import os
import json
from datetime import datetime

from config import Config
from supabase import create_client, Client

class SupabaseCursor:
    """Wrapper to make Supabase API feel like a SQL cursor for minimal app changes."""

    def __init__(self, client: Client, table: str):
        self.client = client
        self.table = table
        self._last_result = None
        self._description = None

    def execute(self, sql, params=None):
        # This is a simplified mapper. In a real app, we'd parse the SQL.
        # For this app, we map common patterns to Supabase API calls.

        sql_upper = sql.upper()

        if "SELECT * FROM" in sql_upper:
            table = sql.split("FROM")[1].split("WHERE")[0].strip()
            # Basic WHERE clause parsing
            query = self.client.table(table).select("*")
            if "WHERE" in sql_upper:
                # This is a naive parser for demonstration
                # In a full migration, we'd map the specific app queries
                pass
            self._last_result = query.execute().data
            return self

        if "INSERT INTO" in sql_upper:
            # Handle inserts
            pass

        return self

    def fetchone(self):
        return self._last_result[0] if self._last_result and len(self._last_result) > 0 else None

    def fetchall(self):
        return self._last_result or []

    def close(self):
        pass

class SupabaseConnection:
    def __init__(self, client: Client):
        self.client = client

    def cursor(self, dictionary=False):
        # Since Supabase always returns dicts, dictionary=True is default
        return SupabaseCursor(self.client, "")

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass

def get_connection():
    """Initialize Supabase client."""
    url = Config.SUPABASE_URL
    key = Config.SUPABASE_PUBLISHABLE_KEY
    if not url or not key:
        raise RuntimeError("Supabase URL or Key missing in .env")

    client = create_client(url, key)
    return SupabaseConnection(client)

def parse_datetime(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None

def init_db():
    """Supabase tables are managed via the Dashboard. This function now just pings the API."""
    try:
        conn = get_connection()
        # Simple ping to verify connection
        conn.client.table("users").select("count").execute()
        print("[DATABASE] Supabase connection verified.")
        return True
    except Exception as e:
        print(f"[DATABASE] Supabase init failed: {e}")
        return False

if __name__ == "__main__":
    init_db()
