"""Minimal Telegram Bot API client: getMe, sendMessage, getUpdates (long polling).

The bot token comes from env (TELEGRAM_BOT_TOKEN) and is never logged: it sits in the URL path,
so errors are logged with the method name only.
"""

import httpx

from app.core.logging import get_logger

log = get_logger(__name__)


class TelegramError(RuntimeError):
    pass


class TelegramClient:
    def __init__(self, token: str, base_url: str = "https://api.telegram.org",
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._client = httpx.AsyncClient(base_url=f"{base_url.rstrip('/')}/bot{token}", transport=transport,
                                         timeout=httpx.Timeout(40, connect=10))

    async def close(self) -> None:
        await self._client.aclose()

    async def _call(self, method: str, payload: dict | None = None) -> object:
        try:
            r = await self._client.post(f"/{method}", json=payload or {})
            body = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise TelegramError(f"{method}: {type(exc).__name__}") from None
        if not body.get("ok"):
            raise TelegramError(f"{method}: {str(body.get('description', 'error'))[:200]}")
        return body.get("result")

    async def get_me(self) -> dict:
        return await self._call("getMe")  # type: ignore[return-value]

    async def send_message(self, chat_id: str, text: str) -> None:
        await self._call("sendMessage", {"chat_id": chat_id, "text": text[:4000], "parse_mode": "HTML",
                                         "disable_web_page_preview": True})

    async def get_updates(self, offset: int | None, timeout_s: int = 25) -> list[dict]:
        payload: dict = {"timeout": timeout_s, "allowed_updates": ["message"]}
        if offset is not None:
            payload["offset"] = offset
        return await self._call("getUpdates", payload)  # type: ignore[return-value]
