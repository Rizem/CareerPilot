import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.api.v1.routes import DB
from app.db.models_stage4 import Application
from app.services.analytics import ManualEvent, csv_export, record_manual_event, report

router = APIRouter(prefix="/api/v1", tags=["analytics"])


@router.post("/applications/{application_id}/events")
def manual_event(application_id: int, body: ManualEvent, db: DB) -> dict[str, bool]:
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(404, "Отклик не найден")
    try:
        record_manual_event(db, application, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"recorded": True}


@router.get("/analytics/overview")
def overview(db: DB, days: int = Query(default=30, ge=1, le=3650), provider: Literal["hh", "mock"] = "hh") -> dict[str, object]:
    return report(db, days=days, provider=provider)


@router.get("/analytics/export")
def export(db: DB, days: int = Query(default=30, ge=1, le=3650), provider: Literal["hh", "mock"] = "hh", fmt: Literal["csv", "json"] = "csv") -> Response:
    data = report(db, days=days, provider=provider)
    content = csv_export(data) if fmt == "csv" else json.dumps(data, ensure_ascii=False, indent=2).encode()
    return Response(content, media_type="text/csv" if fmt == "csv" else "application/json", headers={"Content-Disposition": f'attachment; filename="analytics.{fmt}"'})
