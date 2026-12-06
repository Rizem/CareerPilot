import json
import tempfile
import unittest
from collections.abc import Coroutine
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
from pydantic import BaseModel, SecretStr
from sqlalchemy import select

from app.db.database import make_engine, migrate, sessions
from app.db.models import Capability
from app.db.models_stage1 import HHImportedRecord
from app.domain.enums import Provenance
from app.integrations.hh.real import HHConfig, HHConnection, HHError
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError, ProviderConfig
from app.services.catalog import initialize
from app.services.hh_sync import probe_and_import


def immediate(coro: Coroutine[Any, Any, Any]) -> Any:
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    finally:
        coro.close()
    raise AssertionError("Mock transport unexpectedly suspended")


class MemoryStore:
    def __init__(self) -> None:
        self.data: dict[str, dict[str, object]] = {}

    def get(self, key: str) -> dict[str, object] | None:
        value = self.data.get(key)
        return value.copy() if value else None

    def put(self, key: str, value: dict[str, object]) -> None:
        self.data[key] = value.copy()

    def delete(self, key: str) -> None:
        self.data.pop(key, None)


class Result(BaseModel):
    summary: str


class Stage1Tests(unittest.TestCase):
    def test_oauth_and_read_probe_only(self) -> None:
        paths: list[tuple[str, str]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            paths.append((request.method, request.url.path))
            if request.url.path == "/token":
                params = parse_qs(request.content.decode())
                self.assertIn("code_verifier", params)
                return httpx.Response(200, json={"access_token": "synthetic", "refresh_token": "synthetic-refresh", "expires_in": 3600})
            self.assertEqual(request.headers["Authorization"], "Bearer synthetic")
            if request.url.path == "/me":
                return httpx.Response(200, json={"is_applicant": True, "resumes_url": "https://api.hh.ru/resumes/mine"})
            if request.url.path == "/vacancies":
                return httpx.Response(200, json={"items": []})
            if request.url.path == "/resumes/mine":
                return httpx.Response(200, json={"items": [{"id": "demo-r", "title": "Demo resume"}], "pages": 1})
            self.fail("Unexpected endpoint")

        hh = HHConnection(MemoryStore(), "http://127.0.0.1:8765/callback", httpx.MockTransport(handler))
        hh.configure(HHConfig(client_id="demo", client_secret=SecretStr("fake"), contact="demo@example.com", accepted_terms=True))
        params = parse_qs(urlsplit(hh.begin()).query)
        self.assertEqual(params["code_challenge_method"], ["S256"])
        with self.assertRaises(HHError):
            immediate(hh.complete("bad-state", "code"))
        self.assertEqual(paths, [])
        immediate(hh.complete(params["state"][0], "code"))
        with self.assertRaises(HHError):
            immediate(hh.complete(params["state"][0], "code"))
        with tempfile.TemporaryDirectory() as temp:
            engine = make_engine(Path(temp) / "test.sqlite3")
            try:
                migrate(engine)
                with sessions(engine)() as db:
                    initialize(db, "UTC")
                    result = immediate(probe_and_import(db, hh))
                    self.assertEqual(result["list_resumes"], 1)
                    self.assertEqual(result["list_negotiations"], "unsupported")
                    read_cap = db.get(Capability, "search_vacancies")
                    write_cap = db.get(Capability, "apply")
                    assert read_cap is not None and write_cap is not None
                    self.assertEqual(read_cap.status, "supported")
                    self.assertFalse(write_cap.enabled)
                    self.assertEqual(len(list(db.scalars(select(HHImportedRecord)))), 1)
            finally:
                engine.dispose()
        self.assertEqual([p for p in paths if p[0] != "GET"], [("POST", "/token")])

    def test_llm_cloud_policy_and_structured_response(self) -> None:
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"summary":"ok"}'}}], "usage": {"total_tokens": 12}})

        provider = CompatibleLLMProvider(ProviderConfig(model="test", base_url="https://example.com/v1", api_key=SecretStr("fake-key"), cloud=True, consent=True), httpx.MockTransport(handler))
        with self.assertRaises(ModelError):
            immediate(provider.structured_generate("test", Result, {"text": "demo"}, frozenset({Provenance.HH_API})))
        self.assertEqual(calls, [])
        result = immediate(provider.structured_generate("test", Result, {"text": "user writing"}, frozenset({Provenance.USER_SUPPLIED})))
        self.assertEqual(result.summary, "ok")
        self.assertEqual(len(calls), 1)
        self.assertEqual(provider.usage, {"total_tokens": 12})

    def test_ollama_qwen_native_context_and_truncated_response(self) -> None:
        truncated = False

        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.path, "/api/chat")
            payload = json.loads(request.content)
            self.assertFalse(payload["think"])
            self.assertFalse(payload["stream"])
            self.assertEqual(payload["options"]["num_ctx"], 16384)
            self.assertEqual(payload["format"], Result.model_json_schema())
            return httpx.Response(200, json={"done": True, "done_reason": "length" if truncated else "stop", "message": {"content": '{"summary":"ok"}'}, "prompt_eval_count": 50, "eval_count": 12})

        provider = CompatibleLLMProvider(ProviderConfig(model="qwen3.5:9b", base_url="http://127.0.0.1:11434/v1", cloud=False), httpx.MockTransport(handler))
        result = immediate(provider.structured_generate("test", Result, {"text": "test"}, frozenset({Provenance.HH_DERIVED})))
        self.assertEqual(result.summary, "ok")
        self.assertEqual(provider.usage["total_tokens"], 62)
        truncated = True
        with self.assertRaisesRegex(ModelError, "исчерпан контекст"):
            immediate(provider.structured_generate("test", Result, {"text": "test"}, frozenset({Provenance.HH_DERIVED})))
