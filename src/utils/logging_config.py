"""Настройка логирования."""
import logging
import sys
from pathlib import Path

_BASE_DIR = Path(__file__).resolve().parent.parent.parent
LOGS_DIR = _BASE_DIR / "logs"
LOG_FILE = LOGS_DIR / "bot.log"


def setup_logging() -> logging.Logger:
    """Настраивает логирование: файл logs/bot.log и stdout."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for h in root.handlers[:]:
        root.removeHandler(h)

    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fh.setFormatter(formatter)
    root.addHandler(fh)

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(formatter)
    root.addHandler(sh)

    return logging.getLogger("bot")
