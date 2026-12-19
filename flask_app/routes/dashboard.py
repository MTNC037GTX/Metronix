from datetime import datetime, date, timedelta
from flask import Blueprint, render_template, session, request, redirect, url_for
from db import db_connection
from routes.goals import (
    calculate_debt_goal_progress,
    calculate_net_worth_goal_progress,
    calculate_regular_goal_progress,
)
from services.balance_snapshot_service import (
    LIABILITY_TYPES,
    LIQUID_ASSETS,
    get_unlinked_investment_total,
)

dashboard_bp = Blueprint('dashboard', __name__, template_folder='../templates')


@dashboard_bp.route('/')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    today = date.today()
    selected_year = request.args.get('year', today.year, type=int) or today.year
    selected_month = request.args.get('month', today.month, type=int) or today.month
    if not (1 <= selected_month <= 12):
        selected_month = today.month
    selected_month_start = date(selected_year, selected_month, 1)
    last_month = selected_month_start - timedelta(days=1)

    with db_connection() as conn:
        with conn.cursor() as cur:
            # Year filter for dropdown
            cur.execute("""
                SELECT DISTINCT EXTRACT(YEAR FROM date) AS year
                FROM transactions
                WHERE user_id = %s
                ORDER BY year DESC;
            """, (user_id,))
            years = [int(r['year']) for r in cur.fetchall()]

            # Monthly income vs expense (line chart)
            monthly_data = {m: {'income': 0.0, 'expense': 0.0} for m in range(1, 13)}
            cur.execute("""
                SELECT EXTRACT(MONTH FROM date) AS month,
                       SUM(CASE WHEN type='income' THEN amount ELSE 0 END) AS income,
                       SUM(CASE WHEN type='expense' THEN amount ELSE 0 END) AS expense
                FROM transactions
                WHERE user_id = %s AND EXTRACT(YEAR FROM date) = %s
                GROUP BY month;
            """, (user_id, selected_year))
            for row in cur.fetchall():
                m = int(row['month'])
                monthly_data[m]['income'] = float(row['income'])
                monthly_data[m]['expense'] = float(row['expense'])

            # Selected month income & expense
            cur.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN type='income' THEN amount END), 0) AS income,
                    COALESCE(SUM(CASE WHEN type='expense' THEN amount END), 0) AS expense
                FROM transactions
                WHERE user_id=%s AND date_trunc('month', date)=date_trunc('month', %s::date);
            """, (user_id, selected_month_start))
            current_month_totals = cur.fetchone() or {'income': 0, 'expense': 0}
            income = float(current_month_totals['income'])
            expense = float(current_month_totals['expense'])

            # Last month income & expense
            cur.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN type='income' THEN amount END), 0) AS income,
                    COALESCE(SUM(CASE WHEN type='expense' THEN amount END), 0) AS expense
                FROM transactions
                WHERE user_id=%s AND date_trunc('month', date)=date_trunc('month', %s::date);
            """, (user_id, last_month))
            last_month_totals = cur.fetchone() or {'income': 0, 'expense': 0}
            last_income = float(last_month_totals['income'])
            last_expense = float(last_month_totals['expense'])

            # Total balance split into liquid vs non-liquid active assets (excludes liabilities & archived accounts)
            liquid_list = list(LIQUID_ASSETS)
            cur.execute("""
                SELECT
                    COALESCE(SUM(balance), 0) AS total_balance,
                    COALESCE(SUM(CASE WHEN LOWER(type) = ANY(%s) THEN balance ELSE 0 END), 0) AS liquid_balance,
                    COALESCE(SUM(CASE WHEN LOWER(type) <> ALL(%s) THEN balance ELSE 0 END), 0) AS non_liquid_balance
                FROM accounts
                WHERE user_id=%s
                  AND is_active = TRUE
                  AND LOWER(type) <> ALL(%s);
            """, (liquid_list, liquid_list, user_id, LIABILITY_TYPES))
            bal_row = cur.fetchone()
            unlinked_inv = get_unlinked_investment_total(cur, user_id)
            total_balance = float(bal_row['total_balance'] or 0) + unlinked_inv
            liquid_balance = float(bal_row['liquid_balance'] or 0) + unlinked_inv
            non_liquid_balance = float(bal_row['non_liquid_balance'] or 0)

            # Previous month total assets from balance_snapshots
            cur.execute("""
                SELECT total_assets
                FROM balance_snapshots
                WHERE user_id = %s
                  AND EXTRACT(YEAR FROM snapshot_date) = %s
                  AND EXTRACT(MONTH FROM snapshot_date) = %s
                ORDER BY snapshot_date DESC
                LIMIT 1;
            """, (user_id, last_month.year, last_month.month))
            prev_row = cur.fetchone()
            prev_balance = float(prev_row['total_assets']) if prev_row else 0.0

            # Recent transactions (for selected month)
            cur.execute("""
                SELECT t.date, t.description, c.name AS category, t.amount, t.type
                FROM transactions t
                LEFT JOIN categories c ON t.category_id = c.id
                WHERE t.user_id=%s
                  AND date_trunc('month', t.date) = date_trunc('month', %s::date)
                ORDER BY t.date DESC
                LIMIT 5;
            """, (user_id, selected_month_start))
            transactions = [{
                'date': r['date'].strftime('%Y-%m-%d'),
                'description': r['description'],
                'category': r['category'],
                'amount': float(r['amount']),
                'type': r['type']
            } for r in cur.fetchall()]

            # Budgets (only active budgets for current month when year/month/is_active columns exist)
            cur.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'budgets'
            """)
            budget_cols = {r['column_name'] for r in cur.fetchall()}
            has_b_period = 'year' in budget_cols and 'month' in budget_cols
            has_b_active = 'is_active' in budget_cols

            b_where = ["b.user_id = %s"]
            b_params = [user_id]
            if has_b_period:
                b_where.append("b.year = %s AND b.month = %s")
                b_params.extend([selected_year, selected_month])
            if has_b_active:
                b_where.append("COALESCE(b.is_active, TRUE) = TRUE")
            b_where_sql = " AND ".join(b_where)

            cur.execute(f"SELECT COALESCE(SUM(b.amount), 0) AS total_budget FROM budgets b WHERE {b_where_sql};", tuple(b_params))
            total_budget = float(cur.fetchone()['total_budget'] or 0)

            cur.execute(f"""
                SELECT c.name AS name, b.amount AS budget,
                       COALESCE(SUM(t.amount), 0) AS spent
                FROM budgets b
                JOIN categories c ON c.id = b.category_id
                LEFT JOIN transactions t
                   ON t.category_id=b.category_id
                   AND t.user_id=b.user_id
                   AND t.type='expense'
                   AND date_trunc('month', t.date)=date_trunc('month', %s::date)
                WHERE {b_where_sql}
                GROUP BY c.name, b.amount
                ORDER BY c.name;
            """, (selected_month_start, *b_params))
            budget_categories = []
            for r in cur.fetchall():
                budget = float(r['budget'])
                spent = float(r['spent'])
                remaining_percent = max(0, round((budget - spent) / budget * 100, 1)) if budget > 0 else 0
                budget_categories.append({
                    'name': r['name'],
                    'budget': budget,
                    'spent': spent,
                    'remaining_percent': remaining_percent
                })

            # Financial Goals (reuse live progress logic so linked/debt/net_worth goals reflect real balances)
            cur.execute("""
                SELECT id, name, type, balance
                FROM accounts
                WHERE user_id = %s AND is_active = TRUE
            """, (user_id,))
            accounts = cur.fetchall()

            cur.execute("""
                SELECT
                    g.name,
                    g.goal_type,
                    g.target_amount,
                    g.current_amount,
                    g.initial_amount,
                    g.linked_account_id,
                    a.balance AS linked_balance
                FROM financial_goals g
                LEFT JOIN accounts a ON g.linked_account_id = a.id AND a.user_id = g.user_id
                WHERE g.user_id = %s AND g.is_active = TRUE
                ORDER BY g.created_at DESC;
            """, (user_id,))
            goals = []
            for g in cur.fetchall():
                g_type = g.get('goal_type')
                if g_type == 'debt':
                    current, target, ratio, _ = calculate_debt_goal_progress(g)
                elif g_type == 'net_worth':
                    current, target, ratio, _ = calculate_net_worth_goal_progress(g, accounts)
                else:
                    current, target, ratio, _ = calculate_regular_goal_progress(g)
                if ratio >= 1:
                    continue
                goals.append({
                    'name': g['name'],
                    'current_amount': current,
                    'target_amount': target,
                    'progress_percent': round(ratio * 100),
                })

    income_expense = [{
        'month': datetime(1900, m, 1).strftime('%b'),
        'income': monthly_data[m]['income'],
        'expense': monthly_data[m]['expense']
    } for m in range(1, 13)]

    percent_change = round((total_balance - prev_balance) / abs(prev_balance) * 100, 1) if prev_balance != 0 else 0
    income_change = round((income - last_income) / last_income * 100, 1) if last_income != 0 else 0
    expense_change = round((expense - last_expense) / last_expense * 100, 1) if last_expense != 0 else 0

    active_budget_spent = sum(c['spent'] for c in budget_categories) if budget_categories else 0.0
    budget_summary = {'total_budget': total_budget, 'total_spent': active_budget_spent}

    return render_template(
        'dashboard.html',
        years=years,
        selected_year=selected_year,
        selected_month=selected_month,
        total_balance=total_balance,
        liquid_balance=liquid_balance,
        non_liquid_balance=non_liquid_balance,
        percent_change=percent_change,
        income=income,
        expense=expense,
        income_change=income_change,
        expense_change=expense_change,
        transactions=transactions,
        income_expense=income_expense,
        goals=goals,
        budget_summary=budget_summary,
        budget_categories=budget_categories,
        current_page='dashboard'
    )
