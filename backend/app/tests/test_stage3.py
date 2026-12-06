import tempfile
import unittest
from pathlib import Path

from app.db.database import make_engine, migrate, sessions
from app.db.models_stage3 import Resume
from app.services.resumes import (
    FactInput,
    ResumeInput,
    add_fact,
    approve_change,
    confirm_fact,
    export_resume,
    import_document,
    propose,
    update_fact,
)


class Stage3Tests(unittest.TestCase):
    def test_fact_gate_immutable_versions_and_impact(self) -> None:
        with tempfile.TemporaryDirectory() as path:
            engine = make_engine(Path(path) / "test.sqlite3")
            try:
                migrate(engine)
                with sessions(engine)() as db:
                    fact = add_fact(db, FactInput(kind="Опыт", value="Управлял проектами", visibility="public"))
                    private = add_fact(db, FactInput(kind="NDA", value="секрет", visibility="nda"))
                    confirm_fact(db, private)
                    a, b = Resume(family="A"), Resume(family="B")
                    db.add_all([a, b])
                    db.commit()
                    with self.assertRaises(ValueError):
                        propose(db, a, ResumeInput(title="IT", fact_ids=[fact.id]))
                    confirm_fact(db, fact)
                    with self.assertRaises(ValueError):
                        propose(db, a, ResumeInput(title="IT", fact_ids=[private.id]))
                    first = approve_change(db, propose(db, a, ResumeInput(title="IT", fact_ids=[fact.id])))
                    second = approve_change(db, propose(db, b, ResumeInput(title="PM", fact_ids=[fact.id])))
                    self.assertEqual(update_fact(db, fact, FactInput(kind="Опыт", value="Новая формулировка", visibility="public")), [a.id, b.id])
                    self.assertIn("Управлял проектами", export_resume(first, "md")[0].decode())
                    self.assertNotIn("Новая формулировка", export_resume(second, "md")[0].decode())
                    self.assertEqual(fact.confidence, "user_claimed")
                    document = import_document(db, "demo.txt", "Исходный текст".encode())
                    self.assertEqual(document.id, import_document(db, "copy.txt", "Исходный текст".encode()).id)
            finally:
                engine.dispose()
