import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Account, AuditLog, Capability, Vacancy, VacancySnapshot, utc_now
from app.domain.enums import CapabilityStatus
from app.domain.schemas import MockScore
from app.integrations.hh.client import HHClient
from app.integrations.llm.provider import LLMProvider

CAPABILITIES = {
    "search_vacancies": "Локальный демонстрационный каталог",
    "vacancy_details": "Локальная карточка",
    "employer_details": "Сведения из доступной вакансии",
    "list_resumes": "Локальный импорт (этап 3)",
    "list_negotiations": "Ручной импорт (этап 5)",
    "list_favorites": "Локальные закладки",
    "write_favorites": "Локальные закладки",
    "apply": "Подготовка и ручное действие (этап 4)",
    "read_chats": "Ручной просмотр на hh.ru",
    "send_message": "Ручной черновик (этап 6)",
    "write_resume": "Локальный экспорт (этап 3)",
    "raise_resume": "Ручное действие на hh.ru",
}


def audit(db: Session, action: str, reason: str, decision: str = "local") -> None:
    db.add(AuditLog(action=action, reason=reason, decision=decision))


def initialize(db: Session, timezone: str) -> None:
    if db.get(Account, 1) is None:
        db.add(Account(id=1, timezone=timezone, paused=False))
    for feature, fallback in CAPABILITIES.items():
        if db.get(Capability, feature) is None:
            db.add(Capability(feature=feature, status=CapabilityStatus.UNTESTED.value,
                              enabled=False, fallback=fallback))
    db.commit()


async def refresh_demo(db: Session, hh: HHClient, llm: LLMProvider) -> int:
    items = await hh.search_vacancies()
    for item in items:
        payload = item.model_dump_json()
        content_hash = hashlib.sha256(payload.encode()).hexdigest()
        vacancy = db.scalar(select(Vacancy).where(Vacancy.provider == "mock", Vacancy.external_id == item.external_id))
        if vacancy is None:
            vacancy = Vacancy(provider="mock", **item.model_dump(mode="json"), content_hash=content_hash)
            db.add(vacancy)
            db.flush()
        elif vacancy.content_hash != content_hash:
            for key, value in item.model_dump(mode="json").items():
                setattr(vacancy, key, value)
            vacancy.content_hash = content_hash
        vacancy.last_seen_at = utc_now()
        score = await llm.structured_generate("demo_score_v1", MockScore, {"title": item.title}, frozenset({item.provenance}))
        vacancy.fit_score = score.fit_score
        vacancy.explanation = score.explanation
        existing = db.scalar(select(VacancySnapshot.id).where(VacancySnapshot.vacancy_id == vacancy.id, VacancySnapshot.content_hash == content_hash))
        if existing is None:
            db.add(VacancySnapshot(vacancy_id=vacancy.id, content_hash=content_hash, payload=payload, provenance=item.provenance.value))
    audit(db, "demo_refresh", f"Fixture records processed: {len(items)}")
    db.commit()
    return len(items)
