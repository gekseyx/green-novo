import httpx

from .config import get_settings


class BackendClient:
    """Клиент к платформе Green Novo. Авторизация — сервисный токен (X-Service-Token)."""

    def __init__(self) -> None:
        settings = get_settings()
        self._client = httpx.AsyncClient(base_url=settings.backend_url, timeout=15)
        self._service_token = settings.service_token

    async def exchange_link_code(self, code: str) -> dict | None:
        """Обменять код привязки на пользователя платформы (см. docs/02-api-contracts.md)."""
        response = await self._client.post(
            "/api/v1/auth/bot/exchange/",
            json={"code": code},
            headers={"X-Service-Token": self._service_token},
        )
        if response.status_code == 200:
            return response.json()
        return None

    # TODO(команда 4): вызовы API от имени пользователя (растения, полив, дневник).
    # Решение о механизме (JWT в обмене или сервис-эндпоинты) описано в
    # docs/02-api-contracts.md — принимает владелец платформы.

    async def aclose(self) -> None:
        await self._client.aclose()
