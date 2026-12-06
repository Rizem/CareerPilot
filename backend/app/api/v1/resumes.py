import re
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.v1.integrations import chatgpt_connection
from app.api.v1.routes import DB
from app.db.models_stage3 import CareerFact, ProfileDocument, Resume, ResumeChange, ResumeVersion
from app.domain.enums import Provenance
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError, ProviderConfig
from app.services.applications import check_resume
from app.services.catalog import audit
from app.services.model_runs import run_model
from app.services.resumes import (
    FactInput,
    ResumeInput,
    add_fact,
    approve_change,
    confirm_fact,
    export_resume,
    import_document,
    propose,
    update_fact,
)

router = APIRouter(prefix="/api/v1", tags=["resumes"])


def fact_view(f: CareerFact) -> dict[str, object]:
    return {"id": f.id, "kind": f.kind, "value": f.value, "evidence": f.evidence, "confidence": f.confidence, "visibility": f.visibility, "provenance": f.provenance}


@router.get("/career-facts")
def facts(db: DB) -> list[dict[str, object]]:
    return [fact_view(f) for f in db.scalars(select(CareerFact).order_by(CareerFact.id))]


@router.post("/career-facts")
def new_fact(body: FactInput, db: DB) -> dict[str, object]:
    return fact_view(add_fact(db, body))


@router.post("/career-facts/{fact_id}/confirm")
def confirm(fact_id: int, db: DB) -> dict[str, object]:
    fact = db.get(CareerFact, fact_id)
    if fact is None:
        raise HTTPException(404, "Факт не найден")
    confirm_fact(db, fact)
    return fact_view(fact)


@router.patch("/career-facts/{fact_id}")
def change_fact(fact_id: int, body: FactInput, db: DB) -> dict[str, object]:
    fact = db.get(CareerFact, fact_id)
    if fact is None:
        raise HTTPException(404, "Факт не найден")
    effects = update_fact(db, fact, body)
    return {"fact": fact_view(fact), "affected_resume_ids": effects}


@router.post("/resumes/import")
async def import_resume(file: UploadFile, db: DB) -> dict[str, object]:
    try:
        record = import_document(db, file.filename or "document.txt", await file.read(10_000_001))
    except (ValueError, OSError, UnicodeError) as exc:
        raise HTTPException(400, "Не удалось импортировать документ") from exc
    return {"id": record.id, "name": record.name, "text": record.text, "status": "needs_confirmation"}


@router.get("/profile-documents")
def documents(db: DB) -> list[dict[str, object]]:
    return [{"id": d.id, "name": d.name, "text": d.text} for d in db.scalars(select(ProfileDocument).limit(50))]


class FamilyInput(BaseModel):
    family: str = Field(min_length=1, max_length=160)


@router.post("/resumes")
def new_family(body: FamilyInput, db: DB) -> dict[str, object]:
    resume = Resume(family=body.family)
    db.add(resume)
    db.flush()
    audit(db, "resume_family_create", f"Семейство {resume.id}")
    db.commit()
    return {"id": resume.id, "family": resume.family}


@router.get("/resumes")
def list_resumes(db: DB) -> list[dict[str, object]]:
    return [{"id": r.id, "family": r.family, "hh_resume_id": r.hh_resume_id,
             "versions": [{"id": v.id, "content": v.content, "content_hash": v.content_hash, "parent_id": v.parent_id} for v in db.scalars(select(ResumeVersion).where(ResumeVersion.resume_id == r.id).order_by(ResumeVersion.id.desc()))],
             "changes": [{"id": c.id, "diff": c.diff, "status": c.status} for c in db.scalars(select(ResumeChange).where(ResumeChange.resume_id == r.id).order_by(ResumeChange.id.desc()))]}
            for r in db.scalars(select(Resume).order_by(Resume.id))]


@router.post("/resumes/{resume_id}/propose-changes")
def propose_changes(resume_id: int, body: ResumeInput, db: DB) -> dict[str, object]:
    resume = db.get(Resume, resume_id)
    if resume is None:
        raise HTTPException(404, "Семейство не найдено")
    try:
        change = propose(db, resume, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"id": change.id, "diff": change.diff, "proposed": change.proposed}


class HHResumeLink(BaseModel):
    url: str = Field(max_length=500)
    version_id: int
    user_confirmed: Literal[True]


