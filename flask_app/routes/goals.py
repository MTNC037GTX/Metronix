import math
from datetime import date, timedelta
from flask import Blueprint, flash, render_template, session, redirect, url_for, request
from db import db_connection
from services.balance_snapshot_service import ASSET_TYPES, LIABILITY_TYPES, LIQUID_ASSETS

goals_bp = Blueprint('goals', __name__, url_prefix='/goals')

GOAL_TYPE_LABELS = {
    'savings': 'Savings Goal',
    'debt': 'Debt Reduction',
    'net_worth': 'Net Worth',
    'investment': 'Investment Goal',
    'income': 'Income Target',
}


def _safe_ratio(current, target):
    if target <= 0:
        return 0.0
    return max(0.0, min(1.0, current / target))


def calculate_net_worth_goal_progress(g, accounts):
    target = float(g['target_amount'] or 0)
    asset_types = set(ASSET_TYPES)
    liability_types = set(LIABILITY_TYPES)

    total_assets = sum(
        float(acc.get('balance') or 0)
        for acc in accounts
        if (acc.get('type') or '').lower() in asset_types
    )
    total_liabilities = sum(
        float(acc.get('balance') or 0)
        for acc in accounts
        if (acc.get('type') or '').lower() in liability_types
    )

    current = total_assets + total_liabilities
    progress_ratio = _safe_ratio(current, target)
    remaining_amount = max(0.0, target - current)
    delta_label = 'RM {:,.2f} to go'.format(remaining_amount)
    return current, target, progress_ratio, delta_label


def calculate_debt_goal_progress(g):
    target = abs(float(g['target_amount'] or 0))

    if g.get('linked_account_id'):
        linked_balance = float(g['linked_balance']) if g['linked_balance'] is not None else 0.0
        initial_val = abs(float(g['initial_amount'])) if g.get('initial_amount') else 0.0
        # Legacy rows stored initial_amount=0 and put starting debt in target_amount
        initial_amount = initial_val if initial_val > 0 else target
        current = max(0.0, initial_amount - abs(linked_balance))
    else:
        current = max(0.0, float(g.get('current_amount') or 0))

    remaining_amount = max(0.0, target - current)
    progress_ratio = _safe_ratio(current, target)
    delta_label = 'RM {:,.2f} remaining'.format(remaining_amount)
    return current, target, progress_ratio, delta_label


def calculate_regular_goal_progress(g):
    target = float(g['target_amount'] or 0)

    if g.get('linked_account_id'):
        current = float(g['linked_balance']) if g['linked_balance'] is not None else 0.0
    else:
        current = float(g.get('current_amount') or 0)

    progress_ratio = _safe_ratio(current, target)
    delta_label = 'RM {:,.2f} to go'.format(max(0.0, target - current))
    return current, target, progress_ratio, delta_label


def _round_up(val, step=500):
    if val <= 0:
        return float(step)
    return float(math.ceil(val / step) * step)


def _target_date_for_gap(gap, monthly_savings, today, min_months=6, max_months=24, default_months=12):
    if monthly_savings > 0 and gap > 0:
        months = math.ceil(gap / monthly_savings)
        months = max(min_months, min(max_months, months))
    else:
        months = default_months
    return (today + timedelta(days=30 * months)).strftime('%Y-%m-%d'), months


