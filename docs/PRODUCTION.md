# Production Deployment Guide

## Architecture

```
Clients
  │
  ▼
Nginx (port 80)  ── edge rate limiting, gzip, security headers, static caching
  │  (least_conn load balancer + keepalive + failover)
  ├──► app-1 (Gunicorn gthread workers) ──┐
  └──► app-2 (Gunicorn gthread workers) ──┼──► PostgreSQL 16 (pooled connections + indexes)
                                          └──► Redis 7 (rate limits, cache, shared Wi-Fi config)
```

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` and set a strong `SECRET_KEY` (64+ hex chars), `POSTGRES_PASSWORD`, and `ALLOWED_IP_OR_SUBNET` (if enforcing campus Wi-Fi).
2. Start the full stack:
   ```bash
   docker compose up -d --build
   ```
3. Verify health:
   - `GET /nginx-health` — Nginx liveness
   - `GET /health` — App liveness
   - `GET /health/ready` — PostgreSQL + Redis readiness

## Rate Limiting (Defense in Depth)

- **Nginx edge limits**:
  - `/api/auth/*/login`, `/api/auth/*/register`: `10 req/min` (burst 5)
  - `/api/mark-attendance`: `10 req/sec` (burst 20) — handles classroom bursts
  - `/api/session-attendees/*`: `20 req/sec` (burst 40)
  - `/api/*`: `20 req/sec` (burst 40)
  - Connection cap: `40` concurrent connections per IP
- **Application limits** (`Flask-Limiter` backed by Redis):
  - Login: `5/min` per IP + identifier
  - Register: `5/hr` per IP + identifier
  - Session generation: `20/min` per user
  - Attendance scan: `30/min` per user
  - Live roster poll: `60/min` per user
  - CSV export: `15/min` per user
  - Wi-Fi config updates: `10/min` per user

## Caching Strategy

- **Static hashed Vite assets (`/assets/`)**: cached at Nginx (`30d`) + browser (`1y, immutable`).
- **Subjects / dashboard / history / students lists**: cached in Redis (with bounded thread-safe in-memory fallback) and invalidated on writes.
- **Live roster (`/api/session-attendees/<id>`) & auth endpoints**: explicitly `no-store` and `proxy_cache_bypass 1` so updates are never stale.

## Security Checklist

- Rotate any database or Redis credentials that were ever committed to git history.
- Keep `ENABLE_DEBUG_ENDPOINTS=false` (Nginx also returns `404` for `/debug*`).
- Set `SESSION_COOKIE_SECURE=true` behind HTTPS termination.
- Set `TRUSTED_PROXY_IPS` to your exact reverse proxy CIDR(s).
