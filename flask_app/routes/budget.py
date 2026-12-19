from datetime import date, datetime
from flask import Blueprint, flash, render_template, redirect, url_for, session, request
from db import db_connection

budget_bp = Blueprint('budget', __name__, url_prefix='/budget')

FIXED_CATEGORY_KEYWORDS = ('utilit', 'rent', 'mortgage', 'loan', 'insurance', 'bill', 'internet', 'phone', 'subscription')


def _has_column(cur, table_name, column_name):
    cur.execute("""
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = %s
          AND column_name = %s
        LIMIT 1
    """, (table_name, column_name))
    return cur.fetchone() is not None


def _pct_change(current, previous):
    if previous <= 0:
        return 0
    return round(((current - previous) / previous) * 100, 1)


@budget_bp.route('/', methods=['GET'])
def budget_page():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    today = date.today()
    now = datetime.now()

    selected_year = request.args.get('year', today.year, type=int) or today.year
    selected_month = request.args.get('month', today.month, type=int) or today.month
    if not (1 <= selected_month <= 12):
        selected_month = today.month

    prev_year, prev_month = (selected_year - 1, 12) if selected_month == 1 else (selected_year, selected_month - 1)
    is_past_month = (selected_year, selected_month) < (today.year, today.month)

    with db_connection() as conn:
        with conn.cursor() as cur:
            has_period_cols = _has_column(cur, 'budgets', 'year') and _has_column(cur, 'budgets', 'month')
            has_is_fixed = _has_column(cur, 'categories', 'is_fixed')
            has_is_active = _has_column(cur, 'budgets', 'is_active')
            active_filter = "AND COALESCE(is_active, TRUE) = TRUE" if has_is_active else ""
            active_select = "COALESCE(b.is_active, TRUE) AS is_active," if has_is_active else "TRUE AS is_active,"

            if has_period_cols:
                # Seed current/future month budgets from previous month (or 0) if missing
                if not is_past_month:
                    if has_is_active:
                        cur.execute("""
                            INSERT INTO budgets (user_id, category_id, account_id, year, month, amount, is_active, created_at)
                            SELECT
                                %s,
                                c.id,
                                NULL,
                                %s,
                                %s,
                                COALESCE((
                                    SELECT b_prev.amount
                                    FROM budgets b_prev
                                    WHERE b_prev.user_id = %s
                                      AND b_prev.category_id = c.id
                                      AND (b_prev.year, b_prev.month) < (%s, %s)
                                    ORDER BY b_prev.year DESC, b_prev.month DESC
                                    LIMIT 1
                                ), 0),
                                COALESCE((
                                    SELECT b_prev.is_active
                                    FROM budgets b_prev
                                    WHERE b_prev.user_id = %s
                                      AND b_prev.category_id = c.id
                                      AND (b_prev.year, b_prev.month) < (%s, %s)
                                    ORDER BY b_prev.year DESC, b_prev.month DESC
                                    LIMIT 1
                                ), TRUE),
                                %s
                            FROM categories c
                            WHERE c.user_id = %s
                              AND c.type = 'expense'
                              AND NOT EXISTS (
                                  SELECT 1 FROM budgets b
                                  WHERE b.user_id = %s
                                    AND b.category_id = c.id
                                    AND b.year = %s
                                    AND b.month = %s
                              )
                        """, (
                            user_id, selected_year, selected_month,
                            user_id, selected_year, selected_month,
                            user_id, selected_year, selected_month,
                            now, user_id, user_id, selected_year, selected_month,
                        ))
                    else:
                        cur.execute("""
                            INSERT INTO budgets (user_id, category_id, account_id, year, month, amount, created_at)
                            SELECT
                                %s,
                                c.id,
                                NULL,
                                %s,
                                %s,
                                COALESCE((
                                    SELECT b_prev.amount
                                    FROM budgets b_prev
                                    WHERE b_prev.user_id = %s
                                      AND b_prev.category_id = c.id
                                      AND (b_prev.year, b_prev.month) < (%s, %s)
                                    ORDER BY b_prev.year DESC, b_prev.month DESC
                                    LIMIT 1
                                ), 0),
                                %s
                            FROM categories c
                            WHERE c.user_id = %s
                              AND c.type = 'expense'
                              AND NOT EXISTS (
                                  SELECT 1 FROM budgets b
                                  WHERE b.user_id = %s
                                    AND b.category_id = c.id
                                    AND b.year = %s
                                    AND b.month = %s
                              )
                        """, (
                            user_id, selected_year, selected_month,
                            user_id, selected_year, selected_month,
                            now, user_id, user_id, selected_year, selected_month,
                        ))
                    conn.commit()

                cur.execute(f"""
                    SELECT COALESCE(SUM(amount), 0) AS total
                    FROM budgets
                    WHERE user_id = %s AND year = %s AND month = %s {active_filter}
                """, (user_id, selected_year, selected_month))
                total_budgeted = float(cur.fetchone()['total'] or 0)

                cur.execute(f"""
                    SELECT COALESCE(SUM(amount), 0) AS total
                    FROM budgets
                    WHERE user_id = %s AND year = %s AND month = %s {active_filter}
                """, (user_id, prev_year, prev_month))
                prev_budgeted = float(cur.fetchone()['total'] or 0)

                fixed_select = "COALESCE(c.is_fixed, FALSE) AS is_fixed," if has_is_fixed else "FALSE AS is_fixed,"
                cur.execute(f"""
                    SELECT
                        c.id AS category_id,
                        c.name AS category_name,
                        {fixed_select}
                        {active_select}
                        COALESCE(b.amount, 0) AS budgeted,
                        COALESCE((
                            SELECT SUM(t.amount)
                            FROM transactions t
                            WHERE t.user_id = %s
                              AND t.category_id = c.id
                              AND t.type = 'expense'
                              AND EXTRACT(YEAR FROM t.date) = %s
                              AND EXTRACT(MONTH FROM t.date) = %s
                        ), 0) AS spent
                    FROM categories c
                    LEFT JOIN budgets b
                      ON b.category_id = c.id
                     AND b.user_id = %s
                     AND b.year = %s
                     AND b.month = %s
                    WHERE c.user_id = %s
                      AND c.type = 'expense'
                    ORDER BY c.name
                """, (
                    user_id, selected_year, selected_month,
                    user_id, selected_year, selected_month,
                    user_id,
                ))
                category_budgets = cur.fetchall()
            else:
                # Fallback before year/month columns are migrated
                cur.execute("""
                    INSERT INTO budgets (user_id, category_id, account_id, amount, created_at)
                    SELECT %s, c.id, NULL, 0, %s
                    FROM categories c
                    WHERE c.user_id = %s
                      AND c.type = 'expense'
                      AND NOT EXISTS (
                          SELECT 1 FROM budgets b
                          WHERE b.user_id = %s
                            AND b.category_id = c.id
                      )
                """, (user_id, now, user_id, user_id))
                conn.commit()

                cur.execute(f"""
                    SELECT COALESCE(SUM(amount), 0) AS total
                    FROM budgets
                    WHERE user_id = %s {active_filter}
                """, (user_id,))
                total_budgeted = float(cur.fetchone()['total'] or 0)
                prev_budgeted = total_budgeted

                fixed_select = "COALESCE(c.is_fixed, FALSE) AS is_fixed," if has_is_fixed else "FALSE AS is_fixed,"
                cur.execute(f"""
                    SELECT
                        c.id AS category_id,
                        c.name AS category_name,
                        {fixed_select}
                        {active_select}
                        b.amount AS budgeted,
                        COALESCE((
                            SELECT SUM(t.amount)
                            FROM transactions t
                            WHERE t.user_id = %s
                              AND t.category_id = c.id
                              AND t.type = 'expense'
                              AND EXTRACT(YEAR FROM t.date) = %s
                              AND EXTRACT(MONTH FROM t.date) = %s
                        ), 0) AS spent
                    FROM categories c
                    JOIN budgets b
                      ON b.category_id = c.id
                     AND b.user_id = %s
                    WHERE c.user_id = %s
                      AND c.type = 'expense'
                    ORDER BY c.name
                """, (user_id, selected_year, selected_month, user_id, user_id))
                category_budgets = cur.fetchall()

            # Selected month & previous month expenses for MoM %
            cur.execute("""
                SELECT COALESCE(SUM(amount), 0) AS total
                FROM transactions
                WHERE user_id = %s
                  AND type = 'expense'
                  AND EXTRACT(YEAR FROM date) = %s
                  AND EXTRACT(MONTH FROM date) = %s
            """, (user_id, selected_year, selected_month))
            total_spent = float(cur.fetchone()['total'] or 0)

            cur.execute("""
                SELECT COALESCE(SUM(amount), 0) AS total
                FROM transactions
                WHERE user_id = %s
                  AND type = 'expense'
                  AND EXTRACT(YEAR FROM date) = %s
                  AND EXTRACT(MONTH FROM date) = %s
            """, (user_id, prev_year, prev_month))
            prev_spent = float(cur.fetchone()['total'] or 0)

    for item in category_budgets:
        item['budgeted'] = float(item['budgeted'] or 0)
        item['spent'] = float(item['spent'] or 0)
        item['is_active'] = bool(item.get('is_active', True))
        item['remaining'] = item['budgeted'] - item['spent']
        item['used_percent'] = min(
            round((item['spent'] / item['budgeted']) * 100) if item['budgeted'] > 0 else 0,
            100
        )
        if not has_is_fixed:
            lower = (item['category_name'] or '').lower()
            item['is_fixed'] = any(k in lower for k in FIXED_CATEGORY_KEYWORDS)

    active_spent = sum(item['spent'] for item in category_budgets if item['is_active']) if category_budgets else total_spent
    remaining_budget = total_budgeted - active_spent
    budget_used_percent = min(round((active_spent / total_budgeted) * 100), 100) if total_budgeted > 0 else 0
    budget_change_percent = _pct_change(total_budgeted, prev_budgeted)
    spent_change_percent = _pct_change(total_spent, prev_spent)

    return render_template(
        'budget.html',
        total_budgeted=total_budgeted,
        total_spent=total_spent,
        remaining_budget=remaining_budget,
        budget_used_percent=budget_used_percent,
        budget_change_percent=budget_change_percent,
        spent_change_percent=spent_change_percent,
        category_budgets=category_budgets,
        selected_year=selected_year,
        selected_month=selected_month,
        is_past_month=is_past_month,
        has_is_fixed=has_is_fixed,
        has_is_active=has_is_active,
        current_page='budget',
    )


