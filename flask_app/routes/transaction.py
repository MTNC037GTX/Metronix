from datetime import datetime
from flask import Blueprint, flash, render_template, request, redirect, url_for, session, jsonify
from db import db_connection

transaction_bp = Blueprint('transaction', __name__, url_prefix='/transaction')


@transaction_bp.route('/', methods=['GET'])
def transaction_page():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    today = datetime.today()
    year = request.args.get('year', today.year, type=int)
    month = request.args.get('month', today.month, type=int)
    if not (1 <= month <= 12):
        month = today.month

    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)

    with db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT
                    t.id,
                    t.date,
                    t.description,
                    COALESCE(t.amount, 0) AS amount,
                    t.type,
                    t.category_id,
                    t.account_id,
                    t.transfer_account_id,
                    COALESCE(t.notes, '') AS notes,
                    CASE WHEN t.type = 'transfer' THEN 'Transfer' ELSE c.name END AS category,
                    COALESCE(a.name, '--') AS account,
                    COALESCE(ta.name, '--') AS transfer_account_name,
                    COALESCE(a.balance, 0) AS account_balance
                FROM transactions t
                LEFT JOIN categories c ON t.category_id = c.id
                LEFT JOIN accounts a ON t.account_id = a.id
                LEFT JOIN accounts ta ON t.transfer_account_id = ta.id
                WHERE t.user_id = %s
                  AND EXTRACT(YEAR FROM t.date) = %s
                  AND EXTRACT(MONTH FROM t.date) = %s
                ORDER BY t.date DESC, t.id DESC
            """, (user_id, year, month))
            transactions = cursor.fetchall()

            cursor.execute("""
                SELECT id, name, type
                FROM categories
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY name
            """, (user_id,))
            categories = cursor.fetchall()

            cursor.execute("""
                SELECT id, name, balance
                FROM accounts
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY name
            """, (user_id,))
            accounts = cursor.fetchall()

            cursor.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN type='income' THEN amount END), 0) AS total_income,
                    COALESCE(SUM(CASE WHEN type='expense' THEN amount END), 0) AS total_expense
                FROM transactions
                WHERE user_id = %s
                  AND EXTRACT(YEAR FROM date) = %s
                  AND EXTRACT(MONTH FROM date) = %s
            """, (user_id, year, month))
            current_summary = cursor.fetchone()
            total_income = float(current_summary['total_income'] or 0)
            total_expense = float(current_summary['total_expense'] or 0)
            net_cash_flow = total_income - total_expense

            cursor.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN type='income' THEN amount END), 0) AS total_income,
                    COALESCE(SUM(CASE WHEN type='expense' THEN amount END), 0) AS total_expense
                FROM transactions
                WHERE user_id = %s
                  AND EXTRACT(YEAR FROM date) = %s
                  AND EXTRACT(MONTH FROM date) = %s
            """, (user_id, prev_year, prev_month))
            prev_summary = cursor.fetchone()
            prev_income = float(prev_summary['total_income'] or 0)
            prev_expense = float(prev_summary['total_expense'] or 0)
            prev_net = prev_income - prev_expense

    def calc_change(current, previous):
        if previous == 0:
            return None
        return round(((current - previous) / previous) * 100, 1)

    return render_template(
        'transaction.html',
        transactions=transactions,
        categories=categories,
        accounts=accounts,
        total_income=total_income,
        total_expense=total_expense,
        net_cash_flow=net_cash_flow,
        income_change=calc_change(total_income, prev_income),
        expense_change=calc_change(total_expense, prev_expense),
        net_change=calc_change(net_cash_flow, prev_net),
        selected_year=year,
        selected_month=month,
        current_page='transaction',
        datetime=datetime
    )


@transaction_bp.route('/add', methods=['POST'])
def add_transaction():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    date_val = request.form.get('date') or datetime.today().strftime('%Y-%m-%d')
    description = request.form.get('description') or ''
    txn_type = (request.form.get('type') or 'expense').strip().lower()
    notes = request.form.get('notes') or ''

    if txn_type not in ('income', 'expense'):
        flash('Invalid transaction type.', 'error')
        return redirect(url_for('transaction.transaction_page'))

    try:
        raw_cat = request.form.get('category_id')
        category_id = int(raw_cat) if raw_cat else None
        raw_acct = request.form.get('account_id')
        account_id = int(raw_acct) if raw_acct else None
        amount = float(request.form.get('amount', ''))
    except (TypeError, ValueError):
        flash('Please enter a valid positive amount and account.', 'error')
        return redirect(url_for('transaction.transaction_page'))

    if not account_id or amount <= 0:
        flash('Amount must be greater than zero and an account must be selected.', 'error')
        return redirect(url_for('transaction.transaction_page'))

    delta = amount if txn_type == 'income' else -amount

    with db_connection() as conn:
        with conn.cursor() as cursor:
            if txn_type == 'expense':
                cursor.execute("""
                    UPDATE accounts
                    SET balance = balance + %s, updated_at = NOW()
                    WHERE id = %s AND user_id = %s AND is_active = TRUE
                      AND (allow_negative = TRUE OR balance >= %s)
                """, (delta, account_id, user_id, amount))
            else:
                cursor.execute("""
                    UPDATE accounts
                    SET balance = balance + %s, updated_at = NOW()
                    WHERE id = %s AND user_id = %s AND is_active = TRUE
                """, (delta, account_id, user_id))
            if cursor.rowcount == 0:
                conn.rollback()
                flash('Transaction rejected: account not found, archived, or insufficient balance.', 'error')
                return redirect(url_for('transaction.transaction_page'))

            cursor.execute("""
                INSERT INTO transactions
                (user_id, date, category_id, account_id, description, amount, type, notes, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
            """, (user_id, date_val, category_id, account_id, description, amount, txn_type, notes))
            conn.commit()

    return redirect(url_for('transaction.transaction_page'))


@transaction_bp.route('/add_transfer', methods=['POST'])
def add_transfer():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    date_val = request.form.get('date') or datetime.today().strftime('%Y-%m-%d')
    description = (request.form.get('description') or '').strip() or 'Transfer'
    notes = request.form.get('notes') or ''

    try:
        from_account_id = int(request.form.get('from_account_id', ''))
        to_account_id = int(request.form.get('to_account_id', ''))
        amount = float(request.form.get('amount', ''))
    except (TypeError, ValueError):
        flash('Please select valid accounts and a positive transfer amount.', 'error')
        return redirect(url_for('transaction.transaction_page'))

    if from_account_id == to_account_id or amount <= 0:
        flash('Transfer requires two different accounts and an amount greater than zero.', 'error')
        return redirect(url_for('transaction.transaction_page'))

    with db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                UPDATE accounts
                SET balance = balance - %s, updated_at = NOW()
                WHERE id = %s AND user_id = %s AND is_active = TRUE
                  AND (allow_negative = TRUE OR balance >= %s)
            """, (amount, from_account_id, user_id, amount))
            from_updated = cursor.rowcount
            cursor.execute("""
                UPDATE accounts
                SET balance = balance + %s, updated_at = NOW()
                WHERE id = %s AND user_id = %s AND is_active = TRUE
            """, (amount, to_account_id, user_id))
            to_updated = cursor.rowcount

            if from_updated == 0 or to_updated == 0:
                conn.rollback()
                flash('Transfer rejected: account not found, archived, or insufficient balance.', 'error')
                return redirect(url_for('transaction.transaction_page'))

            cursor.execute("""
                INSERT INTO transactions
                (user_id, date, account_id, transfer_account_id, amount, type, description, notes, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, 'transfer', %s, %s, NOW(), NOW())
            """, (user_id, date_val, from_account_id, to_account_id, amount, description, notes))
            conn.commit()

    return redirect(url_for('transaction.transaction_page'))


