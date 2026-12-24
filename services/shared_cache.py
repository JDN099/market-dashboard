"""Shared state for short-lived Vercel processes. Never stores visitor data."""
from contextlib import closing, contextmanager
from threading import Lock

from psycopg2.extras import Json

from services.database import get_db_connection

_initialized = False
_init_lock = Lock()


@contextmanager
def shared_state(provider):
    """Serialize the read, reserve and refresh cycle per provider across workers."""
    global _initialized
    with closing(get_db_connection()) as conn, conn, conn.cursor() as cur:
        if not _initialized:
            with _init_lock:
                if not _initialized:
                    cur.execute("SELECT pg_advisory_xact_lock(hashtext('marketv:cache-init'))")
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS marketv_provider_cache (
                            provider text PRIMARY KEY, payload jsonb NOT NULL
                        )
                    """)
                    conn.commit()
                    _initialized = True
        # A transaction lock is automatically released, including on disconnect
        # through a transaction pooler. Never lock the watchlist or calendar.
        cur.execute("SET LOCAL lock_timeout = '8s'")
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ('marketv:' + provider,))
        cur.execute("SELECT payload FROM marketv_provider_cache WHERE provider=%s", (provider,))
        row = cur.fetchone()
        state = row[0] if row else {}
        yield state
        if state.pop('_dirty', False):
            cur.execute("""
                INSERT INTO marketv_provider_cache(provider, payload) VALUES (%s, %s)
                ON CONFLICT (provider) DO UPDATE SET payload = EXCLUDED.payload
            """, (provider, Json(state)))
