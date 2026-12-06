import tempfile
import unittest
from collections.abc import Coroutine
from pathlib import Path

from sqlalchemy import func, select

from app.api.v1.routes import favorite, pause, status, unfavorite, vacancies
from app.core.config import ROOT
from app.db.backup import backup_database
from app.db.database import make_engine, migrate, sessions
from app.db.models import VacancySnapshot
from app.integrations.hh.client import FakeHHClient
from app.integrations.llm.provider import MockLLMProvider
from app.services.catalog import initialize, refresh_demo


def run_immediate(coroutine: Coroutine[object, object, int]) -> int:
    """Synthetic providers intentionally perform no async I/O. Assert that contract."""
    try:
        coroutine.send(None)
    except StopIteration as result:
        assert isinstance(result.value, int)
        return result.value
    finally:
        coroutine.close()
    raise AssertionError("Mock provider unexpectedly suspended")


class StorageTests(unittest.TestCase):
    def test_dedup_persistence_and_backup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.sqlite3"
            engine = make_engine(path)
            try:
                migrate(engine)
                with sessions(engine)() as db:
                    initialize(db, "UTC")
                    hh = FakeHHClient(ROOT / "fixtures" / "hh" / "vacancies.json")
                    llm = MockLLMProvider()
                    self.assertEqual(run_immediate(refresh_demo(db, hh, llm)), 5)
                    self.assertEqual(run_immediate(refresh_demo(db, hh, llm)), 5)
                    rows = vacancies(db, q="РУКОВОДИТЕЛЬ", offset=0, limit=50)
                    self.assertEqual(len(rows), 3)
                    favorite(rows[0].id, db)
                    favorite(rows[0].id, db)
                    pause(db)
                    self.assertEqual(status(db).favorites, 1)
                    self.assertTrue(status(db).paused)
                    self.assertFalse(status(db).external_writes_enabled)
                    self.assertEqual(db.scalar(select(func.count()).select_from(VacancySnapshot)), 5)
                backup = backup_database(path, Path(directory) / "backups")
                restored = make_engine(backup)
                try:
                    with sessions(restored)() as db:
                        self.assertTrue(status(db).paused)
                        self.assertEqual(status(db).favorites, 1)
                        unfavorite(rows[0].id, db)
                        self.assertEqual(status(db).favorites, 0)
                finally:
                    restored.dispose()
            finally:
                engine.dispose()
