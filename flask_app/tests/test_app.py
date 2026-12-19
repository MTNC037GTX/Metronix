import unittest
from contextlib import contextmanager
from datetime import date
from unittest.mock import MagicMock, patch
from werkzeug.security import generate_password_hash

from app import create_app
import db
from routes.goals import (
    calculate_debt_goal_progress,
    calculate_net_worth_goal_progress,
    calculate_regular_goal_progress,
)
from routes.investment import summarize_investments
from routes.analytics import resolve_time_window
from routes.report import build_data_pdf
from services.balance_snapshot_service import create_monthly_snapshot


class FakeCursor:
    def __init__(self, fetchone_results=None, fetchall_results=None, rowcounts=None):
        self.executed = []
        self._fetchone = list(fetchone_results or [])
        self._fetchall = list(fetchall_results or [])
        self._rowcounts = list(rowcounts or [])
        self.rowcount = 1

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        if self._rowcounts:
            self.rowcount = self._rowcounts.pop(0)
        else:
            self.rowcount = 1

    def fetchone(self):
        return self._fetchone.pop(0) if self._fetchone else None

    def fetchall(self):
        return self._fetchall.pop(0) if self._fetchall else []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeConn:
    def __init__(self, cursor):
        self._cursor = cursor
        self.committed = 0
        self.rolled_back = 0
        self.closed = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1

    def close(self):
        self.closed = True


def _patch_db(module_path, cursor):
    conn = FakeConn(cursor)

    @contextmanager
    def _fake_db_connection():
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    return patch(module_path, _fake_db_connection), conn


class MetronixTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(start_scheduler=False)
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def _login_session(self, user_id=1):
        with self.client.session_transaction() as sess:
            sess['user_id'] = user_id
            sess['user_email'] = 'demo@metronix.com'

    # --- Config & DB lifecycle ---
    def test_app_config_has_no_hardcoded_secret_or_open_scheduler_api(self):
        self.assertNotEqual(self.app.config['SECRET_KEY'], 'your_super_secret_key')
        self.assertFalse(self.app.config.get('SCHEDULER_API_ENABLED', False))

    def test_db_connection_rolls_back_and_closes_on_error(self):
        fake_conn = FakeConn(FakeCursor())
        with patch.object(db, 'get_db_connection', return_value=fake_conn):
            with self.assertRaises(RuntimeError):
                with db.db_connection():
                    raise RuntimeError('boom')
        self.assertEqual(fake_conn.rolled_back, 1)
        self.assertTrue(fake_conn.closed)

    # --- Auth ---
    def test_login_accepts_hashed_password(self):
        pw_hash = generate_password_hash('secret123')
        cur = FakeCursor(fetchone_results=[{'id': 1, 'email': 'a@b.com', 'password': pw_hash}])
        patcher, conn = _patch_db('routes.auth.db_connection', cur)
        with patcher:
            resp = self.client.post('/login', data={'email': 'a@b.com', 'password': 'secret123'})
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/dashboard', resp.headers['Location'])
        self.assertEqual(conn.committed, 0)  # already hashed, no rewrite

    def test_login_upgrades_legacy_plaintext_password_on_success(self):
        cur = FakeCursor(fetchone_results=[{'id': 1, 'email': 'a@b.com', 'password': '123'}])
        patcher, conn = _patch_db('routes.auth.db_connection', cur)
        with patcher:
            resp = self.client.post('/login', data={'email': 'a@b.com', 'password': '123'})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn.committed, 1)
        update_sql, update_params = cur.executed[1]
        self.assertIn('UPDATE users SET password', update_sql)
        self.assertTrue(update_params[0].startswith(('scrypt:', 'pbkdf2:')))

    def test_login_rejects_wrong_password(self):
        pw_hash = generate_password_hash('secret123')
        cur = FakeCursor(fetchone_results=[{'id': 1, 'email': 'a@b.com', 'password': pw_hash}])
        patcher, _ = _patch_db('routes.auth.db_connection', cur)
        with patcher:
            resp = self.client.post('/login', data={'email': 'a@b.com', 'password': 'wrong'})
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'Invalid email or password', resp.data)

    def test_login_respects_safe_next_url(self):
        pw_hash = generate_password_hash('secret123')
        cur = FakeCursor(fetchone_results=[{'id': 1, 'email': 'a@b.com', 'password': pw_hash}])
        patcher, _ = _patch_db('routes.auth.db_connection', cur)
        with patcher:
            resp = self.client.post('/login', data={'email': 'a@b.com', 'password': 'secret123', 'next': '/'})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.headers['Location'], '/')

        cur = FakeCursor(fetchone_results=[{'id': 1, 'email': 'a@b.com', 'password': pw_hash}])
        patcher, _ = _patch_db('routes.auth.db_connection', cur)
        with patcher:
            resp = self.client.post('/login', data={'email': 'a@b.com', 'password': 'secret123', 'next': 'https://evil.com'})
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/dashboard', resp.headers['Location'])

    def test_login_remember_me_sets_permanent_session(self):
        pw_hash = generate_password_hash('secret123')
        cur = FakeCursor(fetchone_results=[{'id': 1, 'email': 'a@b.com', 'password': pw_hash}])
        patcher, _ = _patch_db('routes.auth.db_connection', cur)
        with patcher:
            resp = self.client.post('/login', data={'email': 'a@b.com', 'password': 'secret123', 'remember': 'on'})
        self.assertEqual(resp.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertTrue(sess.permanent)

    def test_add_transfer_persists_custom_description(self):
        self._login_session()
        cur = FakeCursor(rowcounts=[1, 1, 1])
        patcher, conn = _patch_db('routes.transaction.db_connection', cur)
        with patcher:
            resp = self.client.post('/transaction/add_transfer', data={
                'date': '2026-12-19',
                'from_account_id': '1',
                'to_account_id': '2',
                'amount': '150',
                'description': 'ATM Withdrawal',
            })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn.committed, 1)
        insert_sql, insert_params = cur.executed[-1]
        self.assertIn('INSERT INTO transactions', insert_sql)
        self.assertIn('ATM Withdrawal', insert_params)

    # --- Transactions ---
    def test_logged_out_transaction_posts_redirect_to_login(self):
        for path in ('/transaction/add', '/transaction/add_transfer', '/transaction/delete/1'):
            resp = self.client.post(path)
            self.assertEqual(resp.status_code, 302)
            self.assertTrue(resp.headers['Location'].endswith('/login'))

    def test_add_transaction_rejects_invalid_or_negative_amount(self):
        self._login_session()
        cur = FakeCursor()
        patcher, conn = _patch_db('routes.transaction.db_connection', cur)
        with patcher:
            for bad in ('-50', '0', 'abc'):
                resp = self.client.post('/transaction/add', data={
                    'account_id': '1', 'amount': bad, 'type': 'expense'
                })
                self.assertEqual(resp.status_code, 302)
        self.assertEqual(cur.executed, [])
        self.assertEqual(conn.committed, 0)

    def test_add_transaction_blocks_unowned_account_idor(self):
        self._login_session(user_id=1)
        cur = FakeCursor(rowcounts=[0])
        patcher, conn = _patch_db('routes.transaction.db_connection', cur)
        with patcher:
            resp = self.client.post('/transaction/add', data={
                'account_id': '999', 'amount': '50', 'type': 'expense'
            })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn.committed, 0)
        self.assertEqual(conn.rolled_back, 1)
        self.assertEqual(len(cur.executed), 1)
        self.assertIn('AND user_id = %s', cur.executed[0][0])

    def test_add_transfer_blocks_self_transfer_and_unowned_account(self):
        self._login_session(user_id=1)
        cur = FakeCursor(rowcounts=[1, 0])
        patcher, conn = _patch_db('routes.transaction.db_connection', cur)
        with patcher:
            # Self-transfer does not touch DB
            resp = self.client.post('/transaction/add_transfer', data={
                'from_account_id': '2', 'to_account_id': '2', 'amount': '100'
            })
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(cur.executed, [])

            # Transfer to unowned destination rolls back
            resp = self.client.post('/transaction/add_transfer', data={
                'from_account_id': '2', 'to_account_id': '999', 'amount': '100'
            })
            self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn.committed, 0)
        self.assertEqual(conn.rolled_back, 1)

    def test_delete_transaction_is_idempotent_against_double_click(self):
        self._login_session(user_id=1)
        # First click deletes and reverses; second click gets None from DELETE RETURNING
        cur = FakeCursor(fetchone_results=[
            {'account_id': 2, 'transfer_account_id': None, 'amount': 50, 'type': 'expense'},
            None,
        ])
        patcher, conn = _patch_db('routes.transaction.db_connection', cur)
        with patcher:
            resp = self.client.post('/transaction/delete/10', data={
                'year': '2026', 'month': '10', 'type': 'expense', 'category': 'Food', 'search': 'dinner'
            })
            self.client.post('/transaction/delete/10')
        self.assertEqual(conn.committed, 1)
        self.assertIn('year=2026', resp.headers['Location'])
        self.assertIn('month=10', resp.headers['Location'])
        self.assertIn('type=expense', resp.headers['Location'])
        self.assertIn('category=Food', resp.headers['Location'])
        self.assertIn('search=dinner', resp.headers['Location'])
        update_queries = [sql for sql, _ in cur.executed if sql.strip().startswith('UPDATE accounts')]
        self.assertEqual(len(update_queries), 1)
        self.assertIn('AND user_id = %s', update_queries[0])

    # --- Balance ---
    def test_balance_page_past_year_keeps_live_summary_totals(self):
        self._login_session(user_id=1)
        cur = FakeCursor(
            fetchall_results=[
                [
                    {'name': 'Cash', 'type': 'cash', 'balance': 1000.0, 'updated_at': None},
                    {'name': 'Loan', 'type': 'credit', 'balance': -200.0, 'updated_at': None},
                ],
                [],  # no open investments
                [],  # no snapshots for 2025
                [{'year': 2026}],
            ],
        )
        patcher, _ = _patch_db('routes.balance.db_connection', cur)
        with patcher:
            resp = self.client.get('/balance/?year=2025')
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'RM 1,000.00', resp.data)
        self.assertIn(b'RM -200.00', resp.data)
        self.assertIn(b'RM 800.00', resp.data)

    # --- Dashboard ---
    def test_dashboard_uses_last_month_snapshot_for_percent_change(self):
        self._login_session(user_id=1)
        cur = FakeCursor(
            fetchall_results=[
                [{'year': 2026}],  # years
                [],                # monthly income/expense
                [],                # recent txns
                [],                # budget schema cols
                [],                # budget categories
                [{'id': 2, 'name': 'Savings', 'type': 'savings', 'balance': 2500}, {'id': 3, 'name': 'Done', 'type': 'savings', 'balance': 1000}],  # accounts for goals
                [
                    {'name': 'Emergency', 'goal_type': 'savings', 'target_amount': 10000, 'current_amount': 0, 'initial_amount': 0, 'linked_account_id': 2, 'linked_balance': 2500},
                    {'name': 'Done Goal', 'goal_type': 'savings', 'target_amount': 1000, 'current_amount': 0, 'initial_amount': 0, 'linked_account_id': 3, 'linked_balance': 1000},
                ],  # goals
            ],
            fetchone_results=[
                {'income': 500, 'expense': 200},  # current month
                {'income': 400, 'expense': 200},  # last month
                {'total_balance': 1200, 'liquid_balance': 700, 'non_liquid_balance': 500},  # current total assets
                {'total': 0},                     # get_unlinked_investment_total
                {'total_assets': 1000},           # last month snapshot
                {'total_budget': 1000},           # total budget
            ],
        )
        patcher, _ = _patch_db('routes.dashboard.db_connection', cur)
        with patcher:
            resp = self.client.get('/dashboard/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'20.0% from last month', resp.data)
        self.assertIn(b'RM 700.00', resp.data)
        self.assertIn(b'RM 500.00', resp.data)
        self.assertIn(b'25%', resp.data)
        self.assertNotIn(b'Done Goal', resp.data)

    def test_dashboard_respects_selected_month_filter(self):
        self._login_session(user_id=1)
        cur = FakeCursor(
            fetchall_results=[
                [{'year': 2026}],  # years
                [],                # monthly income/expense
                [],                # recent txns
                [{'column_name': 'year'}, {'column_name': 'month'}, {'column_name': 'is_active'}],  # budget cols
                [],                # budget categories
                [],                # accounts for goals
                [],                # goals
            ],
            fetchone_results=[
                {'income': 900, 'expense': 300},  # selected month (Oct 2026)
                {'income': 600, 'expense': 200},  # previous month (Sep 2026)
                {'total_balance': 1000, 'liquid_balance': 1000, 'non_liquid_balance': 0},
                {'total': 0},                     # get_unlinked_investment_total
                {'total_assets': 800},            # prev snapshot
                {'total_budget': 500},            # total budget
            ],
        )
        patcher, _ = _patch_db('routes.dashboard.db_connection', cur)
        with patcher:
            resp = self.client.get('/api/v1/view/dashboard?year=2026&month=10')
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload['selected_year'], 2026)
        self.assertEqual(payload['selected_month'], 10)
        self.assertEqual(cur.executed[2][1], (1, date(2026, 10, 1)))
        self.assertEqual(cur.executed[3][1], (1, date(2026, 9, 30)))
        self.assertEqual(cur.executed[9][1], (1, 2026, 10))
        self.assertEqual(cur.executed[10][1], (date(2026, 10, 1), 1, 2026, 10))

    # --- Budget ---
    def test_budget_uses_transaction_date_and_computes_mom_spent(self):
        self._login_session(user_id=1)
        cur = FakeCursor(
            fetchone_results=[
                None,          # _has_column(budgets, year) -> False (fallback path)
                None,          # _has_column(categories, is_fixed) -> False
                None,          # _has_column(budgets, is_active) -> False
                {'total': 500},  # total_budgeted
                {'total': 150},  # total_spent (selected month)
                {'total': 100},  # prev_spent (last month -> +50.0%)
            ],
            fetchall_results=[[{'category_id': 3, 'category_name': 'Food', 'is_fixed': False, 'is_active': True, 'budgeted': 500, 'spent': 150}]],
        )
        patcher, _ = _patch_db('routes.budget.db_connection', cur)
        with patcher:
            resp = self.client.get('/budget/?year=2026&month=12')
        self.assertEqual(resp.status_code, 200)
        all_sql = '\n'.join(sql for sql, _ in cur.executed)
        self.assertNotIn('account_id = 1', all_sql)
        self.assertNotIn('created_at >=', all_sql)
        self.assertIn(b'50.0%', resp.data)

    def test_edit_budget_rejects_past_month_and_negative_amount(self):
        self._login_session(user_id=1)
        cur = FakeCursor()
        patcher, conn = _patch_db('routes.budget.db_connection', cur)
        with patcher:
            resp1 = self.client.post('/budget/edit', data={'category_id': '3', 'amount': '-10'})
            resp2 = self.client.post('/budget/edit', data={'category_id': '3', 'amount': '500', 'year': '2025', 'month': '1'})
        self.assertEqual(resp1.status_code, 302)
        self.assertEqual(resp2.status_code, 302)
        self.assertEqual(cur.executed, [])
        self.assertEqual(conn.committed, 0)

    def test_edit_transaction_reverses_old_and_applies_new_balance(self):
        self._login_session(user_id=1)
        cur = FakeCursor(fetchone_results=[
            {'account_id': 1, 'transfer_account_id': None, 'amount': 100, 'type': 'expense'},
        ])
        patcher, conn = _patch_db('routes.transaction.db_connection', cur)
        with patcher:
            resp = self.client.post('/transaction/edit/7', data={
                'txn_type': 'expense',
                'date': '2026-12-10',
                'amount': '150',
                'account_id': '2',
                'category_id': '3',
                'description': 'Updated dinner',
                'year': '2026',
                'month': '12',
                'type': 'expense',
            })
        self.assertEqual(resp.status_code, 302)
        self.assertIn('year=2026', resp.headers['Location'])
        self.assertIn('type=expense', resp.headers['Location'])
        self.assertEqual(conn.committed, 1)
        # Reversed +100 on account 1, subtracted -150 on account 2, then updated transaction
        self.assertIn('balance = balance + %s', cur.executed[1][0])
        self.assertEqual(cur.executed[1][1], (100.0, 1, 1))
        self.assertIn('balance = balance - %s', cur.executed[2][0])
        self.assertEqual(cur.executed[2][1], (150.0, 2, 1, 150.0))
        self.assertIn('UPDATE transactions', cur.executed[3][0])

    def test_toggle_fixed_updates_category_when_column_exists(self):
        self._login_session(user_id=1)
        cur = FakeCursor(fetchone_results=[{'?column?': 1}])
        patcher, conn = _patch_db('routes.budget.db_connection', cur)
        with patcher:
            resp = self.client.post('/budget/toggle_fixed/5', data={'year': '2026', 'month': '12'})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn.committed, 1)
        self.assertIn('SET is_fixed = NOT COALESCE(is_fixed, FALSE)', cur.executed[1][0])

    # --- Goals ---
    def test_goal_progress_handles_zero_target_and_debt_initial_amount(self):
        _, _, ratio, _ = calculate_regular_goal_progress({'target_amount': 0, 'current_amount': 50, 'linked_account_id': None})
        self.assertEqual(ratio, 0.0)

        _, _, ratio, _ = calculate_net_worth_goal_progress({'target_amount': 0}, [{'type': 'cash', 'balance': 100}])
        self.assertEqual(ratio, 0.0)

        # Debt goal with explicit initial_amount tracks reduction against custom target
        current, target, ratio, _ = calculate_debt_goal_progress({
            'target_amount': 5000,
            'initial_amount': 10000,
            'linked_account_id': 6,
            'linked_balance': -8000,
        })
        self.assertEqual((current, target, ratio), (2000.0, 5000.0, 0.4))

        # Legacy debt goal with initial_amount=0 falls back to target
        current, target, ratio, _ = calculate_debt_goal_progress({
            'target_amount': -30000,
            'initial_amount': 0,
            'linked_account_id': 17,
            'linked_balance': -15000,
        })
        self.assertEqual((current, target, ratio), (15000.0, 30000.0, 0.5))

    def test_add_goal_blocks_unowned_linked_account_idor(self):
        self._login_session(user_id=1)
        cur = FakeCursor(fetchone_results=[None])
        patcher, conn = _patch_db('routes.goals.db_connection', cur)
        with patcher:
            resp = self.client.post('/goals/add', data={
                'name': 'Debt',
                'goal_type': 'debt',
                'target_amount': '1000',
                'linked_account_id': '999',
                'target_date': '2027-01-01',
            })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn.committed, 0)
        self.assertEqual(len(cur.executed), 1)
        self.assertIn('AND user_id = %s', cur.executed[0][0])

    def test_generate_goal_recommendations_uses_financial_status(self):
        from routes.goals import generate_goal_recommendations
        accounts = [
            {'id': 1, 'name': 'Maybank', 'type': 'savings', 'balance': 1000},
            {'id': 2, 'name': 'Card', 'type': 'credit', 'balance': -1500},
            {'id': 3, 'name': 'Portfolio', 'type': 'investment', 'balance': 5000},
        ]
        recs = generate_goal_recommendations(accounts, avg_monthly_income=3000, avg_monthly_expense=2000, existing_goals=[], today=date(2026, 12, 13))
        self.assertEqual(len(recs), 3)
        self.assertEqual(recs[0]['goal_type'], 'savings')     # Emergency Fund (runway 0.5 mo < 3 mo)
        self.assertEqual(recs[1]['goal_type'], 'debt')        # Pay Off Card (-1500)
        self.assertEqual(recs[2]['goal_type'], 'investment')  # Portfolio milestone
        self.assertEqual(recs[0]['linked_account_id'], 1)
        self.assertEqual(recs[1]['linked_account_id'], 2)
        self.assertEqual(recs[2]['linked_account_id'], 3)

    # --- Snapshot Service ---
    def test_create_monthly_snapshot_locks_and_inserts_once(self):
        cur = FakeCursor(
            fetchone_results=[None, {'total': 0}],
            fetchall_results=[[
                {'type': 'cash', 'balance': 1500},
                {'type': 'credit', 'balance': -300},
            ]],
        )
        patcher, conn = _patch_db('services.balance_snapshot_service.db_connection', cur)
        with patcher:
            create_monthly_snapshot(1, 2026, 11)
        self.assertEqual(conn.committed, 1)
        self.assertIn('pg_advisory_xact_lock', cur.executed[0][0])
        insert_sql, insert_params = cur.executed[-1]
        self.assertIn('INSERT INTO balance_snapshots', insert_sql)
        self.assertEqual(insert_params, (1, date(2026, 11, 30), 1500.0, -300.0, 1200.0))

    # --- Goals Edit / Delete ---
    def test_edit_and_delete_goal_scoped_to_user(self):
        self._login_session(user_id=1)
        cur = FakeCursor(fetchone_results=[
            {'linked_account_id': 2, 'initial_amount': 0, 'current_amount': 100},
            {'balance': 2500},
        ])
        patcher, conn = _patch_db('routes.goals.db_connection', cur)
        with patcher:
            resp = self.client.post('/goals/edit/5', data={
                'name': 'Emergency Updated',
                'goal_type': 'savings',
                'target_amount': '15000',
                'linked_account_id': '2',
                'target_date': '2027-06-01',
            })
            self.assertEqual(resp.status_code, 302)
            resp2 = self.client.post('/goals/delete/5')
            self.assertEqual(resp2.status_code, 302)
        self.assertEqual(conn.committed, 2)
        self.assertIn('UPDATE financial_goals', cur.executed[2][0])
        self.assertIn('DELETE FROM financial_goals WHERE id = %s AND user_id = %s', cur.executed[3][0])

    # --- Accounts Edit / Archive / Delete ---
    def test_delete_account_archives_when_linked_and_deletes_when_unlinked(self):
        self._login_session(user_id=1)
        # Case 1: has_links = True -> archives
        cur1 = FakeCursor(fetchone_results=[{'id': 2, 'type': 'savings'}, {'has_links': True}])
        patcher1, conn1 = _patch_db('routes.account.db_connection', cur1)
        with patcher1:
            resp = self.client.post('/account/delete/2')
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn1.committed, 1)
        self.assertIn('UPDATE accounts SET is_active = FALSE', cur1.executed[2][0])

        # Case 2: has_links = False -> hard deletes
        cur2 = FakeCursor(fetchone_results=[{'id': 9, 'type': 'cash'}, {'has_links': False}])
        patcher2, conn2 = _patch_db('routes.account.db_connection', cur2)
        with patcher2:
            resp = self.client.post('/account/delete/9')
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn2.committed, 1)
        self.assertIn('DELETE FROM accounts WHERE id = %s AND user_id = %s', cur2.executed[2][0])

    def test_edit_account_updates_name_type_and_status(self):
        self._login_session(user_id=1)
        cur = FakeCursor()
        patcher, conn = _patch_db('routes.account.db_connection', cur)
        with patcher:
            resp = self.client.post('/account/edit/2', data={
                'name': 'Main Savings', 'type': 'Savings', 'is_active': 'false'
            })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn.committed, 1)
        sql, params = cur.executed[0]
        self.assertIn('UPDATE accounts', sql)
        self.assertEqual(params, ('Main Savings', 'savings', False, 2, 1))

    # --- Investments ---
    def test_investment_realized_vs_unrealized_gain_tracking(self):
        holdings, summary, alloc = summarize_investments([
            {'id': 1, 'name': 'AAPL', 'investment_type': 'stock', 'quantity': 10, 'cost_basis': 4500, 'current_value': 5200, 'linked_account_id': 2, 'linked_account_name': 'Savings', 'updated_at': None},
            {'id': 2, 'name': 'ETH Sold', 'investment_type': 'crypto', 'quantity': 0, 'cost_basis': 3000, 'current_value': 3900, 'linked_account_id': None, 'linked_account_name': None, 'updated_at': None},
        ])
        self.assertEqual(summary['total_value'], 5200.0)
        self.assertEqual(summary['unrealized_gain'], 700.0)
        self.assertEqual(summary['realized_gain'], 900.0)
        self.assertEqual(summary['open_count'], 1)
        self.assertEqual(summary['closed_count'], 1)
        self.assertEqual(len(alloc), 1)  # only open holdings in allocation
        self.assertFalse(holdings[0]['is_realized'])
        self.assertTrue(holdings[1]['is_realized'])

    def test_investment_add_blocks_unowned_account_idor(self):
        self._login_session(user_id=1)
        cur = FakeCursor(fetchone_results=[None])
        patcher, conn = _patch_db('routes.investment.db_connection', cur)
        with patcher:
            resp = self.client.post('/investment/add', data={
                'name': 'VOO', 'investment_type': 'etf', 'quantity': '5',
                'cost_basis': '2000', 'current_value': '2200', 'linked_account_id': '999',
            })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(conn.committed, 0)
        self.assertEqual(len(cur.executed), 1)

    # --- Analytics ---
    def test_analytics_time_window_modes(self):
        from werkzeug.datastructures import MultiDict
        today = date(2026, 12, 12)
        w_m = resolve_time_window(MultiDict({'period': 'month', 'year': '2026', 'month': '3'}), today)
        self.assertEqual((w_m['start'], w_m['end']), (date(2026, 3, 1), date(2026, 3, 31)))
        w_q = resolve_time_window(MultiDict({'period': 'quarter', 'year': '2026', 'quarter': '2'}), today)
        self.assertEqual((w_q['start'], w_q['end']), (date(2026, 4, 1), date(2026, 6, 30)))
        w_c = resolve_time_window(MultiDict({'period': 'custom', 'start_date': '2026-05-01', 'end_date': '2026-05-20'}), today)
        self.assertEqual((w_c['start'], w_c['end']), (date(2026, 5, 1), date(2026, 5, 20)))

    def test_analytics_excludes_inactive_budgets_from_section5(self):
        self._login_session(user_id=1)
        cur = FakeCursor(
            fetchone_results=[
                None,  # _has_is_fixed_column
                {'income': 0, 'expense': 0},  # prev period totals
            ],
            fetchall_results=[
                [{'year': 2026}],  # years
                [{'column_name': 'year'}, {'column_name': 'month'}, {'column_name': 'is_active'}],  # budget_cols
                [
                    {'date': date(2026, 12, 5), 'amount': 40, 'type': 'expense', 'category_name': 'Food', 'is_fixed': None, 'category_id': 1},
                    {'date': date(2026, 12, 6), 'amount': 90, 'type': 'expense', 'category_name': 'Travel', 'is_fixed': None, 'category_id': 2},
                ],  # txns
                [
                    {'y': 2026, 'm': 12, 'category_id': 1, 'category_name': 'Food', 'spent': 40},
                    {'y': 2026, 'm': 12, 'category_id': 2, 'category_name': 'Travel', 'spent': 90},
                ],  # hm_rows
                [
                    {'category_id': 1, 'category_name': 'Food', 'budget': 100, 'budget_active': True},
                    {'category_id': 2, 'category_name': 'Travel', 'budget': 0, 'budget_active': False},
                ],  # budgets
                [],  # accounts
                [],  # snapshots
                [],  # raw_goals
            ],
        )
        patcher, _ = _patch_db('routes.analytics.db_connection', cur)
        with patcher, patch('routes.analytics.get_unlinked_investment_total', return_value=0.0):
            resp = self.client.get('/api/v1/view/analytics?period=year&year=2026')
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual([r['name'] for r in payload['budget_heatmap']], ['Food'])
        by_name = {c['name']: c for c in payload['category_analytics']}
        self.assertTrue(by_name['Food']['budget_active'])
        self.assertFalse(by_name['Travel']['budget_active'])
        self.assertEqual(payload['total_period_budget'], 1200.0)
        self.assertEqual(payload['total_budgeted_actual'], 40.0)

    # --- Report PDF & Export ---
    def test_report_data_pdf_builds_valid_pdf_bytes(self):
        pdf = build_data_pdf({
            'year': 2026,
            'total_income': 60000.0,
            'total_expense': 36000.0,
            'net_cash_flow': 24000.0,
            'savings_rate': 40.0,
            'income_breakdown': [{'category': 'Salary', 'total': 60000.0}],
            'expense_breakdown': [{'category': 'Food', 'total': 12000.0}],
            'monthly_rows': [{'month': 'Jan', 'income': 5000.0, 'expense': 3000.0, 'net': 2000.0}],
            'nw_start': 100000.0,
            'nw_start_label': '31 Jan 2026',
            'nw_end': 133900.0,
            'nw_end_label': 'Current',
            'nw_change': 33900.0,
            'holdings': [],
            'inv_summary': {'total_value': 5200.0, 'total_cost': 4500.0, 'unrealized_gain': 700.0, 'unrealized_pct': 15.56, 'realized_gain': 0.0, 'realized_pct': 0.0},
        })
        self.assertTrue(pdf.startswith(b'%PDF-'))
        self.assertGreater(len(pdf), 500)

    def test_report_export_csv_and_json(self):
        self._login_session(user_id=1)
        sample_row = {
            'id': 1, 'name': 'Cash', 'type': 'cash', 'opening_balance': 100,
            'balance': 200, 'is_active': True, 'created_at': date(2026, 1, 1),
        }
        cur_csv = FakeCursor(fetchall_results=[[sample_row]])
        patcher_csv, _ = _patch_db('routes.report.db_connection', cur_csv)
        with patcher_csv:
            resp_csv = self.client.get('/report/export?year=2026&dataset=assets&format=csv')
        self.assertEqual(resp_csv.status_code, 200)
        self.assertIn('metronix_assets_2026.csv', resp_csv.headers['Content-Disposition'])
        self.assertIn(b'Cash', resp_csv.data)

        cur_json = FakeCursor(fetchall_results=[[sample_row]])
        patcher_json, _ = _patch_db('routes.report.db_connection', cur_json)
        with patcher_json:
            resp_json = self.client.get('/report/export?year=2026&dataset=assets&format=json')
        self.assertEqual(resp_json.status_code, 200)
        self.assertIn('metronix_assets_2026.json', resp_json.headers['Content-Disposition'])
        self.assertIn(b'"dataset": "assets"', resp_json.data)


if __name__ == '__main__':
    unittest.main()
