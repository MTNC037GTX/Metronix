import hmac
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import check_password_hash, generate_password_hash
from db import db_connection

auth_bp = Blueprint('auth', __name__, template_folder='../templates')


def _verify_password(stored_password, candidate):
    if stored_password.startswith(('scrypt:', 'pbkdf2:')):
        return check_password_hash(stored_password, candidate), False
    return hmac.compare_digest(stored_password, candidate), True


def _safe_next_url(raw):
    if raw and raw.startswith('/') and not raw.startswith('//'):
        return raw
    return None


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    next_url = _safe_next_url((request.args.get('next') or request.form.get('next') or '').strip())

    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()

        if not email or not password:
            flash('Please enter both email and password', 'error')
            return render_template('landing.html', next_url=next_url)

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
            session.permanent = bool(request.form.get('remember'))
            session['user_id'] = user['id']
            session['user_email'] = user['email']
            return redirect(next_url or url_for('dashboard.dashboard'))

        flash('Invalid email or password. Please try again.', 'error')
        return render_template('landing.html', next_url=next_url)

    if 'user_id' in session and next_url:
        return redirect(next_url)

    return render_template('landing.html', next_url=next_url)


@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login'))
