# 🎓 MANIT Bhopal — Dynamic QR Code Attendance System

[![CI/CD](https://github.com/SameerSahu3112/MANIT_Attendance-/actions/workflows/ci.yml/badge.svg)](https://github.com/SameerSahu3112/MANIT_Attendance-/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11-blue?logo=python&logoColor=white)
![Backend](https://img.shields.io/badge/backend-Flask%20%2B%20PostgreSQL-336791?logo=postgresql&logoColor=white)
![Frontend](https://img.shields.io/badge/frontend-React%2019%20%2B%20Vite-61dafb?logo=react&logoColor=white)
![Deploy](https://img.shields.io/badge/deploy-Render-430098?logo=render&logoColor=white)
![Tests](https://img.shields.io/badge/tests-104%20passing-brightgreen)

A full-stack, anti-proxy classroom attendance platform built for **Maulana Azad National Institute of Technology (MANIT), Bhopal**.

**Live:** https://manit-attendance-1.onrender.com
**Built by:** Sameer Sahu — with AI-assisted development (built using an AI coding agent)

Attendance decides the 75% exam-eligibility rule at MANIT — but manual roll calls eat lecture time, and a forwarded QR screenshot can mark an absent student present. This system makes proxy attendance nearly impossible: signed QR codes that rotate every minute, roster-verified identities, official-email-only accounts, strict section isolation, and one-browser-per-account locks.

---

## 🛡️ Anti-Proxy & Security Features

| Feature | How it stops proxy attendance |
| --- | --- |
| **60-second rotating QR sessions** | Each QR carries an HMAC-signed payload and expires after one minute — shared screenshots are dead on arrival |
| **Roster-verified registration** | Roll number + scholar number + section must match the college's official 1,211-student record; malformed IDs are rejected at the format layer |
| **Official email domains only** | Students must register with `@stu.manit.ac.in`, faculty with `@manit.ac.in` (enforced server-side and client-side) |
| **Faculty OTP email verification** | Professor accounts are activated only after confirming a 6-digit code sent to their official email (Brevo transactional API), plus an admin invitation code is required to register |
| **Section isolation** | A session for one section is invisible to students of any other section — enforced in the API, the dashboard queries, and the tests |
| **One account, one browser** | A second login locks out the first (`BROWSER_ALREADY_ACTIVE`), with heartbeat keep-alive |
| **Sign-out lock during live class** | Professors cannot log out while a session timer is running — the UI button disables itself and the API returns `409 CLASS_SESSION_ACTIVE` |
| **Login rate limiting** | Failed login attempts are throttled per IP/account (5/min) plus daily caps, shutting down credential guessing |
| **Page-change detection** | Tab switches during a live session are logged and surfaced to the professor |
| **Audited manual entry** | Professors can mark a genuine student present manually, but every entry passes ownership/section checks and is written to an audit log |

Production hardening on top: CSP headers, request-ID correlation, `X-Request-ID` audit logs, health-check gating, debug-endpoint authentication, tamper-evident QR signatures, and fail-closed database behavior.

---

## 🌟 Key Features

### 1. Two Dedicated Portals (Login & Registration)
* **Professor Portal** — login with official email; registration requires an admin invitation code (`PROFESSOR_REGISTRATION_CODE`), an `@manit.ac.in` email, and OTP email verification.
* **Student Portal** — login with roll number or scholar number; registration is validated against the official roster (roll format `26X001`, 11-digit scholar number, matching section). Student accounts activate immediately (no OTP for students).

### 2. Live Present (Green) & Absent (Red) Tracking
* Real-time attendee feed during an active session with 🟢 PRESENT / 🔴 ABSENT rows and timestamps.
* Live stat badges: Total Enrolled, Present Count, Absent Count, Turnout %.
* Quick filters: All / Present / Absent.
* Full student directory on the professor dashboard with attendance percentage and 75% eligibility status.

### 3. Student Dashboard: Subject-Wise Charts & 75% Tracking
* Interactive pie charts — attended vs missed, per subject or all subjects combined.
* Metrics card: classes held, attended (count & %), missed (count & %), eligibility alert.
* All-enrolled-subjects grid with progress meters. Session stats are scoped to the student's own section.

### 4. Professor Tools
* Subject management (code, name, section, semester).
* One-click QR generation with a live countdown and fullscreen mode.
* Manual attendance entry with wrong-roll-number protection.
* Session history and CSV export per session.

### 5. Classroom Wi-Fi Restriction (Configurable)
* Gatekeeper middleware can restrict access to the classroom network (`wifi_config.json` or the in-app Wi-Fi settings modal).
* Configure SSID, password, and an allowed IP/subnet; devices outside the network see a clean screen with the required Wi-Fi details.
* Currently disabled for testing (`enforce_wifi_restriction: false`) — flip it on for campus deployment.

---

## 🏗️ Architecture

* **Backend:** Flask + Gunicorn, PostgreSQL (**Neon** serverless — the single source of truth for accounts, subjects, sessions, and attendance), optional Redis for shared rate limiting and caching.
* **Frontend:** React 19 + Vite + Tailwind CSS v4, built into `dist/` and served by Flask (same-origin, no separate hosting).
* **Email:** Brevo transactional API for faculty OTP codes (sender must be verified in the Brevo dashboard; the API key is read from the environment only).
* **Passwords:** salted one-way hashes (PBKDF2-SHA256). OTP codes are stored hashed with a 10-minute TTL and single-use semantics.
* **Assets:** Chart.js and html5-qrcode bundled locally for offline classroom operation.

---

## 🚀 Quick Start

### Environment

```bash
cp .env.example .env   # then fill in the values below
python3 main.py        # starts the dev server on :5001
```

Important variables (see `.env.example` for the full list):

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Neon PostgreSQL connection string (required in production) |
| `SECRET_KEY` | Flask session secret (required in production) |
| `BREVO_API_KEY` / `SENDER_MAIL` | Enable faculty OTP emails (leave empty to disable) |
| `PROFESSOR_REGISTRATION_CODE` | Admin invitation code for faculty self-registration (empty = registration disabled) |
| `REDIS_URL` | Shared rate limiting / cache (optional in development) |
| `ENFORCE_WIFI_RESTRICTION` | Classroom Wi-Fi gatekeeper on/off |

Open:
* **Landing Page**: `http://localhost:5001/`
* **Faculty Portal**: `http://localhost:5001/professor/auth`
* **Student Portal**: `http://localhost:5001/student/auth`

### Deploying on Render

The React interface must be built before Gunicorn starts so Flask can serve the JavaScript and CSS from `dist/assets`. `render.yaml` contains the Blueprint build and start commands. For an existing Render service, set:

**Build Command:**
```bash
npm ci && npm run build && pip install -r requirements.txt
```

**Start Command:**
```bash
gunicorn app:app --bind 0.0.0.0:$PORT --workers 4
```

---

## 🧪 Testing

The test suite is fully **hermetic** — 104 tests run against an in-memory mock database and need no live database, network, or `.env`:

```bash
python -m unittest discover -s tests -t .
```

It covers security (section isolation on dashboards and marking, QR signature tamper-evidence, browser session locks, logout lock during live sessions, email-domain restrictions), production hardening (health-detail gating, debug-endpoint auth, CSP, request-ID correlation), registration validation against the roster, OTP lifecycle, live roster correctness, session persistence, and database resilience under latency/failure.

### Slow-network testing

Two tools verify the app degrades gracefully on a degraded link:

```bash
# 1. Hermetic resilience tests (DB latency, transient failures, 503 degradation)
python -m unittest tests.test_slow_network -v

# 2. Live integration test: boots the real app behind a throttling proxy and
#    drives the full attendance flow, reporting per-request latency.
python scripts/slow_network_test.py --latency-ms 1200 --rate-kbytes 128
```

The throttling proxy (`scripts/throttle_proxy.py`) adds configurable latency and caps bandwidth in front of any backend, so you can rehearse campus-Wi-Fi conditions:

```bash
python scripts/throttle_proxy.py --listen 8099 --backend http://127.0.0.1:5001 \
    --latency-ms 800 --rate-kbytes 256
```

Verified results: the full flow (login → dashboard → generate session → live roster) passes **8/8** at 600 ms latency / 512 KB/s and at a severe 1200 ms / 128 KB/s, with the connection retrying transient database failures and failing fast (503) rather than hanging when the database is unreachable.

---

## 🔁 CI/CD

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request to `main`:

| Job | What it verifies |
| --- | --- |
| **backend-tests** | The hermetic `unittest` suite (Python 3.11) |
| **frontend** | `npm ci` → `tsc --noEmit` type-check → `vite build` |
| **docker-verify** | Builds the production image and smoke-tests `import app` |
| **deploy** | On `main` only, gated on all checks — triggers a Render deploy hook |

To make CI gate deploys, add a `RENDER_DEPLOY_HOOK_URL` repository secret (Render → your service → Settings → Deploy Hook) and disable Render's automatic deploys. Until the secret is set, the deploy step skips and Render's own auto-deploy from `main` applies.

`.github/dependabot.yml` opens weekly update PRs for pip, npm, Docker, and Actions.

---

## 📚 Documentation

* [`docs/PRODUCTION.md`](docs/PRODUCTION.md) — full security, observability, and deployment guide
* [`docs/DATABASE.md`](docs/DATABASE.md) — schema, migrations, and Neon setup
