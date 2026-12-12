import csv
import io
import json
import os
import unittest
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch
from werkzeug.security import generate_password_hash

from app import create_app
import db
from services.balance_snapshot_service import create_monthly_snapshot


class SavepointConnectionProxy:
    """Wraps a real PostgreSQL connection using SAVEPOINTs so route commits persist
    within a single UAT test, route rollbacks revert to the last savepoint, and
    tearDown rolls back everything cleanly without mutating real user data."""

    def __init__(self, real_conn):
        self._conn = real_conn
        self._sp = 0
        with self._conn.cursor() as cur:
            cur.execute(f"SAVEPOINT uat_sp_{self._sp}")

    def cursor(self, *args, **kwargs):
        return self._conn.cursor(*args, **kwargs)

    def commit(self):
        self._sp += 1
        with self._conn.cursor() as cur:
            cur.execute(f"SAVEPOINT uat_sp_{self._sp}")

    def rollback(self):
        with self._conn.cursor() as cur:
            cur.execute(f"ROLLBACK TO SAVEPOINT uat_sp_{self._sp}")
            cur.execute(f"SAVEPOINT uat_sp_{self._sp}")

    def close(self):
        # Outer tearDown rolls back and closes the real connection
        pass


class MetronixUATSuite(unittest.TestCase):
    """End-to-end User Acceptance Test suite running against live PostgreSQL in rolled-back transactions."""

    def setUp(self):
        if not os.environ.get('DB_PASSWORD'):
            os.environ['DB_PASSWORD'] = 'abc123456'
        self.real_conn = db.get_db_connection()
        self.real_conn.autocommit = False
        self.proxy_conn = SavepointConnectionProxy(self.real_conn)

        @contextmanager
        def _uat_db_connection():
            try:
                yield self.proxy_conn
            except Exception:
                self.proxy_conn.rollback()
                raise

        self._patches = [
            patch('db.db_connection', _uat_db_connection),
            patch('routes.auth.db_connection', _uat_db_connection),
            patch('routes.dashboard.db_connection', _uat_db_connection),
            patch('routes.account.db_connection', _uat_db_connection),
            patch('routes.transaction.db_connection', _uat_db_connection),
            patch('routes.balance.db_connection', _uat_db_connection),
            patch('routes.budget.db_connection', _uat_db_connection),
            patch('routes.goals.db_connection', _uat_db_connection),
            patch('routes.investment.db_connection', _uat_db_connection),
            patch('routes.analytics.db_connection', _uat_db_connection),
            patch('routes.report.db_connection', _uat_db_connection),
            patch('routes.settings.db_connection', _uat_db_connection),
            patch('services.balance_snapshot_service.db_connection', _uat_db_connection),
        ]
        for p in self._patches:
            p.start()

        self.app = create_app(start_scheduler=False)
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

        # Create an isolated UAT test user inside the rolled-back transaction
        with self.real_conn.cursor() as cur:
            cur.execute("""
                INSERT INTO users (email, password, created_at, updated_at)
                VALUES (%s, %s, NOW(), NOW())
                RETURNING id
            """, ('uat_qa@metronix.test', generate_password_hash('QaPass#2026')))
            self.uid = cur.fetchone()['id']

            # Create a second user to test cross-user IDOR isolation
            cur.execute("""
                INSERT INTO users (email, password, created_at, updated_at)
                VALUES (%s, %s, NOW(), NOW())
                RETURNING id
            """, ('other_user@metronix.test', generate_password_hash('OtherPass#2026')))
            self.other_uid = cur.fetchone()['id']

            cur.execute("""
                INSERT INTO accounts (user_id, name, type, opening_balance, balance, allow_negative, is_active, created_at, updated_at)
                VALUES (%s, 'Other Secret Wallet', 'cash', 9999, 9999, FALSE, TRUE, NOW(), NOW())
                RETURNING id
            """, (self.other_uid,))
            self.other_acct_id = cur.fetchone()['id']

            # Seed income & expense categories for UAT user
            cur.execute("""
                INSERT INTO categories (user_id, name, type, is_active, created_at)
                VALUES (%s, 'UAT Salary', 'income', TRUE, NOW())
                RETURNING id
            """, (self.uid,))
            self.cat_income = cur.fetchone()['id']

            cur.execute("""
                INSERT INTO categories (user_id, name, type, is_active, created_at)
                VALUES (%s, 'UAT Food', 'expense', TRUE, NOW())
                RETURNING id
            """, (self.uid,))
            self.cat_food = cur.fetchone()['id']

            cur.execute("""
                INSERT INTO categories (user_id, name, type, is_active, created_at)
                VALUES (%s, 'UAT Utilities', 'expense', TRUE, NOW())
                RETURNING id
            """, (self.uid,))
            self.cat_util = cur.fetchone()['id']

        self.proxy_conn.commit()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self.real_conn.rollback()
        self.real_conn.close()

    def _login(self):
        return self.client.post('/login', data={
            'email': 'uat_qa@metronix.test',
            'password': 'QaPass#2026',
        }, follow_redirects=False)

    def _get_balance(self, acct_id):
        with self.real_conn.cursor() as cur:
            cur.execute("SELECT balance, is_active, name, type FROM accounts WHERE id = %s", (acct_id,))
            return cur.fetchone()

    # ------------------------------------------------------------------
    # UAT-AUTH-01 & 02: Access Control, Login, Invalid Login, Logout
    # ------------------------------------------------------------------
    def test_uat_auth_01_protected_routes_require_login(self):
        protected = [
            '/dashboard/', '/transaction/', '/account/', '/budget/',
            '/goals/', '/balance/', '/investment/', '/analytics/', '/report/', '/settings/',
            '/report/pdf', '/report/export',
        ]
        for route in protected:
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 302, f"{route} did not redirect when logged out")
            self.assertIn('/login', resp.headers['Location'])

    def test_uat_auth_02_login_invalid_and_logout_lifecycle(self):
        bad = self.client.post('/login', data={'email': 'uat_qa@metronix.test', 'password': 'wrong'})
        self.assertEqual(bad.status_code, 200)
        self.assertIn(b'Invalid email or password', bad.data)

        ok = self._login()
        self.assertEqual(ok.status_code, 302)
        self.assertIn('/dashboard', ok.headers['Location'])

        dash = self.client.get('/dashboard/')
        self.assertEqual(dash.status_code, 200)

        out = self.client.get('/logout')
        self.assertEqual(out.status_code, 302)
        after = self.client.get('/dashboard/')
        self.assertEqual(after.status_code, 302)

    # ------------------------------------------------------------------
    # UAT-ACC-01 & 02: Account Creation, Liability Sign, Edit, Archive vs Hard Delete
    # ------------------------------------------------------------------
    def test_uat_acc_01_02_crud_liability_sign_and_archive_on_linked_txns(self):
        # NOTE: Let's verify whether add_account works cleanly against live Postgres constraints!
        self._login()
        r1 = self.client.post('/account/add', data={'name': 'UAT Cash', 'type': 'cash', 'opening_balance': '1000'})
        self.assertEqual(r1.status_code, 302)
        r2 = self.client.post('/account/add', data={'name': 'UAT Card', 'type': 'credit', 'opening_balance': '400'})
        self.assertEqual(r2.status_code, 302)

        with self.real_conn.cursor() as cur:
            cur.execute("SELECT id, name, type, balance, is_active FROM accounts WHERE user_id = %s ORDER BY id", (self.uid,))
            accts = cur.fetchall()

        self.assertEqual(len(accts), 2)
        cash_id, card_id = accts[0]['id'], accts[1]['id']
        self.assertEqual(float(accts[0]['balance']), 1000.0)
        self.assertEqual(float(accts[1]['balance']), -400.0)  # positive input auto-flipped for liability

        # Edit UAT Cash name
        self.client.post(f'/account/edit/{cash_id}', data={'name': 'UAT Main Cash', 'type': 'cash', 'is_active': 'true'})
        self.assertEqual(self._get_balance(cash_id)['name'], 'UAT Main Cash')

        # Unlinked account (card_id) -> hard deleted
        self.client.post(f'/account/delete/{card_id}')
        self.assertIsNone(self._get_balance(card_id))

        # Add a transaction to cash_id, then delete cash_id -> must ARCHIVE (is_active = FALSE), not delete
        self.client.post('/transaction/add', data={
            'date': '2026-12-10', 'type': 'expense', 'amount': '50',
            'account_id': str(cash_id), 'category_id': str(self.cat_food), 'description': 'Lunch',
        })
        self.client.post(f'/account/delete/{cash_id}')
        archived = self._get_balance(cash_id)
        self.assertIsNotNone(archived)
        self.assertFalse(archived['is_active'])
        self.assertEqual(float(archived['balance']), 950.0)

    # ------------------------------------------------------------------
    # UAT-TXN-01..04: Income, Expense, Transfer, Edit, Delete, Filters, IDOR
    # ------------------------------------------------------------------
    def test_uat_txn_01_02_03_04_full_ledger_reconciliation_and_idor(self):
        self._login()
        with self.real_conn.cursor() as cur:
            cur.execute("""
                INSERT INTO accounts (user_id, name, type, opening_balance, balance, allow_negative, is_active, created_at, updated_at)
                VALUES (%s, 'Wallet A', 'savings', 2000, 2000, FALSE, TRUE, NOW(), NOW())
                RETURNING id
            """, (self.uid,))
            acct_a = cur.fetchone()['id']
            cur.execute("""
                INSERT INTO accounts (user_id, name, type, opening_balance, balance, allow_negative, is_active, created_at, updated_at)
                VALUES (%s, 'Wallet B', 'ewallet', 500, 500, FALSE, TRUE, NOW(), NOW())
                RETURNING id
            """, (self.uid,))
            acct_b = cur.fetchone()['id']
        self.proxy_conn.commit()

        # 1. Income +1500 on A -> 3500
        self.client.post('/transaction/add', data={
            'date': '2026-12-05', 'type': 'income', 'amount': '1500',
            'account_id': str(acct_a), 'category_id': str(self.cat_income), 'description': 'Bonus',
        })
        self.assertEqual(float(self._get_balance(acct_a)['balance']), 3500.0)

        # 2. Expense -200 on A -> 3300
        self.client.post('/transaction/add', data={
            'date': '2026-12-06', 'type': 'expense', 'amount': '200',
            'account_id': str(acct_a), 'category_id': str(self.cat_food), 'description': 'Groceries',
        })
        self.assertEqual(float(self._get_balance(acct_a)['balance']), 3300.0)

        # 3. Transfer 300 from A to B -> A=3000, B=800
        self.client.post('/transaction/add_transfer', data={
            'date': '2026-12-07', 'from_account_id': str(acct_a), 'to_account_id': str(acct_b), 'amount': '300',
        })
        self.assertEqual(float(self._get_balance(acct_a)['balance']), 3000.0)
        self.assertEqual(float(self._get_balance(acct_b)['balance']), 800.0)

        # Verify Transfer category shows as 'Transfer' on page
        page = self.client.get('/transaction/?year=2026&month=12')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'Transfer', page.data)

        # 4. Edit the 200 expense on A -> change to 350 expense on B! (A goes 3000->3200, B goes 800->450)
        with self.real_conn.cursor() as cur:
            cur.execute("SELECT id FROM transactions WHERE user_id = %s AND description = 'Groceries'", (self.uid,))
            exp_id = cur.fetchone()['id']

        edit_resp = self.client.post(f'/transaction/edit/{exp_id}', data={
            'txn_type': 'expense', 'date': '2026-12-06', 'amount': '350',
            'account_id': str(acct_b), 'category_id': str(self.cat_food),
            'description': 'Big Groceries', 'year': '2026', 'month': '12', 'type': 'expense',
        })
        self.assertEqual(edit_resp.status_code, 302)
        self.assertIn('type=expense', edit_resp.headers['Location'])
        self.assertEqual(float(self._get_balance(acct_a)['balance']), 3200.0)
        self.assertEqual(float(self._get_balance(acct_b)['balance']), 450.0)

        # 5. Delete edited expense -> B restored from 450 to 800, filter preserved
        del_resp = self.client.post(f'/transaction/delete/{exp_id}', data={
            'year': '2026', 'month': '12', 'type': 'expense', 'category': 'UAT Food',
        })
        self.assertIn('category=UAT+Food', del_resp.headers['Location'])
        self.assertEqual(float(self._get_balance(acct_b)['balance']), 800.0)

        # 6. Overdraft protection (DEF-05): expense > balance on allow_negative=FALSE must be blocked
        self.client.post('/transaction/add', data={
            'date': '2026-12-08', 'type': 'expense', 'amount': '99999',
            'account_id': str(acct_b), 'category_id': str(self.cat_food), 'description': 'Overdraft',
        })
        self.assertEqual(float(self._get_balance(acct_b)['balance']), 800.0)

        # 7. IDOR attempt: try charging other user's account -> must not change other_acct_id
        self.client.post('/transaction/add', data={
            'date': '2026-12-08', 'type': 'expense', 'amount': '500',
            'account_id': str(self.other_acct_id), 'category_id': str(self.cat_food), 'description': 'Hack',
        })
        self.assertEqual(float(self._get_balance(self.other_acct_id)['balance']), 9999.0)

    # ------------------------------------------------------------------
    # UAT-BAL-01 & SNAP-01: Balance Sheet & Historical Snapshot Accuracy
    # ------------------------------------------------------------------
    def test_uat_bal_and_snapshot_accuracy(self):
        self._login()
        with self.real_conn.cursor() as cur:
            cur.execute("""
                INSERT INTO accounts (user_id, name, type, opening_balance, balance, allow_negative, is_active, created_at, updated_at)
                VALUES
                    (%s, 'Savings', 'savings', 5000, 5000, FALSE, TRUE, TIMESTAMP '2026-01-01 00:00:00', NOW()),
                    (%s, 'Loan', 'short-term loan', -1200, -1200, TRUE, TRUE, TIMESTAMP '2026-01-01 00:00:00', NOW())
                RETURNING id
            """, (self.uid, self.uid))
            sav_id = cur.fetchall()[0]['id']
        self.proxy_conn.commit()

        # Record a Dec 2026 income of +1000 (so current balance becomes 6000, while Nov 2026 was 5000)
        self.client.post('/transaction/add', data={
            'date': '2026-12-05', 'type': 'income', 'amount': '1000',
            'account_id': str(sav_id), 'category_id': str(self.cat_income), 'description': 'Dec Pay',
        })
        self.assertEqual(float(self._get_balance(sav_id)['balance']), 6000.0)

        # Snapshot for Nov 2026 must back out Dec's +1000 -> Nov assets=5000, liab=-1200, nw=3800
        create_monthly_snapshot(self.uid, 2026, 11)
        create_monthly_snapshot(self.uid, 2026, 11)  # idempotent second call
        with self.real_conn.cursor() as cur:
            cur.execute("SELECT total_assets, total_liabilities, net_worth FROM balance_snapshots WHERE user_id = %s", (self.uid,))
            snaps = cur.fetchall()
        self.assertEqual(len(snaps), 1)
        self.assertEqual(float(snaps[0]['total_assets']), 5000.0)
        self.assertEqual(float(snaps[0]['net_worth']), 3800.0)

        # Balance page for past year 2024 must still show live totals (6000 / -1200 / 4800)
        bal_2024 = self.client.get('/balance/?year=2024')
        self.assertEqual(bal_2024.status_code, 200)
        self.assertIn(b'RM 6,000.00', bal_2024.data)
        self.assertIn(b'RM -1,200.00', bal_2024.data)
        self.assertIn(b'RM 4,800.00', bal_2024.data)

    # ------------------------------------------------------------------
    # UAT-BUD-01 & GOAL-01 & INV-01 & ANA-01 & REP-01
    # ------------------------------------------------------------------
    def test_uat_budget_goals_investments_analytics_and_reports(self):
        self._login()
        with self.real_conn.cursor() as cur:
            cur.execute("""
                INSERT INTO accounts (user_id, name, type, opening_balance, balance, allow_negative, is_active, created_at, updated_at)
                VALUES (%s, 'Goal Savings', 'savings', 10000, 10000, FALSE, TRUE, NOW(), NOW())
                RETURNING id
            """, (self.uid,))
            sav_id = cur.fetchone()['id']
        self.proxy_conn.commit()

        # Budget: load current month (auto-seeds rows), edit UAT Food budget to 800, verify past month edit blocked
        today = date.today()
        b_page = self.client.get(f'/budget/?year={today.year}&month={today.month}')
        self.assertEqual(b_page.status_code, 200)
        self.client.post('/budget/edit', data={
            'category_id': str(self.cat_food), 'amount': '800', 'year': str(today.year), 'month': str(today.month),
        })
        self.client.post('/budget/edit', data={
            'category_id': str(self.cat_food), 'amount': '9999', 'year': '2024', 'month': '1',
        })
        b_after = self.client.get(f'/budget/?year={today.year}&month={today.month}')
        self.assertIn(b'RM 800.00', b_after.data)
        self.assertNotIn(b'RM 9,999.00', b_after.data)

        # Goals: 1 completed goal (target 5000 <= balance 10000) & 1 active goal (target 25000)
        self.client.post('/goals/add', data={
            'name': 'Done Emergency', 'goal_type': 'savings', 'target_amount': '5000',
            'linked_account_id': str(sav_id), 'target_date': '2027-12-31',
        })
        self.client.post('/goals/add', data={
            'name': 'Active House', 'goal_type': 'savings', 'target_amount': '25000',
            'linked_account_id': str(sav_id), 'target_date': '2028-12-31',
        })
        g_page = self.client.get('/goals/')
        self.assertEqual(g_page.status_code, 200)
        self.assertIn(b'Done Emergency', g_page.data)
        self.assertIn(b'Active House', g_page.data)

        # Dashboard must show Active House (40%) and HIDE Done Emergency (completed)
        d_page = self.client.get('/dashboard/')
        self.assertEqual(d_page.status_code, 200)
        self.assertIn(b'Active House', d_page.data)
        self.assertNotIn(b'Done Emergency', d_page.data)

        # Investments: link to investment account -> syncs account balance without double-counting
        with self.real_conn.cursor() as cur:
            cur.execute("""
                INSERT INTO accounts (user_id, name, type, opening_balance, balance, allow_negative, is_active, created_at, updated_at)
                VALUES (%s, 'UAT Brokerage', 'investment', 0, 0, FALSE, TRUE, NOW(), NOW())
                RETURNING id
            """, (self.uid,))
            inv_acct_id = cur.fetchone()['id']
        self.proxy_conn.commit()

        self.client.post('/investment/add', data={
            'name': 'NVDA', 'investment_type': 'stock', 'quantity': '5',
            'cost_basis': '2000', 'current_value': '2600', 'linked_account_id': str(inv_acct_id),
        })
        self.assertEqual(float(self._get_balance(inv_acct_id)['balance']), 2600.0)

        self.client.post('/investment/add', data={
            'name': 'Sold ETF', 'investment_type': 'etf', 'quantity': '0',
            'cost_basis': '1000', 'current_value': '1350', 'linked_account_id': '',
        })
        inv_page = self.client.get('/investment/')
        self.assertEqual(inv_page.status_code, 200)
        self.assertIn(b'RM 600.00', inv_page.data)   # unrealized +600
        self.assertIn(b'RM 350.00', inv_page.data)   # realized +350

        # Settings: add, edit, and delete category
        s_page = self.client.get('/settings/')
        self.assertEqual(s_page.status_code, 200)
        self.client.post('/settings/categories/add', data={'name': 'UAT Health', 'type': 'expense'})
        with self.real_conn.cursor() as cur:
            cur.execute("SELECT id FROM categories WHERE user_id = %s AND name = 'UAT Health'", (self.uid,))
            health_id = cur.fetchone()['id']
        self.client.post(f'/settings/categories/edit/{health_id}', data={'name': 'UAT Medical', 'is_active': 'true'})
        self.client.post(f'/settings/categories/delete/{health_id}')
        with self.real_conn.cursor() as cur:
            cur.execute("SELECT id FROM categories WHERE id = %s", (health_id,))
            self.assertIsNone(cur.fetchone())

        # Analytics across all 4 filter modes
        for q in ('period=year&year=2026', 'period=month&year=2026&month=12', 'period=quarter&year=2026&quarter=4', 'period=custom&start_date=2026-01-01&end_date=2026-12-31'):
            a_resp = self.client.get(f'/analytics/?{q}')
            self.assertEqual(a_resp.status_code, 200)

        # Reports: HTML + PDF + all 4 datasets in CSV & JSON
        rep_page = self.client.get('/report/?year=2026')
        self.assertEqual(rep_page.status_code, 200)

        pdf_resp = self.client.get('/report/pdf?year=2026')
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertTrue(pdf_resp.data.startswith(b'%PDF-'))

        for ds in ('transactions', 'assets', 'liabilities', 'investments'):
            csv_r = self.client.get(f'/report/export?year=2026&dataset={ds}&format=csv')
            self.assertEqual(csv_r.status_code, 200)
            parsed_csv = list(csv.reader(io.StringIO(csv_r.data.decode('utf-8'))))
            self.assertGreaterEqual(len(parsed_csv), 1)

            json_r = self.client.get(f'/report/export?year=2026&dataset={ds}&format=json')
            self.assertEqual(json_r.status_code, 200)
            parsed_json = json.loads(json_r.data.decode('utf-8'))
            self.assertEqual(parsed_json['dataset'], ds)

    # ------------------------------------------------------------------
    # UAT-DEF-01: Archived account excluded from balances & dropdowns
    # ------------------------------------------------------------------
    def test_uat_def01_archived_account_excluded_everywhere(self):
        self._login()
        self.client.post('/account/add', data={'name': 'Active Cash', 'type': 'cash', 'opening_balance': '1000'})
        self.client.post('/account/add', data={'name': 'Old Savings', 'type': 'savings', 'opening_balance': '5000'})
        with self.real_conn.cursor() as cur:
            cur.execute("SELECT id, name FROM accounts WHERE user_id = %s ORDER BY id", (self.uid,))
            rows = cur.fetchall()
        old_id = [r['id'] for r in rows if r['name'] == 'Old Savings'][0]

        # Link a transaction so deleting archives Old Savings (balance 4900, is_active FALSE)
        self.client.post('/transaction/add', data={
            'date': '2026-12-10', 'type': 'expense', 'amount': '100',
            'account_id': str(old_id), 'category_id': str(self.cat_food), 'description': 'Archived Acct Txn',
        })
        self.client.post(f'/account/delete/{old_id}')
        self.assertFalse(self._get_balance(old_id)['is_active'])

        # Dashboard & Balance Sheet must only count Active Cash (RM 1,000.00)
        dash = self.client.get('/dashboard/')
        self.assertIn(b'RM 1,000.00', dash.data)
        self.assertNotIn(b'RM 5,900.00', dash.data)

        bal = self.client.get('/balance/?year=2026')
        self.assertIn(b'RM 1,000.00', bal.data)
        self.assertNotIn(b'RM 5,900.00', bal.data)

        # Historical transaction remains visible, but Old Savings is hidden from Goals dropdown
        txn_page = self.client.get('/transaction/?year=2026&month=12')
        self.assertIn(b'Archived Acct Txn', txn_page.data)
        goals_page = self.client.get('/goals/')
        self.assertNotIn(b'Old Savings', goals_page.data)

    # ------------------------------------------------------------------
    # UAT-DEF-02: Single Portfolio investment account & zero double-count
    # ------------------------------------------------------------------
    def test_uat_def02_single_portfolio_investment_account_sync(self):
        self._login()

        # Creating an investment account directly on /account/add must be blocked with flash
        add_inv = self.client.post('/account/add', data={
            'name': 'Manual Inv', 'type': 'investment', 'opening_balance': '5000',
        }, follow_redirects=True)
        self.assertEqual(add_inv.status_code, 200)
        self.assertIn(b'mx-flash-container', add_inv.data)
        self.assertNotIn(b'Manual Inv', add_inv.data)

        # Loading /account/ auto-creates the single Portfolio account
        acct_page = self.client.get('/account/')
        self.assertEqual(acct_page.status_code, 200)
        self.assertIn(b'Portfolio', acct_page.data)

        with self.real_conn.cursor() as cur:
            cur.execute("SELECT id, name, balance FROM accounts WHERE user_id = %s AND type = 'investment'", (self.uid,))
            inv_accts = cur.fetchall()
        self.assertEqual(len(inv_accts), 1)
        portfolio_id = inv_accts[0]['id']
        self.assertEqual(inv_accts[0]['name'], 'Portfolio')
        self.assertEqual(float(inv_accts[0]['balance']), 0.0)

        # Deleting Portfolio must be blocked with flash
        del_port = self.client.post(f'/account/delete/{portfolio_id}', follow_redirects=True)
        self.assertIn(b'mx-flash-container', del_port.data)
        self.assertIsNotNone(self._get_balance(portfolio_id))

        # Add 2 open holdings (2600 + 1400 = 4000) and 1 closed holding (qty=0, value=1350)
        self.client.post('/investment/add', data={
            'name': 'NVDA', 'investment_type': 'stock', 'quantity': '5',
            'cost_basis': '2000', 'current_value': '2600',
        })
        self.client.post('/investment/add', data={
            'name': 'AAPL', 'investment_type': 'stock', 'quantity': '2',
            'cost_basis': '1000', 'current_value': '1400',
        })
        self.client.post('/investment/add', data={
            'name': 'Closed ETF', 'investment_type': 'etf', 'quantity': '0',
            'cost_basis': '1000', 'current_value': '1350',
        })
        self.assertEqual(float(self._get_balance(portfolio_id)['balance']), 4000.0)

        # Edit NVDA -> 3000, Portfolio becomes 4400
        with self.real_conn.cursor() as cur:
            cur.execute("SELECT id, name FROM investments WHERE user_id = %s", (self.uid,))
            inv_map = {r['name']: r['id'] for r in cur.fetchall()}

        self.client.post(f"/investment/edit/{inv_map['NVDA']}", data={
            'name': 'NVDA', 'investment_type': 'stock', 'quantity': '5',
            'cost_basis': '2000', 'current_value': '3000',
        })
        self.assertEqual(float(self._get_balance(portfolio_id)['balance']), 4400.0)

        # Delete AAPL -> Portfolio becomes 3000
        self.client.post(f"/investment/delete/{inv_map['AAPL']}")
        self.assertEqual(float(self._get_balance(portfolio_id)['balance']), 3000.0)

        # Balance Sheet & Dashboard show RM 3,000.00 (no double-counting to 6,000.00)
        bal = self.client.get('/balance/?year=2026')
        self.assertIn(b'RM 3,000.00', bal.data)
        self.assertNotIn(b'RM 6,000.00', bal.data)

    # ------------------------------------------------------------------
    # UAT-DEF-03..06 & Settings Category Archive / Duplicate Validation
    # ------------------------------------------------------------------
    def test_uat_def03_def04_def05_def06_and_settings_categories(self):
        self._login()

        # DEF-03: Past-year balance chart preserves all 12 months via maskFuture check
        bal_2025 = self.client.get('/balance/?year=2025')
        self.assertEqual(bal_2025.status_code, 200)
        self.assertIn(b'selectedYear = 2025', bal_2025.data)
        self.assertIn(b'maskFuture', bal_2025.data)

        # DEF-04: Transactions pagination DOM & JS present
        txn_page = self.client.get('/transaction/')
        self.assertIn(b'txn-pagination-info', txn_page.data)
        self.assertIn(b'txn-pagination-controls', txn_page.data)
        self.assertIn(b'renderPagination', txn_page.data)

        # DEF-05 & DEF-06: Overdraft rejected AND flash banner rendered
        self.client.post('/account/add', data={'name': 'Strict Wallet', 'type': 'cash', 'opening_balance': '100'})
        with self.real_conn.cursor() as cur:
            cur.execute("SELECT id FROM accounts WHERE user_id = %s AND name = 'Strict Wallet'", (self.uid,))
            w_id = cur.fetchone()['id']

        od_resp = self.client.post('/transaction/add', data={
            'date': '2026-12-10', 'type': 'expense', 'amount': '500',
            'account_id': str(w_id), 'category_id': str(self.cat_food), 'description': 'Too Big',
        }, follow_redirects=True)
        self.assertIn(b'mx-flash-container', od_resp.data)
        self.assertEqual(float(self._get_balance(w_id)['balance']), 100.0)

        # Settings: duplicate category name rejected with flash
        dup_resp = self.client.post('/settings/categories/add', data={
            'name': 'UAT Food', 'type': 'expense',
        }, follow_redirects=True)
        self.assertIn(b'mx-flash-container', dup_resp.data)

        # Settings: deleting a category linked to a transaction archives it instead of hard-deleting
        self.client.post('/transaction/add', data={
            'date': '2026-12-10', 'type': 'expense', 'amount': '20',
            'account_id': str(w_id), 'category_id': str(self.cat_food), 'description': 'Linked Cat',
        })
        self.client.post(f'/settings/categories/delete/{self.cat_food}')
        with self.real_conn.cursor() as cur:
            cur.execute("SELECT is_active FROM categories WHERE id = %s", (self.cat_food,))
            row = cur.fetchone()
        self.assertIsNotNone(row)
        self.assertFalse(row['is_active'])

    # ------------------------------------------------------------------
    # UAT-UI-01: Unified base.html, Card Padding, Account Grid, Analytics Filter
    # ------------------------------------------------------------------
    def test_uat_ui_unification_padding_grid_and_analytics_filter(self):
        self._login()
        pages = [
            '/dashboard/', '/transaction/', '/account/', '/budget/',
            '/goals/', '/balance/', '/investment/', '/analytics/', '/report/', '/settings/',
        ]
        for url in pages:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"{url} returned {resp.status_code}")
            html = resp.data.decode('utf-8')
            self.assertIn('aria-label="Primary Navigation"', html, f"{url} missing unified base.html sidebar")
            self.assertIn('metronix.js', html, f"{url} missing metronix.js")
            settings_pos = html.find('/settings/')
            logout_pos = html.find('/logout')
            self.assertGreater(settings_pos, -1, f"{url} missing Settings nav link")
            self.assertLess(settings_pos, logout_pos, f"{url} Settings link not above Logout")

        # Account page uses 3-column grid (matching other sections) and no investment option in add modal
        acct_html = self.client.get('/account/').data.decode('utf-8')
        self.assertNotIn('lg:grid-cols-4', acct_html)
        self.assertNotIn('value="investment"', acct_html)

        # Analytics Section 7 has In Progress / Completed filter buttons
        ana_html = self.client.get('/analytics/').data.decode('utf-8')
        self.assertIn('In Progress', ana_html)
        self.assertIn('Completed', ana_html)

        # Card padding restored in metronix.css
        css_path = os.path.join(os.path.dirname(__file__), '..', 'static', 'css', 'metronix.css')
        with open(css_path, 'r', encoding='utf-8') as f:
            css = f.read()
        self.assertIn('padding: 1.5rem;', css)


if __name__ == '__main__':
    unittest.main()
