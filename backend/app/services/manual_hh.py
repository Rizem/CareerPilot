"""Explicit, user-assisted local imports from the ordinary HH UI.

This module does not contact HH, impersonate a user or discover credentials.
Records are HH_DERIVED, never HH_API capability confirmations.
"""
import hashlib
import json
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Vacancy, utc_now
from app.db.models_stage1 import HHImportedRecord
from app.domain.enums import Provenance
from app.domain.schemas import VacancyData
from app.services.catalog import audit
from app.services.search import save_vacancy


class ManualVacancyInput(BaseModel):
    url: str = Field(max_length=500)
    title: str = Field(min_length=1, max_length=300)
    employer: str = Field(min_length=1, max_length=300)
    area: str = Field(default="", max_length=100)
    format: Literal["remote", "onsite", "unknown"] = "unknown"
    salary_visibility: Literal["missing", "published", "unknown"] = "unknown"
    salary_from_net: int | None = Field(default=None, ge=0)
    salary_to_net: int | None = Field(default=None, ge=0)
    salary_text: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=12000)

    @model_validator(mode="after")
    def validate_source(self) -> "ManualVacancyInput":
        self.vacancy_id()
        if self.salary_from_net is not None and self.salary_to_net is not None and self.salary_from_net > self.salary_to_net:
            raise ValueError("Некорректная зарплатная вилка")
        if (self.salary_from_net is not None or self.salary_to_net is not None) and self.salary_visibility != "published":
            raise ValueError("Указанные net суммы требуют опубликованной зарплаты")
        if self.salary_text and self.salary_visibility != "published":
            raise ValueError("Текст зарплаты требует опубликованной зарплаты")
        return self

    def vacancy_id(self) -> str:
        parsed = urlsplit(self.url)
        host = parsed.hostname or ""
        match = re.fullmatch(r"/vacancy/(\d+)/?", parsed.path)
        if parsed.scheme != "https" or not (host == "hh.ru" or host.endswith(".hh.ru")) or parsed.username or parsed.password or parsed.port not in (None, 443) or not match:
            raise ValueError("Введите URL карточки вакансии на hh.ru")
        return match.group(1)


def import_vacancy(db: Session, body: ManualVacancyInput, *, commit: bool = True) -> Vacancy:
    item = VacancyData(external_id=body.vacancy_id(), title=body.title, employer=body.employer,
        area=body.area, remote=body.format == "remote", remote_known=body.format != "unknown",
        salary_visibility=body.salary_visibility, salary_from_net=body.salary_from_net,
        salary_to_net=body.salary_to_net, salary_raw={"text": body.salary_text, "source": "HH_UI_OBSERVED"} if body.salary_text else None,
        description=body.description, provenance=Provenance.HH_DERIVED)
    row = save_vacancy(db, item, "hh_ui")
    audit(db, "hh_manual_vacancy", f"Локальный ввод из HH UI, vacancy {row.id}; API не использован")
    if commit:
        db.commit()
    return row


class ResumeObservation(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    views: int | None = Field(default=None, ge=0)
    invitations: int | None = Field(default=None, ge=0)
    visibility: Literal["limited", "unknown"] = "unknown"


class ProfileObservation(BaseModel):
    resumes: list[ResumeObservation] = Field(min_length=1, max_length=30)


def record_profile_observation(db: Session, body: ProfileObservation) -> HHImportedRecord:
    summary = body.model_dump(mode="json")
    serialized = json.dumps(summary, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(serialized.encode()).hexdigest()
    now = utc_now()
    key = f"{now.date().isoformat()}:{digest}"
    old = db.scalar(select(HHImportedRecord).where(HHImportedRecord.kind == "ui_profile_snapshot", HHImportedRecord.external_id == key))
    if old is not None:
        return old
    payload = {"source": "HH_UI_OBSERVED", "observed_at": now.isoformat(), **summary}
    record = HHImportedRecord(kind="ui_profile_snapshot", external_id=key, payload=json.dumps(payload, ensure_ascii=False), provenance="HH_DERIVED")
    db.add(record)
    db.flush()
    audit(db, "hh_ui_profile_snapshot", "Наблюдение из интерфейса HH, не API и не подтверждённая история откликов")
    db.commit()
    return record


class NegotiationObservation(BaseModel):
    vacancy: ManualVacancyInput
    status: Literal["interview", "rejection", "viewed", "not_viewed", "invitation", "waiting", "archived", "deleted", "unknown"]
    displayed_date: str = Field(default="", max_length=60)


class HistoryObservation(BaseModel):
    items: list[NegotiationObservation] = Field(min_length=1, max_length=200)
    confirm: bool = False


def observed_history(db: Session) -> list[dict[str, object]]:
    rows = db.scalars(select(HHImportedRecord).where(HHImportedRecord.kind == "ui_negotiation_observation").order_by(HHImportedRecord.synced_at.desc()))
    return [json.loads(row.payload) for row in rows]


def record_history(db: Session, body: HistoryObservation) -> dict[str, object]:
    seen: set[str] = set()
    results = []
    for item in body.items:
        external = item.vacancy.vacancy_id()
        if external in seen:
            results.append({"external_id": external, "status": "duplicate_in_batch"})
            continue
        seen.add(external)
        old = db.scalar(select(HHImportedRecord).where(HHImportedRecord.kind == "ui_negotiation_observation", HHImportedRecord.external_id == external))
        payload = {"source": "HH_UI_OBSERVED", "external_id": external, "title": item.vacancy.title, "employer": item.vacancy.employer,
                   "state": item.status, "displayed_date": item.displayed_date, "observed_at": utc_now().isoformat()}
        results.append({**payload, "status": "existing" if old else "new"})
        if body.confirm:
            if old:
                old.payload = json.dumps(payload, ensure_ascii=False)
                old.synced_at = utc_now()
            else:
                db.add(HHImportedRecord(kind="ui_negotiation_observation", external_id=external, payload=json.dumps(payload, ensure_ascii=False), provenance="HH_DERIVED"))
            # History cards are incomplete: never overwrite richer catalogue rows.
            if db.scalar(select(Vacancy.id).where(Vacancy.provider.in_(["hh", "hh_ui"]), Vacancy.external_id == external)) is None:
                import_vacancy(db, item.vacancy, commit=False)
    if body.confirm:
        audit(db, "hh_ui_history", f"Локальное наблюдение статусов HH: {len(seen)}; не события отправки")
        db.commit()
    return {"rows": results, "committed": body.confirm, "external_write": False}
