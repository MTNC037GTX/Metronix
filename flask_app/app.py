import os
from datetime import timedelta
from flask import Flask, redirect, render_template, send_from_directory, url_for, session, jsonify, request
from flask_apscheduler import APScheduler
from werkzeug.middleware.proxy_fix import ProxyFix

from routes.dashboard import dashboard_bp
from routes.transaction import transaction_bp
from routes.auth import auth_bp
from routes.account import account_bp
from routes.budget import budget_bp
from routes.goals import goals_bp
from routes.balance import balance_bp
from routes.investment import investment_bp
from routes.analytics import analytics_bp
from routes.report import report_bp
from routes.settings import settings_bp
from routes.api import api_bp

from jobs.monthly_snapshot_job import run_monthly_snapshot


class Config:
    # shortcut: falls back to a random per-process key; set SECRET_KEY in env for multi-worker or persistent sessions
    SECRET_KEY = os.environ.get('SECRET_KEY') or os.urandom(32)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = os.environ.get('VERCEL') == '1' or os.environ.get('FLASK_ENV') == 'production'
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)


scheduler = APScheduler()


def create_app(start_scheduler=None):
    app = Flask(__name__, root_path=os.path.dirname(os.path.abspath(__file__)))
    app.config.from_object(Config)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # Register Blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp, url_prefix='/dashboard')
    app.register_blueprint(transaction_bp)
    app.register_blueprint(account_bp, url_prefix='/account')
    app.register_blueprint(budget_bp, url_prefix='/budget')
    app.register_blueprint(goals_bp, url_prefix='/goals')
    app.register_blueprint(balance_bp, url_prefix='/balance')
    app.register_blueprint(investment_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(api_bp)

    if start_scheduler is None:
        is_vercel = os.environ.get('VERCEL') == '1'
        start_scheduler = (not is_vercel) and (os.environ.get('ENABLE_SCHEDULER', '1') != '0')

    is_reloader_parent = os.environ.get('FLASK_DEBUG') == '1' and os.environ.get('WERKZEUG_RUN_MAIN') != 'true'
    if start_scheduler and not is_reloader_parent:
        if not scheduler.running:
            scheduler.init_app(app)
            scheduler.start()
        try:
            run_monthly_snapshot()
        except Exception:
            pass
        scheduler.add_job(
            id='monthly_balance_snapshot',
            func=run_monthly_snapshot,
            trigger='cron',
            hour=2,
            minute=0,
            replace_existing=True,
        )

    @app.route('/healthz')
    def healthz():
        return jsonify({'status': 'ok'}), 200

    @app.route('/api/cron/monthly-snapshot')
    def cron_monthly_snapshot():
        cron_secret = os.environ.get('CRON_SECRET')
        if cron_secret and request.headers.get('Authorization') != f'Bearer {cron_secret}':
            return jsonify({'error': 'unauthorized'}), 401
        run_monthly_snapshot()
        return jsonify({'status': 'ok'}), 200

    @app.route('/assets/<path:filename>')
    def spa_assets(filename):
        assets_dir = os.path.join(app.root_path, 'spa_assets')
        resp = send_from_directory(assets_dir, filename, max_age=31536000)
        resp.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        return resp

    @app.route('/')
    def home():
        if 'user_id' in session:
            spa_path = os.path.join(app.root_path, app.template_folder or 'templates', 'spa.html')
            if os.path.exists(spa_path):
                return render_template('spa.html')
            return redirect(url_for('dashboard.dashboard'))
        return redirect(url_for('auth.login', next='/'))

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=os.environ.get('FLASK_DEBUG') == '1')
