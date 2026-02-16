"""Конфигурация бота. Читает переменные из .env."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Загрузка .env из корня проекта
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

def _parse_admin_ids() -> set[int]:
    raw = os.getenv("ADMIN_IDS", "").strip()
    if not raw:
        return set()
    ids = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.add(int(part))
    return ids


BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_LINK = os.getenv("CHANNEL_LINK", "").strip() or None  # опционально
ADMIN_IDS = _parse_admin_ids()


def get_channel_username() -> str | None:
    """Извлекает @username канала из CHANNEL_LINK для getChatMember.
    https://t.me/i_am_an_engineer1 -> @i_am_an_engineer1"""
    if not CHANNEL_LINK:
        return None
    part = CHANNEL_LINK.rstrip("/").split("/")[-1].split("?")[0]
    if part and not part.startswith("@"):
        return f"@{part}"
    return part or None

if not BOT_TOKEN:
    print("Ошибка: не задан BOT_TOKEN. Создайте файл .env в корне проекта и добавьте строку BOT_TOKEN=your_token", file=sys.stderr)
    sys.exit(1)
