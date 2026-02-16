"""Точка входа. Запуск Telegram-бота."""
import asyncio
import logging
import sys
from pathlib import Path

# Чтобы импорты работали при запуске как python -m src.main
sys.path.insert(0, str(Path(__file__).resolve().parent))

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import ADMIN_IDS, BOT_TOKEN, CHANNEL_LINK, get_channel_username
from db import (
    init_db,
    get_or_create_user,
    update_user_profile,
    get_user_by_ref_code,
    get_user_by_tg_id,
    get_stats,
    get_top_referrers,
    clear_pending_referrer,
    confirm_referral_and_clear_pending,
    is_user_invited,
    clear_all_data,
)
from services.referral import build_referral_link
from services.export_stats import export_stats_to_csv
from texts import (
    BTN_GO_TO_CHANNEL,
    BTN_MY_LINK,
    MY_LINK_RESPONSE,
    INVITE_MESSAGE_FORWARD,
    NEED_START,
    SUBSCRIPTION_NOT_FOUND,
    SUBSCRIPTION_VERIFIED,
    ADMIN_NO_ACCESS,
    ADMIN_PANEL_TITLE,
    ADMIN_BTN_STATS,
    ADMIN_BTN_TOP,
    ADMIN_BTN_EXPORT,
    ADMIN_BTN_CLEAR_DB,
    ADMIN_BTN_PUBLISH_CHANNEL,
    ADMIN_CLEAR_CONFIRM,
    ADMIN_CLEAR_DONE,
    ADMIN_CLEAR_CANCELLED,
    ADMIN_BTN_CONFIRM_CLEAR,
    ADMIN_BTN_CANCEL_CLEAR,
    ADMIN_PUBLISH_PROMPT,
    ADMIN_PUBLISH_DONE,
    ADMIN_PUBLISH_CANCELLED,
    ADMIN_PUBLISH_NO_CHANNEL,
    ADMIN_PUBLISH_ERROR,
    STATS_REPORT,
    TOP_EMPTY,
    WELCOME_CHANNEL,
    WELCOME_FALLBACK,
    WELCOME_REF,
)

from utils.logging_config import setup_logging

logger = setup_logging()


class AdminStates(StatesGroup):
    waiting_post_text = State()


storage = MemoryStorage()
dp = Dispatcher(storage=storage)


def _get_ref_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для реф-приглашённых: только «Перейти в канал» (url, открывается сразу)."""
    if not CHANNEL_LINK:
        return _get_channel_keyboard()
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=BTN_GO_TO_CHANNEL, url=CHANNEL_LINK)]]
    )


def _get_channel_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для подписчиков канала: только «Моя ссылка» (callback)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=BTN_MY_LINK, callback_data="my_link")]]
    )


def _get_channel_post_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    """Клавиатура для поста в канале: «Моя ссылка» — url на бота с start=from_channel."""
    url = f"https://t.me/{bot_username}?start=from_channel"
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=BTN_MY_LINK, url=url)]]
    )


def _get_forward_invite_keyboard(ref_link: str) -> InlineKeyboardMarkup:
    """Клавиатура для пересылаемого приглашения: «Перейти в канал» — индивидуальная ref-ссылка."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=BTN_GO_TO_CHANNEL, url=ref_link)]]
    )


def _get_admin_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура админ-панели."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=ADMIN_BTN_STATS, callback_data="admin:stats")],
            [InlineKeyboardButton(text=ADMIN_BTN_TOP, callback_data="admin:top")],
            [InlineKeyboardButton(text=ADMIN_BTN_EXPORT, callback_data="admin:export")],
            [InlineKeyboardButton(text=ADMIN_BTN_PUBLISH_CHANNEL, callback_data="admin:publish")],
            [InlineKeyboardButton(text=ADMIN_BTN_CLEAR_DB, callback_data="admin:clear")],
        ]
    )


