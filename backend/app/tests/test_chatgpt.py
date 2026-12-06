import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from email.utils import formatdate
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Request
from pydantic import BaseModel, SecretStr

from app.api.v1.integrations import chatgpt_callback, chatgpt_result
from app.db.database import make_engine, migrate, sessions
from app.db.models_stage7 import ModelRun
from app.domain.enums import Provenance
from app.integrations.llm.chatgpt import (
    ISSUER,
    PLAN_SCOPE,
    RESOURCE,
    ChatGPTConnection,
    ChatGPTProvider,
    clock_offset_seconds,
    verify_id_token,
)
from app.integrations.llm.compatible import ModelError, ProviderConfig
from app.services.model_runs import chatgpt_budget_status
from app.tests.test_stage1 import MemoryStore, immediate


class Summary(BaseModel):
    summary: str


def test_official_flow_and_refresh() -> None:
    immediate(_official_flow_and_refresh())


def test_id_token_clock_skew_is_bounded_and_expiry_remains_strict() -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    signing_key = jwt.PyJWK.from_dict(json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())), algorithm="RS256")
    now = int(time.time())
    base = {"iss": ISSUER, "aud": "test_client", "sub": "test", "nonce": "test_nonce", "exp": now + 600}

    def token(**extra: object) -> str:
        return jwt.encode({**base, **extra}, key, algorithm="RS256")

    assert verify_id_token(token(iat=now + 30, nbf=now + 30), signing_key, "test_client")["sub"] == "test"
    with pytest.raises(jwt.ImmatureSignatureError):
        verify_id_token(token(iat=now + 600, nbf=now + 600, exp=now + 1200), signing_key, "test_client")
    with pytest.raises(jwt.ExpiredSignatureError):
        verify_id_token(token(exp=now - 10), signing_key, "test_client")
    with pytest.raises(jwt.InvalidAudienceError):
        verify_id_token(token(aud="another_client"), signing_key, "test_client")
    with pytest.raises(jwt.InvalidIssuerError):
        verify_id_token(token(iss="https://example.invalid"), signing_key, "test_client")
    offset = clock_offset_seconds(httpx.Response(200, headers={"Date": formatdate(time.time() + 180, usegmt=True)}))
    assert offset is not None and 178 <= offset <= 181
    assert clock_offset_seconds(httpx.Response(200, headers={"Date": "invalid"})) is None


def test_failed_exchange_retains_registration_and_safe_diagnostic() -> None:
    async def scenario() -> None:
        store = MemoryStore()
        connection = ChatGPTConnection(store, "http://127.0.0.1:8768/auth/callback", httpx.MockTransport(lambda _: httpx.Response(400, json={"error": "invalid_grant", "error_description": "private_payload"})))
        params = parse_qs(urlsplit(connection.begin()).query)
        assert connection.status()["authorization_diagnostic"]["stage"] == "waiting_callback"
        with pytest.raises(ModelError, match="HTTP 400"):
            await connection.complete(params["state"][0], "private_code", "oaiapp_retry", "")
        # The diagnostic survives a backend restart; no credential or authorization code is exposed.
        restored = ChatGPTConnection(store, connection.redirect_uri)
        status = restored.status()
        assert not status["signed_in"] and not status["connected"]
        assert status["retry_profile_id"] == "oaiapp_retry"
        assert status["authorization_diagnostic"]["stage"] == "token_exchange"
        assert status["authorization_diagnostic"]["http_status"] == 400
        assert status["last_error"]
        assert "private_payload" not in json.dumps(status) and "private_code" not in json.dumps(status)
        retry = parse_qs(urlsplit(restored.begin(status["retry_profile_id"])).query)
        assert retry["client_id"] == ["oaiapp_retry"]
        assert retry["ext_agent_host_id"] == params["ext_agent_host_id"]

    immediate(scenario())


