"""
Coordinación centralizada e invalidación distribuida de caché — GAMEA Social Monitor.
Sincroniza cachés en memoria entre procesos (Uvicorn workers y Celery workers)
mediante una época en Redis con degradación segura en memoria para tests o dev local.
"""

import os
import time
from collections.abc import Callable

from config import settings

_EPOCH_REDIS_KEY = "gamea:analytics:cache_epoch"
_local_epoch: int = 0
_last_redis_check_ts: float = 0.0
_last_redis_epoch: str = "0"
_REDIS_POLL_INTERVAL_SECONDS = 2.0
_clearers: list[Callable[[], None]] = []


def register_cache_clearer(fn: Callable[[], None]) -> None:
    """Registra una función local de limpieza de caché para invocación coordinada."""
    if fn not in _clearers:
        _clearers.append(fn)


def _is_test_env() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or settings.ENVIRONMENT.upper() == "TEST")


def _clear_registered_local_caches() -> None:
    for fn in list(_clearers):
        try:
            fn()
        except Exception:
            pass


def get_cache_epoch() -> str:
    """
    Retorna la época actual de caché (`<local>_<redis>`).
    Si la época en Redis avanzó (por ejemplo desde Celery Worker), limpia
    automáticamente las cachés locales del proceso actual antes de responder.
    """
    global _last_redis_check_ts, _last_redis_epoch

    if _is_test_env():
        return str(_local_epoch)

    now = time.monotonic()
    if now - _last_redis_check_ts >= _REDIS_POLL_INTERVAL_SECONDS:
        _last_redis_check_ts = now
        try:
            import redis

            client = redis.Redis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=0.25,
                socket_timeout=0.25,
            )
            try:
                val = client.get(_EPOCH_REDIS_KEY)
                remote_epoch = str(val or "0")
                if remote_epoch != _last_redis_epoch:
                    _last_redis_epoch = remote_epoch
                    _clear_registered_local_caches()
            finally:
                client.close()
        except Exception:
            pass

    return f"{_local_epoch}_{_last_redis_epoch}"


def invalidate_all_caches() -> None:
    """
    Invalida inmediatamente todas las cachés locales registradas e incrementa
    la época global en Redis para notificar a otros contenedores/workers.
    """
    global _local_epoch, _last_redis_check_ts, _last_redis_epoch

    _local_epoch += 1
    _clear_registered_local_caches()

    if _is_test_env():
        return

    try:
        import redis

        client = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=0.3,
            socket_timeout=0.3,
        )
        try:
            new_val = client.incr(_EPOCH_REDIS_KEY)
            _last_redis_epoch = str(new_val)
            _last_redis_check_ts = time.monotonic()
        finally:
            client.close()
    except Exception:
        pass
