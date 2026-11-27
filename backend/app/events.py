# [(2) ЭТАП 2 Advanced — Web UI, Redis, worker, Docker: очередь событий (Redis)]
import json

import redis

from .cache import r

QUEUE = "asvt:events"


def emit(kind: str, contract_id: int, **data) -> None:
    try:
        r().lpush(QUEUE, json.dumps({"kind": kind, "contract_id": contract_id, **data}, ensure_ascii=False))
    except redis.RedisError:
        pass
