from collections import defaultdict
from flask import Blueprint, flash, render_template, session, redirect, url_for, request
from db import db_connection
from services.balance_snapshot_service import sync_portfolio_account

investment_bp = Blueprint('investment', __name__, url_prefix='/investment')

INVESTMENT_TYPES = [
    ('stock', 'Stocks'),
    ('etf', 'ETF'),
    ('mmf', 'Money Market Fund (MMF)'),
    ('reit', 'REITs'),
    ('crypto', 'Crypto'),
    ('real_estate', 'Real Estate'),
    ('gold', 'Gold'),
    ('other', 'Others'),
]
INVESTMENT_TYPE_LABELS = dict(INVESTMENT_TYPES)


def _parse_investment_form(form):
    name = (form.get('name') or '').strip()
    inv_type = (form.get('investment_type') or '').strip().lower()
    raw_qty = form.get('quantity')
    raw_cost = form.get('cost_basis')
    raw_val = form.get('current_value')
    raw_linked = form.get('linked_account_id')

    if not name or not inv_type:
        return None

    try:
        quantity = float(raw_qty)
        cost_basis = float(raw_cost)
        current_value = float(raw_val)
    except (TypeError, ValueError):
        return None

    if quantity < 0 or cost_basis < 0 or current_value < 0:
        return None

    linked_account_id = None
    if raw_linked:
        try:
            linked_account_id = int(raw_linked)
        except ValueError:
            return None

    return {
        'name': name,
        'investment_type': inv_type,
        'quantity': quantity,
        'cost_basis': cost_basis,
        'current_value': current_value,
        'linked_account_id': linked_account_id,
    }


def summarize_investments(rows):
    """Compute per-holding and portfolio realized/unrealized gain metrics."""
    holdings = []
    open_value = 0.0
    open_cost = 0.0
    unrealized_gain = 0.0
    realized_gain = 0.0
    realized_cost = 0.0
    by_type = defaultdict(float)

    for r in rows:
        qty = float(r['quantity'] or 0)
        cost = float(r['cost_basis'] or 0)
        val = float(r['current_value'] or 0)
        gain = val - cost
        gain_pct = round((gain / cost) * 100, 2) if cost > 0 else 0.0
        is_realized = qty == 0
        inv_type = (r['investment_type'] or 'other').lower()
        type_label = INVESTMENT_TYPE_LABELS.get(inv_type, inv_type.replace('_', ' ').title())

        if is_realized:
            realized_gain += gain
            realized_cost += cost
        else:
            open_value += val
            open_cost += cost
            unrealized_gain += gain
            if val > 0:
                by_type[type_label] += val

        holdings.append({
            'id': r['id'],
            'name': r['name'],
            'investment_type': inv_type,
            'type_label': type_label,
            'quantity': qty,
            'cost_basis': cost,
            'current_value': val,
            'gain_loss': gain,
            'gain_pct': gain_pct,
            'is_realized': is_realized,
            'status_label': 'Realized (Closed)' if is_realized else 'Unrealized (Open)',
            'linked_account_id': r['linked_account_id'],
            'linked_account_name': r.get('linked_account_name'),
            'updated_at': r['updated_at'].strftime('%Y-%m-%d %H:%M') if r.get('updated_at') else '',
        })

    allocation_data = [
        {'name': label, 'value': round(total, 2)}
        for label, total in sorted(by_type.items(), key=lambda kv: kv[1], reverse=True)
    ]

    summary = {
        'total_value': open_value,
        'total_cost': open_cost,
        'unrealized_gain': unrealized_gain,
        'unrealized_pct': round((unrealized_gain / open_cost) * 100, 2) if open_cost > 0 else 0.0,
        'realized_gain': realized_gain,
        'realized_pct': round((realized_gain / realized_cost) * 100, 2) if realized_cost > 0 else 0.0,
        'total_gain': unrealized_gain + realized_gain,
        'open_count': sum(1 for h in holdings if not h['is_realized']),
        'closed_count': sum(1 for h in holdings if h['is_realized']),
    }
    return holdings, summary, allocation_data


