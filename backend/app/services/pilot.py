"""Local, owner-reviewed RAG drafting. No external write or browser executor."""
import re
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Account, Vacancy
from app.db.models_stage2 import SearchProfile
from app.db.models_stage3 import CareerFact, Resume, ResumeVersion
from app.db.models_stage4 import Application, Approval, CoverLetter
from app.db.models_stage6 import Conversation, Message
from app.domain.enums import Provenance
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError
from app.services.agent import QuestionInput, add_question, retrieve, terms
from app.services.applications import (
    PrepareInput,
    check_resume,
    digest,
    event,
    letter_block,
    letter_for,
    prepare,
)
from app.services.catalog import audit
from app.services.inbox import add_message, classify
from app.services.letter_generation import full_description, generate
from app.services.manual_hh import observed_history
from app.services.model_runs import run_model
from app.services.search import ProfileConfig, evaluate
from app.services.vacancy_preferences import preference_reason
from app.services.writing_style import lint


def resume_focus(title: str) -> str:
    """Prefer the role's stated responsibilities over overlap with generic tags."""
    words = title.casefold().replace('ё', 'е')
    if re.search(r'\b(?:ai|ии|ivr)\b', words) or any(key in words for key in ('нейросет', 'чат бот', 'чат-бот')):
        return 'ai'
    if any(key in words for key in ('crm', 'систем продаж', 'бизнес-процесс', 'автоматизац', 'внедрени')):
        return 'crm'
    if any(key in words for key in ('head of it', 'ит-отдел', 'it-отдел', 'техническ', 'поддержк', 'ит-инфраструктур')):
        return 'it'
    if any(key in words for key in ('проект', 'project manager', 'project lead', 'delivery')):
        return 'pm'
    return ''


