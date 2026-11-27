"""Запуск сайта на ноутбуке без Docker: один процесс = API + страницы на http://localhost:8093.
Нужен работающий PostgreSQL на порту 5433 (ops/local_up.bat). Redis не нужен: без него просто нет кэша и лимитов."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import local_env  # noqa: E402

env = local_env.apply()
import os  # noqa: E402

os.environ.pop("REDIS_URL", None)   # без Redis: кэша и лимитов нет, зато сайт не ждёт его по сети
os.chdir(local_env.ROOT / "backend")
sys.path.insert(0, str(local_env.ROOT / "backend"))
import uvicorn  # noqa: E402

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0" if "--lan" in sys.argv else "127.0.0.1",
                port=int(env.get("WEB_PORT", "8093")), reload="--reload" in sys.argv, log_level="info")
