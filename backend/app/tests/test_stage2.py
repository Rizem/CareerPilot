import tempfile
import unittest
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from app.db.database import make_engine, migrate, sessions
from app.db.models import Vacancy, VacancySnapshot
from app.db.models_stage2 import SearchProfile, VacancyEvaluation
from app.domain.schemas import VacancyData
from app.services.search import (
    ProfileConfig,
    initialize_profiles,
    normalize_vacancy,
    run_search,
    save_vacancy,
)


class Stage2Tests(unittest.TestCase):
    def test_100_synthetic_vacancies_and_salary_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as path:
            engine = make_engine(Path(path) / "test.sqlite3")
            try:
                migrate(engine)
                with sessions(engine)() as db:
                    initialize_profiles(db)
                    profile = db.scalar(select(SearchProfile).where(SearchProfile.id == 1))
                    assert profile is not None
                    profile.config = ProfileConfig(name=profile.name, query="Руководитель IT", keywords=["руководитель", "it", "команда"], remote_required=True, salary_net_min=200000, salary_net_target=250000).model_dump(mode="json")
                    rows = []
                    for i in range(100):
                        item = VacancyData(external_id=f"demo-{i}", title="Руководитель IT", employer=f"Demo-{i%10}", area="Пример города", remote=i != 99, description="IT команда", salary_from_net=None if i % 5 == 0 else 220000, salary_to_net=None if i % 5 == 0 else 280000)
                        rows.append(save_vacancy(db, item, "mock"))
                        save_vacancy(db, item, "mock")
                    db.commit()
                    run = run_search(db, profile, rows, "mock")
                    self.assertEqual(run.result_count, 100)
                    self.assertEqual(db.scalar(select(func.count()).select_from(Vacancy)), 100)
                    self.assertEqual(db.scalar(select(func.count()).select_from(VacancySnapshot)), 100)
                    results = list(db.scalars(select(VacancyEvaluation)))
                    self.assertEqual(len(results), 100)
                    self.assertEqual(results[0].result["decision"], "favorite")
                    estimate = results[0].result["salary_estimate"]
                    assert isinstance(estimate, dict)
                    self.assertEqual(estimate["sample_size"], 15)
                    self.assertEqual(results[-1].result["decision"], "skip")
            finally:
                engine.dispose()

    def test_salary_not_misrepresented(self) -> None:
        base: dict[str, Any] = {"id": "1", "name": "IT", "salary_range": {"from": 200000, "to": 300000, "currency": "RUR", "gross": True, "mode": {"id": "MONTH"}}}
        item = normalize_vacancy(base)
        self.assertIsNone(item.salary_from_net)
        self.assertEqual(item.salary_visibility, "published")
        self.assertFalse(item.remote_known)
        base["salary_range"]["gross"] = False
        self.assertEqual(normalize_vacancy(base).salary_from_net, 200000)
        with self.assertRaises(ValueError):
            ProfileConfig(name="x", query="x", keywords=["x"], salary_net_target=20, salary_net_min=100)