def pilot_plan(db: Session, limit: int = 30, *, include_drafts: bool = False) -> dict[str, Any]:
    """Rank real imported observations across enabled strategies; never mutate or fetch HH."""
    vacancies = list(db.scalars(select(Vacancy).where(Vacancy.provider.in_(["hh", "hh_ui"]), Vacancy.archived.is_(False), Vacancy.provenance != "DEMO").order_by(Vacancy.last_seen_at.desc()).limit(1000)))
    profiles = [(p, ProfileConfig.model_validate(p.config)) for p in db.scalars(select(SearchProfile).where(SearchProfile.enabled.is_(True)))]
    already = {str(row["external_id"]) for row in observed_history(db)}
    drafts: dict[str, Application] = {}
    for app in db.scalars(select(Application).where(Application.provider.in_(["hh", "hh_ui"]))):
        if include_drafts and app.technical_state in {"ready_for_approval", "rag_pending"} and app.hh_state is None:
            drafts[app.external_vacancy_id] = app
        else:
            already.add(app.external_vacancy_id)
    versions: list[tuple[Resume, ResumeVersion]] = []
    for family in db.scalars(select(Resume).where(Resume.active.is_(True))):
        version = db.scalar(select(ResumeVersion).where(ResumeVersion.resume_id == family.id).order_by(ResumeVersion.id.desc()).limit(1))
        if version is not None:
            try:
                check_resume(db, version)
            except ValueError:
                continue
            versions.append((family, version))
    rows: list[dict[str, Any]] = []
    seen = set(already)
    rank = {"apply": 3, "favorite": 2, "research": 1, "skip": 0}
    prior_count = 0
    for vacancy in vacancies:
        if vacancy.external_id in seen:
            prior_count += 1
            continue
        seen.add(vacancy.external_id)
        if not profiles:
            break
        comparisons = [(profile, evaluate(vacancy, config, vacancies)) for profile, config in profiles]
        profile, score = max(comparisons, key=lambda x: (rank[str(x[1]["decision"])], int(str(x[1]["fit_score"]))))
        hits = retrieve(db, f"{vacancy.title} {vacancy.description[:1600]}", top_k=20, public_only=True)
        evidence_ids = {int(str(h["id"])) for h in hits}
        best = None
        best_score = (0, 0, 0)
        focus = resume_focus(vacancy.title)
        for family, version in versions:
            ids = version.content.get("fact_ids")
            if not isinstance(ids, list):
                continue
            matches = len(evidence_ids & {int(str(i)) for i in ids})
            if not matches:
                continue
            overlap = len(terms(family.family) & terms(vacancy.title + " " + profile.name))
            candidate_score = (int(bool(focus) and focus == resume_focus(family.family)), overlap, matches)
            if candidate_score > best_score:
                best, best_score = (family, version), candidate_score
        reasons: list[str] = []
        if score["decision"] == "skip":
            reasons.append("Не проходит критерии стратегии")
        if best is None:
            reasons.append("Нет подходящей актуальной утверждённой версии резюме")
        if not full_description(vacancy):
            reasons.append("Импортируйте полное описание вакансии")
        if reason := preference_reason(vacancy):
            reasons.append(reason)
        draft = drafts.get(vacancy.external_id)
        if include_drafts:
            if vacancy.provenance != "HH_DERIVED" or not vacancy.external_id.isdigit():
                reasons.append("Нет подтверждённого наблюдения HH")
            if draft and (draft.vacancy_id != vacancy.id or draft.salary_snapshot.get("vacancy_hash") != vacancy.content_hash):
                reasons.append("Исходные данные черновика изменились; нужна ручная перепроверка")
        rows.append({"vacancy_id": vacancy.id, "title": vacancy.title, "employer": vacancy.employer,
                     "url": f"https://hh.ru/vacancy/{vacancy.external_id}" if vacancy.external_id.isdigit() else None,
                     "profile_id": profile.id, "profile": profile.name, "decision": score["decision"], "fit_score": score["fit_score"],
                     "salary_signal": score["salary_signal"], "salary_estimate": score["salary_estimate"],
                     "hard_stops": score["hard_stops"], "fact_ids": sorted(evidence_ids), "evidence_count": len(evidence_ids),
                     "resume_version_id": best[1].id if best else None, "resume_family": best[0].family if best else None,
                     "application_id": draft.id if draft else None,
                     "blocked": bool(reasons), "reasons": reasons, "observed_at": vacancy.last_seen_at.isoformat()})
    rows.sort(key=lambda r: (rank[r["decision"]], r["evidence_count"], r["fit_score"]), reverse=True)
    return {"rows": rows[:limit], "total": len(rows), "excluded_history_or_drafts": prior_count, "ready": sum(not r["blocked"] for r in rows), "approved_resume_versions": len(versions), "external_write": False}


class PilotPrepare(BaseModel):
    vacancy_id: int
    profile_id: int
    resume_version_id: int
    confirmed: bool = False


class PilotBatchStep(BaseModel):
    attempted: list[int] = Field(default_factory=list, max_length=1000)


