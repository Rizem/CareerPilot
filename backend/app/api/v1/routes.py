from collections.abc import Generator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.core.policies import authorize_external_write
from app.db.models import Account, AuditLog, Capability, Favorite, Vacancy
from app.domain.enums import Provenance
from app.domain.schemas import StatusView, VacancyView
from app.services.catalog import audit, refresh_demo

router = APIRouter(prefix="/api/v1")


def get_db(request: Request) -> Generator[Session, None, None]:
    with request.app.state.sessions() as db:
        yield db


DB = Annotated[Session, Depends(get_db)]


@router.get("/health")
def health(db: DB) -> dict[str, str]:
    db.execute(select(1))
    return {"status": "ok", "database": "ok", "mode": "mock", "api_revision": "vocanaut-1"}


def status(db: Session, *, local: bool = False, cloud: bool = False) -> StatusView:
    account = db.get(Account, 1)
    assert account is not None
    # No external writes are enabled regardless of configured dry_run.
    dry_run = True
    decision = authorize_external_write(dry_run=dry_run, paused=account.paused)
    cap = db.get(Capability, "search_vacancies")
    manual = db.scalar(select(Vacancy.id).where(Vacancy.provider == "hh_ui").limit(1)) is not None
    hh_provider = "hh_read_only" if cap and cap.enabled and cap.status == "supported" else "hh_ui" if manual else "mock"
    llm_provider = "local+cloud" if local and cloud else "local" if local else "cloud" if cloud else "mock"
    return StatusView(mode="local" if hh_provider != "mock" or local or cloud else "mock", dry_run=dry_run, paused=account.paused, timezone=account.timezone,
                      vacancies=db.scalar(select(func.count()).select_from(Vacancy)) or 0,
                      favorites=db.scalar(select(func.count()).select_from(Favorite).where(Favorite.account_id == 1)) or 0,
                      external_writes_enabled=decision.permitted, hh_provider=hh_provider, llm_provider=llm_provider)


@router.get("/status", response_model=StatusView)
def status_route(request: Request, db: DB) -> StatusView:
    return status(db, local=bool(request.app.state.secret_store.get("local_llm")),
                  cloud=bool(request.app.state.secret_store.get("cloud")))


@router.get("/capabilities")
def capabilities(db: DB) -> list[dict[str, object]]:
    return [{"feature": row.feature, "status": row.status, "enabled": row.enabled,
             "endpoint": row.endpoint, "method": row.method, "doc_ref": row.doc_ref,
             "verified_at": row.verified_at, "fallback": row.fallback}
            for row in db.scalars(select(Capability).order_by(Capability.feature))]


@router.get("/vacancies", response_model=list[VacancyView])
def vacancies(db: DB, q: str = "", favorites_only: bool = False,
              offset: Annotated[int, Query(ge=0)] = 0,
              limit: Annotated[int, Query(ge=1, le=100)] = 50) -> list[VacancyView]:
    favorite_ids = set(db.scalars(select(Favorite.vacancy_id).where(Favorite.account_id == 1)))
    query = select(Vacancy).order_by(Vacancy.fit_score.desc(), Vacancy.id)
    if favorites_only:
        query = query.where(Vacancy.id.in_(favorite_ids))
    rows = list(db.scalars(query))
    # SQLite's default lower() handles ASCII only; casefold correctly handles Russian.
    needle = q.casefold().strip()
    rows = [row for row in rows if needle in f"{row.title} {row.employer} {row.description}".casefold()]
    return [VacancyView(id=row.id, external_id=row.external_id, title=row.title, employer=row.employer,
                        area=row.area, remote=row.remote, remote_known=row.remote_known, archived=row.archived, salary_visibility=row.salary_visibility, salary_raw=row.salary_raw, salary_from_net=row.salary_from_net,
                        salary_to_net=row.salary_to_net, description=row.description,
                        provenance=Provenance(row.provenance), fit_score=row.fit_score, explanation=row.explanation,
                        favorite=row.id in favorite_ids) for row in rows[offset:offset + limit]]


@router.post("/favorites/{vacancy_id}")
def favorite(vacancy_id: int, db: DB) -> dict[str, bool]:
    if db.get(Vacancy, vacancy_id) is None:
        raise HTTPException(404, "Вакансия не найдена")
    db.execute(insert(Favorite).values(account_id=1, vacancy_id=vacancy_id).on_conflict_do_nothing(index_elements=["account_id", "vacancy_id"]))
    audit(db, "favorite_add", f"Local vacancy {vacancy_id}")
    db.commit()
    return {"favorite": True, "external_write": False}


@router.delete("/favorites/{vacancy_id}")
def unfavorite(vacancy_id: int, db: DB) -> dict[str, bool]:
    db.execute(delete(Favorite).where(Favorite.account_id == 1, Favorite.vacancy_id == vacancy_id))
    audit(db, "favorite_remove", f"Local vacancy {vacancy_id}")
    db.commit()
    return {"favorite": False, "external_write": False}


def set_paused(db: Session, paused: bool) -> dict[str, bool]:
    account = db.get(Account, 1)
    assert account is not None
    account.paused = paused
    audit(db, "pause" if paused else "resume", "User changed local global pause")
    db.commit()
    return {"paused": paused}


@router.post("/settings/pause")
def pause(db: DB) -> dict[str, bool]:
    return set_paused(db, True)


@router.post("/settings/resume")
def resume(db: DB) -> dict[str, bool]:
    return set_paused(db, False)


@router.post("/demo/refresh")
async def demo_refresh(request: Request, db: DB) -> dict[str, int]:
    async with request.app.state.refresh_lock:
        count = await refresh_demo(db, request.app.state.hh, request.app.state.llm)
    return {"processed": count}


@router.get("/audit")
def audit_log(db: DB, limit: Annotated[int, Query(ge=1, le=100)] = 50) -> list[dict[str, object]]:
    return [{"id": row.id, "action": row.action, "decision": row.decision,
             "reason": row.reason, "created_at": row.created_at.isoformat() + "Z"}
            for row in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit))]