def _get_admin_clear_confirm_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура подтверждения очистки БД."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=ADMIN_BTN_CONFIRM_CLEAR, callback_data="admin:clear_confirm"),
                InlineKeyboardButton(text=ADMIN_BTN_CANCEL_CLEAR, callback_data="admin:cancel_clear"),
            ]
        ]
    )


def _parse_source_from_payload(payload: str) -> str:
    """Определяет source по payload после /start."""
    if not payload or not payload.strip():
        return "direct"
    payload = payload.strip()
    if payload.startswith("ref_"):
        return f"ref:{payload}"
    if payload == "from_channel":
        return "from_channel"
    return "direct"


@dp.message(Command("start"))
async def cmd_start(message: Message) -> None:
    user = message.from_user
    if not user:
        await message.answer(WELCOME_FALLBACK)
        return

    tg_id = user.id
    username = user.username
    first_name = user.first_name
    last_name = user.last_name

    payload = ""
    if message.text:
        parts = message.text.split(maxsplit=1)
        payload = parts[1] if len(parts) > 1 else ""
    source = _parse_source_from_payload(payload)

    try:
        db_user, created = get_or_create_user(
        tg_id=tg_id,
        username=username,
        first_name=first_name,
        last_name=last_name,
        source=source,
        )
    except Exception as e:
        logger.exception("Ошибка БД при регистрации tg_id=%s: %s", tg_id, e)
        await message.answer("Произошла ошибка. Попробуйте позже.")
        return

    has_pending = False
    if created:
        logger.info(
            "Новый пользователь: tg_id=%s, username=%s, payload=%r, source=%s",
            tg_id, username or "-", payload or "(пусто)", source,
        )
        has_pending = source.startswith("ref:") and db_user.get("pending_referrer_id") is not None
    else:
        pending_referrer_id = None
        if source.startswith("ref:") and not is_user_invited(db_user["id"]):
            ref_code = source[4:]
            referrer = get_user_by_ref_code(ref_code)
            if referrer:
                pending_referrer_id = referrer["id"]
                has_pending = True
        update_user_profile(
            tg_id=tg_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
            pending_referrer_id=pending_referrer_id,
        )
        logger.info(
            "Существующий пользователь: tg_id=%s, username=%s, payload=%r",
            tg_id, username or "-", payload or "(пусто)",
        )

    if has_pending:
        welcome_text = WELCOME_REF
        keyboard = _get_ref_keyboard()
        if keyboard.inline_keyboard and CHANNEL_LINK:
            asyncio.create_task(_delayed_subscription_check(message.bot, tg_id))
    else:
        welcome_text = WELCOME_CHANNEL
        keyboard = _get_channel_keyboard()

    try:
        await message.answer(welcome_text, reply_markup=keyboard)
    except Exception as e:
        logger.warning("Ошибка отправки сообщения tg_id=%s: %s", tg_id, e)


async def _send_my_link_messages(chat_id: int, bot: Bot, link: str) -> None:
    """Отправляет два сообщения: реферальная ссылка + пересылаемое приглашение с кнопкой."""
    await bot.send_message(chat_id, MY_LINK_RESPONSE.format(link=link))
    await bot.send_message(
        chat_id,
        INVITE_MESSAGE_FORWARD,
        reply_markup=_get_forward_invite_keyboard(link),
    )


async def _cmd_my_link(message: Message) -> None:
    """Отправляет пользователю его реферальную ссылку и пересылаемое приглашение."""
    user = message.from_user
    if not user:
        return

    db_user = get_user_by_tg_id(user.id)
    if not db_user:
        await message.answer(NEED_START)
        return

    bot_info = await message.bot.get_me()
    link = build_referral_link(db_user["ref_code"], bot_info.username)
    await _send_my_link_messages(user.id, message.bot, link)


REMINDER_TO_CLEANUP_HOURS = 24