async def pilot_batch_step(db: Session, provider: CompatibleLLMProvider, body: PilotBatchStep) -> dict[str, Any]:
    """Generate one member of a local batch. Each completed draft is durable; no HH writes."""
    check_local(db, provider)
    plan = pilot_plan(db, limit=1000, include_drafts=True)
    attempted = set(body.attempted)
    candidates = [row for row in plan['rows'] if not row['blocked'] and row['vacancy_id'] not in attempted]
    if not candidates:
        return {'status': 'exhausted', 'blocked_count': plan['total'] - plan['ready'], 'external_write': False}
    row = candidates[0]
    vacancy = db.get(Vacancy, row['vacancy_id'])
    version = db.get(ResumeVersion, row['resume_version_id'])
    info = {key: row[key] for key in ('vacancy_id', 'title', 'employer', 'resume_family', 'resume_version_id')}
    if vacancy is None or version is None:
        return {**info, 'status': 'needs_user', 'reason': 'Исходные данные недоступны', 'external_write': False}
    try:
        app = db.get(Application, row['application_id']) if row['application_id'] else None
        if app is None:
            app = prepare(db, PrepareInput(vacancy_id=vacancy.id, profile_id=row['profile_id'], resume_version_id=version.id))
        if app.technical_state not in {'ready_for_approval', 'rag_pending'} or app.hh_state is not None:
            raise ValueError('Черновик больше не доступен')
        check_resume(db, version)
        if app.resume_version_id == version.id and app.technical_state == 'ready_for_approval' and not letter_block(db, app, vacancy):
            return {**info, 'status': 'draft_ready', 'application_id': app.id, 'letter': letter_for(db, app.id).content, 'reused': True, 'external_write': False}
        if app.resume_version_id != version.id:
            event(db, app, 'batch_resume_reselected', payload={'previous_version_id': app.resume_version_id, 'new_version_id': version.id})
            app.resume_version_id = version.id
            app.resume_hash = version.content_hash
            app.profile_id = row['profile_id']
            app.technical_state = 'rag_pending'
            db.commit()
        result = await letter(db, provider, app)
        if result['status'] == 'draft_ready' and letter_block(db, app, vacancy):
            result = {'status': 'needs_user', 'reason': 'Повторная проверка оснований письма не пройдена'}
        return {**info, **result, 'application_id': app.id, 'reused': False, 'external_write': False}
    except ModelError as exc:
        db.rollback()
        # Network/provider failure interrupts the batch, without flooding the model.
        return {**info, 'status': 'model_error', 'reason': str(exc), 'external_write': False}
    except ValueError as exc:
        db.rollback()
        return {**info, 'status': 'needs_user', 'reason': str(exc), 'external_write': False}


ReviewFocus = Literal["delivery", "crm", "service", "business_process", "operations", "automation", "ai", "client_growth", "product"]
REVIEW_FOCUS: dict[ReviewFocus, str] = {
    "delivery": "управления реализацией проектов и работы с заказчиками",
    "crm": "развития CRM, автоматизации и интеграций",
    "service": "организации технической поддержки и повышения качества сервиса",
    "business_process": "развития и оптимизации внутренних бизнес-процессов",
    "operations": "управления командой, экономикой направления и прозрачностью процессов",
    "automation": "внедрения автоматизации и снижения ручной нагрузки",
    "ai": "управления проектами автоматизации и развития новых решений",
    "client_growth": "внедрения решений, развития действующих клиентов и повышения качества сервиса",
    "product": "развития внутренних продуктов, приоритизации задач и оценки бизнес-эффекта",
}


class ReviewedLetterInput(BaseModel):
    application_id: int
    fact_ids: list[int] = Field(min_length=1, max_length=20)
    focus: ReviewFocus
    text: str | None = Field(default=None, min_length=70, max_length=1800, description="Индивидуальный текст для явной локальной проверки; ID фактов не доказывают корректность каждого предложения автоматически.")


class ReviewedLetterBatch(BaseModel):
    items: list[ReviewedLetterInput] = Field(min_length=1, max_length=50)
    confirmed: bool = False


