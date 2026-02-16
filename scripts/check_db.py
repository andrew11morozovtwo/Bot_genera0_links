"""Проверка содержимого БД (users, referrals).
Запуск: python scripts/check_db.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "bot.db"


def main():
    if not DB_PATH.exists():
        print(f"БД не найдена: {DB_PATH}")
        sys.exit(1)

    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    print("=== users ===")
    rows = conn.execute("SELECT * FROM users").fetchall()
    if not rows:
        print("  (пусто)")
    else:
        for row in rows:
            print(dict(row))

    print("\n=== referrals ===")
    rows = conn.execute("SELECT * FROM referrals").fetchall()
    if not rows:
        print("  (пусто)")
    else:
        for row in rows:
            print(dict(row))

    conn.close()
    print("\nГотово.")


if __name__ == "__main__":
    main()