async def _official_flow_and_refresh() -> None:
    store = MemoryStore()
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk["kid"] = "test-key"
    calls: list[httpx.Request] = []
    nonce = ""

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("/token"):
            form = parse_qs(request.content.decode())
            assert form["client_id"] == ["oaiapp_test"]
            assert form["resource"] == [RESOURCE]
            refresh = form["grant_type"] == ["refresh_token"]
            token = jwt.encode({"iss": ISSUER, "aud": "oaiapp_test", "sub": "test", "nonce": nonce, "email": "test@example.com", "iat": int(time.time()) + 30, "nbf": int(time.time()) + 30, "exp": int(time.time()) + 600}, key, algorithm="RS256", headers={"kid": "test-key"})
            if refresh:
                assert form["refresh_token"] == ["refresh-1"]
            else:
                assert form["redirect_uri"] == ["http://127.0.0.1:8768/auth/callback"]
                assert form["code_verifier"]
            return httpx.Response(200, json={"id_token": token, "access_token": "second" if refresh else "first", "refresh_token": "refresh-2" if refresh else "refresh-1", "token_type": "Bearer", "scope": PLAN_SCOPE, "expires_in": 3600 if refresh else 10})
        if request.url.path.endswith("openid-configuration"):
            return httpx.Response(200, json={"issuer": ISSUER, "jwks_uri": ISSUER + "/jwks", "revocation_endpoint": ISSUER + "/revoke"})
        if request.url.path == "/jwks":
            return httpx.Response(200, json={"keys": [jwk]})
        if request.url.path == "/v1/models":
            assert request.headers["Authorization"] == "Bearer second"
            return httpx.Response(200, json={"models": [{"slug": "gpt-6.2-sol", "display_name": "Sol", "visibility": "list"}, {"slug": "hidden", "visibility": "hidden"}]})
        if request.url.path == "/revoke":
            assert parse_qs(request.content.decode())["token"] == ["refresh-2"]
            return httpx.Response(200)
        raise AssertionError(str(request.url))

    connection = ChatGPTConnection(store, "http://127.0.0.1:8768/auth/callback", httpx.MockTransport(handler))
    params = parse_qs(urlsplit(connection.begin()).query)
    nonce = params["nonce"][0]
    assert params["client_id"] == ["dynamic_agent_client"]
    with pytest.raises(ModelError):
        await connection.complete("wrong-state", "code", "oaiapp_test", "")
    assert not calls
    request = Request({"type": "http", "app": SimpleNamespace(state=SimpleNamespace(chatgpt=connection, secret_store=store, llm_lock=asyncio.Lock()))})
    callback = await chatgpt_callback(request, params["state"][0], "code", "oaiapp_test", "")
    assert callback.headers["location"] == "/auth/result?result=connected"
    assert "code=" not in callback.headers["location"]
    assert chatgpt_result(request, "connected").status_code == 200
    assert connection.status()["connected"]
    assert connection.status()["connection_state"] == "verified"
    assert connection.status()["authorization_diagnostic"]["stage"] == "ready"
    assert "access_token" not in json.dumps(connection.status())
    assert await connection.models() == [{"slug": "gpt-6.2-sol", "display_name": "Sol"}]
    assert connection.status()["connection_state"] == "verified"
    with pytest.raises(ModelError):
        await connection.provider()
    connection.configure("gpt-6.2-sol", True, 10000, 20000)
    assert (await connection.provider()).config.api_key.get_secret_value() == "second"
    assert await connection.disconnect()
    assert not connection.status()["connected"]
    assert connection.status()["connection_state"] == "disconnected"
    returning = parse_qs(urlsplit(connection.begin("oaiapp_test")).query)
    assert returning["client_id"] == ["oaiapp_test"]
    assert returning["ext_agent_host_id"] == params["ext_agent_host_id"]


def test_responses_sse_and_provenance() -> None:
    immediate(_responses_sse_and_provenance())


async def _responses_sse_and_provenance() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert str(request.url) == RESOURCE + "/responses"
        assert request.headers["Authorization"] == "Bearer synthetic"
        body = json.loads(request.content)
        assert body["store"] is False and body["stream"] is True
        assert "max_output_tokens" not in body and "messages" not in body
        events = [{"type": "response.output_text.delta", "delta": '{"summary":"ok"}'}, {"type": "response.completed", "response": {"usage": {"input_tokens": 5, "output_tokens": 3, "total_tokens": 8}}}]
        return httpx.Response(200, text="\n\n".join("data: " + json.dumps(event) for event in events))

    provider = ChatGPTProvider(ProviderConfig(model="gpt-6.2-sol", base_url=RESOURCE, api_key=SecretStr("synthetic"), cloud=True, consent=True), httpx.MockTransport(handler))
    with pytest.raises(ModelError):
        await provider.structured_generate("test", Summary, {"text": "local"}, frozenset({Provenance.HH_DERIVED}))
    assert calls == 0
    result = await provider.structured_generate("test", Summary, {}, frozenset({Provenance.USER_SUPPLIED}))
    assert result.summary == "ok"
    assert provider.usage["total_tokens"] == 8


