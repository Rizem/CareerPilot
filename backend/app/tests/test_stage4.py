import tempfile
import unittest
from pathlib import Path

from sqlalchemy import func, select

from app.db.database import make_engine, migrate, sessions
from app.db.models import Account
from app.db.models_stage3 import Resume
from app.db.models_stage4 import ActionOutbox, ApplicationPolicy, CoverLetter
from app.domain.schemas import VacancyData
from app.services.applications import PrepareInput, approve, prepare, submit_dry_run
from app.services.catalog import initialize
from app.services.resumes import (
    FactInput,
    ResumeInput,
    add_fact,
    approve_change,
    confirm_fact,
    propose,
)
from app.services.search import save_vacancy


class Stage4Tests(unittest.TestCase):
    def test_approval_pause_idempotency_and_quota(self) -> None:
        with tempfile.TemporaryDirectory() as path:
            engine = make_engine(Path(path) / "test.sqlite3")
            try:
                migrate(engine)
                with sessions(engine)() as db:
                    initialize(db, "UTC")
                    fact = add_fact(db, FactInput(kind="Опыт", value="Управлял командой", visibility="public"))
                    confirm_fact(db, fact)
                    resume = Resume(family="PM")
                    db.add(resume)
                    db.commit()
                    version = approve_change(db, propose(db, resume, ResumeInput(title="PM", fact_ids=[fact.id])))
                    v = save_vacancy(db, VacancyData(external_id="demo-1", title="PM", employer="Demo", area="Пример города", remote=True, description="Проекты", salary_from_net=200000), "mock")
                    db.commit()
                    body = PrepareInput(vacancy_id=v.id, resume_version_id=version.id)
                    application = prepare(db, body)
                    self.assertEqual(prepare(db, body).id, application.id)
                    self.assertEqual(db.scalar(select(func.count()).select_from(CoverLetter)), 1)
                    with self.assertRaises(ValueError):
                        submit_dry_run(db, application, 0)
                    grant = approve(db, application)
                    account = db.get(Account, 1)
                    assert account is not None
                    account.paused = True
                    db.commit()
                    with self.assertRaises(ValueError):
                        submit_dry_run(db, application, grant.id)
                    account.paused = False
                    db.commit()
                    receipt = submit_dry_run(db, application, grant.id)
                    self.assertFalse(receipt["external_write"])
                    self.assertEqual(receipt, submit_dry_run(db, application, grant.id))
                    self.assertEqual(db.scalar(select(func.count()).select_from(ActionOutbox)), 1)
                    self.assertIsNone(application.hh_state)
                    db.add(ApplicationPolicy(id=1, daily=1, weekly=50, per_company=3, no_salary_percent=30))
                    v2 = save_vacancy(db, VacancyData(external_id="demo-2", title="PM", employer="Demo 2", area="Пример города", remote=True, description="Проекты"), "mock")
                    db.commit()
                    app2 = prepare(db, PrepareInput(vacancy_id=v2.id, resume_version_id=version.id))
                    grant2 = approve(db, app2)
                    with self.assertRaises(ValueError):
                        submit_dry_run(db, app2, grant2.id)
            finally:
                engine.dispose()