def reviewed_letters(db: Session, body: ReviewedLetterBatch) -> dict[str, Any]:
    """Explicit local fact selection, with a non-mutating preview and atomic commit.

    Titles and evidence are taken from live local snapshots. A custom text is
    an explicitly reviewed draft, not an automatic guarantee of semantic truth.
    Default wording uses fixed expressions of interest and original fact values.
    """
    account = db.get(Account, 1)
    if account and account.paused:
        raise ValueError("Включена глобальная пауза")
    if len({i.application_id for i in body.items}) != len(body.items):
        raise ValueError("Повтор отклика в пакете")
    prepared: list[tuple[Application, dict[str, Any]]] = []
    for item in body.items:
        app = db.get(Application, item.application_id)
        if app is None or app.technical_state not in {"ready_for_approval", "rag_pending"}:
            raise ValueError(f"Отклик #{item.application_id} недоступен для персонализации")
        vacancy, version = db.get(Vacancy, app.vacancy_id), db.get(ResumeVersion, app.resume_version_id)
        if vacancy is None or version is None or vacancy.archived or vacancy.provenance != "HH_DERIVED" or vacancy.content_hash != app.salary_snapshot.get("vacancy_hash"):
            raise ValueError(f"Исходные данные отклика #{app.id} изменились или не являются реальным наблюдением HH")
        if reason := preference_reason(vacancy):
            raise ValueError(f"Отклик #{app.id}: {reason}")
        check_resume(db, version)
        hits = {int(str(h["id"])): h for h in retrieve(db, f"{vacancy.title} {vacancy.employer} {vacancy.description}", 20, public_only=True)}
        ids = item.fact_ids
        if len(ids) != len(set(ids)) or not set(ids) <= set(hits):
            raise ValueError(f"Отклик #{app.id}: выбранный факт не входит в актуальный публичный RAG")
        values = [str(hits[i]["value"]).strip() for i in ids]
        first = " ".join(values[:2])
        second = " ".join(values[2:])
        paragraphs = ["Здравствуйте!", f"Меня заинтересовала позиция «{vacancy.title}». Особенно интересны задачи {REVIEW_FOCUS[item.focus]}.", first]
        if second:
            paragraphs.append(second)
        paragraphs.append("Буду рад обсудить детали позиции и то, как мой опыт может быть полезен вашей команде.")
        authored = item.text.strip() if item.text else None
        if authored is not None and len(authored) < 70:
            raise ValueError(f"Отклик #{app.id}: короткий или пустой текст")
        if authored is not None and any(char.isdecimal() for char in authored):
            raise ValueError(f"Отклик #{app.id}: сопроводительное должно быть без цифр")
        prior = list(db.scalars(select(CoverLetter.content).where(CoverLetter.application_id != app.id, CoverLetter.prompt_version.in_(['style_rag_v1', 'pilot_curated_rag_v2', 'owner_edited_style_v1'])).order_by(CoverLetter.id.desc()).limit(80)))
        prior.extend(other.text for other in body.items if other.application_id != item.application_id and other.text)
        quality = lint(authored, prior) if authored else {'issues': ['legacy_template'], 'preferred_length': False}
        if authored is not None and quality['issues']:
            raise ValueError(f"Отклик #{app.id}: не соответствует стилю кандидата: {quality['issues']}")
        if body.confirmed and (not authored or not full_description(vacancy)):
            raise ValueError(f"Отклик #{app.id}: требуется индивидуальный текст и полное описание вакансии")
        line: dict[str, Any] = {"application_id": app.id, "title": vacancy.title, "employer": vacancy.employer, "resume_version_id": version.id, "letter": authored or "\n\n".join(paragraphs), "fact_ids": ids, "evidence": [{"id": i, "value": hits[i]["value"]} for i in ids], "quality": quality, "review_type": "owner_content_review_required", "url": f"https://hh.ru/vacancy/{vacancy.external_id}", "method": "pilot_curated_rag_v2" if authored else "pilot_reviewed_rag_v1"}
        prepared.append((app, line))
    if body.confirmed:
        for app, line in prepared:
            previous = db.scalar(select(CoverLetter).where(CoverLetter.application_id == app.id).order_by(CoverLetter.id.desc()).limit(1))
            if previous is None or previous.content != line["letter"] or previous.fact_ids != line["fact_ids"] or previous.prompt_version != line["method"]:
                db.add(CoverLetter(application_id=app.id, content=line["letter"], content_hash=digest(line["letter"]), fact_ids=line["fact_ids"], prompt_version=line["method"]))
                for grant in db.scalars(select(Approval).where(Approval.application_id == app.id, Approval.status == "granted")):
                    grant.status = "revoked"
                event(db, app, "reviewed_rag_draft_prepared", payload={"fact_ids": line["fact_ids"], "evidence_snapshot": {str(x['id']): x['value'] for x in line['evidence']}, "quality": line['quality'], "review_type": line['review_type'], "external_write": False})
            app.technical_state = "ready_for_approval"
        db.commit()
    return {"rows": [line for _, line in prepared], "count": len(prepared), "committed": body.confirmed, "external_write": False}


