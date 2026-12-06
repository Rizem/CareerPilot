"""Style preferences are not career facts and never become RAG evidence."""
import re
from difflib import SequenceMatcher
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models_stage4 import Application, CoverLetter
from app.db.models_style import StyleRevision

DEFAULT_RULES = (
    'От профессионала к профессионалу. Естественный спокойный русский язык; без канцелярита, искусственного восторга, перечисления резюме, '
    'англицизмов без необходимости, эмодзи, списков, цифр и числовых показателей. Не раскрывать названия прошлых работодателей без необходимости. '
    'Предпочтительно 250–600 символов; каждое предложение полезно. Не придумывать мотивацию. '
    'Связывать конкретную задачу работодателя с подтверждённым опытом. Начало и конец определяются смыслом, а не шаблоном. '
    'Не требуется приглашение к разговору в конце. Письмо объясняет, почему с кандидатом стоит поговорить.'
)
FORBIDDEN = ('меня заинтересовала', 'мне близок', 'моя текущая экспертиза', 'хотелось бы применить', 'рассматриваю это как развитие',
             'буду рад стать частью', 'готов предметно поговорить', 'уверен, что мой опыт', 'в предыдущей роли', 'в рамках своей деятельности',
             'проекты разного масштаба и бюджета', 'задачи, где автоматизация должна давать понятный результат бизнесу')


class StyleFeedback(BaseModel):
    application_id: int
    correction: str = Field(min_length=70, max_length=1800)
    reason: str = Field(default='', max_length=800)
    style_rule: str = Field(default='', max_length=600)
    fact_ids: list[int] = Field(min_length=1, max_length=20)
    confirmed: bool = False


def profile(db: Session) -> dict[str, Any]:
    rows = list(db.scalars(select(StyleRevision).order_by(StyleRevision.id.desc()).limit(12)))
    return {'rules': DEFAULT_RULES, 'learned': [r.rules for r in rows], 'revision': rows[0].id if rows else 0,
            'feedback': [{'id': r.id, 'rule': r.rules, 'analysis': r.analysis} for r in rows]}


def normalize(text: str) -> str:
    return ' '.join(re.findall(r'[а-яa-z]+', text.casefold().replace('ё', 'е')))


def numeric_claim(text: str) -> bool:
    return any(c.isdecimal() for c in text) or bool(re.search(r'\b(?:один|одна|одно|одной|два|две|двух|три|трех|четыре|четырех|пять|пяти|шесть|шести|семь|семи|восемь|восьми|девять|девяти|десять|десяти|двумя|тремя|(?:одиннадцат|двенадцат|тринадцат|четырнадцат|пятнадцат|шестнадцат|семнадцат|восемнадцат|девятнадцат|двадцат|тридцат|пятьдесят|шестьдесят|семьдесят|восемьдесят|девяност|процент|миллион|тысяч)\w*|сорок|сто)\b', normalize(text)))


def letter_evidence(text: str) -> str:
    """Pass only literal non-numeric fragments to the writer, not altered metrics.

    The reviewer and persisted evidence still receive the complete original fact.
    Remove date parentheticals, and omit sentences with any remaining quantities.
    """
    text = re.sub(r'\([^()]*\d[^()]*\)', '', text)
    text = re.sub(r'(?i)\b(?:bitrix|битрикс)\s*24\b', 'Битрикс', text)
    text = re.sub(r'(?i)\b1[сc]\b', 'учётные системы', text)
    return ' '.join(part.strip() for part in re.split(r'(?<=[.!?])\s+|\n+', text) if part.strip() and not numeric_claim(part))


def lint(text: str, prior: list[str] | None = None) -> dict[str, Any]:
    lower = normalize(text)
    issues = []
    if numeric_claim(text):
        issues.append('numeric_claim')
    if any(normalize(p) in lower for p in FORBIDDEN):
        issues.append('template_or_employer_name')
    if re.search(r'не\s+только.{1,160}\bно\s+и\b', lower):
        issues.append('template_pair')
    if re.search(r'(?m)^\s*(?:[-*•]|#)\s+', text) or any(ord(c) >= 0x1F300 for c in text):
        issues.append('formatting')
    if not 70 <= len(text.strip()) <= 1800:
        issues.append('invalid_length')
    if any(SequenceMatcher(None, lower, normalize(old)).ratio() >= .84 for old in (prior or []) if old.strip()):
        issues.append('near_duplicate')
    return {'issues': issues, 'preferred_length': 250 <= len(text.strip()) <= 600, 'characters': len(text.strip())}


def infer_style_rules(before: str, after: str) -> list[str]:
    """Learn observable editorial choices; never promote changed claims into facts."""
    rules = []
    removed = set(lint(before)['issues']) - set(lint(after)['issues'])
    if 'numeric_claim' in removed:
        rules.append('Убирать числовые показатели, оставлять содержательную суть опыта.')
    if removed & {'template_or_employer_name', 'template_pair'}:
        rules.append('Убирать клише и формальные обороты, начинать с содержательного аргумента.')
    if len(after) < len(before) * .8:
        rules.append('Предпочитать более короткое письмо, сокращать пересказ и вводные фразы.')
    elif len(after) > len(before) * 1.25:
        rules.append('Не сокращать содержательный аргумент только ради длины письма.')
    greeting = r'^(?:коллеги[,!\s]+)?(?:добрый день|здравствуйте)[!,\.\s]'
    if re.match(greeting, before.strip(), re.I) and not re.match(greeting, after.strip(), re.I):
        rules.append('Допускается сразу переходить к сути без приветствия.')
    if after.strip().endswith('?') and not before.strip().endswith('?'):
        rules.append('При наличии содержательного вопроса о роли можно завершить письмо им.')
    if before.strip().endswith('?') and not after.strip().endswith('?'):
        rules.append('Не добавлять вопрос в конце только для завершения письма.')
    if after.count('\n\n') > before.count('\n\n'):
        rules.append('Разделять самостоятельные мысли короткими абзацами.')
    return rules


def feedback(db: Session, body: StyleFeedback) -> dict[str, Any]:
    app = db.get(Application, body.application_id)
    old = db.scalar(select(CoverLetter).where(CoverLetter.application_id == body.application_id).order_by(CoverLetter.id.desc()).limit(1))
    if app is None or old is None:
        raise ValueError('Черновик не найден')
    if body.correction.strip() == old.content.strip():
        raise ValueError('Текст не изменён')
    before_sentences = re.split(r'(?<=[.!?])\s+|\n+', old.content.strip())
    after_sentences = re.split(r'(?<=[.!?])\s+|\n+', body.correction.strip())
    removed = [s for s in before_sentences if s and s not in after_sentences]
    added = [s for s in after_sentences if s and s not in before_sentences]
    inferred = infer_style_rules(old.content, body.correction)
    analysis = {'before_issues': lint(old.content)['issues'], 'after_issues': lint(body.correction)['issues'],
                'before_length': len(old.content), 'after_length': len(body.correction), 'reason': body.reason,
                'removed_sentences': removed[:8], 'added_sentences': added[:8], 'inferred_rules': inferred}
    if analysis['after_issues']:
        raise ValueError('Исправление не проходит обязательные правила стиля')
    if body.confirmed:
        rules = body.style_rule.strip() or ' '.join(inferred)
        if not rules:
            rules = 'Предпочитать прямые содержательные формулировки; не добавлять неподтверждённые детали.'
        db.add(StyleRevision(rules=rules, source='owner_feedback', analysis=analysis, application_id=app.id))
    return {'analysis': analysis, 'committed': body.confirmed, 'external_write': False}
