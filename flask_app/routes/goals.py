from datetime import date
from flask import Blueprint, flash, render_template, session, redirect, url_for, request
from db import db_connection
from services.balance_snapshot_service import ASSET_TYPES, LIABILITY_TYPES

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

    return render_template(
        'goals.html',
        goals=goals,
        accounts=accounts,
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