@router.post("/resumes/{resume_id}/link-hh")
def link_hh_resume(resume_id: int, body: HHResumeLink, db: DB) -> dict[str, object]:
    family, version = db.get(Resume, resume_id), db.get(ResumeVersion, body.version_id)
    if not family or not version or version.resume_id != family.id:
        raise HTTPException(404, "Выберите утверждённую локальную версию этого резюме")
    try:
        parsed = urlsplit(body.url)
        match = re.fullmatch(r"/resume/([A-Za-z0-9_-]{8,160})/?", parsed.path)
        if parsed.scheme != "https" or parsed.hostname != "hh.ru" or parsed.username or parsed.password or parsed.port not in (None, 443) or not match:
            raise ValueError("Введите обычную ссылку https://hh.ru/resume/…")
        check_resume(db, version)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    external_id = match.group(1)
    duplicate = db.scalar(select(Resume.id).where(Resume.hh_resume_id == external_id, Resume.id != family.id))
    if duplicate is not None:
        raise HTTPException(409, "Этот идентификатор уже привязан к другому семейству")
    family.hh_resume_id = external_id
    audit(db, "hh_resume_link", f"Владелец сверил локальную версию #{version.id} с HH; семейство #{family.id}. Проверка сайта не выполнялась.")
    db.commit()
    return {"id": family.id, "version_id": version.id, "linked": True, "source": "user_confirmed", "external_write": False}


class AISelection(BaseModel):
    fact_ids: list[int] = Field(min_length=1, max_length=30)


class AIDraftInput(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    cloud: bool = False
    chatgpt: bool = False
    own_material: bool = False


@router.post("/resumes/{resume_id}/propose-ai")
async def propose_ai(resume_id: int, body: AIDraftInput, request: Request, db: DB) -> dict[str, object]:
    resume = db.get(Resume, resume_id)
    if resume is None:
        raise HTTPException(404, "Семейство не найдено")
    facts = list(db.scalars(select(CareerFact).where(CareerFact.confidence == "confirmed", CareerFact.visibility == "public", CareerFact.provenance == "USER_SUPPLIED").limit(30)))
    if not facts:
        raise HTTPException(400, "Нет подтверждённых публичных фактов")
    slot = "chatgpt" if body.chatgpt else "cloud" if body.cloud else "local_llm"
    if body.chatgpt and not body.own_material:
        raise HTTPException(403, "Подтвердите, что заголовок содержит только собственные материалы")
    provider: CompatibleLLMProvider
    try:
        async with request.app.state.llm_lock:
            if body.chatgpt:
                provider = await chatgpt_connection(request).provider()
            else:
                data = request.app.state.secret_store.get(slot)
                if not data:
                    raise HTTPException(400, "Провайдер не настроен")
                provider = CompatibleLLMProvider(ProviderConfig.model_validate(data))
            selection = await run_model(db, provider, "select_relevant_fact_ids_for_resume_only_v1", AISelection, {"title": body.title, "facts": [{"id": f.id, "kind": f.kind, "value": f.value} for f in facts]}, frozenset({Provenance.USER_SUPPLIED}))
        if not set(selection.fact_ids) <= {f.id for f in facts}:
            raise ValueError("Модель предложила неизвестный факт")
        change = propose(db, resume, ResumeInput(title=body.title, fact_ids=selection.fact_ids))
    except (ModelError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    audit(db, "llm_resume_selection", f"{slot}, USER_SUPPLIED, {provider.usage}")
    db.commit()
    return {"id": change.id, "diff": change.diff, "proposed": change.proposed}


@router.post("/resume-changes/{change_id}/approve")
def approve(change_id: int, db: DB) -> dict[str, object]:
    change = db.get(ResumeChange, change_id)
    if change is None:
        raise HTTPException(404, "Предложение не найдено")
    try:
        version = approve_change(db, change)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"id": version.id, "content_hash": version.content_hash}


@router.post("/resume-changes/{change_id}/reject")
def reject(change_id: int, db: DB) -> dict[str, object]:
    change = db.get(ResumeChange, change_id)
    if change is None or change.status != "pending":
        raise HTTPException(409, "Предложение недоступно")
    change.status = "rejected"
    audit(db, "resume_reject", f"Отклонено предложение {change.id}")
    db.commit()
    return {"status": change.status}


@router.get("/resume-versions/{version_id}/export")
def export(version_id: int, db: DB, fmt: Literal["docx", "pdf", "json", "md"] = "docx") -> Response:
    version = db.get(ResumeVersion, version_id)
    if version is None:
        raise HTTPException(404, "Версия не найдена")
    try:
        content, media = export_resume(version, fmt)
    except (OSError, ImportError, ValueError) as exc:
        raise HTTPException(503, "Экспорт недоступен, проверьте зависимости и шрифт") from exc
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="resume-{version_id}.{fmt}"'})
