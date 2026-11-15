# Database Guide

This project uses **PostgreSQL** (direct connection via `psycopg2`), not Supabase.

## Connection

Set `DATABASE_URL` in `.env` or Render env vars:

```
DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DBNAME
```

## Check connection

Run locally:
```bash
.venv/bin/python scripts/check_db.py
```

Or on Render, open `/debug-db` — returns `{"ok": true}` if reachable.

## Schema

See `database.sql` for the full schema. Tables: `users`, `subjects`, `attendance_sessions`, `attendance_records`, etc.

## Local fallback

If the DB is unreachable, the app still starts (schema init is skipped). Login will return "Database connection failed" until the DB is reachable.