@investment_bp.route('/', methods=['GET'])
def investment_page():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    i.id,
                    i.name,
                    i.investment_type,
                    i.quantity,
                    i.cost_basis,
                    i.current_value,
                    i.linked_account_id,
                    i.updated_at,
                    a.name AS linked_account_name
                FROM investments i
                LEFT JOIN accounts a
                  ON i.linked_account_id = a.id
                 AND a.user_id = i.user_id
                WHERE i.user_id = %s
                ORDER BY i.updated_at DESC, i.id DESC
            """, (user_id,))
            rows = cur.fetchall()

            cur.execute("""
                SELECT id, name, type
                FROM accounts
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY name
            """, (user_id,))
            accounts = cur.fetchall()

    holdings, summary, allocation_data = summarize_investments(rows)

    return render_template(
        'investment.html',
        holdings=holdings,
        summary=summary,
        allocation_data=allocation_data,
        accounts=accounts,
        investment_types=INVESTMENT_TYPES,
        current_page='investment',
    )


@investment_bp.route('/add', methods=['POST'])
def add_investment():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    parsed = _parse_investment_form(request.form)
    if not parsed:
        flash('Please enter valid investment details (values cannot be negative).', 'error')
        return redirect(url_for('investment.investment_page'))

    with db_connection() as conn:
        with conn.cursor() as cur:
            if parsed['linked_account_id'] is not None:
                cur.execute(
                    "SELECT id FROM accounts WHERE id = %s AND user_id = %s AND is_active = TRUE",
                    (parsed['linked_account_id'], user_id),
                )
                if not cur.fetchone():
                    flash('Selected linked account was not found.', 'error')
                    return redirect(url_for('investment.investment_page'))

            cur.execute("""
                INSERT INTO investments (
                    user_id, name, investment_type, quantity, cost_basis,
                    current_value, linked_account_id, created_at, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
            """, (
                user_id,
                parsed['name'],
                parsed['investment_type'],
                parsed['quantity'],
                parsed['cost_basis'],
                parsed['current_value'],
                parsed['linked_account_id'],
            ))
            sync_portfolio_account(cur, user_id)
            conn.commit()

    flash(f'Investment "{parsed["name"]}" added.', 'success')
    return redirect(url_for('investment.investment_page'))


@investment_bp.route('/edit/<int:investment_id>', methods=['POST'])
def edit_investment(investment_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    parsed = _parse_investment_form(request.form)
    if not parsed:
        flash('Please enter valid investment details (values cannot be negative).', 'error')
        return redirect(url_for('investment.investment_page'))

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT linked_account_id FROM investments WHERE id = %s AND user_id = %s",
                (investment_id, user_id),
            )
            existing = cur.fetchone()
            if not existing:
                return redirect(url_for('investment.investment_page'))

            if parsed['linked_account_id'] is not None:
                cur.execute(
                    "SELECT id FROM accounts WHERE id = %s AND user_id = %s AND is_active = TRUE",
                    (parsed['linked_account_id'], user_id),
                )
                if not cur.fetchone():
                    flash('Selected linked account was not found.', 'error')
                    return redirect(url_for('investment.investment_page'))

            cur.execute("""
                UPDATE investments
                SET name = %s,
                    investment_type = %s,
                    quantity = %s,
                    cost_basis = %s,
                    current_value = %s,
                    linked_account_id = %s,
                    updated_at = NOW()
                WHERE id = %s AND user_id = %s
            """, (
                parsed['name'],
                parsed['investment_type'],
                parsed['quantity'],
                parsed['cost_basis'],
                parsed['current_value'],
                parsed['linked_account_id'],
                investment_id,
                user_id,
            ))
            sync_portfolio_account(cur, user_id)
            conn.commit()

    flash(f'Investment "{parsed["name"]}" updated.', 'success')
    return redirect(url_for('investment.investment_page'))


@investment_bp.route('/delete/<int:investment_id>', methods=['POST'])
def delete_investment(investment_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM investments WHERE id = %s AND user_id = %s RETURNING linked_account_id",
                (investment_id, user_id),
            )
            deleted = cur.fetchone()
            if deleted:
                sync_portfolio_account(cur, user_id)
            conn.commit()

    flash('Investment deleted.', 'success')
    return redirect(url_for('investment.investment_page'))
