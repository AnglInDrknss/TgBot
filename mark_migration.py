"""Отметить первую миграцию как примененную."""
import sqlite3

conn = sqlite3.connect('survey_bot.db')
cur = conn.cursor()

# Проверяем, существует ли таблица schema_migrations
cur.execute("""
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version TEXT PRIMARY KEY,
        applied_at TEXT DEFAULT (datetime('now'))
    )
""")

# Отмечаем первую миграцию как примененную
cur.execute("INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)", ("001_create_schema.sql",))
conn.commit()

print("✅ Marked 001_create_schema.sql as applied")

# Показываем все примененные миграции
cur.execute("SELECT version, applied_at FROM schema_migrations")
rows = cur.fetchall()
print("\nApplied migrations:")
for row in rows:
    print(f"  - {row[0]} (applied at: {row[1]})")

conn.close()