@budget_bp.route('/edit', methods=['POST'])
def edit_budget():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    today = date.today()

    try:
        category_id = int(request.form.get('category_id', ''))
        amount = float(request.form.get('amount', ''))
        year = int(request.form.get('year') or today.year)
        month = int(request.form.get('month') or today.month)
    except (TypeError, ValueError):
        return redirect(url_for('budget.budget_page'))

    if amount < 0 or not (1 <= month <= 12):
        flash('Budget amount cannot be negative.', 'error')
        return redirect(url_for('budget.budget_page', year=year, month=month))

    # Historical budgets are immutable
    if (year, month) < (today.year, today.month):
        flash('Past month budgets are locked and cannot be edited.', 'error')
        return redirect(url_for('budget.budget_page', year=year, month=month))

    with db_connection() as conn:
        with conn.cursor() as cur:
            has_ym = _has_column(cur, 'budgets', 'year') and _has_column(cur, 'budgets', 'month')
            has_active = _has_column(cur, 'budgets', 'is_active')
            if has_ym:
                cur.execute("""
                    UPDATE budgets
                    SET amount = %s
                    WHERE user_id = %s
                      AND category_id = %s
                      AND year = %s
                      AND month = %s
                """, (amount, user_id, category_id, year, month))
            else:
                cur.execute("""
                    UPDATE budgets
                    SET amount = %s
                    WHERE user_id = %s
                      AND category_id = %s
                """, (amount, user_id, category_id))

            if cur.rowcount == 0:
                cur.execute(
                    "SELECT 1 FROM categories WHERE id = %s AND user_id = %s AND type = 'expense'",
                    (category_id, user_id),
                )
                if cur.fetchone():
                    if has_ym and has_active:
                        cur.execute("""
                            INSERT INTO budgets (user_id, category_id, account_id, year, month, amount, is_active, created_at)
                            VALUES (%s, %s, NULL, %s, %s, %s, TRUE, NOW())
                        """, (user_id, category_id, year, month, amount))
                    elif has_ym:
                        cur.execute("""
                            INSERT INTO budgets (user_id, category_id, account_id, year, month, amount, created_at)
                            VALUES (%s, %s, NULL, %s, %s, %s, NOW())
                        """, (user_id, category_id, year, month, amount))
                    else:
                        cur.execute("""
                            INSERT INTO budgets (user_id, category_id, account_id, amount, created_at)
                            VALUES (%s, %s, NULL, %s, NOW())
                        """, (user_id, category_id, amount))
            conn.commit()

    return redirect(url_for('budget.budget_page', year=year, month=month))


