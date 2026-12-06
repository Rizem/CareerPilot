from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.api.v1.agent import selected_provider
from app.api.v1.routes import DB
from app.db.models import Vacancy
from app.db.models_stage4 import (
    ActionOutbox,
    Application,
    ApplicationEvent,
    ApplicationPolicy,
    Approval,
    CoverLetter,
)
from app.integrations.llm.compatible import ModelError
from app.services.analytics import ManualEvent, record_manual_event
from app.services.applications import (
    PolicyInput,
    PrepareInput,
    approve,
    digest,
    event,
    get_policy,
    letter_block,
    letter_for,
    prepare,
    submit_dry_run,
)
from app.services.catalog import audit
from app.services.letter_generation import full_description
from app.services.manual_hh import observed_history
from app.services.pilot import ReviewedLetterBatch, ReviewedLetterInput, reviewed_letters
from app.services.pilot import letter as rag_letter
from app.services.writing_style import StyleFeedback, feedback, profile

router = APIRouter(prefix="/api/v1/applications", tags=["applications"])


def view(db: DB, row: Application) -> dict[str, object]:
    vacancy = db.get(Vacancy, row.vacancy_id)
    letter = letter_for(db, row.id)
    receipt = db.scalar(select(ActionOutbox).where(ActionOutbox.application_id == row.id).order_by(ActionOutbox.id.desc()).limit(1))
    return {"id": row.id, "vacancy_id": row.vacancy_id, "title": vacancy.title if vacancy else "—", "employer": vacancy.employer if vacancy else "—",
            "provider": row.provider, "resume_version_id": row.resume_version_id, "profile_id": row.profile_id, "technical_state": row.technical_state,
            "hh_state": row.hh_state, "letter": letter.content, "letter_fact_ids": letter.fact_ids, "letter_method": letter.prompt_version, "salary_snapshot": row.salary_snapshot, "receipt": receipt.receipt if receipt else None,
            "letter_block": letter_block(db, row, vacancy),
            "manual_url": f"https://hh.ru/vacancy/{vacancy.external_id}" if vacancy and vacancy.provider in {"hh", "hh_ui"} and vacancy.external_id.isdigit() else None,
            "events": [{"type": e.event_type, "source": e.source, "observed_at": e.observed_at.isoformat()} for e in db.scalars(select(ApplicationEvent).where(ApplicationEvent.application_id == row.id).order_by(ApplicationEvent.id))]}


@router.get("")
def list_applications(db: DB) -> list[dict[str, object]]:
    return [view(db, row) for row in db.scalars(select(Application).order_by(Application.id.desc()).limit(200))]


@router.get("/policy")
def policy(db: DB) -> PolicyInput:
    return get_policy(db)


@router.patch("/policy")
def set_policy(body: PolicyInput, db: DB) -> PolicyInput:
    row = db.get(ApplicationPolicy, 1)
    if row is None:
        db.add(ApplicationPolicy(id=1, **body.model_dump()))
    else:
        for key, value in body.model_dump().items():
            setattr(row, key, value)
    audit(db, "application_policy_update", "Изменены лимиты симуляции; live write запрещён")
    db.commit()
    return body


@router.post("/prepare")
def prepare_application(body: PrepareInput, db: DB) -> dict[str, object]:
    try:
        return view(db, prepare(db, body))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/reviewed-rag-letters")
def review_rag_letters(body: ReviewedLetterBatch, db: DB) -> dict[str, object]:
    try:
        return reviewed_letters(db, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get('/style-profile')
def style_profile(db: DB) -> dict[str, object]:
    return profile(db)


@router.post('/style-feedback')
def style_feedback(body: StyleFeedback, db: DB) -> dict[str, object]:
    try:
        app = db.get(Application, body.application_id)
        vacancy = db.get(Vacancy, app.vacancy_id) if app else None
        if vacancy is None or not full_description(vacancy):
            raise ValueError('Требуется полное описание вакансии')
        preview = reviewed_letters(db, ReviewedLetterBatch(items=[ReviewedLetterInput(application_id=body.application_id, fact_ids=body.fact_ids, focus='delivery', text=body.correction)]))
        result = feedback(db, body)
        if body.confirmed:
            app = db.get(Application, body.application_id)
            assert app is not None
            db.add(CoverLetter(application_id=app.id, content=body.correction.strip(), content_hash=digest(body.correction.strip()), fact_ids=body.fact_ids, prompt_version='owner_edited_style_v1'))
            for grant in db.scalars(select(Approval).where(Approval.application_id == app.id, Approval.status == 'granted')):
                grant.status = 'revoked'
            app.technical_state = 'ready_for_approval'
            event(db, app, 'owner_style_feedback', payload={'fact_ids': body.fact_ids, 'evidence_snapshot': {str(x['id']): x['value'] for x in preview['rows'][0]['evidence']}, 'analysis': result['analysis'], 'external_write': False})
            db.commit()
        return {**result, 'preview': preview['rows'][0]}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class HistoryRecordInput(BaseModel):
    vacancy_id: int
    resume_version_id: int
    event_date: date
    user_confirmed: Literal[True]


@router.post("/record-history")
def record_history_application(body: HistoryRecordInput, db: DB) -> dict[str, object]:
    vacancy = db.get(Vacancy, body.vacancy_id)
    if not vacancy or vacancy.provider not in {"hh", "hh_ui"} or not any(str(r["external_id"]) == vacancy.external_id for r in observed_history(db)):
        raise HTTPException(400, "Нет подтверждаемого наблюдения из истории HH")
    if body.event_date > date.today():
        raise HTTPException(400, "Дата не может быть в будущем")
    try:
        row = prepare(db, PrepareInput(vacancy_id=body.vacancy_id, resume_version_id=body.resume_version_id), history_only=True)
        if row.resume_version_id != body.resume_version_id:
            raise ValueError("Для записи уже выбрана другая версия резюме")
        record_manual_event(db, row, ManualEvent(kind="submitted", event_date=body.event_date, user_confirmed=True))
        return view(db, row)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{application_id}/approve")
def approve_application(application_id: int, db: DB) -> dict[str, object]:
    row = db.get(Application, application_id)
    if row is None:
        raise HTTPException(404, "Отклик не найден")
    try:
        grant = approve(db, row)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"approval_id": grant.id, "expires_at": grant.expires_at.isoformat()}


@router.post("/{application_id}/rag-letter")
async def personalize_letter(application_id: int, request: Request, db: DB) -> dict[str, object]:
    row = db.get(Application, application_id)
    if row is None:
        raise HTTPException(404, "Черновик не найден")
    async with request.app.state.llm_lock:
        provider = selected_provider(request, "local")
        if provider is None:
            raise HTTPException(400, "Настройте локальную LLM")
        try:
            return await rag_letter(db, provider, row)
        except (ModelError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc


class SubmitInput(BaseModel):
    approval_id: int


@router.post("/{application_id}/submit")
def submit(application_id: int, body: SubmitInput, db: DB) -> dict[str, object]:
    row = db.get(Application, application_id)
    if row is None:
        raise HTTPException(404, "Отклик не найден")
    try:
        return submit_dry_run(db, row, body.approval_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{application_id}/cancel")
def cancel(application_id: int, db: DB) -> dict[str, object]:
    row = db.get(Application, application_id)
    if row is None or row.technical_state not in {"ready_for_approval", "approved", "needs_user", "rag_pending"}:
        raise HTTPException(409, "Отклик не может быть отменён")
    row.technical_state = "cancelled"
    event(db, row, "cancelled")
    db.commit()
    return {"state": row.technical_state}
