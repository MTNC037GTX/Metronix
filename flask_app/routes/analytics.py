from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta
import math
import statistics
from flask import Blueprint, render_template, session, redirect, url_for, request
from db import db_connection
from routes.goals import (
    calculate_debt_goal_progress,
    calculate_net_worth_goal_progress,
    calculate_regular_goal_progress,
)
from services.balance_snapshot_service import (
    ASSET_CATEGORIES,
    LIABILITY_TYPES,
    LIQUID_ASSETS,
    get_unlinked_investment_total,
)

analytics_bp = Blueprint('analytics', __name__, url_prefix='/analytics')

# Fallback heuristic used only before categories.is_fixed column is migrated
FIXED_CATEGORY_KEYWORDS = ('utilit', 'rent', 'mortgage', 'loan', 'insurance', 'bill', 'internet', 'phone', 'subscription')


def _has_is_fixed_column(cur):
    cur.execute("""
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'categories'
          AND column_name = 'is_fixed'
        LIMIT 1
    """)
    return cur.fetchone() is not None


def resolve_time_window(args, today=None):
    """Resolve global time filter (month, quarter, year, custom) to current & previous date ranges."""
    today = today or date.today()
    period = (args.get('period') or 'year').lower()
    if period not in ('month', 'quarter', 'year', 'custom'):
        period = 'year'

    year = args.get('year', today.year, type=int) or today.year
    month = args.get('month', today.month, type=int) or today.month
    month = max(1, min(12, month))
    quarter = args.get('quarter', (today.month - 1) // 3 + 1, type=int) or 1
    quarter = max(1, min(4, quarter))

    if period == 'month':
        start = date(year, month, 1)
        end = date(year, month, monthrange(year, month)[1])
        prev_y, prev_m = (year - 1, 12) if month == 1 else (year, month - 1)
        prev_start = date(prev_y, prev_m, 1)
        prev_end = date(prev_y, prev_m, monthrange(prev_y, prev_m)[1])
    elif period == 'quarter':
        q_start_m = (quarter - 1) * 3 + 1
        q_end_m = q_start_m + 2
        start = date(year, q_start_m, 1)
        end = date(year, q_end_m, monthrange(year, q_end_m)[1])
        pq_y, pq = (year - 1, 4) if quarter == 1 else (year, quarter - 1)
        pq_start_m = (pq - 1) * 3 + 1
        pq_end_m = pq_start_m + 2
        prev_start = date(pq_y, pq_start_m, 1)
        prev_end = date(pq_y, pq_end_m, monthrange(pq_y, pq_end_m)[1])
    elif period == 'custom':
        try:
            start = datetime.strptime(args.get('start_date', ''), '%Y-%m-%d').date()
            end = datetime.strptime(args.get('end_date', ''), '%Y-%m-%d').date()
            if start > end:
                start, end = end, start
        except ValueError:
            start = date(year, 1, 1)
            end = date(year, 12, 31)
        span_days = (end - start).days + 1
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span_days - 1)
    else:  # year
        start = date(year, 1, 1)
        end = date(year, 12, 31)
        prev_start = date(year - 1, 1, 1)
        prev_end = date(year - 1, 12, 31)

    return {
        'period': period,
        'year': year,
        'month': month,
        'quarter': quarter,
        'start': start,
        'end': end,
        'prev_start': prev_start,
        'prev_end': prev_end,
    }


def _month_keys(start_dt, end_dt):
    keys = []
    y, m = start_dt.year, start_dt.month
    while (y, m) <= (end_dt.year, end_dt.month):
        keys.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return keys


def _linear_slope(values):
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2.0
    y_mean = sum(values) / n
    denom = sum((i - x_mean) ** 2 for i in range(n))
    if denom == 0:
        return 0.0
    numer = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    return round(numer / denom, 2)


def _growth_rate(current, previous):
    if previous == 0:
        return 0.0
    return round(((current - previous) / abs(previous)) * 100, 1)


