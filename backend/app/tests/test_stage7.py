import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

import httpx
from pydantic import BaseModel, SecretStr
from sqlalchemy import func, select

from app.db.database import make_engine, migrate, sessions
from app.db.models import utc_now
from app.db.models_stage7 import Job, ModelRun
from app.domain.enums import Provenance
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError, ProviderConfig
from app.services.catalog import initialize
from app.services.jobs import JobInput, create_job, tick
from app.services.model_runs import run_model
from app.services.search import initialize_profiles
from app.tests.test_stage1 import immediate


class Result(BaseModel):
    summary: str


class Stage7Tests(unittest.TestCase):
    def test_persisted_jobs_lease_backup_and_budget(self) -> None:
        with tempfile.TemporaryDirectory() as path:
            db_path = Path(path) / "test.sqlite3"
            engine = make_engine(db_path)
            try:
                migrate(engine)
                factory = sessions(engine)
                with factory() as db:
                    initialize(db, "UTC")
                    initialize_profiles(db)
                    backup = create_job(db, JobInput(kind="backup", interval_minutes=60))
                    backup.next_run_at = utc_now() - timedelta(minutes=1)
                    backup.lease_until = utc_now() + timedelta(minutes=1)
                    db.commit()
                    job_id = backup.id
                self.assertEqual(tick(factory, db_path), 0)
                with factory() as db:
                    job = db.get(Job, job_id)
                    assert job is not None
                    job.lease_until = utc_now() - timedelta(minutes=1)
                    db.commit()
                self.assertEqual(tick(factory, db_path), 1)
                self.assertEqual(len(list((db_path.parent / "backups").glob("*.sqlite3"))), 1)
                self.assertEqual(tick(factory, db_path), 0)
                called = []

                def handler(request: httpx.Request) -> httpx.Response:
                    called.append(request)
                    return httpx.Response(200, json={"choices": [{"message": {"content": '{"summary":"ok"}'}}], "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30}})

                with factory() as db:
                    cfg = ProviderConfig(model="demo", base_url="https://example.com/v1", cloud=True, api_key=SecretStr("synthetic"), consent=True, daily_token_budget=1)
                    provider = CompatibleLLMProvider(cfg, httpx.MockTransport(handler))
                    with self.assertRaises(ModelError):
                        immediate(run_model(db, provider, "test", Result, {"text": "x"}, frozenset({Provenance.USER_SUPPLIED})))
                    self.assertEqual(len(called), 0)
                    cfg.daily_token_budget = 10000
                    cfg.input_price_microusd_per_million = 1000000
                    cfg.output_price_microusd_per_million = 2000000
                    result = immediate(run_model(db, provider, "test", Result, {"text": "x"}, frozenset({Provenance.USER_SUPPLIED})))
                    self.assertEqual(result.summary, "ok")
                    self.assertEqual(db.scalar(select(func.count()).select_from(ModelRun)), 1)
                    run = db.scalar(select(ModelRun))
                    assert run is not None
                    self.assertEqual(run.cost_microusd, 40)
                    self.assertEqual(run.budget_tokens, 30)
            finally:
                engine.dispose()
