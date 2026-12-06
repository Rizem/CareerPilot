from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models_stage6 import AnswerBank, Conversation, Message
from app.services.applications import digest
from app.services.catalog import audit


def classify(text: str) -> str:
    text = text.casefold()
    checks = (("test_task", ("тестовое", "тестирован", "оценочное", "экзамен")), ("offer", ("оффер", "договор", "паспорт", "подпишите", "документ")),
              ("rejection", ("не готовы", "отказ", "не можем предложить")), ("salary_query", ("зарплат", "оклад", "вознаграждение", "бюджет", "gross", "net")),
              ("scheduling", ("время", "календар", "когда удобно", "назначить")), ("invitation", ("приглаш", "собеседован", "интервью")))
    return next((kind for kind, words in checks if any(word in text for word in words)), "unknown")


def add_message(db: Session, conversation: Conversation, text: str, *, direction: str, category: str, status: str) -> Message:
    sha = digest(text)
    old = db.scalar(select(Message).where(Message.conversation_id == conversation.id, Message.content_hash == sha, Message.direction == direction))
    if old:
        return old
    message = Message(conversation_id=conversation.id, direction=direction, content=text, content_hash=sha, category=category,
                      provenance="EMPLOYER_CHAT" if direction == "inbound" else "HH_DERIVED", status=status)
    db.add(message)
    db.flush()
    conversation.state = status
    audit(db, "inbox_message", f"Диалог #{conversation.id}, {direction}/{category}/{status}")
    db.commit()
    return message


class AnswerInput(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(min_length=1, max_length=4000)
    applicability: str = Field(min_length=1, max_length=1000)
    confirmed: bool


def add_answer(db: Session, data: AnswerInput) -> AnswerBank:
    if not data.confirmed:
        raise ValueError("Требуется явное подтверждение ответа")
    answer = AnswerBank(question=data.question, answer=data.answer, applicability=data.applicability)
    db.add(answer)
    db.flush()
    audit(db, "answer_bank_add", f"Подтверждён ответ #{answer.id}")
    db.commit()
    return answer


def draft(db: Session, conversation: Conversation, answer_id: int | None = None) -> Message | None:
    incoming = db.scalar(select(Message).where(Message.conversation_id == conversation.id, Message.direction == "inbound").order_by(Message.id.desc()).limit(1))
    if incoming is None:
        raise ValueError("Нет входящего сообщения")
    kind = incoming.category
    if kind == "salary_query":
        text = "Спасибо! Подскажите, пожалуйста, какой бюджет предусмотрен для позиции и указана ли сумма до или после вычета налогов?"
    elif kind == "invitation":
        text = "Спасибо за приглашение! Буду рад обсудить детали позиции. Подскажите, пожалуйста, дальнейший формат общения."
    elif kind == "rejection":
        text = "Спасибо за обратную связь. Буду признателен, если сможете коротко уточнить причины решения."
    elif kind == "unknown" and answer_id is not None:
        answer = db.get(AnswerBank, answer_id)
        if answer is None:
            raise ValueError("Ответ отсутствует")
        # Answer chosen explicitly by the owner; never blindly pattern-match a previous answer.
        text = answer.answer
    else:
        conversation.state = "needs_user"
        audit(db, "inbox_escalation", f"Диалог #{conversation.id}: {kind}")
        db.commit()
        return None
    return add_message(db, conversation, text, direction="outbound_draft", category=kind, status="draft_ready")
