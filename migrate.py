import os
import sqlite3
from datetime import datetime
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

"""Simple migration runner for SQL files in ./migrations.

Usage:
  Optionally set environment variable DATABASE_URL to SQLite file path.
  Windows PowerShell:
    $env:DATABASE_URL = "mydb.sqlite3"
  Or default: database.sqlite3 in project folder.
  Then run:
    python migrate.py

The runner will apply SQL files in lexicographic order and record applied
versions in `schema_migrations` table to avoid reapplying.
"""


MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), "migrations")
DB_URL = os.environ.get("DATABASE_URL")
if not DB_URL:
    DB_URL = os.path.join(os.path.dirname(__file__), "survey_bot.db")
else:
    # Конвертируем SQLAlchemy URL в путь к файлу
    if DB_URL.startswith("sqlite:///"):
        DB_URL = DB_URL.replace("sqlite:///", "")
        # Удаляем ./ если есть
        if DB_URL.startswith("./"):
            DB_URL = DB_URL[2:]
        # Получаем абсолютный путь
        if not os.path.isabs(DB_URL):
            DB_URL = os.path.join(os.path.dirname(__file__), DB_URL)

def get_connection():
    return sqlite3.connect(DB_URL)

def ensure_migrations_table(conn):
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT DEFAULT (datetime('now'))
        )
        """
    )
    conn.commit()

def applied_versions(conn):
    cur = conn.cursor()
    cur.execute("SELECT version FROM schema_migrations")
    return {row[0] for row in cur.fetchall()}

def apply_migration(conn, path, version):
    with open(path, "r", encoding="utf-8") as f:
        sql_text = f.read()
    cur = conn.cursor()
    cur.executescript(sql_text)
    cur.execute(
        "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
        (version, datetime.utcnow().isoformat())
    )
    conn.commit()

def main():
    files = [f for f in os.listdir(MIGRATIONS_DIR) if f.endswith(".sql")]
    files.sort()
    if not files:
        print("No migrations found in", MIGRATIONS_DIR)
        return

    conn = get_connection()
    try:
        ensure_migrations_table(conn)
        applied = applied_versions(conn)
        for fname in files:
            version = fname
            if version in applied:
                print(f"Skipping {version} (already applied)")
                continue
            path = os.path.join(MIGRATIONS_DIR, fname)
            print(f"Applying {version}...")
            apply_migration(conn, path, version)
            print(f"Applied {version}")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
