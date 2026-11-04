import socket

host = '134.209.159.132'
port = 22404

try:
    print(f"Attempting to open socket to {host}:{port}...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(10)
    s.connect((host, port))
    print("TCP Connection Successful!")
    s.close()
except Exception as e:
    print(f"TCP Connection Failed: {e}")
