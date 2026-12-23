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

## Endpoint Access Control

- **`/health`, `/healthz`** — public liveness probes; return only `{"status":"ok"}`.
- **`/health/ready`** — returns `200`/`503` for the load balancer, but database/cache
  internals are disclosed **only** to authenticated professors or callers presenting a
  valid `X-Health-Token` header (set `HEALTH_CHECK_TOKEN`). Anonymous probes see just
  the aggregate status, so internals are never public.
- **`/debug*` endpoints** — double-gated: they `404` unless `ENABLE_DEBUG_ENDPOINTS=true`
  **and** the caller is an authenticated professor. Nginx additionally blocks them at the
  edge. `/debug-wifi` stays reachable (the blocked-page UI needs it) and exposes no
  secrets.

## Security Headers

Every response carries: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
`Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`,
`Strict-Transport-Security` (production), and a **Content-Security-Policy** that locks
scripts to same-origin bundles (`script-src 'self'`, no inline/eval), permits inline
styles for the UI framework, and allows `data:`/`blob:` images for QR codes and camera
captures. A sanitized `X-Request-ID` is echoed on every response for tracing.

## Observability

- **Structured logging** (`logging_config.py`): single-line, UTC-timestamped records on
  stdout with level, logger name, and a per-request correlation ID (`rid=...`) that
  honours a safe inbound `X-Request-ID`. Control verbosity with `LOG_LEVEL`.
- **Audit log**: security-relevant events (login success/failure, logout, attendance
  marked, session created) are emitted as `AUDIT <event> key=value ...` records. No
  passwords or secrets are ever logged.

## CI/CD

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request to `main`:

1. **backend-tests** — installs requirements and runs the hermetic `unittest` suite
   (no database or network required).
2. **frontend** — `npm ci`, TypeScript type-check (`tsc --noEmit`), and `vite build`.
3. **docker-verify** — builds the production Docker image and smoke-tests `import app`.
4. **deploy** — on `main` only, and only if all checks pass, triggers a Render deploy
   hook. Set the `RENDER_DEPLOY_HOOK_URL` repository secret to enable it; if unset the
   step is skipped (Render's own auto-deploy from `main` still applies).

`.github/dependabot.yml` opens weekly update PRs for pip, npm, Docker, and Actions.
