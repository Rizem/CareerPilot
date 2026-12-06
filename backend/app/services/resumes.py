import difflib
import hashlib
import io
import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import utc_now
from app.db.models_stage3 import CareerFact, ProfileDocument, Resume, ResumeChange, ResumeVersion
from app.services.catalog import audit


class FactInput(BaseModel):
    kind: str = Field(min_length=1, max_length=60)
    value: str = Field(min_length=1, max_length=3000)
    evidence: str = Field(default="Личное подтверждение", max_length=500)
    visibility: Literal["public", "private", "nda"] = "private"


class ResumeInput(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    fact_ids: list[int] = Field(min_length=1, max_length=100)


def add_fact(db: Session, body: FactInput) -> CareerFact:
    fact = CareerFact(**body.model_dump(), confidence="user_claimed", provenance="USER_SUPPLIED")
    db.add(fact)
    db.flush()
    audit(db, "fact_create", f"Факт {fact.id} ожидает подтверждения")
    db.commit()
    return fact


def confirm_fact(db: Session, fact: CareerFact) -> None:
    fact.confidence, fact.confirmed_at = "confirmed", utc_now()
    audit(db, "fact_confirm", f"Факт {fact.id} подтверждён владельцем")
    db.commit()


def impacted(db: Session, fact_id: int) -> list[int]:
    return sorted({version.resume_id for version in db.scalars(select(ResumeVersion)) if fact_id in version.content.get("fact_ids", [])})  # type: ignore[operator]


def update_fact(db: Session, fact: CareerFact, data: FactInput) -> list[int]:
    effects = impacted(db, fact.id)
    for key, value in data.model_dump().items():
        setattr(fact, key, value)
    fact.confidence, fact.confirmed_at = "user_claimed", None
    audit(db, "fact_update", f"Изменён факт {fact.id}, затронуты резюме: {effects}")
    db.commit()
    return effects


def extract_document(name: str, content: bytes) -> str:
    if len(content) > 10_000_000:
        raise ValueError("Файл слишком большой")
    ext = Path(name).suffix.lower()
    if ext in {".txt", ".md"}:
        return content.decode("utf-8-sig")[:100000]
    if ext == ".docx":
        from docx import Document
        return "\n".join(p.text for p in Document(io.BytesIO(content)).paragraphs)[:100000]
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages[:100])[:100000]
    raise ValueError("Поддерживаются TXT, MD, DOCX, PDF")


def import_document(db: Session, name: str, content: bytes) -> ProfileDocument:
    sha = hashlib.sha256(content).hexdigest()
    existing = db.scalar(select(ProfileDocument).where(ProfileDocument.checksum == sha))
    if existing is not None:
        return existing
    doc = ProfileDocument(name=Path(name).name[:240], checksum=sha, text=extract_document(name, content))
    db.add(doc)
    db.flush()
    audit(db, "profile_document_import", f"Документ {doc.id} импортирован как непроверенный материал")
    db.commit()
    return doc


def build_content(db: Session, body: ResumeInput) -> dict[str, object]:
    ids = list(dict.fromkeys(body.fact_ids))
    facts = [db.get(CareerFact, i) for i in ids]
    if any(f is None or f.confidence != "confirmed" or f.visibility != "public" or f.provenance != "USER_SUPPLIED" or f.confirmed_at is None for f in facts):
        raise ValueError("Только подтверждённые публичные факты")
    return {"title": body.title, "fact_ids": ids, "facts": [{"id": f.id, "kind": f.kind, "value": f.value} for f in facts if f is not None], "provenance": "USER_SUPPLIED"}


def latest_version(db: Session, resume_id: int) -> ResumeVersion | None:
    return db.scalar(select(ResumeVersion).where(ResumeVersion.resume_id == resume_id).order_by(ResumeVersion.id.desc()).limit(1))


def content_text(content: dict[str, object]) -> str:
    facts = content.get("facts")
    lines = [str(content["title"]), ""]
    if isinstance(facts, list):
        for fact in facts:
            lines.append(f"{fact['kind']}: {fact['value']}")
    return "\n".join(lines)


def propose(db: Session, resume: Resume, body: ResumeInput) -> ResumeChange:
    content = build_content(db, body)
    parent = latest_version(db, resume.id)
    diff = "\n".join(difflib.unified_diff(content_text(parent.content).splitlines() if parent else [], content_text(content).splitlines(), fromfile="Текущая", tofile="Предложенная", lineterm=""))
    change = ResumeChange(resume_id=resume.id, base_version_id=parent.id if parent else None, proposed=content, diff=diff)
    db.add(change)
    db.flush()
    audit(db, "resume_propose", f"Предложение {change.id}")
    db.commit()
    return change


def approve_change(db: Session, change: ResumeChange) -> ResumeVersion:
    if change.status != "pending":
        raise ValueError("Предложение уже рассмотрено")
    parent = latest_version(db, change.resume_id)
    if (parent.id if parent else None) != change.base_version_id:
        raise ValueError("Версия устарела")
    validated = build_content(db, ResumeInput.model_validate({"title": change.proposed["title"], "fact_ids": change.proposed["fact_ids"]}))
    if validated != change.proposed:
        raise ValueError("Факты изменились; создайте новое предложение")
    sha = hashlib.sha256(json.dumps(validated, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    existing = db.scalar(select(ResumeVersion).where(ResumeVersion.resume_id == change.resume_id, ResumeVersion.content_hash == sha))
    version = existing or ResumeVersion(resume_id=change.resume_id, parent_id=change.base_version_id, content=validated, content_hash=sha)
    if existing is None:
        db.add(version)
    change.status = "approved"
    db.flush()
    audit(db, "resume_approve", f"Локальная версия {version.id}; без публикации HH")
    db.commit()
    return version


def export_resume(version: ResumeVersion, fmt: str) -> tuple[bytes, str]:
    text = content_text(version.content)
    if fmt == "json":
        return json.dumps(version.content, ensure_ascii=False, indent=2).encode(), "application/json"
    if fmt == "md":
        return text.encode(), "text/markdown"
    if fmt == "docx":
        from docx import Document
        doc = Document()
        doc.add_heading(str(version.content["title"]), 0)
        for line in text.splitlines()[2:]:
            doc.add_paragraph(line)
        buffer = io.BytesIO()
        doc.save(buffer)
        return buffer.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if fmt == "pdf":
        from xml.sax.saxutils import escape

        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
        font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf"
        pdfmetrics.registerFont(TTFont("CareerPilotArial", str(font)))
        style = ParagraphStyle("resume", fontName="CareerPilotArial", fontSize=11, leading=15)
        buffer = io.BytesIO()
        SimpleDocTemplate(buffer).build([item for line in text.splitlines() for item in (Paragraph(escape(line), style), Spacer(1, 6))])
        return buffer.getvalue(), "application/pdf"
    raise ValueError("Неизвестный формат экспорта")
