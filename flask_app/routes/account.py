from collections import defaultdict
from datetime import date, datetime, timedelta
from flask import Blueprint, flash, render_template, session, redirect, url_for, request
from db import db_connection
from services.balance_snapshot_service import LIABILITY_TYPES, LIQUID_ASSETS, sync_portfolio_account

account_bp = Blueprint('account', __name__, template_folder='../templates')

ICON_MAP = {
    'cash': {
        'icon': 'fas fa-wallet',
        'bg_color': 'bg-income/20',
        'icon_color': 'text-income'
    },
    'credit': {
        'icon': 'fas fa-credit-card',
        'bg_color': 'bg-red-400/20',
        'icon_color': 'text-red-400'
    },
    'ewallet': {
        'icon': 'fa-solid fa-mobile-screen-button',
        'bg_color': 'bg-purple-500/20',
        'icon_color': 'text-purple-500'
    },
    'savings': {
        'icon': 'fas fa-piggy-bank',
        'bg_color': 'bg-teal-500/20',
        'icon_color': 'text-teal-500'
    },
    'investment': {
        'icon': 'fas fa-chart-line',
        'bg_color': 'bg-amber-500/20',
        'icon_color': 'text-amber-500'
    },
    'real estate': {
        'icon': 'fas fa-building',
        'bg_color': 'bg-indigo-500/20',
        'icon_color': 'text-indigo-500'
    },
    'property': {
        'icon': 'fas fa-coins',
        'bg_color': 'bg-cyan-500/20',
        'icon_color': 'text-cyan-500'
    },
    'other assets': {
        'icon': 'fas fa-box-archive',
        'bg_color': 'bg-slate-500/20',
        'icon_color': 'text-slate-500'
    },
    'short-term loan': {
        'icon': 'fas fa-hand-holding-dollar',
        'bg_color': 'bg-red-500/20',
        'icon_color': 'text-red-500'
    },
    'long-term loan': {
        'icon': 'fas fa-file-invoice-dollar',
        'bg_color': 'bg-rose-600/20',
        'icon_color': 'text-rose-600'
    },
}


@account_bp.route('/')
def account_dashboard():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))

    now = datetime.now()
    prev_month_last_day = date(now.year, now.month, 1) - timedelta(days=1)

    with db_connection() as conn:
        with conn.cursor() as cur:
            sync_portfolio_account(cur, user_id)
            conn.commit()

            cur.execute("""
                SELECT id, name, type, opening_balance, balance, is_active, created_at
                FROM accounts
                WHERE user_id = %s
                ORDER BY created_at ASC
            """, (user_id,))
            accounts = cur.fetchall()

            # Fetch top 5 recent transactions per account in a single query
            cur.execute("""
                WITH acct_txns AS (
                    SELECT
                        account_id AS acct_id,
                        id, description, amount, type, account_id, transfer_account_id, date,
                        CASE WHEN type = 'transfer' THEN 'out' ELSE type END AS direction
                    FROM transactions
                    WHERE user_id = %s
                    UNION ALL
                    SELECT
                        transfer_account_id AS acct_id,
                        id, description, amount, type, account_id, transfer_account_id, date,
                        'in' AS direction
                    FROM transactions
                    WHERE user_id = %s
                      AND type = 'transfer'
                      AND transfer_account_id IS NOT NULL
                      AND transfer_account_id <> account_id
                ),
                ranked AS (
                    SELECT *, ROW_NUMBER() OVER (PARTITION BY acct_id ORDER BY date DESC, id DESC) AS rn
                    FROM acct_txns
                )
                SELECT acct_id, id, description, amount, type, account_id, transfer_account_id, date, direction
                FROM ranked
                WHERE rn <= 5
                ORDER BY acct_id, date DESC, id DESC
            """, (user_id, user_id))

            txns_by_acct = defaultdict(list)
            for txn in cur.fetchall():
                txn['date'] = txn['date'].strftime('%Y-%m-%d') if txn['date'] else ''
                txns_by_acct[txn['acct_id']].append(txn)

            # Reconstruct end-of-last-month liquid asset balance to match total_active_balance
            cur.execute("""
                SELECT COALESCE(SUM(
                    a.balance - COALESCE((
                        SELECT SUM(
                            CASE
                                WHEN t.type = 'transfer' AND t.account_id = t.transfer_account_id THEN 0
                                WHEN t.type = 'income' AND t.account_id = a.id THEN t.amount
                                WHEN t.type = 'expense' AND t.account_id = a.id THEN -t.amount
                                WHEN t.type = 'transfer' AND t.account_id = a.id THEN -t.amount
                                WHEN t.type = 'transfer' AND t.transfer_account_id = a.id THEN t.amount
                                ELSE 0
                            END
                        )
                        FROM transactions t
                        WHERE t.user_id = a.user_id
                          AND t.date > %s
                          AND (t.account_id = a.id OR t.transfer_account_id = a.id)
                    ), 0)
                ), 0) AS prev_balance
                FROM accounts a
                WHERE a.user_id = %s
                  AND a.is_active = TRUE
                  AND LOWER(a.type) = ANY(%s)
                  AND a.created_at::date <= %s
            """, (prev_month_last_day, user_id, list(LIQUID_ASSETS), prev_month_last_day))
            prev_month_balance = float(cur.fetchone()['prev_balance'] or 0)

    for acct in accounts:
        key = (acct['type'] or '').lower()
        mapping = ICON_MAP.get(key, {})
        acct['icon'] = mapping.get('icon', 'fas fa-exchange-alt')
        acct['bg_color'] = mapping.get('bg_color', 'bg-gray-500/20')
        acct['icon_color'] = mapping.get('icon_color', 'text-gray-500')
        acct['transactions'] = txns_by_acct[acct['id']]

    accounts_by_type = defaultdict(list)
    for acct in accounts:
        acct_type = (acct['type'] or '').lower()
        type_title = 'E-wallet' if acct_type == 'ewallet' else acct_type.title()
        accounts_by_type[type_title].append(acct)

    total_accounts = len(accounts)
    total_active_balance = float(sum(
        acct['balance']
        for acct in accounts
        if acct['is_active']
        and (acct['type'] or '').lower() in LIQUID_ASSETS
    ))

    if prev_month_balance != 0:
        percent_change = round(((total_active_balance - prev_month_balance) / abs(prev_month_balance)) * 100, 1)
    else:
        percent_change = 0.0

    accounts_this_month = sum(
        1 for acct in accounts
        if acct['created_at'].month == now.month
        and acct['created_at'].year == now.year
    )

    return render_template(
        'account.html',
        accounts_by_type=accounts_by_type,
        total_accounts=total_accounts,
        total_active_balance=total_active_balance,
        prev_month_balance=prev_month_balance,
        percent_change=percent_change,
        accounts_this_month=accounts_this_month,
        current_page='account'
    )


