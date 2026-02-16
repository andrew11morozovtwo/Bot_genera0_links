"""Локальный тест БД: создание пользователя, чтение, реферальная связь.
Запуск: python scripts/test_db.py (из корня проекта)"""
import sys
from pathlib import Path

# Добавляем src в путь
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from db import init_db, get_or_create_user, create_referral, get_user_by_ref_code, get_user_by_tg_id

TEST_DB = ROOT / "data" / "test_bot.db"


def main():
    # Используем тестовую БД, чтобы не трогать основную. Удаляем перед тестом для чистого прогона.
    if TEST_DB.exists():
        TEST_DB.unlink()
    init_db(TEST_DB)

    # 1. Создаём пользователя
    user1, created1 = get_or_create_user(
        tg_id=111111,
        username="test_user",
        first_name="Test",
        last_name="User",
        source="direct",
        db_path=TEST_DB,
    )
    assert created1, "Пользователь должен быть создан"
    assert user1["tg_id"] == 111111
    assert user1["ref_code"] == "ref_111111"
    print("[OK] Пользователь создан:", user1["ref_code"])

    # 2. Повторный вызов - не создаёт дубликат
    user1_again, created2 = get_or_create_user(
        tg_id=111111,
        username="updated_user",
        first_name="Test",
        last_name="User",
        source="direct",
        db_path=TEST_DB,
    )
    assert not created2, "Повторно не должен создавать"
    assert user1_again["id"] == user1["id"]
    print("[OK] Повторный get_or_create_user вернул существующего пользователя")

    # 3. Чтение по ref_code и tg_id
    found = get_user_by_ref_code("ref_111111", db_path=TEST_DB)
    assert found and found["tg_id"] == 111111
    print("[OK] get_user_by_ref_code работает")

    found2 = get_user_by_tg_id(111111, db_path=TEST_DB)
    assert found2 and found2["ref_code"] == "ref_111111"
    print("[OK] get_user_by_tg_id работает")

    # 4. Второй пользователь (приглашённый)
    user2, _ = get_or_create_user(
        tg_id=222222,
        username="invited_user",
        first_name="Invited",
        last_name="User",
        source="ref:ref_111111",
        db_path=TEST_DB,
    )

    # 5. Реферальная связь
    ok = create_referral(
        referrer_user_id=user1["id"],
        invited_user_id=user2["id"],
        db_path=TEST_DB,
    )
    assert ok, "Реферальная связь должна быть добавлена"
    print("[OK] Реферальная связь создана: user1 -> user2")

    # 6. Дубликат не добавляется
    ok2 = create_referral(
        referrer_user_id=user1["id"],
        invited_user_id=user2["id"],
        db_path=TEST_DB,
    )
    assert not ok2, "Повторная связь не должна добавляться"
    print("[OK] Дубликат реферальной связи игнорируется")

    print("\nВсе проверки пройдены.")


if __name__ == "__main__":
    main()
