from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, utc_now


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("account_id", "provider", "external_vacancy_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    vacancy_id: Mapped[int] = mapped_column(ForeignKey("vacancies.id"))
    provider: Mapped[str] = mapped_column(String(30))
    external_vacancy_id: Mapped[str] = mapped_column(String(100))
    resume_version_id: Mapped[int] = mapped_column(ForeignKey("resume_versions.id"))
    profile_id: Mapped[int | None] = mapped_column(ForeignKey("search_profiles.id"))
    technical_state: Mapped[str] = mapped_column(String(40), default="ready_for_approval")
    hh_state: Mapped[str | None] = mapped_column(String(40))
    salary_snapshot: Mapped[dict[str, object]] = mapped_column(JSON)
    resume_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CoverLetter(Base):
    __tablename__ = "cover_letters"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"))
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    fact_ids: Mapped[list[int]] = mapped_column(JSON)
    prompt_version: Mapped[str] = mapped_column(String(80), default="deterministic_v1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"))
    action_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(30), default="granted")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ActionOutbox(Base):
    __tablename__ = "action_outbox"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"))
    operation_key: Mapped[str] = mapped_column(String(100), unique=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(40))
    receipt: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ApplicationEvent(Base):
    __tablename__ = "application_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, object]] = mapped_column(JSON)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ApplicationPolicy(Base):
    __tablename__ = "application_policy"
    id: Mapped[int] = mapped_column(primary_key=True)
    daily: Mapped[int] = mapped_column(default=10)
    weekly: Mapped[int] = mapped_column(default=50)
    per_company: Mapped[int] = mapped_column(default=3)
    no_salary_percent: Mapped[int] = mapped_column(default=30)
