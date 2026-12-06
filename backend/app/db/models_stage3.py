from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, utc_now


class CareerFact(Base):
    __tablename__ = "career_facts"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(60))
    value: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    confidence: Mapped[str] = mapped_column(String(30), default="user_claimed")
    visibility: Mapped[str] = mapped_column(String(30), default="private")
    provenance: Mapped[str] = mapped_column(String(30), default="USER_SUPPLIED")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProfileDocument(Base):
    __tablename__ = "profile_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(240))
    checksum: Mapped[str] = mapped_column(String(64), unique=True)
    text: Mapped[str] = mapped_column(Text)
    provenance: Mapped[str] = mapped_column(String(30), default="USER_SUPPLIED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Resume(Base):
    __tablename__ = "resumes"
    id: Mapped[int] = mapped_column(primary_key=True)
    family: Mapped[str] = mapped_column(String(160))
    hh_resume_id: Mapped[str | None] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(default=True)


class ResumeVersion(Base):
    __tablename__ = "resume_versions"
    __table_args__ = (UniqueConstraint("resume_id", "content_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("resume_versions.id"))
    content: Mapped[dict[str, object]] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ResumeChange(Base):
    __tablename__ = "resume_changes"
    id: Mapped[int] = mapped_column(primary_key=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id"))
    base_version_id: Mapped[int | None] = mapped_column(ForeignKey("resume_versions.id"))
    proposed: Mapped[dict[str, object]] = mapped_column(JSON)
    diff: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
