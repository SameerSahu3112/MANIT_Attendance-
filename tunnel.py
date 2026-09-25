"""
Public Tunnel Launcher for MANIT Attendance System.
Run this AFTER starting main.py to get a shareable public link.
"""
from pyngrok import ngrok, conf
import time

print("================================================================")
print("🌐 MANIT Attendance - Public Tunnel Launcher")
print("================================================================")
print("⚡ Starting tunnel to http://localhost:5001 ...")

try:
    # Open a HTTP tunnel on port 5001
    tunnel = ngrok.connect(5001, "http")
    public_url = tunnel.public_url

    print("\n✅ Tunnel is LIVE!")
    print("================================================================")
    print(f"   🔗 Share this link:   {public_url}")
    print(f"   📱 Anyone on any network can open this on their phone!")
    print(f"   👉 Student Portal:    {public_url}/student/auth")
    print(f"   👉 Faculty Portal:    {public_url}/professor/auth")
    print("================================================================")
    print("\n⚠️  Keep this window open — closing it will stop the tunnel.")
    print("   Press Ctrl+C to stop.\n")

    # Keep alive
    while True:
        time.sleep(10)

except KeyboardInterrupt:
    print("\n🛑 Tunnel stopped.")
    ngrok.disconnect(tunnel.public_url)
    ngrok.kill()
except Exception as e:
    print(f"\n❌ Error: {e}")
    print("\n💡 Fix: Go to https://ngrok.com, sign up free, then run:")
    print("   python3 -c \"from pyngrok import ngrok; ngrok.set_auth_token('YOUR_TOKEN')\"")
    print("   Then run tunnel.py again.")

