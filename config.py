import os
from dotenv import load_dotenv
from wifi_manager import load_wifi_config

# Load environment variables from .env file
load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'manit_dynamic_qr_secret_2026')

    # Flask server configuration used by main.py
    FLASK_HOST = os.environ.get('FLASK_HOST', '0.0.0.0')
    FLASK_PORT = int(os.environ.get('FLASK_PORT', 5001))
    DEBUG = os.environ.get('FLASK_DEBUG', 'false').lower() in ('1', 'true', 'yes', 'on')

    # Wi-Fi / LAN Classroom restriction
    _wifi_cfg = load_wifi_config()
    NETWORK_ONLY = _wifi_cfg.get('enforce_wifi_restriction', True)
    ALLOWED_NETWORK = _wifi_cfg.get('allowed_ip_or_subnet', '')
    WIFI_SSID = os.environ.get('WIFI_SSID', _wifi_cfg.get('wifi_ssid', 'MANIT'))
    WIFI_PASSWORD = os.environ.get('WIFI_PASSWORD', _wifi_cfg.get('wifi_password', ''))

    # Supabase Configuration (for future migration)
    SUPABASE_URL = os.environ.get('NEXT_PUBLIC_SUPABASE_URL') or os.environ.get('SUPABASE_URL', 'https://cxtlaabuwvuegifiyhaj.supabase.co')
    SUPABASE_PUBLISHABLE_KEY = os.environ.get('NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY') or os.environ.get('SUPABASE_KEY', 'sb_publishable_A6wbCqSEpkjB12AJgVpC3Q_I8CQl4on')

    # SQLite Database configuration
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    SQLITE_PATH = os.environ.get('SQLITE_PATH', os.path.join(BASE_DIR, 'attendance.db'))

    # Dynamic QR Attendance Settings
    QR_EXPIRY_MINUTES = 1  # Strictly enforced 1-minute TTL
    ACADEMIC_YEAR = 26     # 2026 -> 26
