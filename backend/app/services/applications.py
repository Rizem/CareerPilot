import hashlib
import json
from datetime import timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.core.policies import authorize_external_write
from app.db.models import Account, Vacancy, utc_now
from app.db.models_stage2 import SearchProfile, VacancyEvaluation
from app.db.models_stage3 import CareerFact, ResumeVersion
from app.db.models_stage4 import (
    ActionOutbox,
    Application,
    ApplicationEvent,
    ApplicationPolicy,
    Approval,
    CoverLetter,
)
from app.services.catalog import audit
from app.services.manual_hh import observed_history
from app.services.resumes import ResumeInput, build_content
from app.services.vacancy_preferences import preference_reason
from app.services.writing_style import lint

UTC = timezone.utc  # noqa: UP017 - diagnostic compatibility with Python 3.10


class PrepareInput(BaseModel):
    vacancy_id: int
    resume_version_id: int
    profile_id: int | None = None
    style: Literal["short", "medium", "full"] = "short"


class PolicyInput(BaseModel):
    daily: int = Field(default=10, ge=0, le=100)
    weekly: int = Field(default=50, ge=0, le=500)
    per_company: int = Field(default=3, ge=0, le=100)
    no_salary_percent: int = Field(default=30, ge=0, le=100)


def get_policy(db: Session) -> PolicyInput:
    row = db.get(ApplicationPolicy, 1)
    return PolicyInput(daily=row.daily, weekly=row.weekly, per_company=row.per_company, no_salary_percent=row.no_salary_percent) if row else PolicyInput()


def check_simulation_limits(db: Session, application: Application, vacancy: Vacancy, account: Account) -> None:
    # Simulation counters are deliberately separate from confirmed HH actions.
    policy = get_policy(db)
    zone = ZoneInfo(account.timezone)
    today = utc_now().astimezone(zone).date()
    week = today - timedelta(days=today.weekday())
    daily = weekly = company = hidden = 0
    records = db.execute(select(ActionOutbox, Application, Vacancy).join(Application, ActionOutbox.application_id == Application.id).join(Vacancy, Application.vacancy_id == Vacancy.id).where(ActionOutbox.status == "simulated", Application.provider == application.provider))
    for receipt, prior, previous_vacancy in records:
        day = receipt.created_at.replace(tzinfo=UTC).astimezone(zone).date()
        if day >= week:
            weekly += 1
        if day == today:
            daily += 1
            company += previous_vacancy.employer == vacancy.employer
            hidden += prior.salary_snapshot.get("visibility") == "missing"
    if daily >= policy.daily or weekly >= policy.weekly or company >= policy.per_company:
        raise ValueError("Достигнут лимит симуляции")
    if vacancy.salary_visibility == "missing" and hidden >= policy.daily * policy.no_salary_percent // 100:
        raise ValueError("Достигнута квота симуляции вакансий без зарплаты")


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def event(db: Session, application: Application, kind: str, source: str = "local", payload: dict[str, object] | None = None) -> None:
    db.add(ApplicationEvent(application_id=application.id, event_type=kind, source=source, payload=payload or {}))
    audit(db, f"application_{kind}", f"Отклик #{application.id}; {source}")


def check_resume(db: Session, version: ResumeVersion) -> None:
    content = build_content(db, ResumeInput.model_validate({"title": version.content["title"], "fact_ids": version.content["fact_ids"]}))
    if content != version.content:
        raise ValueError("Факты версии устарели; требуется обновить резюме")


def letter_for(db: Session, application_id: int) -> CoverLetter:
    letter = db.scalar(select(CoverLetter).where(CoverLetter.application_id == application_id).order_by(CoverLetter.id.desc()).limit(1))
    if letter is None:
        raise ValueError("Нет сопроводительного")
    return letter


