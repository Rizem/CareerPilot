import csv
import io
import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select

from app.api.v1.integrations import chatgpt_connection
from app.api.v1.routes import DB
from app.db.models import Account, Vacancy, utc_now
from app.db.models_agent import AgentRun, KnowledgeQuestion
from app.db.models_stage1 import HHImportedRecord
from app.db.models_stage2 import SearchProfile
from app.db.models_stage3 import CareerFact, Resume, ResumeChange, ResumeVersion
from app.db.models_stage4 import Application
from app.db.models_stage6 import Conversation
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError, ProviderConfig
from app.services.agent import (
    AnswerInput,
    GroundedOutput,
    QuestionInput,
    add_question,
    analyze,
    answer_question,
    context,
    question_view,
    retrieve,
    run_view,
    terms,
)
from app.services.catalog import audit
from app.services.manual_hh import ManualVacancyInput, import_vacancy, observed_history
from app.services.pilot import (
    PilotBatchStep,
    PilotPrepare,
    pilot_batch_step,
    pilot_plan,
    prepare_pilot,
)
from app.services.search import ProfileConfig, evaluate

router = APIRouter(prefix="/api/v1/agent", tags=["career agent"])


class RetrievalInput(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    top_k: int = Field(default=8, ge=1, le=20)


class AskInput(RetrievalInput):
    provider: Literal["rules", "local", "cloud", "chatgpt"] = "local"
    own_material: bool = False


class AssessInput(BaseModel):
    profile_id: int
    provider: Literal["rules", "local"] = "local"


class TriageInput(BaseModel):
    profile_id: int
    limit: int = Field(default=30, ge=1, le=100)


@router.post("/triage")
def triage(body: TriageInput, db: DB) -> dict[str, object]:
    check_pause(db)
    profile = db.get(SearchProfile, body.profile_id)
    if not profile or not profile.enabled:
        raise HTTPException(404, "Активный профиль не найден")
    cfg = ProfileConfig.model_validate(profile.config)
    vacancies = list(db.scalars(select(Vacancy).where(Vacancy.provenance != "DEMO", Vacancy.archived.is_(False)).order_by(Vacancy.id.desc()).limit(1000)))
    prior = {(a.provider if a.provider not in {"hh", "hh_ui"} else "hh", a.external_vacancy_id) for a in db.scalars(select(Application).where(Application.technical_state == "manual_recorded"))}
    prior.update(("hh", str(row["external_id"])) for row in observed_history(db))
    ranked = []
    families = list(db.scalars(select(Resume).where(Resume.active.is_(True))))
    approved_families = {v.resume_id for v in db.scalars(select(ResumeVersion))}
    for v in vacancies:
        result = evaluate(v, cfg, vacancies)
        query = f"{v.title} {v.description[:1600]}"
        hits = retrieve(db, query)
        matched: set[str] = set()
        for hit in hits:
            matches = hit.get("matched")
            if isinstance(matches, list):
                matched.update(str(word) for word in matches)
        words = terms(query)
        coverage = round(100 * len(matched & words) / max(1, len(words))) if words else None
        result["evidence_coverage"] = coverage
        result["evidence_fact_ids"] = [h["id"] for h in hits]
        result["evidence_count"] = len(hits)
        result["career_score"] = coverage
        result["priority_score"] = round(int(str(result["fit_score"])) * .7 + (coverage or 0) * .3)
        result["priority_note"] = "70% совпадение со стратегией + 30% лексическое покрытие подтверждёнными фактами; не вероятность приглашения"
        result["recommendation"] = None
        if families:
            target = terms(v.title + " " + profile.name)
            best = max(families, key=lambda family: (len(terms(family.family) & target), family.id in approved_families))
            overlap = terms(best.family) & target
            if overlap:
                result["recommendation"] = {"resume_id": best.id, "family": best.family, "approved_version_available": best.id in approved_families, "method": "title_overlap"}
        seen = (v.provider if v.provider not in {"hh", "hh_ui"} else "hh", v.external_id) in prior
        if seen:
            result["decision"] = "skip"
            result["prior_application"] = True
        ranked.append({"vacancy_id": v.id, "title": v.title, "employer": v.employer, "url": f"https://hh.ru/vacancy/{v.external_id}" if v.provider in {"hh", "hh_ui"} and v.external_id.isdigit() else None, **result})
    priority = {"apply": 3, "favorite": 2, "research": 1, "skip": 0}
    ranked.sort(key=lambda r: (priority.get(str(r["decision"]), 0), int(str(r["priority_score"]))), reverse=True)
    return {"profile_id": profile.id, "total": len(ranked), "rows": ranked[:body.limit], "external_write": False, "method": "grounded_prioritization_v2"}


class IntakeInput(BaseModel):
    items: list[ManualVacancyInput] = Field(default_factory=list, max_length=200)
    csv_text: str | None = Field(default=None, max_length=500000)
    confirm: bool = False


class MemoryConsent(BaseModel):
    public_facts_enabled: bool


@router.get("/mcp-consent")
def mcp_consent(request: Request) -> dict[str, bool]:
    consent = request.app.state.secret_store.get("agent_mcp") or {}
    return {"public_facts_enabled": consent.get("public_facts_enabled") is True}


@router.post("/mcp-consent")
def set_mcp_consent(body: MemoryConsent, request: Request, db: DB) -> dict[str, bool]:
    request.app.state.secret_store.put("agent_mcp", body.model_dump())
    audit(db, "mcp_public_memory_consent", f"Разрешение публичных собственных фактов: {body.public_facts_enabled}")
    db.commit()
    return body.model_dump()


@router.post("/mcp-memory")
def mcp_memory(body: RetrievalInput, request: Request, db: DB) -> dict[str, object]:
    if not mcp_consent(request)["public_facts_enabled"]:
        raise HTTPException(403, "Владелец не разрешил передачу публичных фактов MCP-клиенту")
    return {"evidence": [{k: h[k] for k in ("id", "kind", "value", "provenance")} for h in retrieve(db, body.query, min(body.top_k, 8), public_only=True)], "external_write": False}


def selected_provider(request: Request, mode: str) -> CompatibleLLMProvider | None:
    if mode == "rules":
        return None
    slot = "cloud" if mode == "cloud" else "local_llm"
    raw = request.app.state.secret_store.get(slot)
    if not raw:
        if mode == "cloud":
            raise HTTPException(400, "Облачный провайдер не настроен")
        return None
    cfg = ProviderConfig.model_validate(raw)
    if cfg.cloud != (mode == "cloud") or (cfg.cloud and not cfg.consent):
        raise HTTPException(403, "Маршрутизация модели запрещена")
    return CompatibleLLMProvider(cfg)


@router.get("/dashboard")
def dashboard(db: DB) -> dict[str, object]:
    return {"questions_open": db.scalar(select(func.count()).select_from(KnowledgeQuestion).where(KnowledgeQuestion.status == "open")),
            "questions_answered": db.scalar(select(func.count()).select_from(KnowledgeQuestion).where(KnowledgeQuestion.status == "answered")),
            "confirmed_facts": db.scalar(select(func.count()).select_from(CareerFact).where(CareerFact.confidence == "confirmed")),
            "unconfirmed_facts": db.scalar(select(func.count()).select_from(CareerFact).where(CareerFact.confidence != "confirmed")),
            "real_vacancies": db.scalar(select(func.count()).select_from(Vacancy).where(Vacancy.provenance != "DEMO")),
            "drafts": db.scalar(select(func.count()).select_from(Application).where(Application.technical_state.in_(["ready_for_approval", "approved", "needs_user"]))),
            "conversations": db.scalar(select(func.count()).select_from(Conversation)), "external_write": False, "browser_mode": "interactive_only"}


@router.get("/pilot-status")
def pilot_status(request: Request, db: DB) -> dict[str, object]:
    snapshot = db.scalar(select(HHImportedRecord).where(HHImportedRecord.kind == "ui_profile_snapshot").order_by(HHImportedRecord.synced_at.desc()).limit(1))
    observation = json.loads(snapshot.payload) if snapshot else {}
    families = [{"id": r.id, "family": r.family, "hh_resume_id": r.hh_resume_id,
                 "approved_versions": db.scalar(select(func.count()).select_from(ResumeVersion).where(ResumeVersion.resume_id == r.id)),
                 "pending_changes": db.scalar(select(func.count()).select_from(ResumeChange).where(ResumeChange.resume_id == r.id, ResumeChange.status == "pending"))}
                for r in db.scalars(select(Resume).where(Resume.active.is_(True)))]
    chat = chatgpt_connection(request).status()
    return {"hh_observed_at": observation.get("observed_at"), "hh_titles": [x.get("title") for x in observation.get("resumes", [])],
            "families": families, "chatgpt_connected": chat["connected"], "chatgpt_model": chat["model"], "chatgpt_consent": chat["consent"],
            "chatgpt_error": chat.get("last_error"), "local_configured": bool(request.app.state.secret_store.get("local_llm")),
            "browser_mode": "interactive_only", "external_write": False}


@router.get("/pilot-plan")
def pilot_queue(db: DB) -> dict[str, object]:
    return pilot_plan(db)


@router.post("/pilot-prepare")
async def pilot_prepare(body: PilotPrepare, request: Request, db: DB) -> dict[str, object]:
    check_pause(db)
    async with request.app.state.llm_lock:
        provider = selected_provider(request, "local")
        if provider is None:
            raise HTTPException(400, "Настройте локальную LLM")
        try:
            return await prepare_pilot(db, provider, body)
        except (ModelError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc


@router.post("/pilot-batch-step")
async def batch_step(body: PilotBatchStep, request: Request, db: DB) -> dict[str, object]:
    check_pause(db)
    async with request.app.state.llm_lock:
        provider = selected_provider(request, "local")
        if provider is None:
            raise HTTPException(400, "Настройте локальную LLM")
        return await pilot_batch_step(db, provider, body)


@router.get("/questions")
def questions(db: DB) -> list[dict[str, object]]:
    return [question_view(q) for q in db.scalars(select(KnowledgeQuestion).order_by(KnowledgeQuestion.id.desc()).limit(300))]


@router.post("/questions")
def question(body: QuestionInput, db: DB) -> dict[str, object]:
    try:
        q = add_question(db, body)
        db.commit()
        return question_view(q)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/questions/{question_id}/answer")
def answer(question_id: int, body: AnswerInput, db: DB) -> dict[str, object]:
    q = db.get(KnowledgeQuestion, question_id)
    if q is None:
        raise HTTPException(404, "Вопрос не найден")
    try:
        fact = answer_question(db, q, body)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"question_id": q.id, "fact_id": fact.id, "status": "answered", "visibility": fact.visibility}


@router.post("/questions/{question_id}/defer")
def defer(question_id: int, db: DB) -> dict[str, object]:
    q = db.get(KnowledgeQuestion, question_id)
    if not q or q.status == "answered":
        raise HTTPException(409, "Вопрос не найден или отвечен")
    q.status, q.updated_at = "deferred", utc_now()
    audit(db, "agent_question_defer", f"Вопрос #{q.id}")
    db.commit()
    return question_view(q)


@router.post("/retrieve")
def retrieval(body: RetrievalInput, db: DB) -> dict[str, object]:
    return {"evidence": retrieve(db, body.query, body.top_k), "method": "lexical_prefix_v1"}


class WorkPrepare(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    own_material: Literal[True]


class WorkResult(WorkPrepare):
    context_hash: str = Field(min_length=64, max_length=64)
    output: GroundedOutput
    reviewed: Literal[True]


@router.post("/work/prepare")
def work_prepare(body: WorkPrepare, db: DB) -> dict[str, object]:
    check_pause(db)
    hits, signature = context(db, body.query, None, None, public_only=True)
    # Export only confirmed, public, user-owned facts. No vacancy, messages, hidden data or credentials.
    return {"query": body.query, "context_hash": signature, "own_material": True, "facts": [
        {k: hit[k] for k in ("id", "kind", "value")} for hit in hits],
        "instruction": "Подготовь JSON с query, context_hash, output: summary, fact_ids, risks, missing_questions (topic,question,reason), career_fit=null. Пользователь проверит ответ перед импортом. Используй только перечисленные факты; ничего не отправляй и не выдумывай. Это текстовая подсказка, не выполнение действий.",
        "external_write": False}


@router.post("/work/import")
def work_import(body: WorkResult, db: DB) -> dict[str, object]:
    check_pause(db)
    hits, signature = context(db, body.query, None, None, public_only=True)
    if signature != body.context_hash:
        raise HTTPException(409, "Контекст изменился; сформируйте новый пакет")
    if not set(body.output.fact_ids).issubset({int(str(h["id"])) for h in hits}):
        raise HTTPException(422, "Результат ссылается на факт вне разрешённого контекста")
    output = body.output.model_dump()
    output["career_fit"] = None
    question_ids = []
    for gap in body.output.missing_questions:
        try:
            question_ids.append(add_question(db, QuestionInput(**gap.model_dump()), source="work").id)
        except ValueError:
            continue
    result = {**output, "question_ids": sorted(set(question_ids)), "ranking": None, "warning": "Импорт ответа интерактивного агента; модель не проверена API. Рекомендации требуют просмотра.", "external_write": False, "advisory": True, "public_only": True}
    old = db.scalar(select(AgentRun).where(AgentRun.provider == "work", AgentRun.context_hash == signature, AgentRun.query == body.query).order_by(AgentRun.id.desc()))
    if old and old.result == result:
        return run_view(db, old)
    record = AgentRun(query=body.query, provider="work", model="ChatGPT / Work (интерактивный импорт)", evidence=hits, context_hash=signature, result=result)
    db.add(record)
    db.flush()
    audit(db, "work_import", f"Интерактивный ответ #{record.id}; проверенные ссылки на факты, внешних записей нет")
    db.commit()
    return run_view(db, record)


def check_pause(db: DB) -> None:
    account = db.get(Account, 1)
    if account and account.paused:
        raise HTTPException(409, "Включена глобальная пауза")


@router.post("/ask")
async def ask(body: AskInput, request: Request, db: DB) -> dict[str, object]:
    check_pause(db)
    if body.provider in {"cloud", "chatgpt"} and not body.own_material:
        raise HTTPException(403, "Cloud допускает только явно подтверждённый собственный материал")
    try:
        async with request.app.state.llm_lock:
            provider = await chatgpt_connection(request).provider() if body.provider == "chatgpt" else selected_provider(request, body.provider)
            return run_view(db, await analyze(db, body.query, provider))
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/assess/{vacancy_id}")
async def assess(vacancy_id: int, body: AssessInput, request: Request, db: DB) -> dict[str, object]:
    check_pause(db)
    vacancy, profile = db.get(Vacancy, vacancy_id), db.get(SearchProfile, body.profile_id)
    if not vacancy or not profile or not profile.enabled:
        raise HTTPException(404, "Вакансия или активный профиль не найден")
    provider = selected_provider(request, body.provider)
    query = f"{vacancy.title} {vacancy.description[:1600]} {profile.name}"
    async with request.app.state.llm_lock:
        return run_view(db, await analyze(db, query, provider, vacancy=vacancy, profile=profile))


@router.get("/runs")
def runs(db: DB) -> list[dict[str, object]]:
    return [run_view(db, r) for r in db.scalars(select(AgentRun).order_by(AgentRun.id.desc()).limit(50))]


@router.post("/intake")
def intake(body: IntakeInput, db: DB) -> dict[str, object]:
    items = body.items
    if body.csv_text is not None:
        if items:
            raise HTTPException(400, "Передайте либо JSON, либо CSV")
        try:
            reader = csv.DictReader(io.StringIO(body.csv_text.lstrip("\ufeff")))
            if not reader.fieldnames or not {"url", "title", "employer"}.issubset(reader.fieldnames):
                raise ValueError("CSV требует колонки url,title,employer")
            for row_number, row in enumerate(reader, 2):
                if row_number > 201:
                    raise ValueError("Не более 200 строк")
                clean = {k: v for k, v in row.items() if k in ManualVacancyInput.model_fields and v not in (None, "")}
                try:
                    items.append(ManualVacancyInput.model_validate(clean))
                except ValidationError as exc:
                    raise ValueError(f"Некорректная строка CSV #{row_number}") from exc
        except (ValueError, csv.Error) as exc:
            raise HTTPException(422, str(exc)) from exc
    if not items:
        raise HTTPException(422, "Пакет пуст")
    results: list[dict[str, object]] = []
    seen: set[str] = set()
    for item in items:
        key = item.vacancy_id()
        if key in seen:
            results.append({"external_id": key, "status": "duplicate_in_batch"})
            continue
        seen.add(key)
        existing = db.scalar(select(Vacancy).where(Vacancy.provider == "hh_ui", Vacancy.external_id == key))
        if existing:
            # Preserve richer fields when an incoming observation lacks them.
            if not item.description and existing.description:
                item.description = existing.description
            if item.format == "unknown" and existing.remote_known:
                item.format = "remote" if existing.remote else "onsite"
            if item.salary_visibility == "unknown" and existing.salary_visibility in {"published", "missing"}:
                item.salary_visibility = existing.salary_visibility  # type: ignore[assignment]
                item.salary_from_net, item.salary_to_net = existing.salary_from_net, existing.salary_to_net
                item.salary_text = str((existing.salary_raw or {}).get("text", ""))
        entry: dict[str, object] = {"external_id": key, "title": item.title, "employer": item.employer, "status": "existing" if existing else "new"}
        if body.confirm:
            vacancy = import_vacancy(db, item, commit=False)
            entry["vacancy_id"] = vacancy.id
        results.append(entry)
    if body.confirm:
        db.commit()
    return {"rows": results, "items": [item.model_dump(mode="json") for item in items] if not body.confirm else [], "committed": body.confirm, "external_write": False}