async def prepare_pilot(db: Session, provider: CompatibleLLMProvider, body: PilotPrepare) -> dict[str, Any]:
    check_local(db, provider)
    if not body.confirmed:
        raise ModelError("Сначала подтвердите выбранную вакансию и резюме")
    candidate = next((r for r in pilot_plan(db, limit=1000)["rows"] if r["vacancy_id"] == body.vacancy_id), None)
    if not candidate or candidate["blocked"] or candidate["profile_id"] != body.profile_id or candidate["resume_version_id"] != body.resume_version_id:
        raise ModelError("Очередь изменилась или вакансия заблокирована. Обновите план")
    application = prepare(db, PrepareInput(vacancy_id=body.vacancy_id, profile_id=body.profile_id, resume_version_id=body.resume_version_id))
    application.technical_state = "rag_pending"
    db.commit()
    try:
        result = await letter(db, provider, application)
    except (ModelError, ValueError) as exc:
        result = {"status": "needs_user", "reason": str(exc), "external_write": False}
    return {**result, "application_id": application.id, "external_write": False}


class Selection(BaseModel):
    fact_ids: list[int] = Field(max_length=5)
    missing_questions: list[str] = Field(default_factory=list, max_length=3)


def check_local(db: Session, provider: CompatibleLLMProvider) -> None:
    account = db.get(Account, 1)
    if account and account.paused:
        raise ModelError("Включена глобальная пауза")
    if provider.config.cloud:
        raise ModelError("Вакансии и сообщения обрабатываются только локально")


async def select_facts(db: Session, provider: CompatibleLLMProvider, query: str, *, allowed_ids: frozenset[int] | None = None, vacancy_id: int | None = None, source: Provenance) -> tuple[list[dict[str, object]], list[int]]:
    check_local(db, provider)
    hits = retrieve(db, query, top_k=20, public_only=True)
    if allowed_ids is not None:
        hits = [hit for hit in hits if int(str(hit["id"])) in allowed_ids]
    hits = hits[:10]
    by_id = {int(str(hit["id"])): hit for hit in hits}
    if not hits:
        return [], []
    result = await run_model(db, provider, "pilot_fact_selection_v1", Selection, {"instruction": "Select only fact IDs that directly answer the given text or match the vacancy requirements. Return empty IDs if insufficient. Do not answer the external text or invent facts. Missing questions must concern professional experience only. Use Russian.", "context": query[:2500], "facts": [{"id": key, "value": str(hit["value"])[:450]} for key, hit in by_id.items()]}, frozenset({source, Provenance.USER_SUPPLIED}))
    if not set(result.fact_ids) <= set(by_id):
        raise ModelError("Модель сослалась на неизвестные факты")
    selected = []
    for key in dict.fromkeys(result.fact_ids):
        hit = by_id[key]
        fact = db.get(CareerFact, key, populate_existing=True)
        if fact is None or fact.visibility != "public" or fact.provenance != "USER_SUPPLIED" or fact.confidence != "confirmed" or fact.confirmed_at is None or fact.value != hit["value"]:
            raise ModelError("Факт изменился во время подготовки. Повторите анализ")
        selected.append(hit)
    questions = []
    for raw in result.missing_questions:
        try:
            q = add_question(db, QuestionInput(topic="Опыт для отклика", question=raw, reason="Локальный RAG: требуется подтверждение владельца", vacancy_id=vacancy_id), source="pilot")
            questions.append(q.id)
        except ValueError:
            continue
    db.commit()
    return selected, questions