async def _delayed_subscription_check(bot: Bot, tg_id: int) -> None:
    """Через 2 минуты после нажатия «Перейти в канал» проверяет подписку."""
    await asyncio.sleep(120)

    try:
        db_user = get_user_by_tg_id(tg_id)
    except Exception as e:
        logger.exception("Ошибка БД в _delayed_subscription_check: %s", e)
        return
    if not db_user or db_user.get("pending_referrer_id") is None:
        return

    channel = get_channel_username()
    if not channel:
        return

    try:
        member = await bot.get_chat_member(chat_id=channel, user_id=tg_id)
    except Exception as e:
        logger.warning("get_chat_member failed: %s", e)
        return

    if member.status in (ChatMemberStatus.LEFT, ChatMemberStatus.KICKED):
        try:
            await bot.send_message(tg_id, SUBSCRIPTION_NOT_FOUND)
        except Exception:
            pass
        asyncio.create_task(_delayed_cleanup_unsubscribed(bot, tg_id, db_user["id"]))
        return

    try:
        created = confirm_referral_and_clear_pending(db_user["id"])
    except Exception as e:
        logger.exception("Ошибка БД при создании реферала: %s", e)
        return
    if created:
        logger.info("Реферал создан: invited tg_id=%s", tg_id)
    try:
        await bot.send_message(tg_id, SUBSCRIPTION_VERIFIED)
    except Exception as e:
        logger.warning("Ошибка отправки tg_id=%s: %s", tg_id, e)


async def _delayed_cleanup_unsubscribed(bot: Bot, tg_id: int, user_id: int) -> None:
    """Через сутки после напоминания: если не подписан — очищаем pending, чтобы не загружать память."""
    await asyncio.sleep(REMINDER_TO_CLEANUP_HOURS * 3600)

    db_user = get_user_by_tg_id(tg_id)
    if not db_user or db_user.get("pending_referrer_id") is None:
        return

    channel = get_channel_username()
    if not channel:
        return

    try:
        member = await bot.get_chat_member(chat_id=channel, user_id=tg_id)
    except Exception:
        return

    if member.status in (ChatMemberStatus.LEFT, ChatMemberStatus.KICKED):
        try:
            clear_pending_referrer(user_id)
        except Exception as e:
            logger.warning("Ошибка clear_pending_referrer: %s", e)
        else:
            logger.info("Очищен pending_referrer_id для tg_id=%s (не подписался за %d ч)", tg_id, REMINDER_TO_CLEANUP_HOURS)


async def _callback_my_link(callback: CallbackQuery) -> None:
    """Обработка нажатия «Моя ссылка» (inline-кнопка)."""
    user = callback.from_user
    if not user:
        return

    db_user = get_user_by_tg_id(user.id)
    if not db_user:
        await callback.answer(NEED_START, show_alert=True)
        return

    bot_info = await callback.bot.get_me()
    link = build_referral_link(db_user["ref_code"], bot_info.username)
    await callback.answer()
    await _send_my_link_messages(user.id, callback.bot, link)


async def _cmd_admin(message: Message) -> None:
    """Панель администратора (только для админов)."""
    if not message.from_user or message.from_user.id not in ADMIN_IDS:
        await message.answer(ADMIN_NO_ACCESS)
        return
    logger.info("Админ-панель открыта tg_id=%s", message.from_user.id)
    await message.answer(ADMIN_PANEL_TITLE, reply_markup=_get_admin_keyboard())


async def _cmd_stats(message: Message) -> None:
    """Статистика (только для админов)."""
    if not message.from_user or message.from_user.id not in ADMIN_IDS:
        await message.answer(ADMIN_NO_ACCESS)
        return
    logger.info("Админ-команда /stats от tg_id=%s", message.from_user.id)
    try:
        users_count, refs_count = get_stats()
        await message.answer(STATS_REPORT.format(users=users_count, referrals=refs_count))
    except Exception as e:
        logger.exception("Ошибка /stats: %s", e)
        await message.answer("Ошибка при получении статистики.")