def prepare(db: Session, body: PrepareInput, *, history_only: bool = False) -> Application:
    vacancy = db.get(Vacancy, body.vacancy_id)
    version = db.get(ResumeVersion, body.resume_version_id)
    if vacancy is None or vacancy.archived or version is None:
        raise ValueError("Вакансия или резюме недоступны")
    if not history_only and (reason := preference_reason(vacancy)):
        raise ValueError(reason)
    check_resume(db, version)
    sources = ("hh", "hh_ui") if vacancy.provider in {"hh", "hh_ui"} else (vacancy.provider,)
    duplicate = db.scalar(select(Application).where(Application.account_id == 1, Application.provider.in_(sources), Application.external_vacancy_id == vacancy.external_id))
    if duplicate is not None:
        return duplicate
    if vacancy.provider in {"hh", "hh_ui"} and any(str(r["external_id"]) == vacancy.external_id for r in observed_history(db)) and not history_only:
        raise ValueError("Отклик уже виден в истории HH. Для аналитики зафиксируйте его как прошлое событие, не создавайте повторный отклик.")
    estimate = None
    if body.profile_id is not None:
        profile = db.get(SearchProfile, body.profile_id)
        if profile is None or not profile.enabled:
            raise ValueError("Профиль недоступен")
        evaluation = db.scalar(select(VacancyEvaluation).where(VacancyEvaluation.profile_id == profile.id, VacancyEvaluation.vacancy_id == vacancy.id))
        if evaluation and evaluation.result.get("hard_stops"):
            raise ValueError("Вакансия не прошла стоп-условия")
        estimate = evaluation.result.get("salary_estimate") if evaluation else None
    stmt = insert(Application).values(account_id=1, vacancy_id=vacancy.id, provider=vacancy.provider, external_vacancy_id=vacancy.external_id,
                              resume_version_id=version.id, profile_id=body.profile_id, resume_hash=version.content_hash, technical_state="ready_for_approval", created_at=utc_now(),
                              salary_snapshot={"visibility": vacancy.salary_visibility, "from_net": vacancy.salary_from_net, "to_net": vacancy.salary_to_net, "estimate": estimate, "vacancy_hash": vacancy.content_hash})
    inserted_id = db.execute(stmt.on_conflict_do_nothing(index_elements=["account_id", "provider", "external_vacancy_id"]).returning(Application.id)).scalar_one_or_none()
    if inserted_id is None:
        duplicate = db.scalar(select(Application).where(Application.account_id == 1, Application.provider == vacancy.provider, Application.external_vacancy_id == vacancy.external_id))
        assert duplicate is not None
        return duplicate
    application = db.get(Application, inserted_id)
    assert application is not None
    facts = version.content["facts"]
    assert isinstance(facts, list)
    count = {"short": 2, "medium": 4, "full": 8}[body.style]
    selected = facts[:count]
    letter = "Здравствуйте!\n\nМеня заинтересовала позиция «" + vacancy.title + "».\n" + "\n".join(str(fact["value"]) for fact in selected) + "\n\nБуду рад обсудить задачу и возможный вклад."
    if vacancy.provider in {"hh", "hh_ui"} and not history_only:
        application.technical_state = "rag_pending"
        letter = "Требуется персонализированное письмо на основе RAG и профиля стиля."
        selected = []
    db.add(CoverLetter(application_id=application.id, content=letter, content_hash=digest(letter), fact_ids=[fact["id"] for fact in selected]))
    event(db, application, "draft_prepared")
    db.commit()
    return application


def action_hash(db: Session, application: Application) -> str:
    letter = letter_for(db, application.id)
    return digest({"id": application.id, "vacancy": application.external_vacancy_id, "resume_hash": application.resume_hash, "letter_hash": letter.content_hash, "salary_snapshot": application.salary_snapshot})


def letter_block(db: Session, application: Application, vacancy: Vacancy | None) -> str | None:
    if vacancy is None or vacancy.archived:
        return "Вакансия недоступна"
    if reason := preference_reason(vacancy):
        return reason
    if vacancy.provider in {"hh", "hh_ui"}:
        latest = letter_for(db, application.id)
        if len(vacancy.description.strip()) < 250:
            return "Требуется полный текст вакансии"
        if latest.prompt_version not in {"style_rag_v1", "pilot_curated_rag_v2", "owner_edited_style_v1"} or lint(latest.content)["issues"]:
            return "Требуется индивидуальное письмо по профилю стиля"
        evidence_event = db.scalar(select(ApplicationEvent).where(ApplicationEvent.application_id == application.id, ApplicationEvent.event_type.in_(['rag_draft_prepared', 'reviewed_rag_draft_prepared', 'owner_style_feedback'])).order_by(ApplicationEvent.id.desc()).limit(1))
        snapshot = evidence_event.payload.get('evidence_snapshot') if evidence_event else None
        if not isinstance(snapshot, dict) or not latest.fact_ids:
            return "Требуется заново проверить основания письма"
        for fid in latest.fact_ids:
            fact = db.get(CareerFact, fid)
            if not fact or fact.visibility != 'public' or fact.provenance != 'USER_SUPPLIED' or fact.confidence != 'confirmed' or fact.confirmed_at is None or snapshot.get(str(fid)) != fact.value:
                return "Факты письма изменились; требуется повторная проверка"
    return None


