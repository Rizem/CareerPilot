import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.models import Capability, utc_now
from app.db.models_stage1 import HHImportedRecord
from app.integrations.hh.real import DOC, HHConnection, HHError
from app.services.catalog import audit


def set_probe(db: Session, feature: str, path: str, status: str) -> None:
    cap = db.get(Capability, feature)
    if cap is None:
        return
    cap.endpoint, cap.method, cap.doc_ref = path, "GET", DOC
    cap.status, cap.enabled, cap.verified_at = status, status == "supported", utc_now()


def reset_capabilities(db: Session) -> None:
    for cap in db.scalars(select(Capability)):
        cap.status, cap.enabled, cap.verified_at = "untested", False, None
    db.commit()


def failure_status(error: HHError) -> str:
    if error.status in {401, 403}:
        return "forbidden"
    if error.status == 404:
        return "unsupported"
    return "temporarily_unavailable"


def save_records(db: Session, kind: str, items: list[Any]) -> int:
    count = 0
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str | int):
            continue
        # Only necessary normalized summary fields; never persist tokens or unsolicited PII.
        summary = {key: item[key] for key in ("id", "title", "created_at", "updated_at", "state", "status") if key in item}
        for key in ("vacancy", "resume"):
            if isinstance(item.get(key), dict):
                summary[key] = {field: item[key][field] for field in ("id", "name", "title") if field in item[key]}
        stmt = insert(HHImportedRecord).values(kind=kind, external_id=str(item["id"]), payload=json.dumps(summary, ensure_ascii=False), provenance="HH_API", synced_at=utc_now())
        db.execute(stmt.on_conflict_do_update(index_elements=["kind", "external_id"], set_={"payload": stmt.excluded.payload, "synced_at": stmt.excluded.synced_at}))
        count += 1
    return count


async def probe_and_import(db: Session, hh: HHConnection) -> dict[str, object]:
    # Explicit user-triggered read only. No writes beyond OAuth token exchange.
    me = await hh.me()
    if me.get("is_applicant") is not True:
        raise HHError(403, "Требуется аккаунт соискателя")
    result: dict[str, object] = {}
    try:
        page = await hh.vacancies("IT", per_page=1)
        if not isinstance(page.get("items"), list):
            raise HHError(502, "Неизвестная схема вакансий")
        set_probe(db, "search_vacancies", "/vacancies", "supported")
        result["search_vacancies"] = "supported"
        if page["items"] and isinstance(page["items"][0], dict):
            item = page["items"][0]
            for feature, path, identifier, method in (("vacancy_details", "/vacancies/{vacancy_id}", item.get("id"), hh.vacancy), ("employer_details", "/employers/{employer_id}", (item.get("employer") or {}).get("id"), hh.employer)):
                if identifier is None:
                    continue
                try:
                    await method(str(identifier))
                    set_probe(db, feature, path, "supported")
                    result[feature] = "supported"
                except HHError as exc:
                    set_probe(db, feature, path, failure_status(exc))
                    result[feature] = failure_status(exc)
    except HHError as exc:
        set_probe(db, "search_vacancies", "/vacancies", failure_status(exc))
        result["search_vacancies"] = failure_status(exc)
    for feature, key, path, kind in (("list_resumes", "resumes_url", "/resumes/mine", "resume"), ("list_negotiations", "negotiations_url", "/negotiations", "negotiation")):
        try:
            first = await hh.linked_list(me, key, path)
            items = first.get("items")
            if not isinstance(items, list):
                raise HHError(502, "Неизвестная схема списка")
            count = save_records(db, kind, items)
            pages = first.get("pages", 1)
            if isinstance(pages, int):
                for index in range(1, min(pages, 20)):
                    next_page = await hh.linked_list(me, key, path, index)
                    next_items = next_page.get("items")
                    if not isinstance(next_items, list):
                        raise HHError(502, "Неизвестная схема списка")
                    count += save_records(db, kind, next_items)
            set_probe(db, feature, path, "supported")
            result[feature] = count
        except HHError as exc:
            set_probe(db, feature, path, failure_status(exc))
            result[feature] = failure_status(exc)
    audit(db, "hh_read_probe", "Проверка read-only возможностей HH")
    db.commit()
    return result