async def _cmd_export(message: Message) -> None:
    """Экспорт статистики в CSV (только для админов)."""
    if not message.from_user or message.from_user.id not in ADMIN_IDS:
        await message.answer(ADMIN_NO_ACCESS)
        return
    logger.info("Админ-команда /export от tg_id=%s", message.from_user.id)
    try:
        path = export_stats_to_csv()
        document = FSInputFile(path)
        await message.answer_document(document, caption="Статистика участников")
    except Exception as e:
        logger.exception("Ошибка экспорта: %s", e)
        await message.answer("Ошибка при создании файла.")


async def _cmd_top(message: Message) -> None:
    """Топ пригласителей (только для админов)."""
    if not message.from_user or message.from_user.id not in ADMIN_IDS:
        await message.answer(ADMIN_NO_ACCESS)
        return
    logger.info("Админ-команда /top от tg_id=%s", message.from_user.id)
    try:
        top = get_top_referrers(limit=10)
    except Exception as e:
        logger.exception("Ошибка /top: %s", e)
        await message.answer("Ошибка при получении топа.")
        return
    if not top:
        await message.answer(TOP_EMPTY)
        return
    lines = []
    for i, (user, count) in enumerate(top, 1):
        fn, ln = user.get("first_name"), user.get("last_name")
        un = user.get("username")
        if fn and ln:
            name = f"{fn} {ln}"
        elif fn:
            name = fn
        elif un:
            name = f"@{un}"
        else:
            name = f"tg_id={user['tg_id']}"
        lines.append(f"{i}. {name} — {count}")
    try:
        await message.answer("Топ пригласителей:\n\n" + "\n".join(lines))
    except Exception as e:
        logger.warning("Ошибка отправки /top: %s", e)


async def _cmd_test_ref(message: Message) -> None:
    """Тест: показать приветствие при переходе по реферальной ссылке (текст + «Перейти в канал»)."""
    user = message.from_user
    if not user:
        return
    try:
        get_or_create_user(
            tg_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            source="direct",
        )
        await message.answer(WELCOME_REF, reply_markup=_get_ref_keyboard())
    except Exception as e:
        logger.warning("Ошибка /test_ref: %s", e)


async def _admin_receive_post_text(message: Message, state: FSMContext) -> None:
    """Приём текста для публикации в канал (когда админ в состоянии ожидания)."""
    if not message.from_user or message.from_user.id not in ADMIN_IDS:
        await state.clear()
        return
    text = (message.text or "").strip()
    if text == "/cancel":
        await state.clear()
        await message.answer(ADMIN_PUBLISH_CANCELLED)
        return
    if not text:
        await message.answer("Отправьте непустой текст или /cancel для отмены.")
        return
    channel = get_channel_username()
    if not channel:
        await state.clear()
        await message.answer(ADMIN_PUBLISH_NO_CHANNEL)
        return
    try:
        bot_info = await message.bot.get_me()
        keyboard = _get_channel_post_keyboard(bot_info.username)
        await message.bot.send_message(
            chat_id=channel,
            text=text,
            reply_markup=keyboard,
        )
        await state.clear()
        await message.answer(ADMIN_PUBLISH_DONE)
    except Exception as e:
        logger.exception("Ошибка публикации в канал: %s", e)
        await message.answer(ADMIN_PUBLISH_ERROR.format(error=str(e)))


async def _cmd_test_channel(message: Message) -> None:
    """Тест: показать приветствие как при старте из канала."""
    user = message.from_user
    if not user:
        return
    try:
        get_or_create_user(
            tg_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            source="direct",
        )
        await message.answer(WELCOME_CHANNEL, reply_markup=_get_channel_keyboard())
    except Exception as e:
        logger.warning("Ошибка /test_channel: %s", e)


