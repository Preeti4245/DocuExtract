"""
Quick script to add a test user to the database
"""

import sqlite3
from werkzeug.security import generate_password_hash
from datetime import datetime
import uuid

DB_PATH = 'docuextract.db'

def add_test_user(email, password):
    """Add a test user to the database"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        user_id = str(uuid.uuid4())
        hashed_password = generate_password_hash(password)
        
        cursor.execute(
            'INSERT INTO users (user_id, email, password, created_at) VALUES (?, ?, ?, ?)',
            (user_id, email, hashed_password, datetime.utcnow().isoformat())
        )
        conn.commit()
        conn.close()
        
        print(f"✅ Test user created successfully!")
        print(f"📧 Email: {email}")
        print(f"🔑 Password: {password}")
        print(f"👤 User ID: {user_id}")
        
    except sqlite3.IntegrityError:
        print(f"⚠️  User '{email}' already exists!")
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    # Add test user
    add_test_user("test@example.com", "password123")
