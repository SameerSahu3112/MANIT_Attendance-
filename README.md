# 🎓 MANIT Bhopal - Dynamic QR Code Attendance System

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

### 5. Database Configuration (MySQL or SQLite)
* `DB_BACKEND=auto` (default) attempts MySQL and falls back to local SQLite (`attendance.db`) for local development.
* Set `DB_BACKEND=mysql` in production when using MySQL. A connection or initialization failure is reported instead of silently redirecting writes into a separate SQLite database.
* Set `DB_BACKEND=sqlite` to explicitly use SQLite. On hosts with ephemeral filesystems, set `SQLITE_PATH` to a file on the host's persistent disk or the database will be reset when the app is redeployed/restarted.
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

### 3. Demo Credentials
* **Professor**: `bholanathroy@manit.ac.in` / `prof123`
* **Demo Student**: `2611C011045` / `2611C011045`
# Updated UI files
