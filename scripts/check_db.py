import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
from db import get_connection

conn = get_connection()
if not conn:
    print("DB connection FAILED")
    sys.exit(1)
cur = conn.cursor()
cur.execute("SELECT 1")
print("DB connection OK")
cur.close()
conn.close()