from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.api.v1.routes import DB
from app.db.models import Capability, Vacancy
from app.db.models_stage2 import SearchProfile, SearchRun, VacancyEvaluation
from app.integrations.hh.real import HHError
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError, ProviderConfig
from app.services.assessment import assess_local
from app.services.catalog import audit
from app.services.manual_hh import ManualVacancyInput, import_vacancy
from app.services.search import ProfileConfig, normalize_vacancy, run_search, save_vacancy

router = APIRouter(prefix="/api/v1", tags=["search"])


def profile_view(row: SearchProfile) -> dict[str, object]:
    return {"id": row.id, "version": row.version, **row.config}


@router.get("/search-profiles")
def profiles(db: DB) -> list[dict[str, object]]:
    return [profile_view(row) for row in db.scalars(select(SearchProfile).order_by(SearchProfile.id))]


@router.post("/search-profiles")
def create_profile(config: ProfileConfig, db: DB) -> dict[str, object]:
    row = SearchProfile(name=config.name, enabled=config.enabled, config=config.model_dump(mode="json"))
    db.add(row)
    db.flush()
    audit(db, "search_profile_create", f"Профиль {row.id}")
    db.commit()
    return profile_view(row)


@router.patch("/search-profiles/{profile_id}")
def update_profile(profile_id: int, config: ProfileConfig, db: DB) -> dict[str, object]:
    row = db.get(SearchProfile, profile_id)
    if row is None:
        raise HTTPException(404, "Профиль не найден")
    row.name, row.enabled, row.config = config.name, config.enabled, config.model_dump(mode="json")
    row.version += 1
    db.execute(delete(VacancyEvaluation).where(VacancyEvaluation.profile_id == profile_id))
    audit(db, "search_profile_update", f"Профиль {row.id}, версия {row.version}")
    db.commit()
    return profile_view(row)


class SearchRequest(BaseModel):
    profile_id: int
    mode: Literal["mock", "hh", "hh_ui"] = "mock"
    max_pages: int = Field(default=2, ge=1, le=5)


@router.post("/search-runs")
async def search(request: Request, body: SearchRequest, db: DB) -> dict[str, object]:
    profile = db.get(SearchProfile, body.profile_id)
    if profile is None or not profile.enabled:
        raise HTTPException(400, "Профиль не существует или отключён")
    if body.mode in {"mock", "hh_ui"}:
        rows = list(db.scalars(select(Vacancy).where(Vacancy.provider == body.mode)))
    else:
        cap = db.get(Capability, "search_vacancies")
        if cap is None or not cap.enabled or cap.status != "supported":
            raise HTTPException(403, "Сначала подтвердите поисковый read capability HH")
        async with request.app.state.hh_lock:
            try:
                pulled = []
                for index in range(body.max_pages):
                    page = await request.app.state.hh_real.vacancies(str(profile.config["query"]), index, 20)
                    if not isinstance(page.get("items"), list):
                        raise HHError(502, "Неизвестная схема списка")
                    for item in page["items"]:
                        if isinstance(item, dict) and item.get("id"):
                            pulled.append(normalize_vacancy(item))
                    pages = page.get("pages")
                    if not page["items"] or not isinstance(pages, int) or index + 1 >= pages:
                        break
                rows = [save_vacancy(db, item, "hh") for item in {item.external_id: item for item in pulled}.values()]
            except HHError as exc:
                raise HTTPException(503 if exc.status >= 500 else 400, exc.reason) from exc
    run = run_search(db, profile, rows, body.mode)
    return {"id": run.id, "result_count": run.result_count, "mode": run.mode}


@router.get("/search-runs")
def runs(db: DB) -> list[dict[str, object]]:
    return [{"id": row.id, "profile_id": row.profile_id, "profile_version": row.profile_version, "mode": row.mode,
             "result_count": row.result_count, "created_at": row.created_at.isoformat()} for row in db.scalars(select(SearchRun).order_by(SearchRun.id.desc()).limit(50))]


@router.get("/search-profiles/{profile_id}/results")
def search_results(profile_id: int, db: DB, mode: Literal["mock", "hh", "hh_ui"] = "mock") -> list[dict[str, object]]:
    records = db.execute(select(VacancyEvaluation, Vacancy).join(Vacancy, VacancyEvaluation.vacancy_id == Vacancy.id)
                         .where(VacancyEvaluation.profile_id == profile_id, Vacancy.provider == mode).limit(500))
    result = [{"vacancy_id": vacancy.id, "title": vacancy.title, "employer": vacancy.employer,
               "provenance": vacancy.provenance, "salary_from_net": vacancy.salary_from_net,
               "salary_to_net": vacancy.salary_to_net, "salary_raw": vacancy.salary_raw, **evaluation.result}
              for evaluation, vacancy in records]
    return sorted(result, key=lambda item: int(str(item["fit_score"])), reverse=True)


@router.post("/vacancies/manual-hh")
def manual_vacancy(body: ManualVacancyInput, db: DB) -> dict[str, object]:
    row = import_vacancy(db, body)
    return {"id": row.id, "external_id": row.external_id, "provider": row.provider, "provenance": row.provenance, "external_write": False}


@router.post("/search-profiles/{profile_id}/results/{vacancy_id}/analyze")
async def analyze(request: Request, profile_id: int, vacancy_id: int, db: DB) -> dict[str, object]:
    profile, vacancy = db.get(SearchProfile, profile_id), db.get(Vacancy, vacancy_id)
    evaluation = db.scalar(select(VacancyEvaluation).where(VacancyEvaluation.profile_id == profile_id,
                                                             VacancyEvaluation.vacancy_id == vacancy_id))
    if not profile or not vacancy or not evaluation:
        raise HTTPException(404, "Сначала выполните поиск")
    data = request.app.state.secret_store.get("local_llm")
    if not data:
        raise HTTPException(400, "Локальная модель не настроена")
    try:
        async with request.app.state.llm_lock:
            return await assess_local(db, CompatibleLLMProvider(ProviderConfig.model_validate(data)), vacancy, profile, evaluation)
    except ModelError as exc:
        raise HTTPException(400, str(exc)) from exc
