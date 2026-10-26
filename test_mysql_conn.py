import mysql.connector
from dotenv import load_dotenv
import os

load_dotenv()

try:
    print("Connecting to MySQL with SSL...")
    conn = mysql.connector.connect(
        host=os.environ.get('DB_HOST'),
        port=int(os.environ.get('DB_PORT', 3306)),
        user=os.environ.get('DB_USER'),
        password=os.environ.get('DB_PASSWORD'),
        database=os.environ.get('DB_NAME'),
        connect_timeout=10,
        ssl_ca=os.environ.get('DB_SSL_CA'),
        ssl_verify_cert=True
    )
    print("Successfully connected!")
    conn.close()
except Exception as e:
    print(f"Connection failed: {e}")
