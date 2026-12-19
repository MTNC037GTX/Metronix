from datetime import date, datetime, timedelta
from decimal import Decimal
from flask import Blueprint, current_app, get_flashed_messages, jsonify, request, session, template_rendered
from werkzeug.security import generate_password_hash

from db import db_connection
from routes.auth import _verify_password
from routes.dashboard import dashboard
from routes.transaction import transaction_page
from routes.account import account_dashboard
from routes.budget import budget_page
from routes.goals import goals_page
from routes.balance import balance_page
from routes.investment import investment_page
from routes.analytics import analytics_page
from routes.report import report_page
from routes.settings import settings_page

api_bp = Blueprint('api', __name__, url_prefix='/api/v1')

VIEW_MAP = {
    'dashboard': dashboard,
    'transaction': transaction_page,
    'account': account_dashboard,
    'budget': budget_page,
    'goals': goals_page,
    'balance': balance_page,
    'investment': investment_page,
    'analytics': analytics_page,
    'report': report_page,
    'settings': settings_page,
}

SKIP_KEYS = {
    'g', 'request', 'session', 'config', 'url_for', 'get_flashed_messages',
    'cycler', 'joiner', 'lipsum', 'namespace', 'range', 'dict', 'datetime',
    'csrf_token',
}


def _to_jsonable(val):
    if val is None or isinstance(val, (bool, int, float, str)):
        return val
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, dict):
        return {str(k): _to_jsonable(v) for k, v in val.items() if not callable(v)}
    if isinstance(val, (list, tuple, set)):
        return [_to_jsonable(v) for v in val]
    return str(val)


def _fetch_daily_heatmap(user_id, days=84):
    """Return last 84 days of daily expense count and total amount for Source 08 heatmap."""
    end_dt = date.today()
    start_dt = end_dt - timedelta(days=days - 1)
    by_day = {}
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    date::date AS day,
                    COUNT(*) AS count,
                    COALESCE(SUM(amount), 0) AS total
                FROM transactions
                WHERE user_id = %s
                  AND type = 'expense'
                  AND date >= %s
                  AND date <= %s
                GROUP BY date::date
                ORDER BY day ASC
            """, (user_id, start_dt, end_dt))
            for r in cur.fetchall():
                by_day[r['day'].isoformat()] = {
                    'count': int(r['count']),
                    'total': round(float(r['total'] or 0), 2),
                }

    max_total = max((v['total'] for v in by_day.values()), default=0.0)
    grid = []
    for i in range(days):
        d = start_dt + timedelta(days=i)
        iso = d.isoformat()
        info = by_day.get(iso, {'count': 0, 'total': 0.0})
        level = 0
        if info['total'] > 0 and max_total > 0:
            ratio = info['total'] / max_total
            level = 1 if ratio <= 0.25 else 2 if ratio <= 0.5 else 3 if ratio <= 0.75 else 4
        grid.append({
            'date': iso,
            'label': d.strftime('%d %b %Y'),
            'short': d.strftime('%b'),
            'count': info['count'],
            'total': info['total'],
            'level': level,
        })
    return grid


def _drain_flashes():
    return [
        {'category': cat, 'message': msg}
        for cat, msg in get_flashed_messages(with_categories=True)
    ]


@api_bp.route('/me', methods=['GET'])
def api_me():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'authenticated': False, 'flashes': _drain_flashes()}), 200
    return jsonify({
        'authenticated': True,
        'user_id': uid,
        'email': session.get('user_email', ''),
        'flashes': _drain_flashes(),
    }), 200


@api_bp.route('/flashes', methods=['GET'])
def api_flashes():
    return jsonify({'flashes': _drain_flashes()}), 200


@api_bp.route('/login', methods=['POST'])
def api_login():
    data = request.get_json(silent=True) or request.form
    email = (data.get('email') or '').strip()
    password = (data.get('password') or '').strip()

    if not email or not password:
        return jsonify({'ok': False, 'error': 'Please enter both email and password.'}), 400

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE email = %s;", (email,))
            user = cur.fetchone()
            valid = False
            if user:
                valid, needs_upgrade = _verify_password(user['password'], password)
                if valid and needs_upgrade:
                    cur.execute(
                        "UPDATE users SET password = %s, updated_at = NOW() WHERE id = %s;",
                        (generate_password_hash(password), user['id']),
                    )
                    conn.commit()

    if user and valid:
        session['user_id'] = user['id']
        session['user_email'] = user['email']
        return jsonify({'ok': True, 'user': {'id': user['id'], 'email': user['email']}}), 200

    return jsonify({'ok': False, 'error': 'Invalid email or password. Please try again.'}), 401


@api_bp.route('/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({'ok': True}), 200


@api_bp.route('/view/<page>', methods=['GET'])
def api_view(page):
    if 'user_id' not in session:
        return jsonify({'error': 'unauthorized'}), 401

    view_fn = VIEW_MAP.get(page)
    if not view_fn:
        return jsonify({'error': 'unknown view'}), 404

    captured = {}

    def _record(sender, template, context, **extra):
        captured.update(context)

    app = current_app._get_current_object()
    with template_rendered.connected_to(_record, app):
        view_fn()

    payload = {
        k: _to_jsonable(v)
        for k, v in captured.items()
        if k not in SKIP_KEYS and not k.startswith('_') and not callable(v)
    }

    if page in ('analytics', 'transaction'):
        payload['daily_heatmap'] = _fetch_daily_heatmap(session['user_id'])

    if page == 'account':
        # Convert accounts_by_type defaultdict cleanly into ordered list
        grouped = []
        raw_grouped = captured.get('accounts_by_type') or {}
        for type_label, accts in raw_grouped.items():
            grouped.append({
                'type': type_label,
                'accounts': _to_jsonable(accts),
            })
        payload['accounts_grouped'] = grouped

    payload['flashes'] = _drain_flashes()
    return jsonify(payload), 200
