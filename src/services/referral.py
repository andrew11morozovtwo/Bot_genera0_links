"""Сервис реферальных ссылок."""


def build_referral_link(ref_code: str, bot_username: str) -> str:
    """Строит персональную реферальную ссылку на бота."""
    return f"https://t.me/{bot_username}?start={ref_code}"
