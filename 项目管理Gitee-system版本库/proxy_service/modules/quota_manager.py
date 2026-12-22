import time
import logging
from datetime import datetime
from typing import Tuple

from . import storage, config

logger = logging.getLogger(__name__)


def _today_str() -> str:
    return datetime.now().strftime("%Y%m%d")


def _minute_str() -> str:
    return datetime.now().strftime("%Y%m%d%H%M")


def _day_key(user_id: str) -> str:
    return f"quota:day:{user_id}:{_today_str()}"


def _minute_key(user_id: str) -> str:
    return f"quota:minute:{user_id}:{_minute_str()}"


def check_and_record(user_id: str) -> Tuple[bool, str]:
    day_used = storage.get_counter(_day_key(user_id))
    minute_used = storage.get_counter(_minute_key(user_id))

    if day_used >= config.DAILY_CALL_LIMIT:
        return False, f"Daily quota exceeded ({day_used}/{config.DAILY_CALL_LIMIT})"

    if minute_used >= config.RATE_LIMIT:
        return False, f"Rate limit exceeded ({minute_used}/{config.RATE_LIMIT} per minute)"

    day_ttl = 86400 - int(time.time()) % 86400
    minute_ttl = 60 - int(time.time()) % 60

    storage.increment_counter(_day_key(user_id), ttl=day_ttl)
    storage.increment_counter(_minute_key(user_id), ttl=minute_ttl)
    return True, ""


def get_quota_info(user_id: str) -> dict:
    day_used = storage.get_counter(_day_key(user_id))
    minute_used = storage.get_counter(_minute_key(user_id))
    return {
        "daily_used": day_used,
        "daily_limit": config.DAILY_CALL_LIMIT,
        "minute_used": minute_used,
        "minute_limit": config.RATE_LIMIT,
    }