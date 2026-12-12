from datetime import datetime
from db import db_connection
from services.balance_snapshot_service import create_monthly_snapshot


def run_monthly_snapshot():
    today = datetime.now()

    if today.month == 1:
        last_month_year = today.year - 1
        last_month = 12
    else:
        last_month_year = today.year
        last_month = today.month - 1

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT user_id FROM accounts WHERE user_id IS NOT NULL")
            users = [row['user_id'] for row in cur.fetchall()]

    for user_id in users:
        create_monthly_snapshot(user_id, last_month_year, last_month)


if __name__ == '__main__':
    run_monthly_snapshot()
