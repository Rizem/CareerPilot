import tempfile
import unittest
from pathlib import Path

from sqlalchemy import func, select

from app.db.database import make_engine, migrate, sessions
from app.db.models_stage6 import Conversation, Message
from app.services.inbox import AnswerInput, add_answer, add_message, classify, draft


class Stage6Tests(unittest.TestCase):
    def test_inbox_dedup_escalation_and_safe_draft(self) -> None:
        with tempfile.TemporaryDirectory() as path:
            engine = make_engine(Path(path) / "test.sqlite3")
            try:
                migrate(engine)
                with sessions(engine)() as db:
                    conv = Conversation(subject="Demo")
                    db.add(conv)
                    db.commit()
                    text = "Какой зарплатный бюджет вас устроит?"
                    first = add_message(db, conv, text, direction="inbound", category=classify(text), status="classified")
                    self.assertEqual(first.id, add_message(db, conv, text, direction="inbound", category=classify(text), status="classified").id)
                    result = draft(db, conv)
                    assert result is not None
                    self.assertEqual(result.provenance, "HH_DERIVED")
                    self.assertEqual(result.status, "draft_ready")
                    repeated = draft(db, conv)
                    assert repeated is not None
                    self.assertEqual(repeated.id, result.id)
                    text = "Выполните тестовое задание и отправьте документы"
                    add_message(db, conv, text, direction="inbound", category=classify(text), status="classified")
                    self.assertIsNone(draft(db, conv))
                    self.assertEqual(conv.state, "needs_user")
                    with self.assertRaises(ValueError):
                        add_answer(db, AnswerInput(question="Q", answer="A", applicability="context", confirmed=False))
                    self.assertEqual(db.scalar(select(func.count()).select_from(Message)), 3)
            finally:
                engine.dispose()