def _is_fixed_category(name):
    lower = (name or '').lower()
    return any(k in lower for k in FIXED_CATEGORY_KEYWORDS)


@analytics_bp.route('/', methods=['GET'])
def analytics_page():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    today = date.today()
    window = resolve_time_window(request.args, today=today)
    start_dt, end_dt = window['start'], window['end']
    prev_start, prev_end = window['prev_start'], window['prev_end']

    # Trailing 6-month window for budget heatmap & chronic overspend detection
    hm_months = []
    hy, hm = end_dt.year, end_dt.month
    for _ in range(6):
        hm_months.append((hy, hm))
        hy, hm = (hy - 1, 12) if hm == 1 else (hy, hm - 1)
    hm_months.reverse()
    hm_start = date(hm_months[0][0], hm_months[0][1], 1)
    hm_end = date(hm_months[-1][0], hm_months[-1][1], monthrange(hm_months[-1][0], hm_months[-1][1])[1])

    with db_connection() as conn:
        with conn.cursor() as cur:
            # Available years for filter
            cur.execute("""
                SELECT DISTINCT EXTRACT(YEAR FROM date)::int AS year
                FROM transactions
                WHERE user_id = %s
                ORDER BY year DESC
            """, (user_id,))
            years = [r['year'] for r in cur.fetchall()]
            if today.year not in years:
                years.insert(0, today.year)
            if window['year'] not in years:
                years.insert(0, window['year'])
            years = sorted(set(years), reverse=True)

            has_is_fixed = _has_is_fixed_column(cur)
            fixed_col = "COALESCE(c.is_fixed, FALSE) AS is_fixed" if has_is_fixed else "NULL AS is_fixed"

            cur.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'budgets'
            """)
            budget_cols = {r['column_name'] for r in cur.fetchall()}
            has_b_period = 'year' in budget_cols and 'month' in budget_cols
            has_b_active = 'is_active' in budget_cols

            # Current period transactions
            cur.execute(f"""
                SELECT
                    t.date,
                    t.amount,
                    t.type,
                    COALESCE(c.name, 'Uncategorized') AS category_name,
                    {fixed_col},
                    t.category_id
                FROM transactions t
                LEFT JOIN categories c ON t.category_id = c.id
                WHERE t.user_id = %s
                  AND t.date BETWEEN %s AND %s
                  AND t.type IN ('income', 'expense')
            """, (user_id, start_dt, end_dt))
            txns = cur.fetchall()

            # Previous period totals
            cur.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END), 0) AS income,
                    COALESCE(SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END), 0) AS expense
                FROM transactions
                WHERE user_id = %s
                  AND date BETWEEN %s AND %s
            """, (user_id, prev_start, prev_end))
            prev_row = cur.fetchone()
            prev_income = float(prev_row['income'] or 0)
            prev_expense = float(prev_row['expense'] or 0)

            # Trailing 6-month expenses by category & month (for heatmap & chronic overspend)
            cur.execute("""
                SELECT
                    EXTRACT(YEAR FROM t.date)::int AS y,
                    EXTRACT(MONTH FROM t.date)::int AS m,
                    t.category_id,
                    COALESCE(c.name, 'Uncategorized') AS category_name,
                    COALESCE(SUM(t.amount), 0) AS spent
                FROM transactions t
                LEFT JOIN categories c ON t.category_id = c.id
                WHERE t.user_id = %s
                  AND t.type = 'expense'
                  AND t.date BETWEEN %s AND %s
                GROUP BY 1, 2, 3, 4
            """, (user_id, hm_start, hm_end))
            hm_rows = cur.fetchall()

            # Monthly budgets per category (latest period row when year/month exist)
            if has_b_period:
                active_col = "COALESCE(is_active, TRUE) AS is_active" if has_b_active else "TRUE AS is_active"
                active_expr = (
                    "CASE WHEN b.id IS NULL THEN FALSE ELSE b.is_active END AS budget_active"
                    if has_b_active
                    else "TRUE AS budget_active"
                )
                cur.execute(f"""
                    SELECT
                        c.id AS category_id,
                        c.name AS category_name,
                        COALESCE(b.amount, 0) AS budget,
                        {active_expr}
                    FROM categories c
                    LEFT JOIN (
                        SELECT DISTINCT ON (category_id)
                            id, category_id, amount, {active_col}
                        FROM budgets
                        WHERE user_id = %s
                        ORDER BY category_id, year DESC, month DESC
                    ) b ON b.category_id = c.id
                    WHERE c.user_id = %s AND c.type = 'expense'
                    ORDER BY c.name
                """, (user_id, user_id))
            else:
                active_expr = (
                    "CASE WHEN COUNT(b.id) = 0 THEN FALSE ELSE BOOL_OR(COALESCE(b.is_active, TRUE)) END AS budget_active"
                    if has_b_active
                    else "TRUE AS budget_active"
                )
                cur.execute(f"""
                    SELECT
                        c.id AS category_id,
                        c.name AS category_name,
                        COALESCE(SUM(b.amount), 0) AS budget,
                        {active_expr}
                    FROM categories c
                    LEFT JOIN budgets b ON b.category_id = c.id AND b.user_id = %s
                    WHERE c.user_id = %s AND c.type = 'expense'
                    GROUP BY c.id, c.name
                    ORDER BY c.name
                """, (user_id, user_id))
            budgets = cur.fetchall()

            # Accounts (active only, matching Balance Sheet & Dashboard)
            cur.execute("""
                SELECT id, name, type, balance, is_active
                FROM accounts
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY name
            """, (user_id,))
            accounts = cur.fetchall()
            unlinked_investments = get_unlinked_investment_total(cur, user_id)

            # Balance snapshots for net worth trend
            cur.execute("""
                SELECT snapshot_date, total_assets, total_liabilities, net_worth
                FROM balance_snapshots
                WHERE user_id = %s
                ORDER BY snapshot_date ASC
            """, (user_id,))
            snapshots = cur.fetchall()

            # Active goals
            cur.execute("""
                SELECT
                    g.id, g.name, g.goal_type, g.target_amount, g.current_amount,
                    g.initial_amount, g.start_date, g.target_date, g.linked_account_id,
                    a.balance AS linked_balance
                FROM financial_goals g
                LEFT JOIN accounts a ON g.linked_account_id = a.id AND a.user_id = g.user_id
                WHERE g.user_id = %s AND g.is_active = TRUE
                ORDER BY g.created_at DESC
            """, (user_id,))
            raw_goals = cur.fetchall()

    # -------------------------------------------------
    # Aggregate monthly & category totals for period
    # -------------------------------------------------
    m_keys = _month_keys(start_dt, end_dt)
    m_labels = [date(y, m, 1).strftime('%b %Y' if len(m_keys) > 12 else '%b') for y, m in m_keys]
    monthly_income = {k: 0.0 for k in m_keys}
    monthly_expense = {k: 0.0 for k in m_keys}
    income_by_source = defaultdict(float)
    expense_by_cat = defaultdict(float)
    cat_monthly = defaultdict(lambda: {k: 0.0 for k in m_keys})

    total_income = 0.0
    total_expense = 0.0
    fixed_expense = 0.0
    variable_expense = 0.0

    for t in txns:
        amt = float(t['amount'] or 0)
        key = (t['date'].year, t['date'].month)
        cat = t['category_name']
        if t['type'] == 'income':
            total_income += amt
            if key in monthly_income:
                monthly_income[key] += amt
            income_by_source[cat] += amt
        elif t['type'] == 'expense':
            total_expense += amt
            if key in monthly_expense:
                monthly_expense[key] += amt
            expense_by_cat[cat] += amt
            if key in cat_monthly[cat]:
                cat_monthly[cat][key] += amt
            is_fixed = bool(t['is_fixed']) if t.get('is_fixed') is not None else _is_fixed_category(cat)
            if is_fixed:
                fixed_expense += amt
            else:
                variable_expense += amt

    # -------------------------------------------------
    # Section 1: Financial Overview + Cashflow
    # -------------------------------------------------
    net_cash_flow = total_income - total_expense
    savings_rate = round((net_cash_flow / total_income) * 100, 1) if total_income > 0 else 0.0
    effective_end = min(end_dt, today) if start_dt <= today else end_dt
    period_days = max(1, (effective_end - start_dt).days + 1)
    avg_daily_spending = round(total_expense / period_days, 2)

    cash_balance = sum(
        float(a['balance'] or 0)
        for a in accounts
        if a['is_active'] and (a['type'] or '').lower() in (LIQUID_ASSETS - {'investment'})
    )
    active_exp_months = [v for v in monthly_expense.values() if v > 0]
    avg_monthly_expense = (sum(active_exp_months) / len(active_exp_months)) if active_exp_months else 0.0
    cash_runway_months = round(cash_balance / avg_monthly_expense, 1) if avg_monthly_expense > 0 else None

    income_series = [round(monthly_income[k], 2) for k in m_keys]
    expense_series = [round(monthly_expense[k], 2) for k in m_keys]
    net_series = [round(monthly_income[k] - monthly_expense[k], 2) for k in m_keys]

    # -------------------------------------------------
    # Section 2: Income Analytics
    # -------------------------------------------------
    income_growth = _growth_rate(total_income, prev_income)
    ranked_income = sorted(income_by_source.items(), key=lambda kv: kv[1], reverse=True)
    best_income_source = ranked_income[0][0] if ranked_income else 'None'
    top_source_share = round((ranked_income[0][1] / total_income) * 100, 1) if (ranked_income and total_income > 0) else 0.0
    income_dependency_risk = top_source_share > 70.0

    non_zero_inc = [v for v in income_series if v > 0]
    if len(non_zero_inc) >= 2 and statistics.mean(non_zero_inc) > 0:
        inc_cv = statistics.pstdev(non_zero_inc) / statistics.mean(non_zero_inc)
    else:
        inc_cv = 0.0
    volatility_label = 'Low' if inc_cv < 0.15 else ('Medium' if inc_cv < 0.35 else 'High')

    # -------------------------------------------------
    # Section 3: Expense Analytics + Anomaly Detection
    # -------------------------------------------------
    expense_growth = _growth_rate(total_expense, prev_expense)
    ranked_expenses = sorted(expense_by_cat.items(), key=lambda kv: kv[1], reverse=True)
    top5_expenses = [
        {
            'name': name,
            'amount': round(val, 2),
            'share': round((val / total_expense) * 100, 1) if total_expense > 0 else 0.0,
        }
        for name, val in ranked_expenses[:5]
    ]
    fixed_ratio = round((fixed_expense / total_expense) * 100, 1) if total_expense > 0 else 0.0
    variable_ratio = round(100.0 - fixed_ratio, 1) if total_expense > 0 else 0.0

    anomalies = []
    if len(active_exp_months) >= 3:
        exp_mean = statistics.mean(active_exp_months)
        exp_std = statistics.pstdev(active_exp_months)
        threshold = exp_mean + 1.5 * exp_std
        for idx, val in enumerate(expense_series):
            if val > threshold and exp_std > 0:
                anomalies.append({'index': idx, 'month': m_labels[idx], 'value': val})

    # -------------------------------------------------
    # Section 4 & 5: Category-Level & Budget Performance
    # -------------------------------------------------
    num_months = max(1, len(m_keys))
    hm_lookup = defaultdict(float)
    for r in hm_rows:
        hm_lookup[(r['category_name'], r['y'], r['m'])] += float(r['spent'] or 0)

    hm_month_labels = [date(y, m, 1).strftime('%b %y') for y, m in hm_months]
    category_analytics = []
    budget_heatmap = []
    chronic_overspend = []
    total_period_budget = 0.0
    total_budgeted_actual = 0.0

    for b in budgets:
        cat_name = b['category_name']
        budget_active = bool(b.get('budget_active', True))
        monthly_budget = float(b['budget'] or 0) if budget_active else 0.0
        period_budget = monthly_budget * num_months
        actual = round(expense_by_cat.get(cat_name, 0.0), 2)

        util_pct = round((actual / period_budget) * 100, 1) if period_budget > 0 else 0.0
        series = [round(cat_monthly[cat_name][k], 2) for k in m_keys]
        slope = _linear_slope(series)
        color_band = 'green' if util_pct < 80 else ('yellow' if util_pct <= 100 else 'red')

        category_analytics.append({
            'name': cat_name,
            'actual': actual,
            'budget': round(period_budget, 2),
            'monthly_budget': round(monthly_budget, 2),
            'budget_active': budget_active,
            'utilization': util_pct,
            'color_band': color_band,
            'slope': slope,
            'series': series,
        })

        if not budget_active:
            continue

        total_period_budget += period_budget
        total_budgeted_actual += actual

        # Heatmap cells + 3 consecutive overspend months check
        cells = []
        consec = 0
        is_chronic = False
        for y, m in hm_months:
            spent_m = round(hm_lookup[(cat_name, y, m)], 2)
            pct_m = round((spent_m / monthly_budget) * 100, 1) if monthly_budget > 0 else 0.0
            band_m = 'green' if pct_m < 80 else ('yellow' if pct_m <= 100 else 'red')
            cells.append({'spent': spent_m, 'pct': pct_m, 'band': band_m})
            if monthly_budget > 0 and spent_m > monthly_budget:
                consec += 1
                if consec >= 3:
                    is_chronic = True
            else:
                consec = 0

        if is_chronic:
            chronic_overspend.append(cat_name)

        budget_heatmap.append({
            'name': cat_name,
            'monthly_budget': round(monthly_budget, 2),
            'cells': cells,
            'chronic': is_chronic,
        })

    overspend_amount = round(max(0.0, total_budgeted_actual - total_period_budget), 2)
    underspend_amount = round(max(0.0, total_period_budget - total_budgeted_actual), 2)

    # -------------------------------------------------
    # Section 6: Asset & Net Worth Analytics
    # -------------------------------------------------
    total_assets = 0.0
    total_liabilities = 0.0
    asset_class_breakdown = []
    for cat_label, types in ASSET_CATEGORIES.items():
        val = sum(float(a['balance'] or 0) for a in accounts if (a['type'] or '').lower() in types)
        if cat_label == 'Investments':
            val += unlinked_investments
        total_assets += val
        if val > 0:
            asset_class_breakdown.append({'name': cat_label, 'value': round(val, 2)})

    total_liabilities = sum(
        float(a['balance'] or 0) for a in accounts if (a['type'] or '').lower() in LIABILITY_TYPES
    )
    current_net_worth = round(total_assets + total_liabilities, 2)

    nw_labels = [s['snapshot_date'].strftime('%b %Y') for s in snapshots]
    nw_values = [round(float(s['net_worth']), 2) for s in snapshots]
    # Append current live point if snapshots don't include current month
    if not snapshots or (snapshots[-1]['snapshot_date'].year, snapshots[-1]['snapshot_date'].month) != (today.year, today.month):
        nw_labels.append('Current')
        nw_values.append(current_net_worth)

    nw_changes = [0.0] + [round(nw_values[i] - nw_values[i - 1], 2) for i in range(1, len(nw_values))]
    nw_start = nw_values[0] if len(nw_values) >= 2 else current_net_worth
    nw_change = round(current_net_worth - nw_start, 2)
    nw_growth_rate = _growth_rate(current_net_worth, nw_start) if len(nw_values) >= 2 else 0.0

    # -------------------------------------------------
    # Section 7: Financial Goal Analytics
    # -------------------------------------------------
    goal_analytics = []
    for g in raw_goals:
        g_type = g['goal_type']
        if g_type == 'debt':
            current, target, ratio, _ = calculate_debt_goal_progress(g)
        elif g_type == 'net_worth':
            current, target, ratio, _ = calculate_net_worth_goal_progress(g, accounts)
        else:
            current, target, ratio, _ = calculate_regular_goal_progress(g)

        remaining = round(max(0.0, target - current), 2)
        target_date = g['target_date']
        start_date = g['start_date']

        if target_date and target_date > today:
            months_left = max(1.0, (target_date - today).days / 30.44)
            req_monthly = round(remaining / months_left, 2)
        else:
            req_monthly = remaining

        # Forecast completion based on average monthly pace since start_date
        if remaining == 0:
            forecast_label = 'Completed'
            status = 'Completed'
        elif start_date and current > 0 and today > start_date:
            elapsed_days = max(1, (today - start_date).days)
            daily_rate = current / elapsed_days
            days_needed = int(math.ceil(remaining / daily_rate)) if daily_rate > 0 else 99999
            if days_needed < 36500:
                forecast_date = today + timedelta(days=days_needed)
                forecast_label = forecast_date.strftime('%d %b %Y')
                status = 'On Track' if (target_date and forecast_date <= target_date) else 'Off Track'
            else:
                forecast_label = 'Insufficient pace'
                status = 'Off Track'
        else:
            forecast_label = 'No pace yet'
            status = 'Off Track'

        goal_analytics.append({
            'name': g['name'],
            'goal_type': g_type,
            'current': round(current, 2),
            'target': round(target, 2),
            'remaining': remaining,
            'progress_pct': round(ratio * 100, 1),
            'req_monthly': req_monthly,
            'forecast_label': forecast_label,
            'target_date': target_date.strftime('%d %b %Y') if target_date else '--',
            'status': status,
        })

    return render_template(
        'analytics.html',
        window=window,
        years=years,
        # Section 1
        total_income=round(total_income, 2),
        total_expense=round(total_expense, 2),
        net_cash_flow=round(net_cash_flow, 2),
        savings_rate=savings_rate,
        avg_daily_spending=avg_daily_spending,
        cash_runway_months=cash_runway_months,
        m_labels=m_labels,
        income_series=income_series,
        expense_series=expense_series,
        net_series=net_series,
        # Section 2
        income_growth=income_growth,
        volatility_label=volatility_label,
        inc_cv=round(inc_cv, 2),
        best_income_source=best_income_source,
        top_source_share=top_source_share,
        income_dependency_risk=income_dependency_risk,
        income_source_names=[k for k, _ in ranked_income],
        income_source_vals=[round(v, 2) for _, v in ranked_income],
        # Section 3
        expense_growth=expense_growth,
        fixed_expense=round(fixed_expense, 2),
        variable_expense=round(variable_expense, 2),
        fixed_ratio=fixed_ratio,
        variable_ratio=variable_ratio,
        top5_expenses=top5_expenses,
        expense_cat_names=[k for k, _ in ranked_expenses],
        expense_cat_vals=[round(v, 2) for _, v in ranked_expenses],
        anomalies=anomalies,
        # Section 4 & 5
        category_analytics=category_analytics,
        total_period_budget=round(total_period_budget, 2),
        total_budgeted_actual=round(total_budgeted_actual, 2),
        overspend_amount=overspend_amount,
        underspend_amount=underspend_amount,
        hm_month_labels=hm_month_labels,
        budget_heatmap=budget_heatmap,
        chronic_overspend=chronic_overspend,
        # Section 6
        current_net_worth=current_net_worth,
        nw_change=nw_change,
        nw_growth_rate=nw_growth_rate,
        nw_labels=nw_labels,
        nw_values=nw_values,
        nw_changes=nw_changes,
        asset_class_breakdown=asset_class_breakdown,
        # Section 7
        goal_analytics=goal_analytics,
        current_page='analytics',
    )
