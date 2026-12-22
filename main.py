"""
MANIT Smart Attendance System Entry Point.
Department of Computer Science & Engineering
Maulana Azad National Institute of Technology, Bhopal
"""
import sys
from config import Config
from db import init_db
import wifi_manager
from app import app

def main():
    print("================================================================")
    print("🎓 MANIT Bhopal - Dynamic QR Code Attendance System")
    print("   Academic Year: 2026 | Session Format: XY2601")
    print("   Security: 1-Minute Strict Expiration Window + Classroom Wi-Fi")
    print("================================================================")
    
    # 1. Verify and initialize PostgreSQL tables
    print("⚡ Checking PostgreSQL database & schema...")
    try:
        if init_db():
            print("✅ PostgreSQL database schema is ready.")
        else:
            print("⚠️  Database unreachable at startup; the app will serve with limited data until the database is available.")
    except Exception as e:
        print(f"⚠️  Database initialization error: {e}. Continuing with limited functionality.")

    host = Config.FLASK_HOST
    port = Config.FLASK_PORT
    net_info = wifi_manager.get_network_summary()

    print("\n📶 Classroom Wi-Fi Security Configuration:")
    print(f"   Wi-Fi Name (SSID): {net_info['wifi_ssid']}")
    pwd_display = net_info['wifi_password'] if net_info['wifi_password'] else "Open Network (No Password)"
    print(f"   Wi-Fi Password:    {pwd_display}")
    print(f"   Allowed Subnet:    {net_info['effective_subnet']}")
    print(f"   Restriction Mode:  {'Strict Classroom Wi-Fi Active' if net_info['enforce_wifi_restriction'] else 'Disabled'}")

    server_ip = net_info['server_ip']
    print(f"\n🌐 Web Server starting at: http://{host}:{port}")
    print(f"   👉 Landing Page:        http://localhost:{port}/")
    print(f"   👉 Faculty Portal:      http://localhost:{port}/professor/auth")
    print(f"   👉 Student Portal:      http://localhost:{port}/student/auth")
    print(f"   👉 Students Access URL: http://{server_ip}:{port}/  ← Share this on MANIT Wi-Fi")
    print("================================================================\n")
    
    app.run(host=host, port=port, debug=Config.DEBUG)

if __name__ == "__main__":
    main()
