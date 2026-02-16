"""Очистка БД для повторного тестирования с теми же аккаунтами.
Запуск: python scripts/clear_db.py

Та же логика доступна в боте через /admin -> Очистить БД."""
import sys
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "bot.db"


def main():
    if not DB_PATH.exists():
        print(f"БД не найдена: {DB_PATH}")
        sys.exit(1)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM referrals")
    conn.execute("DELETE FROM users")
    conn.commit()
    conn.close()
    print("БД очищена (users и referrals).")


if __name__ == "__main__":
    main()
