import os
from flask import Flask, redirect, url_for, session
from flask_apscheduler import APScheduler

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

from jobs.monthly_snapshot_job import run_monthly_snapshot


class Config:
    # shortcut: falls back to a random per-process key; set SECRET_KEY in env for multi-worker or persistent sessions
    SECRET_KEY = os.environ.get('SECRET_KEY') or os.urandom(32)


scheduler = APScheduler()


def create_app(start_scheduler=None):
    app = Flask(__name__)
    app.config.from_object(Config)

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

    if start_scheduler is None:
        start_scheduler = os.environ.get('ENABLE_SCHEDULER', '1') != '0'

    is_reloader_parent = os.environ.get('FLASK_DEBUG') == '1' and os.environ.get('WERKZEUG_RUN_MAIN') != 'true'
    if start_scheduler and not is_reloader_parent:
        if not scheduler.running:
            scheduler.init_app(app)
            scheduler.start()
        run_monthly_snapshot()
        scheduler.add_job(
            id='monthly_balance_snapshot',
            func=run_monthly_snapshot,
            trigger='cron',
            hour=2,
            minute=0,
            replace_existing=True,
        )

    @app.route('/')
    def home():
        if 'user_id' in session:
            return redirect(url_for('dashboard.dashboard'))
        return redirect(url_for('auth.login'))

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=os.environ.get('FLASK_DEBUG') == '1')