async def _callback_admin(callback: CallbackQuery, state: FSMContext) -> None:
    """Обработка кнопок админ-панели."""
    user = callback.from_user
    if not user or user.id not in ADMIN_IDS:
        await callback.answer(ADMIN_NO_ACCESS, show_alert=True)
        return
    data = callback.data or ""
    await callback.answer()
    if data == "admin:stats":
        try:
            users_count, refs_count = get_stats()
            await callback.message.answer(STATS_REPORT.format(users=users_count, referrals=refs_count))
        except Exception as e:
            logger.exception("Ошибка admin:stats: %s", e)
            await callback.message.answer("Ошибка при получении статистики.")
    elif data == "admin:top":
        try:
            top = get_top_referrers(limit=10)
        except Exception as e:
            logger.exception("Ошибка admin:top: %s", e)
            await callback.message.answer("Ошибка при получении топа.")
            return
        if not top:
            await callback.message.answer(TOP_EMPTY)
            return
        lines = []
        for i, (u, count) in enumerate(top, 1):
            fn, ln = u.get("first_name"), u.get("last_name")
            un = u.get("username")
            name = f"{fn} {ln}".strip() if (fn or ln) else (f"@{un}" if un else f"tg_id={u['tg_id']}")
            lines.append(f"{i}. {name} — {count}")
        await callback.message.answer("Топ пригласителей:\n\n" + "\n".join(lines))
    elif data == "admin:export":
        try:
            path = export_stats_to_csv()
            document = FSInputFile(path)
            await callback.message.answer_document(document, caption="Статистика участников")
        except Exception as e:
            logger.exception("Ошибка admin:export: %s", e)
            await callback.message.answer("Ошибка при создании файла.")
    elif data == "admin:clear":
        await callback.message.answer(
            ADMIN_CLEAR_CONFIRM,
            reply_markup=_get_admin_clear_confirm_keyboard(),
        )
    elif data == "admin:clear_confirm":
        try:
            if clear_all_data():
                await callback.message.answer(ADMIN_CLEAR_DONE)
            else:
                await callback.message.answer("БД не найдена или ошибка очистки.")
        except Exception as e:
            logger.exception("Ошибка admin:clear_confirm: %s", e)
            await callback.message.answer("Ошибка при очистке БД.")
    elif data == "admin:cancel_clear":
        await callback.message.answer(ADMIN_CLEAR_CANCELLED)
    elif data == "admin:publish":
        channel = get_channel_username()
        if not channel:
            await callback.message.answer(ADMIN_PUBLISH_NO_CHANNEL)
            return
        await state.set_state(AdminStates.waiting_post_text)
        await callback.message.answer(ADMIN_PUBLISH_PROMPT)


dp.message.register(_cmd_admin, Command("admin"))
dp.message.register(
    _admin_receive_post_text,
    StateFilter(AdminStates.waiting_post_text),
    F.text,
)
dp.message.register(_cmd_my_link, Command("link"))
dp.message.register(_cmd_my_link, F.text == BTN_MY_LINK)
dp.message.register(_cmd_test_ref, Command("test_ref"))
dp.message.register(_cmd_test_channel, Command("test_channel"))
dp.message.register(_cmd_stats, Command("stats"))
dp.message.register(_cmd_export, Command("export"))
dp.message.register(_cmd_top, Command("top"))
dp.callback_query.register(_callback_my_link, F.data == "my_link")
dp.callback_query.register(_callback_admin, F.data.startswith("admin:"))


async def main() -> None:
    try:
        init_db()
    except Exception as e:
        logger.exception("Ошибка инициализации БД: %s", e)
        raise
    bot = Bot(token=BOT_TOKEN)
    logger.info("Бот запущен")
    try:
        await dp.start_polling(bot)
    except Exception as e:
        logger.exception("Критическая ошибка polling: %s", e)
        raise


if __name__ == "__main__":
    asyncio.run(main())
