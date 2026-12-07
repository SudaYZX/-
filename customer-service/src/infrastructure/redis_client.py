from redis.asyncio import Redis

from src.common.settings.settings import get_settings

_settings = get_settings()

redis_client = Redis(
    host=_settings.redis_host,
    port=_settings.redis_port,
    password=_settings.redis_password or None,
    decode_responses=True,
)
