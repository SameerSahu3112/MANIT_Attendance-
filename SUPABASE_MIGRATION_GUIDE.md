# Supabase Migration Guide

This guide explains how to migrate the MANIT Attendance System from SQLite to Supabase.

## ⚠️ IMPORTANT: Current Status

**The application currently uses SQLite and is fully functional.**

Supabase credentials are configured in `.env` but the system is NOT yet using Supabase. Removing SQLite files now would break the application.

**DO NOT remove the SQLite database files until after completing the full migration.**

## Prerequisites

1. Create a Supabase project at https://supabase.com
2. Get your project URL and API keys from Supabase dashboard
3. Update `.env` file with your Supabase credentials

## Migration Steps

### Step 1: Run the Supabase Schema

1. Open your Supabase project dashboard
2. Go to SQL Editor
3. Open `supabase_schema.sql` file
4. Copy and execute the SQL script in the Supabase SQL Editor
5. This will create all required tables with proper constraints and indexes

### Step 2: Migrate Existing Data (Optional)

If you have existing data in SQLite that you want to migrate:

```python
# Run this script to migrate data from SQLite to Supabase
import sqlite3
from supabase import create_client
from config import Config

# Connect to SQLite
sqlite_conn = sqlite3.connect(Config.SQLITE_PATH)
sqlite_cursor = sqlite_conn.cursor(dictionary=True)

# Connect to Supabase
supabase = create_client(Config.SUPABASE_URL, Config.SUPABASE_PUBLISHABLE_KEY)

# Migrate users
sqlite_cursor.execute("SELECT * FROM users")
users = sqlite_cursor.fetchall()
for user in users:
    supabase.table('users').insert(user).execute()

# Migrate subjects
sqlite_cursor.execute("SELECT * FROM subjects")
subjects = sqlite_cursor.fetchall()
for subject in subjects:
    supabase.table('subjects').insert(subject).execute()

# Continue for other tables...
```

### Step 3: Update Application Code

After running the schema and migrating data, you'll need to:

1. Install Supabase Python client:
```bash
pip install supabase
```

2. Update `requirements.txt` to include:
```
supabase>=2.0.0
```

3. Update the database layer in `db.py` to use Supabase instead of SQLite
   - Replace `get_connection()` to return Supabase client
   - Update cursor operations to use Supabase API calls
   - This requires significant code changes due to SQL vs API differences

### Step 4: Remove SQLite Files

After successful migration and testing:

```bash
# Remove SQLite database files
rm attendance.db
rm attendance.db-shm
rm attendance.db-wal
```

### Step 5: Update Dependencies

Remove SQLite-specific dependencies from `requirements.txt`:
- Keep: `Flask`, `Werkzeug`, `qrcode`, `Pillow`, `gunicorn`, `python-dotenv`, `cryptography`
- Add: `supabase>=2.0.0`
- Remove: `PyMySQL` (if not needed)

## Important Notes

### Why Not Remove SQLite Now?

The application currently works with SQLite. Removing SQLite files without completing the Supabase migration would break the application. The migration requires:

1. **Code Rewrite**: The database layer uses raw SQL queries which need to be converted to Supabase API calls
2. **Testing**: All functionality must be tested after migration
3. **Data Verification**: Ensure all data migrates correctly
4. **Rollback Plan**: Keep SQLite backup until Supabase is fully working

### Current Architecture

The app uses:
- SQLite for primary data storage
- Direct SQL queries via sqlite3
- Foreign key constraints and indexes
- WAL mode for performance

### Supabase Architecture

Supabase provides:
- PostgreSQL database (not just a wrapper)
- REST API for data access
- Real-time subscriptions
- Row Level Security (RLS)
- Built-in authentication

### Recommended Approach

For a production system, consider:

1. **Keep SQLite for development** - it's simple and works well
2. **Use Supabase for production** - better for multi-user scenarios
3. **Implement database abstraction layer** - to switch between databases easily
4. **Use an ORM** - SQLAlchemy or Django ORM would make migration easier

## Alternative: Use Supabase PostgreSQL Directly

Instead of migrating to Supabase API, you can:

1. Use Supabase as a PostgreSQL database
2. Keep the existing sqlite3 Python code
3. Change connection string to connect to Supabase PostgreSQL
4. Use `psycopg2` or `pg8000` library

This would require minimal code changes:
```python
import psycopg2
from psycopg2.extras import RealDictCursor

def get_connection():
    conn = psycopg2.connect(
        host='your-project.supabase.co',
        database='postgres',
        user='postgres',
        password='your-db-password',
        port=5432
    )
    return conn
```

## Testing

After migration, run the security tests:

```bash
python test_security.py
```

This will verify:
- Database constraints
- Access control
- QR code security
- Session expiry
- Cross-section prevention

## Support

If you encounter issues during migration:
1. Check Supabase logs in dashboard
2. Verify table schemas match
3. Test with small data subsets first
4. Keep SQLite backup until migration is complete