def approve(db: Session, application: Application) -> Approval:
    if application.technical_state not in {"ready_for_approval", "approved"}:
        raise ValueError("Отклик не готов к утверждению")
    vacancy, version = db.get(Vacancy, application.vacancy_id), db.get(ResumeVersion, application.resume_version_id)
    if vacancy is None or vacancy.archived or vacancy.content_hash != application.salary_snapshot.get("vacancy_hash") or version is None:
        raise ValueError("Исходные данные изменились; проверьте черновик")
    if reason := letter_block(db, application, vacancy):
        raise ValueError(reason)
    check_resume(db, version)
    for existing in db.scalars(select(Approval).where(Approval.application_id == application.id, Approval.status == "granted")):
        existing.status = "revoked"
    approval = Approval(application_id=application.id, action_hash=action_hash(db, application), expires_at=utc_now() + timedelta(hours=1))
    application.technical_state = "approved"
    db.add(approval)
    db.flush()
    event(db, application, "approved")
    db.commit()
    return approval


def submit_dry_run(db: Session, application: Application, approval_id: int) -> dict[str, object]:
    key = f"application:{application.id}:dryrun"
    existing = db.scalar(select(ActionOutbox).where(ActionOutbox.operation_key == key))
    if existing is not None:
        if approval_id != existing.receipt.get("approval_id"):
            raise ValueError("Неверное согласование")
        return existing.receipt
    account = db.get(Account, 1)
    approval = db.get(Approval, approval_id)
    if account is None or account.paused:
        raise ValueError("Глобальная пауза")
    if application.technical_state != "approved" or approval is None or approval.application_id != application.id or approval.status != "granted":
        raise ValueError("Требуется действующее согласование")
    if approval.expires_at.replace(tzinfo=UTC) < utc_now() or approval.action_hash != action_hash(db, application):
        raise ValueError("Согласование истекло или черновик изменился")
    vacancy, version = db.get(Vacancy, application.vacancy_id), db.get(ResumeVersion, application.resume_version_id)
    if vacancy is None or vacancy.archived or vacancy.content_hash != application.salary_snapshot.get("vacancy_hash") or version is None:
        raise ValueError("Исходные данные изменились; необходимо пересмотреть черновик")
    if reason := letter_block(db, application, vacancy):
        raise ValueError(reason)
    check_resume(db, version)
    if application.profile_id is not None:
        profile = db.get(SearchProfile, application.profile_id)
        if profile is None or not profile.enabled:
            raise ValueError("Профиль отключён")
        if vacancy.salary_to_net is not None and vacancy.salary_to_net < int(str(profile.config["salary_net_min"])):
            raise ValueError("Ниже текущего зарплатного минимума")
    decision = authorize_external_write(dry_run=True, paused=account.paused)
    if decision.permitted:
        raise AssertionError("Dry run policy must deny external write")
    check_simulation_limits(db, application, vacancy, account)
    receipt = {"status": "simulated", "external_write": False, "approval_id": approval.id, "reason": decision.reason, "manual_url": f"https://hh.ru/vacancy/{vacancy.external_id}" if vacancy.provider in {"hh", "hh_ui"} and vacancy.external_id.isdigit() else None}
    stmt = insert(ActionOutbox).values(application_id=application.id, operation_key=key, payload_hash=approval.action_hash, status="simulated", receipt=receipt, created_at=utc_now())
    inserted = db.execute(stmt.on_conflict_do_nothing(index_elements=["operation_key"]).returning(ActionOutbox.id)).scalar_one_or_none()
    if inserted is None:
        existing = db.scalar(select(ActionOutbox).where(ActionOutbox.operation_key == key))
        assert existing is not None
        if existing.receipt.get("approval_id") != approval_id:
            raise ValueError("Неверное согласование")
        return existing.receipt
    approval.status = "consumed"
    application.technical_state = "needs_user"
    event(db, application, "dry_run", payload={"external_write": False})
    db.commit()
    return receipt