def generate_goal_recommendations(accounts, avg_monthly_income, avg_monthly_expense, existing_goals, today):
    """Build up to 3 tailored goal recommendations from the user's live balances & 3-month cashflow."""
    asset_set = set(ASSET_TYPES)
    liability_set = set(LIABILITY_TYPES)
    liquid_cash_types = {'cash', 'savings', 'ewallet'}

    liquid_cash = sum(float(a['balance'] or 0) for a in accounts if (a.get('type') or '').lower() in liquid_cash_types)
    inv_accts = [a for a in accounts if (a.get('type') or '').lower() == 'investment']
    investment_total = sum(float(a['balance'] or 0) for a in inv_accts)
    debt_accts = [a for a in accounts if (a.get('type') or '').lower() in liability_set and float(a['balance'] or 0) < 0]
    total_assets = sum(float(a['balance'] or 0) for a in accounts if (a.get('type') or '').lower() in asset_set)
    total_liabilities = sum(float(a['balance'] or 0) for a in accounts if (a.get('type') or '').lower() in liability_set)
    net_worth = total_assets + total_liabilities

    savings_accts = [a for a in accounts if (a.get('type') or '').lower() in ('savings', 'cash')]
    primary_savings = max(savings_accts, key=lambda a: float(a['balance'] or 0)) if savings_accts else None
    portfolio_acct = inv_accts[0] if inv_accts else None

    monthly_savings = max(0.0, avg_monthly_income - avg_monthly_expense)
    active_types = {g['goal_type'] for g in existing_goals if g.get('status') != 'completed'}
    recs = []

    # 1. Emergency Fund (if liquid cash < 6 months of expenses, or starter fund when expenses exist)
    if avg_monthly_expense > 0:
        runway = liquid_cash / avg_monthly_expense
        if runway < 6:
            target_months = 3 if runway < 3 else 6
            target_amt = max(_round_up(avg_monthly_expense * target_months, 500), _round_up(liquid_cash + 500, 500))
            t_date, est_mo = _target_date_for_gap(target_amt - liquid_cash, monthly_savings, today)
            recs.append({
                'name': f'{target_months}-Month Emergency Fund',
                'goal_type': 'savings',
                'goal_type_label': GOAL_TYPE_LABELS['savings'],
                'target_amount': int(target_amt),
                'target_date': t_date,
                'linked_account_id': primary_savings['id'] if primary_savings else '',
                'badge': 'High Priority' if runway < 3 else 'Safety Net',
                'reason': f'Liquid cash covers {runway:.1f} mo of RM {avg_monthly_expense:,.0f}/mo avg expenses (~{est_mo} mo plan).',
            })

    # 2. Debt Payoff (if any active liability has a negative balance)
    if debt_accts:
        top_debt = max(debt_accts, key=lambda a: abs(float(a['balance'] or 0)))
        debt_amt = round(abs(float(top_debt['balance'])), 2)
        t_date, est_mo = _target_date_for_gap(debt_amt, monthly_savings, today)
        recs.append({
            'name': f"Pay Off {top_debt['name']}",
            'goal_type': 'debt',
            'goal_type_label': GOAL_TYPE_LABELS['debt'],
            'target_amount': debt_amt,
            'target_date': t_date,
            'linked_account_id': top_debt['id'],
            'badge': 'Debt Free',
            'reason': f"Clear RM {debt_amt:,.2f} balance on {top_debt['name']} (~{est_mo} mo plan).",
        })

    # 3. Investment Growth Milestone
    if 'investment' not in active_types:
        if investment_total <= 0:
            inv_target = _round_up(max(3000.0, monthly_savings * 6), 1000)
            inv_reason = 'Start building long-term compounding wealth in your Portfolio.'
        else:
            step = 1000 if investment_total < 20000 else 5000
            inv_target = _round_up(investment_total * 1.25, step)
            inv_reason = f'Grow your RM {investment_total:,.0f} Portfolio by +25% to the next milestone.'
        t_date, _ = _target_date_for_gap(inv_target - investment_total, monthly_savings, today)
        recs.append({
            'name': f'Portfolio RM {int(inv_target):,} Milestone',
            'goal_type': 'investment',
            'goal_type_label': GOAL_TYPE_LABELS['investment'],
            'target_amount': int(inv_target),
            'target_date': t_date,
            'linked_account_id': portfolio_acct['id'] if portfolio_acct else '',
            'badge': 'Wealth Growth',
            'reason': inv_reason,
        })

    # 4. Net Worth Milestone
    if 'net_worth' not in active_types:
        if net_worth <= 0:
            nw_target = 10000.0
            nw_reason = 'Build your first RM 10,000 positive net worth milestone.'
        else:
            step = 5000 if net_worth < 50000 else 10000
            nw_target = _round_up(net_worth * 1.3, step)
            nw_reason = f'Step up from your current RM {net_worth:,.0f} net worth.'
        t_date, _ = _target_date_for_gap(nw_target - net_worth, monthly_savings, today, default_months=18)
        recs.append({
            'name': f'Net Worth RM {int(nw_target):,}',
            'goal_type': 'net_worth',
            'goal_type_label': GOAL_TYPE_LABELS['net_worth'],
            'target_amount': int(nw_target),
            'target_date': t_date,
            'linked_account_id': '',
            'badge': 'Milestone',
            'reason': nw_reason,
        })

    # 5. Fallback Income Target if fewer than 3 recommendations
    if len(recs) < 3:
        inc_target = _round_up(max(3000.0, avg_monthly_income * 1.15), 500)
        t_date, _ = _target_date_for_gap(0, 0, today, default_months=12)
        recs.append({
            'name': f'Monthly Income RM {int(inc_target):,}',
            'goal_type': 'income',
            'goal_type_label': GOAL_TYPE_LABELS['income'],
            'target_amount': int(inc_target),
            'target_date': t_date,
            'linked_account_id': '',
            'badge': 'Income Boost',
            'reason': f'Aim +15% above your recent RM {avg_monthly_income:,.0f}/mo average income.',
        })

    return recs[:3]


