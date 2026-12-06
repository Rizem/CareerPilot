from datetime import timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.db.backup import backup_database
from app.db.models import Account, Vacancy, utc_now
from app.db.models_stage2 import SearchProfile
from app.db.models_stage7 import Job
from app.services.catalog import audit
from app.services.search import run_search


class JobInput(BaseModel):
    kind: Literal["backup", "demo_search", "hh_ui_search"]
    interval_minutes: int = Field(ge=5, le=10080)
    profile_id: int | None = None
    enabled: bool = True


def create_job(db: Session, body: JobInput) -> Job:
    if body.kind in {"demo_search", "hh_ui_search"} and (not body.profile_id or db.get(SearchProfile, body.profile_id) is None):
        raise ValueError("Не задан поисковый профиль")
    job = Job(kind=body.kind, payload={"profile_id": body.profile_id}, interval_minutes=body.interval_minutes, enabled=body.enabled,
              next_run_at=utc_now() + timedelta(minutes=body.interval_minutes))
    db.add(job)
    db.flush()
    audit(db, "job_create", f"Задача #{job.id}: {job.kind}")
    db.commit()
    return job


def tick(factory: sessionmaker[Session], db_path: Path) -> int:
    processed = 0
    now = utc_now()
    with factory() as db:
        candidates = list(db.scalars(select(Job.id).where(Job.enabled.is_(True), Job.next_run_at <= now,
                         or_(Job.lease_until.is_(None), Job.lease_until < now)).order_by(Job.next_run_at).limit(5)))
        for job_id in candidates:
            claimed = db.execute(update(Job).where(Job.id == job_id, Job.enabled.is_(True), Job.next_run_at <= now,
                                or_(Job.lease_until.is_(None), Job.lease_until < now)).values(status="running", lease_until=now + timedelta(minutes=10), attempts=Job.attempts + 1).returning(Job.id)).scalar_one_or_none()
            db.commit()
            if claimed is None:
                continue
            job = db.get(Job, job_id)
            assert job is not None
            try:
                if job.kind == "backup":
                    backup = backup_database(db_path, db_path.parent / "backups")
                    result = f"Бэкап: {backup.name}"
                elif job.kind in {"demo_search", "hh_ui_search"}:
                    account = db.get(Account, 1)
                    profile = db.get(SearchProfile, job.payload.get("profile_id"))
                    if not account or account.paused or not profile or not profile.enabled:
                        result = "Пропущено: пауза или отключённый профиль"
                    else:
                        mode = "mock" if job.kind == "demo_search" else "hh_ui"
                        rows = list(db.scalars(select(Vacancy).where(Vacancy.provider == mode)))
                        run = run_search(db, profile, rows, mode)
                        result = f"{mode} поиск #{run.id}: {run.result_count} результатов"
                else:
                    raise ValueError("Unsupported job kind")
                job.status, job.last_result, job.attempts = "ready", result, 0
                job.next_run_at = utc_now() + timedelta(minutes=job.interval_minutes)
                job.lease_until = None
                audit(db, "job_completed", f"Задача #{job.id}: {result}")
                db.commit()
                processed += 1
            except Exception:
                db.rollback()
                job = db.get(Job, job_id)
                assert job is not None
                job.status, job.last_result = "failed_retryable", "Ошибка выполнения, см. диагностику"
                job.next_run_at = utc_now() + timedelta(minutes=min(60, 2 ** min(job.attempts, 6)))
                job.lease_until = None
                audit(db, "job_failed", f"Задача #{job.id}", "failed")
                db.commit()
    return processed
