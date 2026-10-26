import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

try:
    print("Testing PyMySQL connection WITHOUT SSL verification...")
    conn = pymysql.connect(
        host=os.environ.get('DB_HOST'),
        port=int(os.environ.get('DB_PORT', 3306)),
        user=os.environ.get('DB_USER'),
        password=os.environ.get('DB_PASSWORD'),
        database=os.environ.get('DB_NAME'),
        connect_timeout=10,
        ssl_disabled=True # Try to force no SSL
    )
    print("SUCCESS: Connected without SSL verification!")
    conn.close()
except Exception as e:
    print(f"FAILURE: {e}")
