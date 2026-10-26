import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

try:
    print("Testing PyMySQL connection with SSL...")
    conn = pymysql.connect(
        host=os.environ.get('DB_HOST'),
        port=int(os.environ.get('DB_PORT', 3306)),
        user=os.environ.get('DB_USER'),
        password=os.environ.get('DB_PASSWORD'),
        database=os.environ.get('DB_NAME'),
        connect_timeout=10,
        ssl={'ca': os.environ.get('DB_SSL_CA')}
    )
    print("SUCCESS: Connected to MySQL via PyMySQL!")
    conn.close()
except Exception as e:
    print(f"FAILURE: {e}")
