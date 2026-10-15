import os
from dotenv import load_dotenv
from wifi_manager import load_wifi_config

# Load environment variables from .env file
load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'manit_dynamic_qr_secret_2026')

    # Flask server configuration used by main.py.
    FLASK_HOST = os.environ.get('FLASK_HOST', '0.0.0.0')
    FLASK_PORT = int(os.environ.get('FLASK_PORT', 5001))
    DEBUG = os.environ.get('FLASK_DEBUG', 'false').lower() in ('1', 'true', 'yes', 'on')

    # Wi-Fi / LAN Classroom restriction
    _wifi_cfg = load_wifi_config()
    NETWORK_ONLY = _wifi_cfg.get('enforce_wifi_restriction', True)
    ALLOWED_NETWORK = _wifi_cfg.get('allowed_ip_or_subnet', '')
    WIFI_SSID = os.environ.get('WIFI_SSID', _wifi_cfg.get('wifi_ssid', 'MANIT'))
    WIFI_PASSWORD = os.environ.get('WIFI_PASSWORD', _wifi_cfg.get('wifi_password', ''))

    # MySQL settings accept both common provider names and app-specific DB_* names.
    DB_HOST = (os.environ.get('MYSQLHOST') or os.environ.get('MYSQL_HOST')
               or os.environ.get('DB_HOST', 'localhost'))
    DB_USER = (os.environ.get('MYSQLUSER') or os.environ.get('MYSQL_USER')
               or os.environ.get('DB_USER', 'root'))
    DB_PASSWORD = (os.environ.get('MYSQLPASSWORD') or os.environ.get('MYSQL_PASSWORD')
                   or os.environ.get('DB_PASSWORD', ''))
    DB_NAME = (os.environ.get('MYSQLDATABASE') or os.environ.get('MYSQL_DATABASE')
               or os.environ.get('DB_NAME', 'attendance_db'))
    DB_PORT = int(os.environ.get('MYSQLPORT') or os.environ.get('MYSQL_PORT')
                  or os.environ.get('DB_PORT', 3306))

    # Dynamic QR Attendance Settings
    QR_EXPIRY_MINUTES = 1  # Strictly enforced 1-minute TTL
    ACADEMIC_YEAR = 26     # 2026 -> 26
