# MANIT Attendance System 

## Run

```bash
pip install -r requirements.txt
python main.py
```

Open http://localhost:5001/

The MySQL database must be running. Configure DB_HOST, DB_USER, DB_PASSWORD,
DB_NAME, and DB_PORT through environment variables when needed.

## Classroom Wi-Fi mode

The server is configured for classroom/LAN use. It accepts loopback requests
and private LAN addresses, and rejects public addresses. To restrict it to
the exact Wi-Fi subnet, set `ALLOWED_NETWORK` before starting it:

Linux/macOS:

```bash
export ALLOWED_NETWORK=192.168.1.0/24
python main.py
```

Windows PowerShell:

```powershell
$env:ALLOWED_NETWORK="192.168.1.0/24"
python main.py
```

Find the subnet with `ipconfig` on Windows or `ip addr` on Linux. Use the
teacher computer's Wi-Fi address and subnet mask to choose the correct CIDR.

New QR sessions expire after 1 minute. The teacher and student portfolios
include separate attendance analytics charts.

## Student accounts

Students register from the Student Portfolio link. The scholar number format
is `2611X011YYY`, where `X` identifies the branch and `YYY` is the roll
number. The initial password is the same as the scholar number. After login,
students can use **Change password** to set a private password.

The database initializer migrates the existing `users` table by adding the
`scholar_number` column. Existing demo students are assigned scholar numbers
using the `2611C011YYY` format.

Run `python main.py`, not only the SQL file, after installing the updated
project. Startup now performs the migration on an existing MySQL database,
creates the professor account and subjects if they are missing, and stops
with a clear error instead of starting the web app against an old schema.

The built-in professor login is:

```text
Email:    bholanathroy@manit.ac.in
Password: prof123
```

Change that demo password before using the system outside local testing.

The teacher portfolio shows the live count as `Live attendance: N students`
while the active QR lecture is being polled. The word "session" remains an
internal database concept because each lecture needs a separate attendance
window; students do not select or manage it.

The landing page no longer uses demo student dropdowns. Students use:

```text
/login?role=student
/register
/change-password
```
