import os

# Unit tests must not depend on a developer's .env. Integration tests read the real
# DATABASE_URL / REDIS_URL from the environment (or .env) - see test_integration.py.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@127.0.0.1:1/test")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:1/0")
os.environ.setdefault("LOG_JSON", "false")
os.environ.setdefault("INGESTION_ENABLED", "false")  # unit tests never hit exchanges

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture
def unreachable_settings() -> Settings:
    """Settings pointing at ports where nothing listens (port 1)."""
    return Settings(
        database_url="postgresql+asyncpg://test:test@127.0.0.1:1/test",
        redis_url="redis://127.0.0.1:1/0",
        environment="test",
        log_json=False,
        ingestion_enabled=False,
        _env_file=None,  # type: ignore[call-arg]
    )


@pytest.fixture
async def client(unreachable_settings: Settings):
    app = create_app(unreachable_settings)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    await app.state.redis.aclose()
    await app.state.engine.dispose()
