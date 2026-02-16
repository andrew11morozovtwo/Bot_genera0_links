"""Экспорт статистики в CSV."""
import csv
from pathlib import Path

from db.repository import get_all_users_for_export
from db.database import DB_DIR

EXPORTS_DIR = DB_DIR / "exports"


def export_stats_to_csv(path: Path | None = None) -> Path:
    """
    Формирует CSV с колонками: tg_id, username, full_name, invited_count.
    Строки отсортированы по invited_count по убыванию.
    Возвращает путь к созданному файлу.
    """
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

    if path is None:
        from datetime import datetime
        name = f"stats_{datetime.utcnow().strftime('%Y-%m-%d_%H-%M-%S')}.csv"
        path = EXPORTS_DIR / name

    rows = get_all_users_for_export()

    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["tg_id", "username", "full_name", "invited_count"])
        for tg_id, username, full_name, invited_count in rows:
            writer.writerow([tg_id, username or "", full_name, invited_count])

    return path
