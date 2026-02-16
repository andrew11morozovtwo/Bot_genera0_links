"""Репозиторий: операции с пользователями и рефералами."""
from datetime import datetime
from pathlib import Path
from typing import Optional

import sqlite3

from db.database import get_db_path


def _connect(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_user(row: sqlite3.Row) -> dict:
    return dict(row) if row else None


def _now_iso() -> str:
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")


def _make_ref_code(tg_id: int) -> str:
    return f"ref_{tg_id}"


def get_or_create_user(
    tg_id: int,
    username: Optional[str],
    first_name: Optional[str],
    last_name: Optional[str],
    source: str,
    db_path: Optional[Path] = None,
) -> tuple[dict, bool]:
    """
    Возвращает (user, created).
    При создании генерирует ref_code = ref_<tg_id>.
    При source=ref:... сохраняет pending_referrer_id (реферал создаётся после проверки подписки).
    """
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            "SELECT id, tg_id, username, first_name, last_name, ref_code, registered_at, source, pending_referrer_id FROM users WHERE tg_id = ?",
            (tg_id,),
        )
        row = cur.fetchone()
        if row:
            return _row_to_user(row), False

        ref_code = _make_ref_code(tg_id)
        registered_at = _now_iso()
        pending_referrer_id = None
        if source.startswith("ref:"):
            ref_code_str = source[4:]
            referrer = get_user_by_ref_code(ref_code_str, db_path)
            if referrer:
                pending_referrer_id = referrer["id"]

        cur = conn.execute(
            """INSERT INTO users (tg_id, username, first_name, last_name, ref_code, registered_at, source, pending_referrer_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (tg_id, username, first_name, last_name, ref_code, registered_at, source, pending_referrer_id),
        )
        conn.commit()
        user = {
            "id": cur.lastrowid,
            "tg_id": tg_id,
            "username": username,
            "first_name": first_name,
            "last_name": last_name,
            "ref_code": ref_code,
            "registered_at": registered_at,
            "source": source,
            "pending_referrer_id": pending_referrer_id,
        }
        return user, True
    finally:
        conn.close()


def update_user_profile(
    tg_id: int,
    username: Optional[str],
    first_name: Optional[str],
    last_name: Optional[str],
    pending_referrer_id: Optional[int] = None,
    db_path: Optional[Path] = None,
) -> bool:
    """Обновляет username, first_name, last_name. Если передан pending_referrer_id — сохраняет его."""
    conn = _connect(db_path)
    try:
        if pending_referrer_id is not None:
            cur = conn.execute(
                "UPDATE users SET username = ?, first_name = ?, last_name = ?, pending_referrer_id = ? WHERE tg_id = ?",
                (username, first_name, last_name, pending_referrer_id, tg_id),
            )
        else:
            cur = conn.execute(
                "UPDATE users SET username = ?, first_name = ?, last_name = ? WHERE tg_id = ?",
                (username, first_name, last_name, tg_id),
            )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def set_user_ref_code(user_id: int, ref_code: str, db_path: Optional[Path] = None) -> bool:
    """Обновляет ref_code у пользователя. Возвращает True при успехе."""
    conn = _connect(db_path)
    try:
        cur = conn.execute("UPDATE users SET ref_code = ? WHERE id = ?", (ref_code, user_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def create_referral(
    referrer_user_id: int,
    invited_user_id: int,
    db_path: Optional[Path] = None,
) -> bool:
    """Создаёт реферальную связь. Игнорирует дубликаты (UNIQUE). Возвращает True если запись добавлена."""
    conn = _connect(db_path)
    try:
        created_at = _now_iso()
        conn.execute(
            """INSERT OR IGNORE INTO referrals (referrer_user_id, invited_user_id, created_at)
               VALUES (?, ?, ?)""",
            (referrer_user_id, invited_user_id, created_at),
        )
        conn.commit()
        return conn.total_changes > 0
    finally:
        conn.close()


def get_user_by_ref_code(ref_code: str, db_path: Optional[Path] = None) -> Optional[dict]:
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            "SELECT id, tg_id, username, first_name, last_name, ref_code, registered_at, source FROM users WHERE ref_code = ?",
            (ref_code,),
        )
        row = cur.fetchone()
        return _row_to_user(row)
    finally:
        conn.close()


def get_user_by_tg_id(tg_id: int, db_path: Optional[Path] = None) -> Optional[dict]:
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            "SELECT id, tg_id, username, first_name, last_name, ref_code, registered_at, source, pending_referrer_id FROM users WHERE tg_id = ?",
            (tg_id,),
        )
        row = cur.fetchone()
        return _row_to_user(row)
    finally:
        conn.close()


def is_user_invited(user_id: int, db_path: Optional[Path] = None) -> bool:
    """Проверяет, есть ли пользователь среди приглашённых (уже учтён в referrals)."""
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            "SELECT 1 FROM referrals WHERE invited_user_id = ? LIMIT 1",
            (user_id,),
        )
        return cur.fetchone() is not None
    finally:
        conn.close()


def set_pending_referrer(tg_id: int, referrer_user_id: int, db_path: Optional[Path] = None) -> bool:
    """Устанавливает pending_referrer_id (при повторном заходе по ref-ссылке)."""
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            "UPDATE users SET pending_referrer_id = ? WHERE tg_id = ?",
            (referrer_user_id, tg_id),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def clear_pending_referrer(user_id: int, db_path: Optional[Path] = None) -> bool:
    """Очищает pending_referrer_id без создания referral."""
    conn = _connect(db_path)
    try:
        cur = conn.execute("UPDATE users SET pending_referrer_id = NULL WHERE id = ?", (user_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def confirm_referral_and_clear_pending(user_id: int, db_path: Optional[Path] = None) -> bool:
    """
    Если у пользователя есть pending_referrer_id: создаёт referral, обнуляет pending.
    Возвращает True, если реферал был создан.
    """
    conn = _connect(db_path)
    try:
        cur = conn.execute("SELECT pending_referrer_id FROM users WHERE id = ?", (user_id,))
        row = cur.fetchone()
        if not row or row["pending_referrer_id"] is None:
            return False
        referrer_id = row["pending_referrer_id"]
        created_at = _now_iso()
        cur = conn.execute(
            "INSERT OR IGNORE INTO referrals (referrer_user_id, invited_user_id, created_at) VALUES (?, ?, ?)",
            (referrer_id, user_id, created_at),
        )
        ref_created = cur.rowcount > 0
        conn.execute("UPDATE users SET pending_referrer_id = NULL WHERE id = ?", (user_id,))
        conn.commit()
        return ref_created
    finally:
        conn.close()


def get_stats(db_path: Optional[Path] = None) -> tuple[int, int]:
    """Возвращает (total_users, total_referrals)."""
    conn = _connect(db_path)
    try:
        users_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        refs_count = conn.execute("SELECT COUNT(*) FROM referrals").fetchone()[0]
        return users_count, refs_count
    finally:
        conn.close()


def get_all_users_for_export(db_path: Optional[Path] = None) -> list[tuple[int, Optional[str], str, int]]:
    """
    Все пользователи для экспорта: (tg_id, username, full_name, invited_count).
    Отсортировано по invited_count по убыванию.
    """
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            """SELECT u.tg_id, u.username, u.first_name, u.last_name,
                      COALESCE(refs.cnt, 0) AS invited_count
               FROM users u
               LEFT JOIN (
                   SELECT referrer_user_id, COUNT(*) AS cnt
                   FROM referrals GROUP BY referrer_user_id
               ) refs ON refs.referrer_user_id = u.id
               ORDER BY invited_count DESC, u.tg_id"""
        )
        rows = cur.fetchall()
        result = []
        for r in rows:
            fn = r["first_name"] or ""
            ln = r["last_name"] or ""
            full_name = f"{fn} {ln}".strip() or "-"
            result.append((r["tg_id"], r["username"], full_name, r["invited_count"]))
        return result
    finally:
        conn.close()


def get_top_referrers(limit: int = 10, db_path: Optional[Path] = None) -> list[tuple[dict, int]]:
    """
    Топ пригласителей. Возвращает список (user, invited_count) по убыванию.
    """
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            """SELECT u.id, u.tg_id, u.username, u.first_name, u.last_name,
                      COUNT(r.id) AS invited_count
               FROM users u
               JOIN referrals r ON r.referrer_user_id = u.id
               GROUP BY u.id
               ORDER BY invited_count DESC
               LIMIT ?""",
            (limit,),
        )
        return [(_row_to_user(row), row["invited_count"]) for row in cur.fetchall()]
    finally:
        conn.close()


def clear_all_data(db_path: Optional[Path] = None) -> bool:
    """
    Удаляет все записи из users и referrals (для тестирования).
    Возвращает True при успехе.
    """
    path = db_path or get_db_path()
    if not path.exists():
        return False
    conn = sqlite3.connect(path)
    try:
        conn.execute("DELETE FROM referrals")
        conn.execute("DELETE FROM users")
        conn.commit()
        return True
    finally:
        conn.close()
