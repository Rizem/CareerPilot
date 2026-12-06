from datetime import datetime

from sqlalchemy import DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, utc_now


class HHImportedRecord(Base):
    __tablename__ = "hh_imported_records"
    __table_args__ = (UniqueConstraint("kind", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(120))
    payload: Mapped[str] = mapped_column(Text)
    provenance: Mapped[str] = mapped_column(String(32), default="HH_API")
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
