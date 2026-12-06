from datetime import timedelta
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.db.database import make_engine, migrate, sessions
from app.db.models import utc_now
from app.db.models_stage2 import SearchProfile, VacancyEvaluation
from app.db.models_stage3 import Resume
from app.domain.enums import Provenance
from app.domain.schemas import VacancyData
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError, ProviderConfig
from app.main import create_app
from app.services.analytics import report
from app.services.applications import PrepareInput, approve, prepare, submit_dry_run
from app.services.assessment import assess_local
from app.services.catalog import initialize
from app.services.jobs import JobInput, create_job, tick
from app.services.manual_hh import (
    ManualVacancyInput,
    ProfileObservation,
    import_vacancy,
    record_profile_observation,
)
from app.services.pilot import ReviewedLetterBatch, ReviewedLetterInput, reviewed_letters
from app.services.resumes import (
    FactInput,
    ResumeInput,
    add_fact,
    approve_change,
    confirm_fact,
    propose,
)
from app.services.search import initialize_profiles, run_search, save_vacancy
from app.tests.test_stage1 import immediate


def test_local_hh_workflow(tmp_path: Path) -> None:
    path = tmp_path / "test.sqlite3"
    engine = make_engine(path)
    try:
        migrate(engine)
        factory = sessions(engine)
        with factory() as db:
            initialize(db, "UTC")
            initialize_profiles(db)
            profile = db.scalar(select(SearchProfile))
            assert profile is not None
            with pytest.raises(ValueError):
                ManualVacancyInput(url="https://hh.ru.example.com/vacancy/123456", title="PM", employer="Test")
            body = ManualVacancyInput(url="https://hh.ru/vacancy/123456", title="PM", employer="Test", format="remote",
                                      salary_visibility="published", salary_from_net=250000, description="Project management. " + "Manage delivery, plan project work, coordinate the team and stakeholders. " * 5)
            v = import_vacancy(db, body)
            assert v.provider == "hh_ui" and v.provenance == Provenance.HH_DERIVED
            assert import_vacancy(db, body).id == v.id
            snapshot = ProfileObservation.model_validate({"resumes": [{"title": "Test resume", "views": 2}]})
            assert record_profile_observation(db, snapshot).id == record_profile_observation(db, snapshot).id
            run_search(db, profile, [v], "hh_ui")
            evaluation = db.scalar(select(VacancyEvaluation))
            assert evaluation is not None
            decision = evaluation.result["decision"]
            fact = add_fact(db, FactInput(kind="skill", value="Project management", visibility="public"))
            confirm_fact(db, fact)
            config = ProviderConfig(model="test", base_url="http://127.0.0.1:11434/v1", cloud=False)

            def provider(ids: list[int]) -> CompatibleLLMProvider:
                import json
                response = {"summary": "Test", "fact_ids": ids, "risks": [], "questions": [], "career_fit": 80}
                return CompatibleLLMProvider(config, httpx.MockTransport(lambda request: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(response)}}]})))

            with pytest.raises(ModelError):
                immediate(assess_local(db, provider([9999]), v, profile, evaluation))
            result = immediate(assess_local(db, provider([fact.id]), v, profile, evaluation))
            assert result["career_fit"] == 80 and evaluation.result["decision"] == decision
            resume = Resume(family="PM")
            db.add(resume)
            db.commit()
            version = approve_change(db, propose(db, resume, ResumeInput(title="PM", fact_ids=[fact.id])))
            application = prepare(db, PrepareInput(vacancy_id=v.id, resume_version_id=version.id))
            other = save_vacancy(db, VacancyData(external_id=v.external_id, title=v.title, employer=v.employer, area="", remote=True, description="Test"), "hh")
            assert prepare(db, PrepareInput(vacancy_id=other.id, resume_version_id=version.id)).id == application.id
            with pytest.raises(ValueError):
                approve(db, application)
            reviewed_letters(db, ReviewedLetterBatch(items=[ReviewedLetterInput(application_id=application.id, fact_ids=[fact.id], focus='delivery', text='Добрый день! Знаком с управлением проектами. Готов обсудить организацию реализации и взаимодействие команды.')], confirmed=True))
            receipt = submit_dry_run(db, application, approve(db, application).id)
            assert receipt["external_write"] is False and receipt["manual_url"] == body.url
            summary = cast(dict[str, Any], report(db, days=30, provider="hh"))
            assert summary["overview"]["applications_submitted"] == 0
            assert summary["hh_ui_profile_snapshot"]["resumes"][0]["views"] == 2
            job = create_job(db, JobInput(kind="hh_ui_search", profile_id=profile.id, interval_minutes=60))
            job.next_run_at = utc_now() - timedelta(minutes=1)
            db.commit()
        assert tick(factory, path) == 1
    finally:
        engine.dispose()


def test_manual_http_routes(tmp_path: Path) -> None:
    headers = {"X-CareerPilot-Client": "local"}
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://127.0.0.1:8765") as client:
        profile_id = client.get("/api/v1/search-profiles").json()[0]["id"]
        response = client.post("/api/v1/vacancies/manual-hh", headers=headers, json={"title": "Test PM", "employer": "Test", "url": "https://hh.ru/vacancy/123456"})
        assert response.status_code == 200
        vacancy_id = response.json()["id"]
        assert response.json()["external_write"] is False
        assert client.get("/api/v1/status").json()["hh_provider"] == "hh_ui"
        assert client.post("/api/v1/search-runs", headers=headers, json={"profile_id": profile_id, "mode": "hh_ui"}).json()["result_count"] == 1
        result = client.get(f"/api/v1/search-profiles/{profile_id}/results?mode=hh_ui").json()
        assert result[0]["vacancy_id"] == vacancy_id
        assert client.post(f"/api/v1/search-profiles/{profile_id}/results/{vacancy_id}/analyze", headers=headers).status_code == 400
        assert client.post("/api/v1/integrations/hh/ui-profile-observation", headers=headers, json={"resumes": [{"title": "Test resume"}]}).status_code == 200
        assert client.get("/api/v1/analytics/overview").json()["hh_ui_profile_snapshot"]["source"] == "HH_UI_OBSERVED"
