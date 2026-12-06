import csv
import io
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Account, utc_now
from app.db.models_stage1 import HHImportedRecord
from app.db.models_stage2 import SearchProfile
from app.db.models_stage4 import Application, ApplicationEvent
from app.services.applications import event
from app.services.manual_hh import observed_history


class ManualEvent(BaseModel):
    kind: Literal["submitted", "viewed", "invitation", "rejection", "interview_scheduled", "interview_completed", "offer", "accepted", "salary_confirmed"]
    event_date: date
    user_confirmed: Literal[True]
    salary_net: int | None = Field(default=None, ge=0)


def record_manual_event(db: Session, application: Application, body: ManualEvent) -> None:
    account = db.get(Account, application.account_id)
    today = utc_now().astimezone(ZoneInfo(account.timezone if account else "UTC")).date()
    if body.event_date > today:
        raise ValueError("Дата события не может быть в будущем")
    if body.kind == "salary_confirmed" and body.salary_net is None:
        raise ValueError("Подтвердите net сумму")
    existing = list(db.scalars(select(ApplicationEvent).where(ApplicationEvent.application_id == application.id, ApplicationEvent.event_type == body.kind, ApplicationEvent.source == "user_confirmed")))
    payload: dict[str, object] = {"event_date": body.event_date.isoformat(), "salary_net": body.salary_net}
    if any(e.payload == payload for e in existing):
        return
    if body.kind != "submitted" and db.scalar(select(ApplicationEvent.id).where(ApplicationEvent.application_id == application.id, ApplicationEvent.event_type == "submitted", ApplicationEvent.source == "user_confirmed").limit(1)) is None:
        raise ValueError("Сначала зафиксируйте отправленный вручную отклик")
    event(db, application, body.kind, "user_confirmed", payload)
    if body.kind == "submitted":
        application.technical_state = "manual_recorded"
    db.commit()


def metric(n: int, denominator: int) -> dict[str, object]:
    return {"numerator": n, "denominator": denominator, "rate": n / denominator if denominator else None}


class AnalyticsRow(TypedDict):
    application_id: int
    resume_version_id: int
    strategy_id: int | None
    state: str
    age_days: int
    milestones: list[str]
    salary_visibility: object
    confirmed_salary_net: object
    salary_qualified: bool | None
    provider: str


def report(db: Session, *, days: int = 30, provider: str = "hh") -> dict[str, object]:
    account = db.get(Account, 1)
    today = utc_now().astimezone(ZoneInfo(account.timezone if account else "UTC")).date()
    cutoff = today - timedelta(days=days - 1)
    providers = ["hh", "hh_ui"] if provider == "hh" else [provider]
    apps = list(db.scalars(select(Application).where(Application.provider.in_(providers))))
    evs: dict[int, list[ApplicationEvent]] = defaultdict(list)
    for e in db.scalars(select(ApplicationEvent).where(ApplicationEvent.source == "user_confirmed").order_by(ApplicationEvent.id)):
        evs[e.application_id].append(e)
    cohorts: dict[str, list[AnalyticsRow]] = defaultdict(list)
    rows: list[AnalyticsRow] = []
    for app in apps:
        events = sorted(evs[app.id], key=lambda e: (str(e.payload.get("event_date", "")), e.id))
        submissions = [e for e in events if e.event_type == "submitted" and e.payload.get("event_date")]
        if not submissions:
            continue
        submitted = min(date.fromisoformat(str(e.payload["event_date"])) for e in submissions)
        if not cutoff <= submitted <= today:
            continue
        kinds = {e.event_type for e in events}
        outcomes = [e.event_type for e in events if e.event_type in {"invitation", "rejection", "offer", "accepted"}]
        state = outcomes[-1] if outcomes else "pending"
        salary = next((e.payload.get("salary_net") for e in reversed(events) if e.event_type == "salary_confirmed"), None)
        profile = db.get(SearchProfile, app.profile_id) if app.profile_id else None
        minimum = int(str(profile.config["salary_net_min"])) if profile else None
        qualifying = salary >= minimum if isinstance(salary, int) and minimum is not None else None
        row: AnalyticsRow = {"application_id": app.id, "resume_version_id": app.resume_version_id, "strategy_id": app.profile_id,
               "state": state, "age_days": (today - submitted).days, "milestones": sorted(kinds),
               "salary_visibility": app.salary_snapshot.get("visibility"), "confirmed_salary_net": salary, "salary_qualified": qualifying, "provider": app.provider}
        rows.append(row)
        cohorts[f"resume:{app.resume_version_id}"].append(row)
        cohorts[f"strategy:{app.profile_id or 'none'}"].append(row)
        cohorts[f"salary:{row['salary_visibility']}"].append(row)
        cohorts[f"source:{app.provider}"].append(row)
        for age in (7, 14, 30):
            if (today - submitted).days >= age:
                cohorts[f"age_at_least:{age}"].append(row)
    def metrics(records: list[AnalyticsRow]) -> dict[str, object]:
        n = len(records)
        counts = {name: sum(name in r["milestones"] for r in records) for name in ("viewed", "invitation", "rejection", "interview_scheduled", "interview_completed", "offer", "accepted")}
        qualified = sum("invitation" in r["milestones"] and r["salary_qualified"] is True for r in records)
        known = sum(r["salary_qualified"] is not None for r in records)
        return {"applications_submitted": n, "milestones": counts, "current_states": dict(Counter(str(r["state"]) for r in records)),
                "invitation_rate": metric(counts["invitation"], n), "response_rate": metric(sum(bool(set(r["milestones"]) & {"invitation", "rejection", "offer"}) for r in records), n),
                "qualified_opportunity_rate_lower_bound": metric(qualified, n), "salary_qualification_known": known, "small_sample": n < 30}
    imported: Counter[str] = Counter()
    if provider == "hh":
        for r in db.scalars(select(HHImportedRecord).where(HHImportedRecord.kind == "negotiation")):
            raw = json.loads(r.payload)
            state = raw.get("state")
            imported[str(state.get("id", "unknown") if isinstance(state, dict) else "unknown")] += 1
    observed = db.scalar(select(HHImportedRecord).where(HHImportedRecord.kind == "ui_profile_snapshot").order_by(HHImportedRecord.id.desc()).limit(1)) if provider == "hh" else None
    history = observed_history(db) if provider == "hh" else []
    return {"as_of": today.isoformat(), "days": days, "provider": provider, "overview": metrics(rows),
            "segments": {name: metrics(records) for name, records in cohorts.items()}, "observed_hh_import_states": dict(imported),
            "hh_ui_profile_snapshot": json.loads(observed.payload) if observed else None,
            "hh_ui_history": history, "hh_ui_history_states": dict(Counter(str(r["state"]) for r in history)),
            "records": rows, "methodology": "Только user-confirmed отправленные отклики; симуляции исключены. Импорт HH без доказанной позиции в воронке отображается отдельно. QOR lower bound по подтверждённой net зарплате, не полный qualified fit."}


def csv_export(data: dict[str, object]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["application_id", "resume_version_id", "strategy_id", "state", "age_days", "salary_visibility", "confirmed_salary_net"])
    records = data.get("records")
    if isinstance(records, list):
        for row in records:
            values = [str(row.get(k) if row.get(k) is not None else "") for k in ("application_id", "resume_version_id", "strategy_id", "state", "age_days", "salary_visibility", "confirmed_salary_net")]
            writer.writerow(["'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value for value in values])
    return out.getvalue().encode("utf-8-sig")
