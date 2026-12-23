# 🎓 MANIT Bhopal - Dynamic QR Code Attendance System

[![CI/CD](https://github.com/SameerSahu3112/MANIT_Attendance-/actions/workflows/ci.yml/badge.svg)](https://github.com/SameerSahu3112/MANIT_Attendance-/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11-blue?logo=python&logoColor=white)
![Backend](https://img.shields.io/badge/backend-Flask%20%2B%20PostgreSQL-336791?logo=postgresql&logoColor=white)
![Frontend](https://img.shields.io/badge/frontend-React%2019%20%2B%20Vite-61dafb?logo=react&logoColor=white)
![Deploy](https://img.shields.io/badge/deploy-Render-430098?logo=render&logoColor=white)

A full-stack, anti-proxy classroom attendance platform developed for **Maulana Azad National Institute of Technology (MANIT), Bhopal** (Department of Computer Science & Engineering).

---

## 🌟 Key Features & Updates

### 1. 2 Dedicated Portals for Faculty & Students (Login & Registration)
* **Faculty / Professor Portal** (`/professor/auth` or `/professor/login` & `/professor/register`):
  * Dedicated login with faculty credentials.
  * Faculty self-registration with name, official email, department, and password.
* **Student Portal** (`/student/auth` or `/student/login` & `/student/register`):
  * Dedicated student login with scholar number (e.g. `2611C011045`) and password.
  * Student registration with validation for 11-character MANIT scholar numbers (`2611X011YYY`).

### 2. Live Present (Green) & Absent (Red) Tracking + Student Details
* **Real-Time Live Attendance Feed**:
  * Displays **all registered students** in real-time during an active lecture session.
  * Students who scan the QR code transition to 🟢 **PRESENT** (highlighted green row + timestamp).
  * Students who haven't checked in remain 🔴 **ABSENT** (clear red indicator).
  * Live summary stat badges: **Total Enrolled**, **🟢 Present Count**, **🔴 Absent Count**, and **Turnout %**.
  * Quick filter tabs: `[ All Students ]`, `[ 🟢 Present ]`, `[ 🔴 Absent ]`.
* **Student Details Master Roster**:
  * Professor dashboard includes a complete student directory showing Scholar Number, Roll Number, Name, Email, Department, Total Classes Attended/Held, Percentage, and 75% Exam Eligibility status.

### 3. Student Portfolio: Subject-Wise Pie Charts with Data Boxes
* **Interactive Pie Charts**:
  * High-contrast visual pie charts displaying **Attended (Present in Green)** vs **Missed (Absent in Red)**.
  * Switch between **All Subjects Combined** and any specific subject (e.g., *CS-301 Computer Networks*, *CS-302 DBMS*, *CS-303 OS*).
* **Attendance Data Box**:
  * Dedicated metrics card alongside the pie chart displaying:
    * Total Classes Held
    * 🟢 Classes Attended (Count & %)
    * 🔴 Classes Missed (Count & %)
    * 🎯 MANIT 75% Exam Eligibility criteria alert.
* **All Enrolled Subjects Grid**:
  * Interactive cards for all courses showing progress meters and eligibility status.

### 4. Classroom Wi-Fi IP & Password Restriction
* **Configurable Wi-Fi Gatekeeper**:
  * Configure your Wi-Fi settings in `wifi_config.json` or via the in-app **📶 Wi-Fi Settings** modal on the professor dashboard.
  * Specify:
    * **Wi-Fi Name (SSID)**: e.g. `MANIT_Classroom_WiFi`
    * **Wi-Fi Password**: e.g. `Classroom@MANIT2026`
    * **Allowed IP or Subnet**: e.g. `192.168.1.0/24` or your machine's Wi-Fi IP.
  * Any student or device attempting access outside the authorized Wi-Fi network is blocked and shown a clean screen displaying the required Wi-Fi network details.

### 5. Database Configuration (SQLite)
* The application currently uses a SQLite database file at `SQLITE_PATH` (default: `attendance.db`). Startup creates the app tables and does not add demo users or sample attendance data.
* Render's filesystem is temporary unless the service has a persistent disk. Without persistent storage, database records can be lost when the service restarts or redeploys.
* Wi-Fi settings are stored in `wifi_config.json`, not in the SQL database. Set `WIFI_CONFIG_PATH` to a file on the same persistent disk if those settings must survive redeploys.
* Account passwords are stored as salted one-way hashes, not readable plaintext. The supplied password is verified as entered, but its original text cannot be recovered from the database.
* All assets (`Chart.js` and `html5-qrcode`) are bundled locally for 100% offline classroom Wi-Fi operation.

---

## 🚀 Quick Start

### Deploying on Render

The React interface must be built before Gunicorn starts so Flask can serve the
JavaScript and CSS files from `dist/assets`. `render.yaml` contains the
Blueprint build and start commands. For an existing Render service that is not
managed by a Blueprint, set its **Build Command** to:

```bash
npm ci && npm run build && pip install -r requirements.txt
```

Keep its **Start Command** as:

```bash
gunicorn app:app --bind 0.0.0.0:$PORT --workers 4
```

### 1. Run Server
```bash
python3 main.py
```

Open:
* **Landing Page**: `http://localhost:5001/`
* **Faculty Portal**: `http://localhost:5001/professor/auth`
* **Student Portal**: `http://localhost:5001/student/auth`

### 2. Wi-Fi Configuration (`wifi_config.json`)
You can edit `wifi_config.json` directly or use the in-app Wi-Fi modal on the professor dashboard:
```json
{
  "wifi_ssid": "Your_WiFi_Name",
  "wifi_password": "Your_WiFi_Password",
  "allowed_ip_or_subnet": "192.168.1.0/24",
  "enforce_wifi_restriction": true,
  "allow_localhost": true
}
```

### 3. Accounts
The app does not create default accounts. Register a professor or student in the portal, or seed the database from the JSON roster with `python scripts/seed_from_json.py`.

---

## 🧪 Testing

The test suite is fully **hermetic** — it runs against an in-memory mock database
and needs no live database, network, or `.env`:

```bash
python -m unittest discover -s tests -t .
```

It covers security (section isolation, QR signature tamper-evidence, browser
session locks), production hardening (health-detail gating, debug-endpoint auth,
CSP, request-ID correlation), live roster correctness, session persistence, and
database resilience under latency/failure.

### Slow-network testing

Two tools verify the app degrades gracefully on a degraded link:

```bash
# 1. Hermetic resilience tests (DB latency, transient failures, 503 degradation)
python -m unittest tests.test_slow_network -v

# 2. Live integration test: boots the real app behind a throttling proxy and
#    drives the full attendance flow, reporting per-request latency.
python scripts/slow_network_test.py --latency-ms 1200 --rate-kbytes 128
```

The throttling proxy (`scripts/throttle_proxy.py`) adds configurable latency and
caps bandwidth in front of any backend, so you can rehearse campus-Wi-Fi conditions:

```bash
python scripts/throttle_proxy.py --listen 8099 --backend http://127.0.0.1:5001 \
    --latency-ms 800 --rate-kbytes 256
```

Verified results: the full flow (login → dashboard → generate session → live
roster) passes **8/8** at 600 ms latency / 512 KB/s and at a severe 1200 ms /
128 KB/s, with the connection retrying transient database failures and failing
fast (503) rather than hanging when the database is unreachable.

---

## 🔁 CI/CD

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request
to `main`:

| Job | What it verifies |
| --- | --- |
| **backend-tests** | The hermetic `unittest` suite (Python 3.11) |
| **frontend** | `npm ci` → `tsc --noEmit` type-check → `vite build` |
| **docker-verify** | Builds the production image and smoke-tests `import app` |
| **deploy** | On `main` only, gated on all checks — triggers a Render deploy hook |

To make CI gate deploys, add a `RENDER_DEPLOY_HOOK_URL` repository secret
(Render → your service → Settings → Deploy Hook) and disable Render's automatic
deploys. Until the secret is set, the deploy step skips and Render's own
auto-deploy from `main` applies.

`.github/dependabot.yml` opens weekly update PRs for pip, npm, Docker, and
Actions. See [`docs/PRODUCTION.md`](docs/PRODUCTION.md) for the full security,
observability, and deployment guide.
