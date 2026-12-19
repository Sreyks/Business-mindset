"""Локальный запуск на ноутбуке без Docker: читает .env и добавляет адрес своего PostgreSQL (порт 5433)."""
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    env.update({
        "DB_HOST": "127.0.0.1", "DB_PORT": "5433",
        "DB_DIR": str(ROOT / "backend" / "db"), "LOGINS_DIR": str(ROOT / "local"), "FRONTEND_DIR": str(ROOT / "frontend"),
    })
    return env


def apply() -> dict:
    env = load()
    os.environ.update(env)
    return env