@goals_bp.route('/', methods=['GET'])
def goals_page():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    today = date.today()

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    g.id,
                    g.name,
                    g.goal_type,
                    g.target_amount,
                    g.current_amount,
                    g.initial_amount,
                    g.start_date,
                    g.target_date,
                    g.linked_account_id,
                    a.name AS linked_name,
                    a.balance AS linked_balance
                FROM financial_goals g
                LEFT JOIN accounts a
                  ON g.linked_account_id = a.id
                 AND a.user_id = g.user_id
                WHERE g.user_id = %s
                  AND g.is_active = TRUE
                ORDER BY g.created_at DESC
            """, (user_id,))
            raw_goals = cur.fetchall()

            cur.execute("""
                SELECT id, name, type, balance
                FROM accounts
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY name
            """, (user_id,))
            accounts = cur.fetchall()

            # Last 90 days income & expense to tailor goal recommendations
            ninety_days_ago = today - timedelta(days=90)
            cur.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END), 0) AS total_income,
                    COALESCE(SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END), 0) AS total_expense
                FROM transactions
                WHERE user_id = %s
                  AND date >= %s
            """, (user_id, ninety_days_ago))
            cf_row = cur.fetchone() or {}
            avg_monthly_income = float(cf_row.get('total_income') or 0) / 3.0
            avg_monthly_expense = float(cf_row.get('total_expense') or 0) / 3.0

    goals = []
    total_goals = 0
    completed_count = 0
    on_track_count = 0
    at_risk_count = 0

    for g in raw_goals:
        total_goals += 1
        start_date = g['start_date']
        target_date = g['target_date']
        goal_type = g['goal_type']

        if goal_type == 'debt':
            current, target, progress_ratio, delta_label = calculate_debt_goal_progress(g)
        elif goal_type == 'net_worth':
            current, target, progress_ratio, delta_label = calculate_net_worth_goal_progress(g, accounts)
        else:
            current, target, progress_ratio, delta_label = calculate_regular_goal_progress(g)

        progress_percent = round(progress_ratio * 100)

        if progress_ratio >= 1:
            status = 'completed'
            status_label = 'Completed'
            completed_count += 1
        elif not target_date or not start_date:
            status = 'at_risk'
            status_label = 'At Risk'
            at_risk_count += 1
        else:
            total_days = (target_date - start_date).days
            elapsed_days = (today - start_date).days

            if total_days <= 0 or elapsed_days < 0:
                status = 'at_risk'
                status_label = 'At Risk'
                at_risk_count += 1
            else:
                expected_progress = elapsed_days / total_days
                if progress_ratio >= expected_progress:
                    status = 'on_track'
                    status_label = 'On Track'
                    on_track_count += 1
                else:
                    status = 'at_risk'
                    status_label = 'At Risk'
                    at_risk_count += 1

        target_label = 'Target by {}'.format(target_date.strftime('%d %b %Y')) if target_date else 'No target date'

        goals.append({
            'id': g['id'],
            'name': g['name'],
            'goal_type': goal_type,
            'goal_type_label': GOAL_TYPE_LABELS.get(goal_type, 'Goal'),
            'linked_account_id': g['linked_account_id'],
            'linked_name': g['linked_name'],
            'current_amount': current,
            'target_amount': target,
            'progress_percent': progress_percent,
            'status': status,
            'status_label': status_label,
            'target_label': target_label,
            'target_date_iso': target_date.strftime('%Y-%m-%d') if target_date else '',
            'delta_label': delta_label
        })

    goal_recommendations = generate_goal_recommendations(
        accounts, avg_monthly_income, avg_monthly_expense, goals, today
    )

    return render_template(
        'goals.html',
        goals=goals,
        accounts=accounts,
        goal_recommendations=goal_recommendations,
        total_goals=total_goals,
        on_track_count=on_track_count,
        at_risk_count=at_risk_count,
        completed_count=completed_count,
        current_page='goals'
    )


