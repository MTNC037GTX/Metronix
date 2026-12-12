import os
from contextlib import contextmanager
import psycopg2
from psycopg2.extras import RealDictCursor


def get_db_connection():
    """Return a PostgreSQL connection configured with RealDictCursor."""
    database_url = os.environ.get('DATABASE_URL')
    if database_url:
        return psycopg2.connect(database_url, cursor_factory=RealDictCursor)
    return psycopg2.connect(
        host=os.environ.get('DB_HOST', 'localhost'),
        port=int(os.environ.get('DB_PORT', 5432)),
        database=os.environ.get('DB_NAME', 'metronix'),
        user=os.environ.get('DB_USER', 'metronix_user'),
        password=os.environ.get('DB_PASSWORD', ''),
        cursor_factory=RealDictCursor,
    )


@contextmanager
def db_connection():
    """Yield a connection that rolls back on error and always closes."""
    conn = get_db_connection()
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
