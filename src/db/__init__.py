"""Пакет работы с БД."""
from db.database import init_db, get_db_path
from db.repository import (
    get_or_create_user,
    update_user_profile,
    set_user_ref_code,
    create_referral,
    get_user_by_ref_code,
    get_user_by_tg_id,
    get_stats,
    get_top_referrers,
    set_pending_referrer,
    clear_pending_referrer,
    confirm_referral_and_clear_pending,
    is_user_invited,
    clear_all_data,
)

__all__ = [
    "init_db",
    "get_db_path",
    "get_or_create_user",
    "update_user_profile",
    "set_user_ref_code",
    "create_referral",
    "get_user_by_ref_code",
    "get_user_by_tg_id",
    "get_stats",
    "get_top_referrers",
    "set_pending_referrer",
    "clear_pending_referrer",
    "confirm_referral_and_clear_pending",
    "is_user_invited",
    "clear_all_data",
]
