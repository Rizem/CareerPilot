from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.api.v1.routes import DB
from app.db.backup import backup_database
from app.db.models import utc_now
from app.db.models_stage7 import Job, ModelRun
from app.services.analytics import report
from app.services.catalog import audit
from app.services.jobs import JobInput, create_job

router = APIRouter(prefix="/api/v1", tags=["operations"])


@router.get("/jobs")
def jobs(request: Request, db: DB) -> dict[str, object]:
    return {"scheduler_available": request.app.state.scheduler_available,
            "jobs": [{"id": j.id, "kind": j.kind, "enabled": j.enabled, "status": j.status, "next_run_at": j.next_run_at.isoformat(), "interval_minutes": j.interval_minutes, "payload": j.payload, "last_result": j.last_result} for j in db.scalars(select(Job).order_by(Job.id))]}


@router.post("/jobs")
def create(body: JobInput, db: DB) -> dict[str, object]:
    try:
        job = create_job(db, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"id": job.id}


@router.post("/jobs/{job_id}/run-now")
def run_now(job_id: int, db: DB) -> dict[str, object]:
    job = db.get(Job, job_id)
    if not job or not job.enabled:
        raise HTTPException(400, "Задача недоступна")
    job.next_run_at = utc_now()
    db.commit()
    return {"queued": True}


@router.post("/jobs/{job_id}/disable")
def disable(job_id: int, db: DB) -> dict[str, object]:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Задача не найдена")
    job.enabled = False
    audit(db, "job_disable", f"Задача #{job.id} отключена")
    db.commit()
    return {"enabled": False}


@router.post("/backup")
def backup(request: Request, db: DB) -> dict[str, object]:
    path = request.app.state.config.db_path
    result = backup_database(path, path.parent / "backups")
    audit(db, "backup", f"Создан {result.name}")
    db.commit()
    return {"file": result.name, "verified": True}


@router.get("/model-runs")
def model_runs(db: DB) -> list[dict[str, object]]:
    return [{"id": r.id, "provider": r.provider, "model": r.model, "prompt_version": r.prompt_version, "provenance": r.provenance, "status": r.status,
             "usage": r.usage, "budget_tokens": r.budget_tokens, "cost_microusd": r.cost_microusd, "created_at": r.created_at.isoformat()}
            for r in db.scalars(select(ModelRun).order_by(ModelRun.id.desc()).limit(200))]


@router.get("/optimization/recommendations")
def recommendations(db: DB) -> dict[str, object]:
    result = report(db, days=90, provider="hh")
    # No autonomous policy changes; recommendations are explicitly read-only.
    overview = result["overview"]
    assert isinstance(overview, dict)
    n = overview["applications_submitted"]
    if isinstance(n, int) and n < 30:
        return {"status": "insufficient_data", "sample_size": n, "suggestions": ["Собирайте подтверждённые исходы, прежде чем менять стратегию. Не делайте вывод о победителе на малой выборке."]}
    return {"status": "review", "sample_size": n, "suggestions": ["Сравните приглашения по одновозрастным когортам и версиям резюме. Проверяйте скрытые зарплаты до затратного собеседования. Изменения только вручную."]}
