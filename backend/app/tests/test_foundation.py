import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.config import Settings
from app.core.policies import authorize_cloud, authorize_external_write, derived_lineage
from app.db.database import make_engine, migrate, sessions
from app.db.models import VacancySnapshot
from app.domain.enums import Provenance
from app.main import create_app


class FoundationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(data_dir=Path(self.tmp.name), dry_run=False)
        self.headers = {"X-CareerPilot-Client": "local"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def client(self) -> TestClient:
        return TestClient(create_app(self.settings, serve_ui=False), base_url="http://127.0.0.1")

    def test_migrations_and_pragmas(self) -> None:
        engine = make_engine(self.settings.db_path)
        try:
            migrate(engine)
            migrate(engine)
            with engine.connect() as db:
                self.assertEqual(db.scalar(text("PRAGMA journal_mode")), "wal")
                self.assertEqual(db.scalar(text("PRAGMA foreign_keys")), 1)
                self.assertEqual(db.scalar(text("SELECT version_num FROM alembic_version")), "0009_style_profile")
        finally:
            engine.dispose()

    def test_health_catalog_persistence_and_no_external_write(self) -> None:
        with self.client() as client:
            self.assertEqual(client.get("/api/v1/health").json()["database"], "ok")
            status = client.get("/api/v1/status").json()
            self.assertTrue(status["dry_run"])
            self.assertFalse(status["external_writes_enabled"])
            rows = client.get("/api/v1/vacancies").json()
            self.assertEqual(len(rows), 5)
            self.assertTrue(all(row["provenance"] == "DEMO" for row in rows))
            self.assertTrue(any(row["salary_from_net"] is None for row in rows))
            self.assertEqual(len(client.get("/api/v1/vacancies", params={"q": "РУКОВОДИТЕЛЬ"}).json()), 3)
            self.assertEqual(len(client.get("/api/v1/vacancies", params={"limit": 2}).json()), 2)
            vacancy_id = rows[0]["id"]
            for _ in range(2):
                self.assertEqual(client.post(f"/api/v1/favorites/{vacancy_id}", headers=self.headers).status_code, 200)
                self.assertEqual(client.post("/api/v1/demo/refresh", headers=self.headers).status_code, 200)
            self.assertEqual(client.get("/api/v1/status").json()["favorites"], 1)
            self.assertTrue(client.post("/api/v1/settings/pause", headers=self.headers).json()["paused"])
            self.assertTrue(all(not row["enabled"] and row["status"] == "untested" for row in client.get("/api/v1/capabilities").json()))
            self.assertEqual(client.post("/api/v1/applications/prepare", headers=self.headers).status_code, 422)
        with self.client() as client:
            self.assertTrue(client.get("/api/v1/status").json()["paused"])
            self.assertEqual(len(client.get("/api/v1/vacancies", params={"favorites_only": True}).json()), 1)
            self.assertFalse(client.post("/api/v1/settings/resume", headers=self.headers).json()["paused"])
            self.assertEqual(client.delete(f"/api/v1/favorites/{vacancy_id}", headers=self.headers).status_code, 200)
            self.assertGreater(len(client.get("/api/v1/audit").json()), 0)
        engine = make_engine(self.settings.db_path)
        try:
            with sessions(engine)() as db:
                self.assertEqual(len(list(db.scalars(select(VacancySnapshot)))), 5)
        finally:
            engine.dispose()

    def test_reject_untrusted_origin_and_missing_header(self) -> None:
        with self.client() as client:
            self.assertEqual(client.post("/api/v1/settings/pause").status_code, 403)
            self.assertEqual(client.post("/api/v1/settings/pause", headers={**self.headers, "Origin": "https://example.com"}).status_code, 403)
            self.assertEqual(client.get("/api/v1/status", headers={"Host": "evil.example"}).status_code, 400)
            self.assertFalse(client.get("/api/v1/status").json()["paused"])

    def test_cloud_provenance_and_write_policy(self) -> None:
        own = frozenset({Provenance.USER_SUPPLIED})
        self.assertTrue(authorize_cloud(own, consent=True).permitted)
        self.assertFalse(authorize_cloud(own, consent=False).permitted)
        for tag in Provenance:
            if tag != Provenance.USER_SUPPLIED:
                self.assertFalse(authorize_cloud(own | {tag}, consent=True).permitted)
        restricted = derived_lineage(own, frozenset({Provenance.HH_API}))
        self.assertIn(Provenance.HH_DERIVED, restricted)
        self.assertFalse(authorize_cloud(restricted, consent=True).permitted)
        self.assertFalse(authorize_external_write(dry_run=False, paused=False).permitted)
        self.assertFalse(authorize_external_write(dry_run=True, paused=False).permitted)
