"""Local analysis, writing and a separate critical review; no external actions."""
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Vacancy
from app.db.models_stage4 import Application, CoverLetter
from app.domain.enums import Provenance
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError
from app.services.agent import QuestionInput, add_question, retrieve
from app.services.model_runs import run_model
from app.services.vacancy_preferences import preference_reason
from app.services.writing_style import letter_evidence, lint, profile


class VacancyBrief(BaseModel):
    tasks: list[str] = Field(min_length=1, max_length=8)
    requirements: list[str] = Field(max_length=10)
    seniority: str
    gaps: list[str] = Field(max_length=8)
    questions: list[str] = Field(max_length=5)
    relevant_ids: list[int] = Field(max_length=20)
    angle: str
    fit: Literal['suitable', 'uncertain', 'incompatible']
    description_sufficient: bool


class LetterDraft(BaseModel):
    text: str = Field(min_length=70, max_length=1800)
    fact_ids: list[int] = Field(min_length=1, max_length=20)


class LetterReview(BaseModel):
    grounded: bool
    relevant: bool
    specific: bool
    supporting_ids: list[int] = Field(max_length=20)
    naturalness: int = Field(ge=0, le=10)
    factual_accuracy: int = Field(ge=0, le=10)
    relevance: int = Field(ge=0, le=10)
    personalization: int = Field(ge=0, le=10)
    confidence: int = Field(ge=0, le=10)
    conciseness: int = Field(ge=0, le=10)
    originality: int = Field(ge=0, le=10)
    no_repetition: int = Field(ge=0, le=10)
    issues: list[str] = Field(max_length=8)


def full_description(vacancy: Vacancy) -> bool:
    # Nonempty snippets are not evidence of a full description. This is a conservative
    # minimum only; the analysis must independently affirm sufficiency.
    return len(vacancy.description.strip()) >= 250