@transaction_bp.route('/delete/<int:transaction_id>', methods=['POST'])
def delete_transaction(transaction_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']

    redirect_params = {}
    for key in ('year', 'month', 'type', 'category', 'search'):
        val = (request.form.get(key) or '').strip()
        if val:
            redirect_params[key] = val

    with db_connection() as conn:
        with conn.cursor() as cursor:
            # Delete first with RETURNING so concurrent double-clicks cannot reverse balances twice
            cursor.execute("""
                DELETE FROM transactions
                WHERE id = %s AND user_id = %s
                RETURNING account_id, transfer_account_id, amount, type
            """, (transaction_id, user_id))
            txn = cursor.fetchone()
            if not txn:
                return redirect(url_for('transaction.transaction_page', **redirect_params))

            account_id = txn['account_id']
            transfer_account_id = txn['transfer_account_id']
            amount = float(txn['amount'] or 0)
            txn_type = txn['type']

            if txn_type == 'income' and account_id:
                cursor.execute(
                    "UPDATE accounts SET balance = balance - %s WHERE id = %s AND user_id = %s",
                    (amount, account_id, user_id),
                )
            elif txn_type == 'expense' and account_id:
                cursor.execute(
                    "UPDATE accounts SET balance = balance + %s WHERE id = %s AND user_id = %s",
                    (amount, account_id, user_id),
                )
            elif txn_type == 'transfer' and account_id and transfer_account_id:
                cursor.execute(
                    "UPDATE accounts SET balance = balance + %s WHERE id = %s AND user_id = %s",
                    (amount, account_id, user_id),
                )
                cursor.execute(
                    "UPDATE accounts SET balance = balance - %s WHERE id = %s AND user_id = %s",
                    (amount, transfer_account_id, user_id),
                )

            conn.commit()

    return redirect(url_for('transaction.transaction_page', **redirect_params))


@transaction_bp.route('/edit/<int:transaction_id>', methods=['POST'])
def edit_transaction(transaction_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    redirect_params = {}
    for key in ('year', 'month', 'type', 'category', 'search'):
        val = (request.form.get(key) or '').strip()
        if val:
            redirect_params[key] = val

    date_val = request.form.get('date') or datetime.today().strftime('%Y-%m-%d')
    description = (request.form.get('description') or '').strip()
    txn_type = (request.form.get('txn_type') or 'expense').strip().lower()
    notes = request.form.get('notes') or ''

    if txn_type not in ('income', 'expense', 'transfer'):
        return redirect(url_for('transaction.transaction_page', **redirect_params))

    try:
        amount = float(request.form.get('amount', ''))
        account_id = int(request.form.get('account_id', ''))
        raw_cat = request.form.get('category_id')
        category_id = int(raw_cat) if (raw_cat and txn_type != 'transfer') else None
        raw_ta = request.form.get('transfer_account_id')
        transfer_account_id = int(raw_ta) if (raw_ta and txn_type == 'transfer') else None
    except (TypeError, ValueError):
        return redirect(url_for('transaction.transaction_page', **redirect_params))

    if amount <= 0:
        return redirect(url_for('transaction.transaction_page', **redirect_params))
    if txn_type == 'transfer' and (not transfer_account_id or transfer_account_id == account_id):
        return redirect(url_for('transaction.transaction_page', **redirect_params))

    with db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT account_id, transfer_account_id, amount, type
                FROM transactions
                WHERE id = %s AND user_id = %s
                FOR UPDATE
            """, (transaction_id, user_id))
            old = cursor.fetchone()
            if not old:
                return redirect(url_for('transaction.transaction_page', **redirect_params))

            old_amt = float(old['amount'] or 0)
            old_type = old['type']
            old_acct = old['account_id']
            old_ta = old['transfer_account_id']

            # Reverse old balance effect
            if old_type == 'income' and old_acct:
                cursor.execute("UPDATE accounts SET balance = balance - %s WHERE id = %s AND user_id = %s", (old_amt, old_acct, user_id))
            elif old_type == 'expense' and old_acct:
                cursor.execute("UPDATE accounts SET balance = balance + %s WHERE id = %s AND user_id = %s", (old_amt, old_acct, user_id))
            elif old_type == 'transfer' and old_acct and old_ta:
                cursor.execute("UPDATE accounts SET balance = balance + %s WHERE id = %s AND user_id = %s", (old_amt, old_acct, user_id))
                cursor.execute("UPDATE accounts SET balance = balance - %s WHERE id = %s AND user_id = %s", (old_amt, old_ta, user_id))

            # Apply new balance effect, verify ownership, and enforce allow_negative
            if txn_type == 'income':
                cursor.execute("UPDATE accounts SET balance = balance + %s, updated_at = NOW() WHERE id = %s AND user_id = %s AND is_active = TRUE", (amount, account_id, user_id))
                if cursor.rowcount == 0:
                    conn.rollback()
                    flash('Edit rejected: account not found or archived.', 'error')
                    return redirect(url_for('transaction.transaction_page', **redirect_params))
            elif txn_type == 'expense':
                cursor.execute("""
                    UPDATE accounts
                    SET balance = balance - %s, updated_at = NOW()
                    WHERE id = %s AND user_id = %s AND is_active = TRUE
                      AND (allow_negative = TRUE OR balance >= %s)
                """, (amount, account_id, user_id, amount))
                if cursor.rowcount == 0:
                    conn.rollback()
                    flash('Edit rejected: account not found, archived, or insufficient balance.', 'error')
                    return redirect(url_for('transaction.transaction_page', **redirect_params))
            else:  # transfer
                cursor.execute("""
                    UPDATE accounts
                    SET balance = balance - %s, updated_at = NOW()
                    WHERE id = %s AND user_id = %s AND is_active = TRUE
                      AND (allow_negative = TRUE OR balance >= %s)
                """, (amount, account_id, user_id, amount))
                from_ok = cursor.rowcount
                cursor.execute("UPDATE accounts SET balance = balance + %s, updated_at = NOW() WHERE id = %s AND user_id = %s AND is_active = TRUE", (amount, transfer_account_id, user_id))
                to_ok = cursor.rowcount
                if from_ok == 0 or to_ok == 0:
                    conn.rollback()
                    flash('Transfer edit rejected: account not found, archived, or insufficient balance.', 'error')
                    return redirect(url_for('transaction.transaction_page', **redirect_params))

            cursor.execute("""
                UPDATE transactions
                SET date = %s,
                    category_id = %s,
                    account_id = %s,
                    transfer_account_id = %s,
                    description = %s,
                    amount = %s,
                    type = %s,
                    notes = %s,
                    updated_at = NOW()
                WHERE id = %s AND user_id = %s
            """, (
                date_val,
                category_id,
                account_id,
                transfer_account_id,
                description or ('Transfer' if txn_type == 'transfer' else ''),
                amount,
                txn_type,
                notes,
                transaction_id,
                user_id,
            ))
            conn.commit()

    return redirect(url_for('transaction.transaction_page', **redirect_params))


@transaction_bp.route('/account_balance/<int:account_id>', methods=['GET'])
def get_account_balance(account_id):
    if 'user_id' not in session:
        return jsonify({"balance": 0})

    user_id = session['user_id']
    with db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT COALESCE(balance, 0) AS balance
                FROM accounts
                WHERE id = %s AND user_id = %s
            """, (account_id, user_id))
            result = cursor.fetchone()

    balance = float(result['balance']) if result else 0
    return jsonify({"balance": balance})
