from datetime import date
from calendar import monthrange
from db import db_connection

ASSET_CATEGORIES = {
    'Cash and Equivalents': ['cash', 'ewallet', 'savings'],
    'Investments': ['investment'],
    'Real Estate': ['real estate'],
    'Personal Property': ['property'],
    'Other Assets': ['other assets'],
}

LIABILITY_CATEGORIES = {
    'Short-term Debt': ['short-term loan', 'credit'],
    'Long-term Debt': ['long-term loan'],
}

ASSET_TYPES = [t for types in ASSET_CATEGORIES.values() for t in types]
LIABILITY_TYPES = [t for types in LIABILITY_CATEGORIES.values() for t in types]
LIQUID_ASSETS = {'cash', 'savings', 'ewallet', 'investment'}


def sync_portfolio_account(cur, user_id):
    """Ensure the user has one active 'Portfolio' investment account equal to all open investments."""
    cur.execute("""
        SELECT COALESCE(SUM(current_value), 0) AS total
        FROM investments
        WHERE user_id = %s AND quantity > 0
    """, (user_id,))
    total_open = float(cur.fetchone()['total'] or 0)

    cur.execute("""
        SELECT id FROM accounts
        WHERE user_id = %s AND LOWER(type) = 'investment'
        ORDER BY id ASC
        LIMIT 1
    """, (user_id,))
    row = cur.fetchone()

    if row:
        cur.execute("""
            UPDATE accounts
            SET name = 'Portfolio', balance = %s, is_active = TRUE, updated_at = NOW()
            WHERE id = %s AND user_id = %s
        """, (total_open, row['id'], user_id))
        return row['id']

    cur.execute("""
        INSERT INTO accounts (
            user_id, name, type, opening_balance, balance,
            allow_negative, is_active, created_at, updated_at
        )
        VALUES (%s, 'Portfolio', 'investment', 0, %s, FALSE, TRUE, NOW(), NOW())
        RETURNING id
    """, (user_id, total_open))
    return cur.fetchone()['id']


def get_unlinked_investment_total(cur, user_id):
    """Return 0 when a Portfolio investment account exists (all open investments roll into it);
    otherwise return total open investments."""
    cur.execute("""
        SELECT 1 FROM accounts
        WHERE user_id = %s AND LOWER(type) = 'investment' AND is_active = TRUE
        LIMIT 1
    """, (user_id,))
    if cur.fetchone():
        return 0.0
    cur.execute("""
        SELECT COALESCE(SUM(current_value), 0) AS total
        FROM investments
        WHERE user_id = %s AND quantity > 0
    """, (user_id,))
    row = cur.fetchone()
    return float(row['total'] or 0) if row else 0.0


def create_monthly_snapshot(user_id, year, month):
    """Create a monthly balance snapshot for the user if missing."""
    last_day = monthrange(year, month)[1]
    snapshot_date = date(year, month, last_day)

    with db_connection() as conn:
        with conn.cursor() as cur:
            # Serialize concurrent snapshot runs for the same user and month
            cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (user_id, year * 100 + month))

            cur.execute("""
                SELECT 1 FROM balance_snapshots
                WHERE user_id = %s
                  AND EXTRACT(YEAR FROM snapshot_date) = %s
                  AND EXTRACT(MONTH FROM snapshot_date) = %s
                LIMIT 1
            """, (user_id, year, month))

            if cur.fetchone():
                return

            # Reconstruct balances as of snapshot_date by backing out later transactions
            cur.execute("""
                SELECT
                    LOWER(a.type) AS type,
                    a.balance - COALESCE((
                        SELECT SUM(
                            CASE
                                WHEN t.type = 'transfer' AND t.account_id = t.transfer_account_id THEN 0
                                WHEN t.type = 'income' AND t.account_id = a.id THEN t.amount
                                WHEN t.type = 'expense' AND t.account_id = a.id THEN -t.amount
                                WHEN t.type = 'transfer' AND t.account_id = a.id THEN -t.amount
                                WHEN t.type = 'transfer' AND t.transfer_account_id = a.id THEN t.amount
                                ELSE 0
                            END
                        )
                        FROM transactions t
                        WHERE t.user_id = a.user_id
                          AND t.date > %s
                          AND (t.account_id = a.id OR t.transfer_account_id = a.id)
                    ), 0) AS balance
                FROM accounts a
                WHERE a.user_id = %s
                  AND a.is_active = TRUE
                  AND a.created_at::date <= %s
            """, (snapshot_date, user_id, snapshot_date))

            total_assets = 0.0
            total_liabilities = 0.0
            net_worth = 0.0

            for r in cur.fetchall():
                acc_type = r['type']
                acc_balance = float(r['balance'] or 0)
                net_worth += acc_balance

                if acc_type in ASSET_TYPES:
                    total_assets += acc_balance
                elif acc_type in LIABILITY_TYPES:
                    total_liabilities += acc_balance

            unlinked_inv = get_unlinked_investment_total(cur, user_id)
            total_assets += unlinked_inv
            net_worth += unlinked_inv

            cur.execute("""
                INSERT INTO balance_snapshots
                    (user_id, snapshot_date, total_assets, total_liabilities, net_worth)
                VALUES (%s, %s, %s, %s, %s)
            """, (user_id, snapshot_date, total_assets, total_liabilities, net_worth))
            conn.commit()