@goals_bp.route('/add', methods=['POST'])
def add_goal():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    today = date.today()

    name = (request.form.get('name') or '').strip()
    goal_type = (request.form.get('goal_type') or '').strip()
    raw_target = request.form.get('target_amount')
    raw_linked = request.form.get('linked_account_id')
    target_date = request.form.get('target_date')

    if not name or not goal_type or not target_date:
        return redirect(url_for('goals.goals_page'))

    try:
        target_amount = float(raw_target)
    except (TypeError, ValueError):
        return redirect(url_for('goals.goals_page'))

    if target_amount <= 0:
        flash('Goal target amount must be greater than zero.', 'error')
        return redirect(url_for('goals.goals_page'))

    linked_required_types = {'savings', 'debt', 'investment'}
    linked_account_id = None
    if raw_linked:
        try:
            linked_account_id = int(raw_linked)
        except ValueError:
            flash('Invalid linked account.', 'error')
            return redirect(url_for('goals.goals_page'))
    elif goal_type in linked_required_types:
        flash('Please select a linked account for this goal type.', 'error')
        return redirect(url_for('goals.goals_page'))

    with db_connection() as conn:
        with conn.cursor() as cur:
            initial_amount = 0.0
            current_amount = 0.0

            if linked_account_id is not None:
                cur.execute(
                    "SELECT balance FROM accounts WHERE id = %s AND user_id = %s",
                    (linked_account_id, user_id),
                )
                row = cur.fetchone()
                if not row:
                    return redirect(url_for('goals.goals_page'))
                if goal_type == 'debt':
                    initial_amount = abs(float(row['balance'] or 0))

            cur.execute("""
                INSERT INTO financial_goals (
                    user_id,
                    name,
                    goal_type,
                    target_amount,
                    current_amount,
                    initial_amount,
                    start_date,
                    target_date,
                    linked_account_id,
                    is_active,
                    created_at,
                    updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, NOW(), NOW())
            """, (
                user_id,
                name,
                goal_type,
                target_amount,
                current_amount,
                initial_amount,
                today,
                target_date,
                linked_account_id,
            ))
            conn.commit()

    return redirect(url_for('goals.goals_page'))


@goals_bp.route('/edit/<int:goal_id>', methods=['POST'])
def edit_goal(goal_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    name = (request.form.get('name') or '').strip()
    goal_type = (request.form.get('goal_type') or '').strip()
    raw_target = request.form.get('target_amount')
    raw_current = request.form.get('current_amount')
    raw_linked = request.form.get('linked_account_id')
    target_date = request.form.get('target_date')

    if not name or not goal_type or not target_date:
        return redirect(url_for('goals.goals_page'))

    try:
        target_amount = float(raw_target)
    except (TypeError, ValueError):
        return redirect(url_for('goals.goals_page'))

    if target_amount <= 0:
        flash('Goal target amount must be greater than zero.', 'error')
        return redirect(url_for('goals.goals_page'))

    linked_required_types = {'savings', 'debt', 'investment'}
    linked_account_id = None
    if raw_linked:
        try:
            linked_account_id = int(raw_linked)
        except ValueError:
            flash('Invalid linked account.', 'error')
            return redirect(url_for('goals.goals_page'))
    elif goal_type in linked_required_types:
        flash('Please select a linked account for this goal type.', 'error')
        return redirect(url_for('goals.goals_page'))

    current_amount = None
    if raw_current not in (None, ''):
        try:
            current_amount = max(0.0, float(raw_current))
        except ValueError:
            return redirect(url_for('goals.goals_page'))

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT linked_account_id, initial_amount, current_amount FROM financial_goals WHERE id = %s AND user_id = %s",
                (goal_id, user_id),
            )
            existing = cur.fetchone()
            if not existing:
                return redirect(url_for('goals.goals_page'))

            initial_amount = float(existing['initial_amount'] or 0)
            new_current = float(existing['current_amount'] or 0) if current_amount is None else current_amount

            if linked_account_id is not None:
                cur.execute(
                    "SELECT balance FROM accounts WHERE id = %s AND user_id = %s",
                    (linked_account_id, user_id),
                )
                acct = cur.fetchone()
                if not acct:
                    return redirect(url_for('goals.goals_page'))
                if goal_type == 'debt' and (existing['linked_account_id'] != linked_account_id or initial_amount == 0):
                    initial_amount = abs(float(acct['balance'] or 0))

            cur.execute("""
                UPDATE financial_goals
                SET name = %s,
                    goal_type = %s,
                    target_amount = %s,
                    current_amount = %s,
                    initial_amount = %s,
                    target_date = %s,
                    linked_account_id = %s,
                    updated_at = NOW()
                WHERE id = %s AND user_id = %s
            """, (
                name,
                goal_type,
                target_amount,
                new_current,
                initial_amount,
                target_date,
                linked_account_id,
                goal_id,
                user_id,
            ))
            conn.commit()

    return redirect(url_for('goals.goals_page'))


@goals_bp.route('/delete/<int:goal_id>', methods=['POST'])
def delete_goal(goal_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM financial_goals WHERE id = %s AND user_id = %s",
                (goal_id, user_id),
            )
            conn.commit()

    return redirect(url_for('goals.goals_page'))