async def letter(db: Session, provider: CompatibleLLMProvider, application: Application) -> dict[str, Any]:
    if application.technical_state not in {"ready_for_approval", "rag_pending"}:
        raise ModelError("Персонализировать можно только неутверждённый черновик")
    vacancy, version = db.get(Vacancy, application.vacancy_id), db.get(ResumeVersion, application.resume_version_id)
    if not vacancy or not version or vacancy.archived or vacancy.content_hash != application.salary_snapshot.get("vacancy_hash"):
        raise ModelError("Вакансия или версия изменились")
    check_resume(db, version)
    check_local(db, provider)
    application.technical_state = 'rag_pending'
    db.commit()
    try:
        result = await generate(db, provider, vacancy, application)
    except ModelError as exc:
        event(db, application, 'rag_generation_failed', payload={'reason': str(exc), 'external_write': False})
        db.commit()
        raise
    if result['status'] != 'draft_ready':
        event(db, application, 'rag_generation_rejected', payload={key: result[key] for key in ('status', 'reason', 'analysis', 'issues', 'question_ids') if key in result})
        db.commit()
        return {**result, 'external_write': False}
    db.refresh(application)
    db.refresh(vacancy)
    if application.technical_state not in {"ready_for_approval", "rag_pending"} or vacancy.archived or vacancy.content_hash != application.salary_snapshot.get("vacancy_hash"):
        raise ModelError("Черновик изменился во время анализа")
    check_resume(db, version)
    text, ids = result['text'], result['fact_ids']
    for i in ids:
        fact = db.get(CareerFact, i, populate_existing=True)
        if not fact or fact.visibility != 'public' or fact.provenance != 'USER_SUPPLIED' or fact.confidence != 'confirmed' or fact.confirmed_at is None or fact.value != result['evidence_snapshot'][i]:
            raise ModelError('Факт изменился во время генерации')
    application.technical_state = "ready_for_approval"
    # Preserve earlier versions and invalidate any prior approval.
    old = db.scalar(select(CoverLetter).where(CoverLetter.application_id == application.id).order_by(CoverLetter.id.desc()).limit(1))
    if old is None or old.content != text or old.fact_ids != ids or old.prompt_version != "style_rag_v1":
        db.add(CoverLetter(application_id=application.id, content=text, content_hash=digest(text), fact_ids=ids, prompt_version="style_rag_v1"))
        for grant in db.scalars(select(Approval).where(Approval.application_id == application.id, Approval.status == "granted")):
            grant.status = "revoked"
        event(db, application, "rag_draft_prepared", payload={"fact_ids": ids, "analysis": result['analysis'], "quality": result['quality'], "style_revision": result['style_revision'], "evidence_snapshot": {str(i): value for i, value in result['evidence_snapshot'].items()}, "external_write": False})
    db.commit()
    return {**result, "letter": text, "external_write": False}


async def reply(db: Session, provider: CompatibleLLMProvider, conversation: Conversation) -> dict[str, Any]:
    check_local(db, provider)
    incoming = db.scalar(select(Message).where(Message.conversation_id == conversation.id, Message.direction == "inbound").order_by(Message.id.desc()).limit(1))
    if incoming is None:
        raise ModelError("Нет входящего сообщения")
    # Explicit owner review for negotiations and requests involving commitments.
    if classify(incoming.content) != "unknown":
        return {"status": "needs_user", "reason": "Зарплата, сроки, приглашения и документы требуют решения владельца", "external_write": False}
    selected, questions = await select_facts(db, provider, incoming.content, source=Provenance.EMPLOYER_CHAT)
    if not selected or questions:
        return {"status": "needs_user", "question_ids": questions, "reason": "Не хватает подтверждённого ответа", "external_write": False}
    latest = db.scalar(select(Message.id).where(Message.conversation_id == conversation.id, Message.direction == "inbound").order_by(Message.id.desc()).limit(1))
    if latest != incoming.id:
        raise ModelError("Поступило новое сообщение. Повторите подготовку")
    text = "Здравствуйте!\n" + "\n".join(str(hit["value"]) for hit in selected)
    message = add_message(db, conversation, text, direction="outbound_draft", category="rag_review", status="draft_ready")
    audit(db, "pilot_reply_draft", f"Черновик #{message.id}; подтверждённые факты: {[hit['id'] for hit in selected]}; отправка отключена")
    db.commit()
    return {"status": "draft_ready", "message_id": message.id, "fact_ids": [hit["id"] for hit in selected], "content": message.content, "external_write": False}
