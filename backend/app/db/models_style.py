from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, utc_now


class StyleRevision(Base):
    __tablename__ = 'style_revisions'
    id: Mapped[int] = mapped_column(primary_key=True)
    rules: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    analysis: Mapped[dict[str, object]] = mapped_column(JSON)
    application_id: Mapped[int | None] = mapped_column(ForeignKey('applications.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
