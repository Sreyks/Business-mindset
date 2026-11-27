"""Прогон автотестов на ноутбуке без Docker: те же настройки, что у ops/local_web.py (свой PostgreSQL на порту 5433).
Запуск из папки ASVT:   .venv\\Scripts\\python.exe ops\\local_test.py            (все тесты)
                        .venv\\Scripts\\python.exe ops\\local_test.py -k password  (только те, в чьём имени есть «password»)
Тесты с меткой redis без Redis помечаются «пропущено» — это нормально."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import local_env  # noqa: E402

local_env.apply()
import os  # noqa: E402

os.environ.pop("REDIS_URL", None)                    # на ноутбуке Redis не запущен
os.chdir(local_env.ROOT / "backend")
sys.path.insert(0, str(local_env.ROOT / "backend"))
import pytest  # noqa: E402

if __name__ == "__main__":
    sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", *sys.argv[1:]]))
