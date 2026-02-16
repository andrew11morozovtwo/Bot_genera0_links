"""Инициализация БД и подключение."""
import sqlite3
from pathlib import Path
from typing import Optional

_BASE_DIR = Path(__file__).resolve().parent.parent.parent  # корень проекта
DB_DIR = _BASE_DIR / "data"
DB_PATH = DB_DIR / "bot.db"


def get_db_path() -> Path:
    return DB_PATH


def init_db(db_path: Optional[Path] = None) -> None:
    """Создаёт таблицы при первом запуске. При повторном — не трогает данные."""
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path)
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tg_id INTEGER UNIQUE NOT NULL,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                ref_code TEXT UNIQUE NOT NULL,
                registered_at TEXT NOT NULL,
                source TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS referrals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                referrer_user_id INTEGER NOT NULL REFERENCES users(id),
                invited_user_id INTEGER NOT NULL REFERENCES users(id),
                created_at TEXT NOT NULL,
                UNIQUE(referrer_user_id, invited_user_id)
            );

            CREATE INDEX IF NOT EXISTS idx_users_tg_id ON users(tg_id);
            CREATE INDEX IF NOT EXISTS idx_users_ref_code ON users(ref_code);
            CREATE INDEX IF NOT EXISTS idx_referrals_referrer ON referrals(referrer_user_id);
        """)
        try:
            conn.execute("ALTER TABLE users ADD COLUMN pending_referrer_id INTEGER REFERENCES users(id)")
        except sqlite3.OperationalError:
            pass
        conn.commit()
    finally:
        conn.close()
