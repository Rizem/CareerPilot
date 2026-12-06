import json
from html import escape
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.v1.routes import DB
from app.db.models_stage1 import HHImportedRecord
from app.domain.enums import Provenance
from app.integrations.hh.real import HHConfig, HHError
from app.integrations.llm.chatgpt import ChatGPTConnection
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError, ProviderConfig
from app.services.catalog import audit
from app.services.hh_sync import probe_and_import, reset_capabilities
from app.services.manual_hh import (
    HistoryObservation,
    ProfileObservation,
    observed_history,
    record_history,
    record_profile_observation,
)
from app.services.model_runs import chatgpt_budget_status, run_model

router = APIRouter(prefix="/api/v1/integrations", tags=["integrations"])
oauth_router = APIRouter()


def chatgpt_connection(request: Request) -> ChatGPTConnection:
    connection: ChatGPTConnection = request.app.state.chatgpt
    connection.store = request.app.state.secret_store
    return connection


class ChatGPTStart(BaseModel):
    profile_id: str | None = Field(default=None, max_length=256)


class ChatGPTSettings(BaseModel):
    model: str = Field(min_length=1, max_length=160)
    consent: bool = False
    daily_token_budget: int = Field(default=100000, ge=0, le=10000000)
    monthly_token_budget: int = Field(default=1000000, ge=0, le=100000000)


@router.get("/chatgpt/status")
def chatgpt_status(request: Request, db: DB) -> dict[str, Any]:
    status = chatgpt_connection(request).status()
    return {**status, "local_budget": chatgpt_budget_status(db, status["daily_token_budget"], status["monthly_token_budget"])}


@router.post("/chatgpt/authorize")
async def chatgpt_authorize(request: Request, body: ChatGPTStart) -> dict[str, str]:
    async with request.app.state.llm_lock:
        try:
            return {"url": chatgpt_connection(request).begin(body.profile_id)}
        except ModelError as exc:
            raise HTTPException(400, str(exc)) from exc