def test_incomplete_stream_is_not_success() -> None:
    immediate(_incomplete_stream_is_not_success())


async def _incomplete_stream_is_not_success() -> None:
    provider = ChatGPTProvider(ProviderConfig(model="gpt-6.2-sol", base_url=RESOURCE, api_key=SecretStr("synthetic"), cloud=True, consent=True), httpx.MockTransport(lambda request: httpx.Response(200, text='data: {"type":"response.output_text.delta","delta":"{}"}')))
    with pytest.raises(ModelError):
        await provider.structured_generate("test", Summary, {}, frozenset({Provenance.USER_SUPPLIED}))


def test_connection_observes_rate_limit_without_assuming_remaining_quota() -> None:
    async def scenario() -> None:
        store = MemoryStore()
        store.put("chatgpt", {"active": "test", "consent": True, "profiles": {"test": {"access_token": "synthetic", "scopes": [PLAN_SCOPE], "expires_at": time.time() + 3600, "model": "test"}}})
        code = 429

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/v1/models":
                return httpx.Response(200, json={"models": [{"slug": "test", "display_name": "Test", "visibility": "list"}]})
            if code == 429:
                return httpx.Response(429)
            if code == 401:
                return httpx.Response(401)
            return httpx.Response(200, text='data: {"type":"response.output_text.delta","delta":"{\\"summary\\":\\"ok\\"}"}\n\ndata: {"type":"response.completed"}')

        connection = ChatGPTConnection(store, "http://127.0.0.1:8768/auth/callback", httpx.MockTransport(handler))
        assert connection.status()["connection_state"] == "signed_in"
        provider = await connection.provider()
        with pytest.raises(ModelError):
            await provider.structured_generate("test", Summary, {}, frozenset({Provenance.USER_SUPPLIED}))
        assert connection.status()["last_inference"]["state"] == "limited"
        assert connection.status()["subscription_usage_available"] is False
        await connection.models()
        assert connection.status()["connection_state"] == "verified"
        assert connection.status()["last_inference"]["state"] == "limited"
        code = 401
        with pytest.raises(ModelError):
            await provider.structured_generate("test", Summary, {}, frozenset({Provenance.USER_SUPPLIED}))
        assert connection.status()["connection_state"] == "check_failed"
        code = 200
        result = await provider.structured_generate("test", Summary, {}, frozenset({Provenance.USER_SUPPLIED}))
        assert result.summary == "ok"
        assert connection.status()["connection_state"] == "verified"
        assert connection.status()["last_inference"]["state"] == "ok"
        assert "synthetic" not in json.dumps(connection.status())

    immediate(scenario())


def test_chatgpt_local_budget_counts_actual_and_reserved_usage(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "budget.sqlite3")
    try:
        migrate(engine)
        with sessions(engine)() as db:
            now = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)  # noqa: UP017
            for provider, offset, budget, usage in [("chatgpt", 0, 40, {"total_tokens": 40}), ("chatgpt", 0, 100, {}), ("chatgpt", 1, 20, {"total_tokens": 20}), ("chatgpt", 30, 90, {}), ("local", 0, 900, {})]:
                db.add(ModelRun(provider=provider, model="test", prompt_version="test", provenance=[], status="success", usage=usage, budget_tokens=budget, created_at=now-timedelta(days=offset)))
            db.commit()
            result = chatgpt_budget_status(db, 100, 1000, now=now)
            assert result["daily"] == {"limit": 100, "counted": 140, "remaining": 0, "requests": 2, "actual_tokens": 40, "estimated_requests": 1}
            assert result["monthly"] == {"limit": 1000, "counted": 160, "remaining": 840, "requests": 3, "actual_tokens": 60, "estimated_requests": 1}
    finally:
        engine.dispose()
