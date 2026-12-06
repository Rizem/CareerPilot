import base64
import hashlib
import secrets
import time
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
from pydantic import BaseModel, Field, SecretStr

from app.core.secrets import SecretStore

API = "https://api.hh.ru"
AUTH = "https://hh.ru/oauth/authorize"
DOC = "https://api.hh.ru/openapi/redoc"


class HHConfig(BaseModel):
    client_id: str = Field(min_length=1, max_length=200)
    client_secret: SecretStr = Field(min_length=1, max_length=1000)
    contact: str = Field(min_length=3, max_length=200, pattern=r"^[^\s()]+@[^\s()]+$")
    accepted_terms: bool


class HHError(Exception):
    def __init__(self, status: int, reason: str) -> None:
        super().__init__(reason)
        self.status = status
        self.reason = reason


class HHConnection:
    """Only OAuth and documented read operations. Never exposes a generic HTTP endpoint."""

    def __init__(self, store: SecretStore, redirect_uri: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.store = store
        self.redirect_uri = redirect_uri
        self.transport = transport
        self.pending: tuple[str, str, float] | None = None

    def configure(self, config: HHConfig) -> None:
        if not config.accepted_terms:
            raise HHError(400, "Необходимо принять условия HH")
        self.pending = None
        self.store.put("hh", {"client_id": config.client_id, "client_secret": config.client_secret.get_secret_value(), "contact": config.contact})

    def status(self) -> dict[str, object]:
        data = self.store.get("hh") or {}
        return {"configured": bool(data.get("client_id")), "connected": bool(data.get("access_token")), "redirect_uri": self.redirect_uri}

    def begin(self) -> str:
        data = self.store.get("hh")
        if not data:
            raise HHError(400, "Укажите данные зарегистрированного приложения")
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        self.pending = (state, verifier, time.monotonic() + 600)
        return AUTH + "?" + urlencode({"response_type": "code", "client_id": str(data["client_id"]), "redirect_uri": self.redirect_uri,
                                        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})

    def client(self, data: dict[str, object], *, authenticated: bool = False) -> httpx.AsyncClient:
        headers = {"HH-User-Agent": f"CareerPilot/0.2 ({data['contact']})"}
        if authenticated:
            headers["Authorization"] = "Bearer " + str(data["access_token"])
        return httpx.AsyncClient(base_url=API, headers=headers, timeout=20, follow_redirects=False, transport=self.transport)

    @staticmethod
    def response(response: httpx.Response) -> dict[str, Any]:
        if response.status_code != 200:
            raise HHError(response.status_code, f"HH HTTP {response.status_code}")
        try:
            value = response.json()
        except ValueError as exc:
            raise HHError(502, "Некорректный ответ HH") from exc
        if not isinstance(value, dict):
            raise HHError(502, "Неизвестный формат ответа HH")
        return value

    async def _token(self, data: dict[str, object], params: dict[str, str]) -> None:
        try:
            async with self.client(data) as client:
                answer = self.response(await client.post("/token", data=params))
        except httpx.HTTPError as exc:
            raise HHError(503, "HH недоступен") from exc
        if not isinstance(answer.get("access_token"), str) or not isinstance(answer.get("refresh_token"), str) or not isinstance(answer.get("expires_in"), int):
            raise HHError(502, "Неполный ответ OAuth")
        data.update(access_token=answer["access_token"], refresh_token=answer["refresh_token"], expires_at=time.time() + answer["expires_in"])
        self.store.put("hh", data)

    async def complete(self, state: str, code: str) -> None:
        pending = self.pending
        if not pending or not secrets.compare_digest(state, pending[0]) or time.monotonic() > pending[2]:
            raise HHError(400, "Неверный или истёкший OAuth state")
        self.pending = None
        data = self.store.get("hh")
        if not data or not code:
            raise HHError(400, "Авторизация не завершена")
        await self._token(data, {"grant_type": "authorization_code", "client_id": str(data["client_id"]), "client_secret": str(data["client_secret"]), "redirect_uri": self.redirect_uri,
                                 "code": code, "code_verifier": pending[1]})

    async def _auth(self) -> dict[str, object]:
        data = self.store.get("hh")
        if not data or not data.get("access_token"):
            raise HHError(401, "HH не подключён")
        expiry = data.get("expires_at")
        if not isinstance(expiry, int | float):
            raise HHError(401, "Неизвестный срок токена")
        if time.time() >= expiry:
            await self._token(data, {"grant_type": "refresh_token", "refresh_token": str(data["refresh_token"]), "client_id": str(data["client_id"]), "client_secret": str(data["client_secret"])})
        return data

    async def _get(self, path: str, params: dict[str, str | int] | None = None) -> dict[str, Any]:
        data = await self._auth()
        try:
            async with self.client(data, authenticated=True) as client:
                return self.response(await client.get(path, params=params))
        except httpx.HTTPError as exc:
            raise HHError(503, "HH недоступен") from exc

    async def me(self) -> dict[str, Any]:
        return await self._get("/me")

    async def vacancies(self, text: str, page: int = 0, per_page: int = 20) -> dict[str, Any]:
        return await self._get("/vacancies", {"text": text, "page": page, "per_page": per_page})

    async def vacancy(self, vacancy_id: str) -> dict[str, Any]:
        if not vacancy_id.isdigit():
            raise HHError(400, "Некорректный ID вакансии")
        return await self._get(f"/vacancies/{vacancy_id}")

    async def employer(self, employer_id: str) -> dict[str, Any]:
        if not employer_id.isdigit():
            raise HHError(400, "Некорректный ID работодателя")
        return await self._get(f"/employers/{employer_id}")

    async def linked_list(self, me: dict[str, Any], link_key: str, expected_path: str, page: int = 0) -> dict[str, Any]:
        # Use only the account-specific link HH actually returned and a strict host/path allowlist.
        link = me.get(link_key)
        if not isinstance(link, str):
            raise HHError(404, "HH не предоставил ссылку для этого аккаунта")
        parts = urlsplit(link)
        if parts.scheme != "https" or parts.netloc != "api.hh.ru" or parts.path != expected_path or parts.query or parts.fragment:
            raise HHError(403, "Ссылка не совпадает с разрешённым HH контрактом")
        return await self._get(expected_path, {"page": page, "per_page": 20})

    def disconnect(self) -> None:
        self.pending = None
        self.store.delete("hh")
