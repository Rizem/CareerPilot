import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from app.db.database import make_engine, migrate, sessions
from app.db.models import utc_now
from app.db.models_stage3 import Resume, ResumeVersion
from app.db.models_stage4 import Application, ApplicationEvent
from app.domain.schemas import VacancyData
from app.services.analytics import csv_export, report
from app.services.catalog import initialize
from app.services.search import save_vacancy


class Stage5Tests(unittest.TestCase):
    def test_overlapping_milestones_and_states(self) -> None:
        with tempfile.TemporaryDirectory() as path:
            engine = make_engine(Path(path) / "test.sqlite3")
            try:
                migrate(engine)
                with sessions(engine)() as db:
                    initialize(db, "UTC")
                    resume = Resume(family="Demo")
                    db.add(resume)
                    db.flush()
                    version = ResumeVersion(resume_id=resume.id, content={"title": "Demo", "facts": [], "fact_ids": []}, content_hash="demo")
                    db.add(version)
                    db.flush()
                    day = utc_now().astimezone(ZoneInfo("UTC")).date().isoformat()
                    for i in range(100):
                        v = save_vacancy(db, VacancyData(external_id=str(i), title="Demo", employer="Demo", area="Пример города", remote=True, description="demo"), "mock")
                        app = Application(account_id=1, vacancy_id=v.id, provider="mock", external_vacancy_id=v.external_id, resume_version_id=version.id, resume_hash="demo", salary_snapshot={"visibility": "missing"})
                        db.add(app)
                        db.flush()
                        kinds = ["submitted"] + (["viewed"] if i < 60 else []) + (["invitation"] if i < 20 else ["rejection"] if i < 50 else [])
                        for kind in kinds:
                            db.add(ApplicationEvent(application_id=app.id, event_type=kind, source="user_confirmed", payload={"event_date": day}))
                        db.add(ApplicationEvent(application_id=app.id, event_type="dry_run", source="local", payload={}))
                    db.commit()
                    data = report(db, provider="mock")
                    overview = data["overview"]
                    assert isinstance(overview, dict)
                    self.assertEqual(overview["applications_submitted"], 100)
                    self.assertEqual(overview["milestones"]["viewed"], 60)
                    self.assertEqual(overview["milestones"]["invitation"], 20)
                    self.assertEqual(overview["milestones"]["rejection"], 30)
                    self.assertEqual(overview["current_states"]["pending"], 50)
                    real_overview = report(db, provider="hh")["overview"]
                    assert isinstance(real_overview, dict)
                    self.assertIsNone(real_overview["invitation_rate"]["rate"])
                    self.assertTrue(csv_export(data).startswith(b"\xef\xbb\xbf"))
            finally:
                engine.dispose()
