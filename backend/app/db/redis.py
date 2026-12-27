"""Redis client factory and health probe."""

from redis.asyncio import Redis


def create_redis(redis_url: str) -> Redis:
    # from_url does not connect until the first command.
    return Redis.from_url(redis_url, decode_responses=True, socket_timeout=5)


async def check_redis(client: Redis) -> dict[str, str | None]:
    await client.ping()
    info = await client.info(section="server")
    return {"redis_version": info.get("redis_version")}
