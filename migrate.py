import sqlite3
import os

DB_PATH = "energy.db"

def migrate():
    if not os.path.exists(DB_PATH):
        print(f"Database {DB_PATH} not found.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        cursor.execute("ALTER TABLE devices ADD COLUMN auto_mode_enabled BOOLEAN DEFAULT 0;")
        print("Added auto_mode_enabled")
    except sqlite3.OperationalError as e:
        print(f"Column auto_mode_enabled might already exist: {e}")

    try:
        cursor.execute("ALTER TABLE devices ADD COLUMN auto_start_time VARCHAR(5) DEFAULT NULL;")
        print("Added auto_start_time")
    except sqlite3.OperationalError as e:
        print(f"Column auto_start_time might already exist: {e}")

    try:
        cursor.execute("ALTER TABLE devices ADD COLUMN auto_end_time VARCHAR(5) DEFAULT NULL;")
        print("Added auto_end_time")
    except sqlite3.OperationalError as e:
        print(f"Column auto_end_time might already exist: {e}")

    conn.commit()
    conn.close()
    print("Migration complete.")

if __name__ == "__main__":
    migrate()