@account_bp.route('/add', methods=['POST'])
def add_account():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))

    name = (request.form.get('name') or '').strip()
    type_ = (request.form.get('type') or '').strip().lower()
    opening_balance = request.form.get('opening_balance', 0)

    if not name or not type_:
        flash('Account name and type are required.', 'error')
        return redirect(url_for('account.account_dashboard'))

    if type_ == 'investment':
        flash('Investment holdings are managed in the Investments page (synced to Portfolio automatically).', 'error')
        return redirect(url_for('account.account_dashboard'))

    try:
        opening_balance = float(opening_balance)
    except (TypeError, ValueError):
        opening_balance = 0.0

    is_liability = type_ in LIABILITY_TYPES
    if is_liability and opening_balance > 0:
        opening_balance = -opening_balance

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO accounts (
                    user_id,
                    name,
                    type,
                    opening_balance,
                    balance,
                    allow_negative,
                    is_active,
                    created_at,
                    updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, TRUE, NOW(), NOW())
            """, (
                user_id,
                name,
                type_,
                opening_balance,
                opening_balance,
                is_liability,
            ))
            conn.commit()

    flash(f'Account "{name}" created.', 'success')
    return redirect(url_for('account.account_dashboard'))


@account_bp.route('/edit/<int:account_id>', methods=['POST'])
def edit_account(account_id):
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))

    name = (request.form.get('name') or '').strip()
    type_ = (request.form.get('type') or '').strip().lower()
    is_active = request.form.get('is_active', 'true').lower() in ('true', '1', 'on', 'active')

    if not name or not type_:
        return redirect(url_for('account.account_dashboard'))

    if type_ == 'investment':
        flash('Investment Portfolio is managed automatically from the Investments page.', 'error')
        return redirect(url_for('account.account_dashboard'))

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE accounts
                SET name = %s,
                    type = %s,
                    is_active = %s,
                    updated_at = NOW()
                WHERE id = %s AND user_id = %s AND LOWER(type) <> 'investment'
            """, (name, type_, is_active, account_id, user_id))
            conn.commit()

    return redirect(url_for('account.account_dashboard'))


@account_bp.route('/delete/<int:account_id>', methods=['POST'])
def delete_account(account_id):
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, LOWER(type) AS type FROM accounts WHERE id = %s AND user_id = %s",
                (account_id, user_id),
            )
            acct = cur.fetchone()
            if not acct:
                return redirect(url_for('account.account_dashboard'))
            if acct['type'] == 'investment':
                flash('Portfolio account cannot be deleted; manage holdings on the Investments page.', 'error')
                return redirect(url_for('account.account_dashboard'))

            cur.execute("""
                SELECT (
                    EXISTS (SELECT 1 FROM transactions WHERE account_id = %s OR transfer_account_id = %s)
                    OR EXISTS (SELECT 1 FROM financial_goals WHERE linked_account_id = %s)
                    OR EXISTS (SELECT 1 FROM investments WHERE linked_account_id = %s)
                    OR EXISTS (SELECT 1 FROM budgets WHERE account_id = %s)
                ) AS has_links
            """, (account_id, account_id, account_id, account_id, account_id))
            has_links = cur.fetchone()['has_links']

            if has_links:
                # Preserve ledger history by archiving accounts with linked records
                cur.execute(
                    "UPDATE accounts SET is_active = FALSE, updated_at = NOW() WHERE id = %s AND user_id = %s",
                    (account_id, user_id),
                )
                flash('Account has linked records and was archived.', 'success')
            else:
                cur.execute(
                    "DELETE FROM accounts WHERE id = %s AND user_id = %s",
                    (account_id, user_id),
                )
                flash('Account deleted.', 'success')
            conn.commit()

    return redirect(url_for('account.account_dashboard'))
