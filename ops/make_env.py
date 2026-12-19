#!/usr/bin/env python3
"""Создаёт файл .env со случайными паролями (если его ещё нет). Права 600 — читать можете только вы.

  python3 ops/make_env.py

Пароли длинные и случайные: их не нужно запоминать — программы читают их из .env сами.
Если .env уже есть, скрипт ничего не трогает (иначе база перестала бы пускать).
"""
import os
import pathlib
import secrets
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"

if ENV.exists():
    sys.exit(f"{ENV} уже есть — ничего не меняю.")

content = f"""# Пароли АСВТ1. НЕ показывать, НЕ коммитить в Git, НЕ писать в чат.
POSTGRES_DB=asvt
OWNER_USER=asvt_owner
OWNER_PASSWORD={secrets.token_hex(24)}
APP_USER=asvt_app
APP_PASSWORD={secrets.token_hex(24)}
REPORT_USER=asvt_report
REPORT_PASSWORD={secrets.token_hex(24)}
# Ключ шифрования паспортов. Потеряете ключ — паспорта не расшифровать (копия базы без ключа бесполезна).
REDIS_PASSWORD={secrets.token_hex(16)}
PASSPORT_KEY={secrets.token_hex(32)}
WEB_PORT=8093
"""
fd = os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    f.write(content)
print(f"Создан {ENV} (права 600)")
