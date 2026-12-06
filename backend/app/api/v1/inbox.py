from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.v1.agent import selected_provider
from app.api.v1.routes import DB
from app.db.models_stage4 import Application
from app.db.models_stage6 import AnswerBank, Conversation, Message
from app.integrations.llm.compatible import ModelError
from app.services.catalog import audit
from app.services.inbox import AnswerInput, add_answer, add_message, classify, draft
from app.services.pilot import reply as rag_reply

router = APIRouter(prefix="/api/v1", tags=["inbox"])


class ConversationInput(BaseModel):
    subject: str = Field(min_length=1, max_length=240)
    application_id: int | None = None


class MessageInput(BaseModel):
    text: str = Field(min_length=1, max_length=10000)


class DraftInput(BaseModel):
    answer_id: int | None = None


def message_view(row: Message) -> dict[str, object]:
    return {"id": row.id, "direction": row.direction, "content": row.content, "category": row.category, "status": row.status, "provenance": row.provenance}


@router.get("/conversations")
def conversations(db: DB) -> list[dict[str, object]]:
    return [{"id": row.id, "subject": row.subject, "application_id": row.application_id, "state": row.state,
             "messages": [message_view(m) for m in db.scalars(select(Message).where(Message.conversation_id == row.id).order_by(Message.id))]}
            for row in db.scalars(select(Conversation).order_by(Conversation.id.desc()).limit(100))]


@router.post("/conversations")
def new_conversation(body: ConversationInput, db: DB) -> dict[str, object]:
    if body.application_id and db.get(Application, body.application_id) is None:
        raise HTTPException(404, "Отклик не найден")
    row = Conversation(subject=body.subject, application_id=body.application_id)
    db.add(row)
    db.flush()
    audit(db, "inbox_create", f"Локальный диалог #{row.id}")
    db.commit()
    return {"id": row.id}


@router.post("/conversations/{conversation_id}/messages")
def ingest(conversation_id: int, body: MessageInput, db: DB) -> dict[str, object]:
    row = db.get(Conversation, conversation_id)
    if row is None:
        raise HTTPException(404, "Диалог отсутствует")
    kind = classify(body.text)
    return message_view(add_message(db, row, body.text, direction="inbound", category=kind, status="classified"))


@router.post("/conversations/{conversation_id}/draft")
def draft_reply(conversation_id: int, body: DraftInput, db: DB) -> dict[str, object]:
    row = db.get(Conversation, conversation_id)
    if row is None:
        raise HTTPException(404, "Диалог отсутствует")
    try:
        result = draft(db, row, body.answer_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return message_view(result) if result else {"status": "needs_user"}


@router.post("/messages/{message_id}/approve")
def approve_message(message_id: int, db: DB) -> dict[str, object]:
    row = db.get(Message, message_id)
    if row is None or row.direction != "outbound_draft" or row.status not in {"draft_ready", "manual_ready"}:
        raise HTTPException(409, "Нет подходящего черновика")
    row.status = "manual_ready"
    audit(db, "inbox_manual_ready", f"Черновик #{row.id}; не отправлен")
    db.commit()
    return {"status": row.status, "external_write": False, "content": row.content}


@router.post("/conversations/{conversation_id}/rag-reply")
async def prepare_rag_reply(conversation_id: int, request: Request, db: DB) -> dict[str, object]:
    row = db.get(Conversation, conversation_id)
    if row is None:
        raise HTTPException(404, "Диалог не найден")
    async with request.app.state.llm_lock:
        provider = selected_provider(request, "local")
        if provider is None:
            raise HTTPException(400, "Настройте локальную LLM")
        try:
            return await rag_reply(db, provider, row)
        except (ModelError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc


@router.get("/answer-bank")
def answers(db: DB) -> list[dict[str, object]]:
    return [{"id": a.id, "question": a.question, "answer": a.answer, "applicability": a.applicability} for a in db.scalars(select(AnswerBank).order_by(AnswerBank.id))]


@router.post("/answer-bank")
def save_answer(body: AnswerInput, db: DB) -> dict[str, object]:
    try:
        record = add_answer(db, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"id": record.id}
