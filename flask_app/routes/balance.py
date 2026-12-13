from datetime import datetime
from flask import Blueprint, render_template, session, redirect, url_for, request
from db import db_connection
from services.balance_snapshot_service import (
    ASSET_CATEGORIES,
    ASSET_TYPES,
    LIABILITY_CATEGORIES,
    LIABILITY_TYPES,
)

balance_bp = Blueprint('balance', __name__, url_prefix='/balance')


@balance_bp.route('/', methods=['GET'])
def balance_page():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    now = datetime.now()
    current_year = now.year
    current_month = now.month
    selected_year = request.args.get('year', current_year, type=int)

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT name, type, balance, updated_at
                FROM accounts
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY name
            """, (user_id,))
            accounts = cur.fetchall()

            cur.execute("""
                SELECT name, current_value
                FROM investments
                WHERE user_id = %s AND quantity > 0
                ORDER BY current_value DESC, name
            """, (user_id,))
            open_investments = cur.fetchall()

            cur.execute("""
                SELECT
                    EXTRACT(MONTH FROM snapshot_date)::int AS month,
                    total_assets,
                    total_liabilities,
                    net_worth
                FROM balance_snapshots
                WHERE user_id = %s
                  AND EXTRACT(YEAR FROM snapshot_date) = %s
            """, (user_id, selected_year))
            snapshots_by_month = {r['month']: r for r in cur.fetchall()}

            cur.execute("""
                SELECT DISTINCT EXTRACT(YEAR FROM snapshot_date)::int AS year
                FROM balance_snapshots
                WHERE user_id = %s
                ORDER BY year DESC
            """, (user_id,))
            years = [r['year'] for r in cur.fetchall()]

    assets = []
    liabilities = []
    total_assets = 0.0
    total_liabilities = 0.0

    for cat, types in ASSET_CATEGORIES.items():
        if cat == 'Investments' and open_investments:
            cat_accounts = [
                {'name': inv['name'], 'amount': inv['current_value']}
                for inv in open_investments
            ]
        else:
            cat_accounts = [
                {'name': acc['name'], 'amount': acc['balance']}
                for acc in accounts
                if (acc['type'] or '').lower() in types
            ]
        if cat_accounts:
            cat_subtotal = sum(float(acc['amount'] or 0) for acc in cat_accounts)
            assets.append({'category': cat, 'accounts': cat_accounts, 'subtotal': cat_subtotal})
            total_assets += cat_subtotal

    for cat, types in LIABILITY_CATEGORIES.items():
        cat_accounts = [
            {'name': acc['name'], 'amount': acc['balance']}
            for acc in accounts
            if (acc['type'] or '').lower() in types
        ]
        if cat_accounts:
            cat_subtotal = sum(float(acc['amount'] or 0) for acc in cat_accounts)
            liabilities.append({'category': cat, 'accounts': cat_accounts, 'subtotal': cat_subtotal})
            total_liabilities += cat_subtotal

    net_worth = total_assets + total_liabilities

    # --- Line Chart Data ---
    current_liabilities = abs(total_liabilities)
    balance_history = []

    for month in range(1, 13):
        if selected_year > current_year or (selected_year == current_year and month >= current_month):
            m_assets = total_assets
            m_liabilities = current_liabilities
            m_net_worth = net_worth
        else:
            row = snapshots_by_month.get(month)
            if row:
                m_assets = float(row['total_assets'])
                m_liabilities = abs(float(row['total_liabilities']))
                m_net_worth = float(row['net_worth'])
            else:
                m_assets = 0.0
                m_liabilities = 0.0
                m_net_worth = 0.0

        balance_history.append({
            'month': datetime(selected_year, month, 1).strftime('%b'),
            'total_assets': m_assets,
            'total_liabilities': m_liabilities,
            'net_worth': m_net_worth,
        })

    if selected_year not in years:
        years.insert(0, selected_year)

    # --- Pie Chart Data ---
    asset_types_set = set(ASSET_TYPES)
    liability_types_set = set(LIABILITY_TYPES)
    asset_pie_data = []
    liability_pie_data = []

    for acc in accounts:
        amount = float(acc['balance'] or 0)
        acc_type = (acc['type'] or '').lower()

        if acc_type == 'investment' and open_investments:
            continue
        if acc_type in asset_types_set:
            if amount > 0:
                asset_pie_data.append({'name': acc['name'], 'value': amount})
        elif acc_type in liability_types_set:
            if amount != 0:
                liability_pie_data.append({'name': acc['name'], 'value': abs(amount)})

    for inv in open_investments:
        val = float(inv['current_value'] or 0)
        if val > 0:
            asset_pie_data.append({'name': inv['name'], 'value': val})

    return render_template(
        'balance.html',
        assets=assets,
        liabilities=liabilities,
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        net_worth=net_worth,
        balance_history=balance_history,
        asset_pie_data=asset_pie_data,
        liability_pie_data=liability_pie_data,
        selected_year=selected_year,
        years=years,
        current_page='balance'
    )