@budget_bp.route('/toggle_fixed/<int:category_id>', methods=['POST'])
def toggle_fixed(category_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    year = request.form.get('year')
    month = request.form.get('month')

    with db_connection() as conn:
        with conn.cursor() as cur:
            if _has_column(cur, 'categories', 'is_fixed'):
                cur.execute("""
                    UPDATE categories
                    SET is_fixed = NOT COALESCE(is_fixed, FALSE)
                    WHERE id = %s AND user_id = %s AND type = 'expense'
                """, (category_id, user_id))
                conn.commit()

    params = {}
    if year:
        params['year'] = year
    if month:
        params['month'] = month
    return redirect(url_for('budget.budget_page', **params))


@budget_bp.route('/toggle_active/<int:category_id>', methods=['POST'])
def toggle_active(category_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    today = date.today()
    try:
        year = int(request.form.get('year') or today.year)
        month = int(request.form.get('month') or today.month)
    except (TypeError, ValueError):
        year, month = today.year, today.month

    if (year, month) < (today.year, today.month):
        flash('Past month budgets are locked and cannot be edited.', 'error')
        return redirect(url_for('budget.budget_page', year=year, month=month))

    with db_connection() as conn:
        with conn.cursor() as cur:
            if _has_column(cur, 'budgets', 'is_active'):
                if _has_column(cur, 'budgets', 'year') and _has_column(cur, 'budgets', 'month'):
                    cur.execute("""
                        UPDATE budgets
                        SET is_active = NOT COALESCE(is_active, TRUE)
                        WHERE user_id = %s
                          AND category_id = %s
                          AND year = %s
                          AND month = %s
                    """, (user_id, category_id, year, month))
                else:
                    cur.execute("""
                        UPDATE budgets
                        SET is_active = NOT COALESCE(is_active, TRUE)
                        WHERE user_id = %s
                          AND category_id = %s
                    """, (user_id, category_id))
                conn.commit()

    return redirect(url_for('budget.budget_page', year=year, month=month))
