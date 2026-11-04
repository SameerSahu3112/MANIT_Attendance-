import os
from db import get_connection
from dotenv import load_dotenv

load_dotenv()

def check_db():
    try:
        print("Attempting to connect to Supabase...")
        db = get_connection()
        cursor = db.cursor(dictionary=True)

        # Check for users
        cursor.execute("SELECT COUNT(*) as total FROM users")
        user_count = cursor.fetchone()["total"]
        print(f"Database Connection: SUCCESS")
        print(f"Total users in database: {user_count}")

        if user_count > 0:
            cursor.execute("SELECT name, email, role FROM users LIMIT 5")
            users = cursor.fetchall()
            print("Sample users:")
            for u in users:
                print(f"- {u['name']} ({u['role']})")
        else:
            print("Database is currently empty. You need to register new accounts.")

        cursor.close()
        db.close()
    except Exception as e:
        print(f"Database check failed: {e}")

if __name__ == "__main__":
    check_db()
