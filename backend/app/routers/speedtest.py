"""Проверка скорости: запасной (собственный) сервер замера на случай, когда внешний недоступен.

Основной замер идёт в браузере до публичного сервера Cloudflare (speed.cloudflare.com) — см. frontend/js/cab/speed.js:
только так можно померить настоящую скорость домашнего интернета, а не скорость внутри одного компьютера.
Адреса ниже — запасной вариант («сервер АСВТ»). В настоящей компании это был бы тест-сервер на площадке оператора:
тогда он честно показывал бы скорость линии абонента до сети оператора.

Как это устроено (так работают и «Спидтест», и кабинеты провайдеров):
  1) ПИНГ    — браузер много раз просит самый маленький адрес (/api/health) и замеряет время ответа.
  2) ЗАГРУЗКА — GET /api/cabinet/speedtest/down: сервер льёт поток случайных байт, браузер считает, сколько пришло.
  3) ОТДАЧА   — POST /api/cabinet/speedtest/up: браузер шлёт блоки данных, сервер их принимает и выбрасывает.
Считает скорость БРАУЗЕР (байты × 8 / время): серверу верить на слово нельзя.

Шейпинг (по умолчанию ВЫКЛЮЧЕН). Раньше сервер притормаживал поток до скорости тарифа, как провайдер на линии абонента, —
из-за этого тест не мог показать больше тарифа. Теперь по умолчанию поток идёт на полной скорости. Включить старое
поведение можно переменной окружения SPEEDTEST_SHAPE_TO_PLAN=1."""
import asyncio
import os
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from .. import cache, security
from ..db import pool
from ..security import require_subscriber
from ..shared import contract_card

router = APIRouter()

BLOCK = os.urandom(128 * 1024)      # один блок случайных байт: его же отдаём снова и снова (сжиматься он не умеет)
MAX_SECONDS = 12                    # дольше двенадцати секунд поток не льём, даже если браузер забыл его закрыть
MAX_UP_BYTES = 24 * 1024 * 1024     # за один запрос принимаем не больше 24 МБ
_rates: dict[int, tuple[float, int]] = {}   # договор → (когда узнали, байт в секунду): тариф не спрашиваем у базы на каждый блок


def _shape() -> bool:
    """Притормаживать ли поток до скорости тарифа (по умолчанию нет)."""
    return os.getenv("SPEEDTEST_SHAPE_TO_PLAN", "0") == "1"


def _bytes_per_sec(contract_id: int) -> int:
    """Скорость тарифа договора, переведённая из Мбит/с в байты в секунду. Результат помним минуту."""
    now = time.monotonic()
    hit = _rates.get(contract_id)
    if hit and now - hit[0] < 60:
        return hit[1]
    with pool.connection() as conn:
        mbps = contract_card(conn, contract_id).get("speed_mbps") or 100
    rate = int(mbps * 1_000_000 / 8)
    _rates[contract_id] = (now, rate)
    return rate


_busy: dict[tuple[str, int], float] = {}     # (направление, договор) → момент, до которого «линия занята»


async def _pace(way: str, contract_id: int, n: int, rate: int, slack: float) -> None:
    """Общая «труба» договора: сколько бы потоков ни было, вместе они не быстрее тарифа.
    Каждый кусок n байт занимает линию на n/rate секунд; если очередь длиннее slack — ждём."""
    now = time.monotonic()
    # now - 0.25: если мы проспали дольше нужного (часы Windows грубые), наверстываем до четверти секунды — иначе средняя скорость занижается
    busy = max(_busy.get((way, contract_id), now), now - 0.25) + n / rate
    _busy[(way, contract_id)] = busy
    wait = busy - now - slack
    if wait > 0:
        await asyncio.sleep(wait)


def _limit(request: Request, user: dict) -> None:
    # Один замер — это один запрос «down». Не больше 10 замеров в минуту: тест нагружает сервер.
    if not cache.allow(f"speedtest:{user['contract_id']}:{security.client_ip(request)}", 10, 60):
        raise HTTPException(429, "Слишком много проверок подряд. Подождите минуту.")


@router.get("/api/cabinet/speedtest/down")
async def speedtest_down(request: Request, user: dict = Depends(require_subscriber)):
    """Поток случайных байт. Браузер сам закрывает его, когда намерился."""
    _limit(request, user)
    rate = await asyncio.to_thread(_bytes_per_sec, user["contract_id"]) if _shape() else 0

    async def stream():
        started = time.perf_counter()
        while time.perf_counter() - started < MAX_SECONDS:
            yield BLOCK
            if rate:
                await _pace("down", user["contract_id"], len(BLOCK), rate, 0.004)   # притормаживаем ровно до скорости тарифа
            else:
                await asyncio.sleep(0)                                              # даём шанс другим запросам

    return StreamingResponse(stream(), media_type="application/octet-stream",
                             headers={"Cache-Control": "no-store", "Content-Encoding": "identity"})


@router.post("/api/cabinet/speedtest/up")
async def speedtest_up(request: Request, user: dict = Depends(require_subscriber)):
    """Принимает блок данных и выбрасывает."""
    rate = await asyncio.to_thread(_bytes_per_sec, user["contract_id"]) if _shape() else 0
    got = 0
    async for chunk in request.stream():
        got += len(chunk)
        if got > MAX_UP_BYTES:
            raise HTTPException(413, "Слишком большой блок для проверки")
        if rate:
            # Паузы редкие и длинные (slack 30 мс): между ними читаем на полной скорости. Спать после каждого маленького куска нельзя:
            # у Windows грубые часы (шаг ~15 мс), и отправитель успевал бы отдать лишь размер буфера сокета за паузу.
            await _pace("up", user["contract_id"], len(chunk), rate, 0.03)
    return {"bytes": got}