@oauth_router.get("/auth/callback", include_in_schema=False)
async def chatgpt_callback(request: Request, state: str = "", code: str = "", client_id: str = "", error: str = "") -> RedirectResponse:
    async with request.app.state.llm_lock:
        try:
            connection = chatgpt_connection(request)
            await connection.complete(state, code, client_id, error)
            if connection.status()["connected"]:
                try:
                    await connection.models()
                    connection.authorization_stage("ready", "Подключение ChatGPT проверено; доступные модели загружены.")
                    outcome = "connected"
                except ModelError as exc:
                    check = connection.status()["last_model_check"]
                    status = check.get("http_status")
                    message = f"Вход сохранён, но проверка моделей не прошла: {exc}" + (f" (HTTP {status})" if status else "")
                    connection.authorization_stage("model_check", message, failed=True, http_status=status)
                    outcome = "failed"
            else:
                outcome = "failed"
                message = "Вход подтверждён, но нет разрешения на использование подписки ChatGPT."
                connection.authorization_stage("permission_required", message, failed=True)
        except ModelError as exc:
            chatgpt_connection(request).last_error = str(exc)
            outcome = "failed"
        except OSError:
            chatgpt_connection(request).last_error = "Не удалось сохранить сессию в защищённом хранилище Windows."
            outcome = "failed"
    return RedirectResponse("/auth/result?result=" + outcome, status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@oauth_router.get("/auth/result", include_in_schema=False)
def chatgpt_result(request: Request, result: str = "failed") -> HTMLResponse:
    status = chatgpt_connection(request).status()
    success = result == "connected" and status["connection_state"] == "verified"
    outcome = "connected" if success else "failed"
    message = "ChatGPT подключён. Вернитесь в CareerPilot и сохраните разрешение на обработку собственных материалов." if success else status.get("last_error") or "Авторизация не завершена. Проверьте состояние в CareerPilot."
    return HTMLResponse(f'<!doctype html><html lang="ru"><meta charset="utf-8"><title>CareerPilot · ChatGPT</title><h1>{"Подключение завершено" if success else "Требуется проверка подключения"}</h1><p>{escape(message)}</p><p>Вернитесь в приложение CareerPilot. Состояние обновится автоматически.</p><a href="/?chatgpt={outcome}">Открыть веб-интерфейс CareerPilot</a></html>', headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'none'; base-uri 'none'; frame-ancestors 'none'"})


@router.post("/chatgpt/models")
async def chatgpt_models(request: Request) -> dict[str, object]:
    async with request.app.state.llm_lock:
        try:
            await chatgpt_connection(request).models()
            return chatgpt_connection(request).status()
        except ModelError as exc:
            raise HTTPException(400, str(exc)) from exc


@router.post("/chatgpt/config")
async def chatgpt_config(request: Request, body: ChatGPTSettings, db: DB) -> dict[str, Any]:
    async with request.app.state.llm_lock:
        try:
            chatgpt_connection(request).configure(body.model, body.consent, body.daily_token_budget, body.monthly_token_budget)
        except ModelError as exc:
            raise HTTPException(400, str(exc)) from exc
        audit(db, "chatgpt_configure", "ChatGPT plan provider settings saved")
        db.commit()
        return chatgpt_connection(request).status()


@router.post("/chatgpt/disconnect")
async def chatgpt_disconnect(request: Request) -> dict[str, bool]:
    async with request.app.state.llm_lock:
        return {"connected": False, "revocation_confirmed": await chatgpt_connection(request).disconnect()}


@router.get("/hh/status")
def hh_status(request: Request) -> dict[str, object]:
    return request.app.state.hh_real.status()


@router.post("/hh/config")
async def hh_config(request: Request, config: HHConfig, db: DB) -> dict[str, bool]:
    async with request.app.state.hh_lock:
        try:
            request.app.state.hh_real.configure(config)
        except HHError as exc:
            raise HTTPException(400, exc.reason) from exc
        reset_capabilities(db)
        audit(db, "hh_configure", "Настройки HH сохранены в DPAPI")
        db.commit()
    return {"configured": True}


@router.post("/hh/authorize")
async def hh_authorize(request: Request) -> dict[str, str]:
    async with request.app.state.hh_lock:
        try:
            url = request.app.state.hh_real.begin()
        except HHError as exc:
            raise HTTPException(400, exc.reason) from exc
    return {"url": url}


@router.get("/hh/callback")
async def hh_callback(request: Request, db: DB, state: str = "", code: str = "", error: str = "") -> RedirectResponse:
    async with request.app.state.hh_lock:
        try:
            if error:
                raise HHError(400, "Авторизация отменена")
            await request.app.state.hh_real.complete(state, code)
        except HHError:
            return RedirectResponse("/?hh=auth_failed", status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        reset_capabilities(db)
        audit(db, "hh_oauth", "Авторизация HH завершена; write по-прежнему запрещён")
        db.commit()
    return RedirectResponse("/?hh=connected", status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.post("/hh/probe")
async def hh_probe(request: Request, db: DB) -> dict[str, object]:
    async with request.app.state.hh_lock:
        try:
            return await probe_and_import(db, request.app.state.hh_real)
        except HHError as exc:
            if exc.status in {401, 403}:
                reset_capabilities(db)
            raise HTTPException(400 if exc.status < 500 else 503, exc.reason) from exc


@router.post("/hh/disconnect")
async def hh_disconnect(request: Request, db: DB) -> dict[str, bool]:
    async with request.app.state.hh_lock:
        request.app.state.hh_real.disconnect()
        reset_capabilities(db)
        audit(db, "hh_disconnect", "Локальные токены удалены")
        db.commit()
    return {"connected": False}


@router.get("/hh/imports")
def hh_imports(db: DB) -> list[dict[str, Any]]:
    return [{"kind": r.kind, "external_id": r.external_id, "payload": json.loads(r.payload), "provenance": r.provenance}
            for r in db.scalars(select(HHImportedRecord).order_by(HHImportedRecord.id).limit(100))]


@router.post("/hh/ui-profile-observation")
def hh_ui_profile(body: ProfileObservation, db: DB) -> dict[str, object]:
    record = record_profile_observation(db, body)
    return {"id": record.id, "source": "HH_UI_OBSERVED", "external_write": False}


@router.get("/hh/ui-history")
def hh_history(db: DB) -> list[dict[str, object]]:
    return observed_history(db)


@router.post("/hh/ui-history")
def hh_history_import(body: HistoryObservation, db: DB) -> dict[str, object]:
    return record_history(db, body)


class ModelTest(BaseModel):
    cloud: bool
    text: str = Field(min_length=1, max_length=1000)


class ModelTestResult(BaseModel):
    summary: str


@router.post("/chatgpt/test")
async def chatgpt_test(request: Request, db: DB) -> dict[str, object]:
    async with request.app.state.llm_lock:
        try:
            provider = await chatgpt_connection(request).provider()
            result = await run_model(db, provider, "chatgpt_connection_test_v1", ModelTestResult, {"text": "This is a CareerPilot connection test. Confirm success in Russian."}, frozenset({Provenance.USER_SUPPLIED}))
        except ModelError as exc:
            raise HTTPException(400, str(exc)) from exc
    return {"summary": result.summary, "usage": provider.usage}


@router.post("/llm/config")
def llm_config(request: Request, config: ProviderConfig, db: DB) -> dict[str, bool]:
    slot = "cloud" if config.cloud else "local_llm"
    serialized = config.model_dump(mode="json")
    serialized["api_key"] = config.api_key.get_secret_value()
    request.app.state.secret_store.put(slot, serialized)
    audit(db, "llm_configure", f"Настройки провайдера {slot} сохранены в DPAPI")
    db.commit()
    return {"configured": True}


@router.get("/llm/status")
def llm_status(request: Request) -> dict[str, object]:
    result: dict[str, object] = {}
    for slot in ("cloud", "local_llm"):
        config = request.app.state.secret_store.get(slot)
        result[slot] = {"configured": bool(config), "model": config.get("model") if config else None, "consent": config.get("consent", False) if config else False}
    return result


@router.post("/llm/test")
async def llm_test(request: Request, task: ModelTest, db: DB) -> dict[str, object]:
    slot = "cloud" if task.cloud else "local_llm"
    data = request.app.state.secret_store.get(slot)
    if not data:
        raise HTTPException(400, "Провайдер не настроен")
    provider = CompatibleLLMProvider(ProviderConfig.model_validate(data))
    try:
        async with request.app.state.llm_lock:
            result = await run_model(db, provider, "summarize_user_text_v1", ModelTestResult, {"text": task.text}, frozenset({Provenance.USER_SUPPLIED}))
    except ModelError as exc:
        audit(db, "llm_test", f"{slot}: запрос не завершён", "blocked")
        db.commit()
        raise HTTPException(400, str(exc)) from exc
    audit(db, "llm_test", f"{slot}: USER_SUPPLIED; {provider.usage}")
    db.commit()
    return {"summary": result.summary, "usage": provider.usage}