async def generate(db: Session, provider: CompatibleLLMProvider, vacancy: Vacancy, application: Application) -> dict[str, Any]:
    if provider.config.cloud:
        raise ModelError('Данные вакансии и письма обрабатываются только локально')
    if reason := preference_reason(vacancy):
        return {'status': 'needs_user', 'reason': reason}
    if not full_description(vacancy):
        return {'status': 'needs_user', 'reason': 'Нет достаточного описания вакансии. Импортируйте полный текст'}
    # A small confirmed memory should not lose facts just because the employer
    # uses a different term for the same experience. Lexical hits still rank first.
    hits = retrieve(db, f'{vacancy.title} {vacancy.description}', 40, public_only=True, include_unmatched=True)
    evidence = {int(str(h['id'])): str(h['value']) for h in hits}
    if not evidence:
        return {'status': 'needs_user', 'reason': 'Нет релевантных подтверждённых публичных фактов'}
    source = frozenset({Provenance(vacancy.provenance), Provenance.USER_SUPPLIED})
    style = profile(db)
    inputs: dict[str, object] = {'vacancy': {'title': vacancy.title, 'description': vacancy.description}, 'facts': [{'id': i, 'value': value} for i, value in evidence.items()]}
    instruction = ('Анализируй весь текст. Выдели задачи, требования, уровень и существенные пробелы. '
                   'description_sufficient оценивает только полноту текста вакансии, независимо от соответствия кандидата. '
                   'Различай обязательные требования, преимущества и сведения о работодателе: размер всей компании не равен размеру команды роли. '
                   'Сверь каждый предполагаемый пробел со всеми предоставленными фактами. Не объявляй указанный в фактах навык отсутствующим. '
                   'Переносимый опыт допустим там, где работодатель допускает аналогичный опыт. Не требуй идентичного названия должности. '
                   'Если обязательная квалификация отсутствует, fit incompatible; при существенной неопределённости uncertain; '
                   'при достаточном соответствии suitable, даже если необязательные преимущества не подтверждены. '
                   'Исключай роль, ориентированную именно на внедрение или развитие 1С, но не обычное упоминание 1С среди интеграций или инструментов кандидата. '
                   'relevant_ids — только нужные для вакансии значения поля id из массива facts, не порядковые номера. Не выдумывай факты. '
                   'В questions оставляй только вопросы о существенном обязательном опыте, отсутствующем во всех facts. Не спрашивай о предпочтениях, преимуществах или уже подтверждённом опыте. '
                   'В angle выбери аргумент: Head of IT — команда и процессы; CRM — развитие систем и сопровождение; PM — реализация, заказчик, команда; '
                   'руководитель бизнеса — экономика и управление; AI — только подтверждённые AI-компетенции и автоматизация; '
                   'аналитик — предметный опыт без управленческого пафоса; поддержка — организация сервиса.')
    brief = await run_model(db, provider, 'cover_letter_analysis_v1', VacancyBrief, {**inputs, 'instruction': instruction}, source)
    if not set(brief.relevant_ids) <= set(evidence):
        brief = await run_model(db, provider, 'cover_letter_analysis_v1', VacancyBrief, {**inputs, 'instruction': instruction, 'feedback': 'Предыдущий ответ содержал неизвестные ID. Используй строго значения id из facts.'}, source)
        if not set(brief.relevant_ids) <= set(evidence):
            return {'status': 'needs_user', 'reason': 'Модель дважды сослалась на неизвестные факты; требуется ручная проверка'}
    question_ids = []
    for q in brief.questions[:2] if brief.fit == 'uncertain' else []:
        try:
            question_ids.append(add_question(db, QuestionInput(topic='Опыт для вакансии', question=q, reason='Пробел в анализе требований работодателя', vacancy_id=vacancy.id), source='letter_generation').id)
        except ValueError:
            continue
    db.commit()
    if not brief.description_sufficient or brief.fit != 'suitable' or not brief.relevant_ids:
        return {'status': 'needs_user', 'reason': 'Требуется уточнить соответствие вакансии и опыт', 'analysis': brief.model_dump(), 'question_ids': question_ids}
    # Analysis IDs prioritize evidence; do not let a model's imperfect selection
    # conceal other confirmed facts from the author or independent reviewer.
    writer_evidence = {i: text for i, value in evidence.items() if (text := letter_evidence(value))}
    if not writer_evidence:
        return {'status': 'needs_user', 'reason': 'Нет содержательного подтверждённого опыта без числовых показателей', 'analysis': brief.model_dump(), 'question_ids': question_ids}
    prior = list(db.scalars(select(CoverLetter.content).where(CoverLetter.application_id != application.id).order_by(CoverLetter.id.desc()).limit(80)))
    draft_inputs: dict[str, object] = {'analysis': {'tasks': [letter_evidence(t) for t in brief.tasks if letter_evidence(t)], 'angle': letter_evidence(brief.angle), 'prioritized_ids': brief.relevant_ids}, 'facts': [{'id': i, 'value': value} for i, value in writer_evidence.items()], 'style': style['rules'], 'learned_style': style['learned'],
        'instruction': 'Напиши индивидуальное короткое письмо по конкретной задаче работодателя. Редактируй как опытный руководитель. В поле text не должно быть ни одной арабской цифры, количества, числа прописью, названия последнего работодателя, выдуманных мотивов или шаблонных вступлений/заключений. Не вставляй ID в текст. Если дан предыдущий черновик, устрани все указанные замечания, сохраняя только подтверждённую суть. Факты перефразируй; используй только нужные ID. Не превращай стиль или описание вакансии в утверждения о кандидате.'}
    issues: list[str] = []
    previous = ''
    for _attempt in range(3):
        feedback = ['Убери все цифры, числа прописью и количественные показатели из письма.' if issue == 'numeric_claim' else issue for issue in issues]
        draft = await run_model(db, provider, 'cover_letter_write_edit_v1', LetterDraft, {**draft_inputs, 'previous_feedback': feedback, 'previous_draft': previous}, source)
        previous = draft.text
        if not set(draft.fact_ids) <= set(writer_evidence):
            issues = ['Неизвестные ID фактов']
            continue
        checks = lint(draft.text, prior)
        if checks['issues']:
            issues = checks['issues']
            continue
        # Separate model invocation, not the author's self-rating. No style feedback or prior draft in this prompt.
        review = await run_model(db, provider, 'cover_letter_independent_review_v1', LetterReview, {'vacancy': inputs['vacancy'], 'facts': [{'id': i, 'value': value} for i, value in evidence.items()], 'author_ids': draft.fact_ids, 'text': draft.text, 'instruction': 'Критически проверь каждое утверждение против ВСЕХ фактов, не только ссылок автора. В supporting_ids верни точные ID фактов, подтверждающих написанное; корректируй неполные ссылки автора. Если утверждение не подтверждено ни одним фактом, grounded=false. Оцени связь с задачей, стиль и смысловые повторы. Если письмо подходит любой компании, specific=false. В issues только блокирующие нарушения: не перечисляй подтверждённые утверждения; не требуй упоминания необязательных навыков или всех фактов. Не выдумывай опыт. Если нарушений нет, issues=[]; не исправляй письмо.'}, source)
        scores = review.model_dump(exclude={'grounded', 'relevant', 'specific', 'issues', 'supporting_ids'})
        supporting = list(dict.fromkeys(review.supporting_ids))
        if not supporting or not set(supporting) <= set(evidence):
            issues = ['Проверяющая модель не подтвердила корректные ссылки на факты']
            continue
        if review.grounded and review.relevant and review.specific and not review.issues and min(scores.values()) >= 7:
            return {'status': 'draft_ready', 'text': draft.text.strip(), 'fact_ids': supporting,
                    'analysis': brief.model_dump(), 'quality': {**review.model_dump(), **checks}, 'evidence_snapshot': {i: evidence[i] for i in supporting}, 'style_revision': style['revision'], 'question_ids': question_ids}
        issues = review.issues or ['Письмо не прошло независимую оценку качества']
    return {'status': 'needs_user', 'reason': 'Письмо не прошло контроль качества; требуется перепроверка', 'issues': issues, 'analysis': brief.model_dump(), 'question_ids': question_ids}
