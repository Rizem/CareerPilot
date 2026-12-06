import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.db.database import make_engine, migrate, sessions
from app.db.models_stage2 import SearchProfile
from app.db.models_stage3 import Resume
from app.db.models_stage4 import ActionOutbox, Application, CoverLetter
from app.db.models_stage6 import Conversation, Message
from app.domain.enums import Provenance
from app.domain.schemas import VacancyData
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError, ProviderConfig
from app.services.applications import PrepareInput, approve, prepare
from app.services.catalog import initialize
from app.services.inbox import add_message
from app.services.pilot import (
    PilotBatchStep,
    PilotPrepare,
    ReviewedLetterBatch,
    ReviewedLetterInput,
    letter,
    pilot_batch_step,
    pilot_plan,
    prepare_pilot,
    reply,
    resume_focus,
    reviewed_letters,
)
from app.services.resumes import (
    FactInput,
    ResumeInput,
    add_fact,
    approve_change,
    confirm_fact,
    propose,
)
from app.services.search import ProfileConfig, save_vacancy
from app.services.vacancy_preferences import preference_block, specialization_block
from app.services.writing_style import (
    StyleFeedback,
    feedback,
    infer_style_rules,
    letter_evidence,
    lint,
    numeric_claim,
)
from app.services.writing_style import profile as style_profile
from app.tests.test_stage1 import immediate

DESCRIPTION = "Задачи: внедрение и развитие CRM, анализ требований пользователей, организация проектной работы, контроль реализации и качества сопровождения. Требования: практический опыт внедрения CRM, взаимодействие с бизнесом, понимание процессов и готовность обсуждать решения с командой."
LETTER = "Добрый день! Внедрял CRM. Для вашей задачи развития системы полезен мой практический опыт внедрения."


def test_role_focus_and_numeric_evidence() -> None:
    assert resume_focus('Руководитель группы технического сопровождения и развития систем продаж') == 'crm'
    assert resume_focus('Head of CRM') == 'crm'
    assert resume_focus('Руководитель проектов AI и автоматизации') == 'ai'
    assert resume_focus('Руководитель IT-проектов / IT Project Manager') == 'pm'
    assert resume_focus('Руководитель IT-отдела / Head of IT') == 'it'
    assert resume_focus('Retail Operations Manager') == ''
    value = 'Работал в Example Consulting (2020–2022) с amoCRM. Вёл пять проектов. Управлял интеграциями Битрикс24 и ERP.'
    safe = letter_evidence(value)
    assert 'amoCRM' in safe and 'интеграциями Битрикс и ERP' in safe
    assert 'проектов' not in safe and not numeric_claim(safe)


def response_for(request: httpx.Request, fact_id: int) -> httpx.Response:
    payload = json.loads(request.content)
    task = payload['messages'][0]['content']
    if 'cover_letter_analysis' in task:
        result = dict(tasks=['Внедрение CRM'], requirements=['Опыт CRM'], seniority='manager', gaps=[], questions=[], relevant_ids=[fact_id], angle='Опыт CRM', fit='suitable', description_sufficient=True)
    elif 'cover_letter_write_edit' in task:
        result = dict(text=LETTER, fact_ids=[fact_id])
    elif 'cover_letter_independent_review' in task:
        result = dict(grounded=True, relevant=True, specific=True, supporting_ids=[fact_id], naturalness=8, factual_accuracy=9, relevance=9, personalization=8, confidence=8, conciseness=8, originality=8, no_repetition=9, issues=[])
    else:
        result = dict(fact_ids=[fact_id], missing_questions=[])
    return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(result)}}]})


def test_local_pilot_letter_and_reply(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "pilot.sqlite3")
    try:
        migrate(engine)
        with sessions(engine)() as db:
            initialize(db, "UTC")
            fact = add_fact(db, FactInput(kind="CRM", value="Внедрял CRM", visibility="public"))
            confirm_fact(db, fact)
            private = add_fact(db, FactInput(kind="CRM", value="Закрытый CRM-проект", visibility="private"))
            confirm_fact(db, private)
            resume = Resume(family="CRM")
            db.add(resume)
            db.commit()
            version = approve_change(db, propose(db, resume, ResumeInput(title="CRM", fact_ids=[fact.id])))
            vacancy = save_vacancy(db, VacancyData(external_id="123", title="CRM", employer="Test", area="Test", description=DESCRIPTION, remote=True), "hh_ui")
            db.commit()
            app = prepare(db, PrepareInput(vacancy_id=vacancy.id, resume_version_id=version.id))

            invalid = CompatibleLLMProvider(ProviderConfig(model="test", base_url="http://127.0.0.1:11434/v1", cloud=False), httpx.MockTransport(lambda request: response_for(request, private.id)))
            rejected = immediate(letter(db, invalid, app))
            assert rejected['status'] == 'needs_user' and 'дважды' in rejected['reason']
            assert app.technical_state == 'rag_pending'
            analysis_calls = 0

            def handler(request: httpx.Request) -> httpx.Response:
                nonlocal analysis_calls
                assert request.url.host == "127.0.0.1"
                payload = json.loads(request.content)
                assert "Закрытый" not in payload["messages"][1]["content"]
                if 'cover_letter_analysis' in payload['messages'][0]['content']:
                    analysis_calls += 1
                    if analysis_calls == 1:
                        return response_for(request, private.id)
                if 'cover_letter_write_edit' in payload['messages'][0]['content']:
                    assert 'ни одной арабской цифры' in payload['messages'][0]['content']
                    assert all(not numeric_claim(f['value']) for f in json.loads(payload['messages'][1]['content'])['facts'])
                return response_for(request, fact.id)

            provider = CompatibleLLMProvider(ProviderConfig(model="test", base_url="http://127.0.0.1:11434/v1", cloud=False), httpx.MockTransport(handler))
            result = immediate(letter(db, provider, app))
            assert result["status"] == "draft_ready"
            assert analysis_calls == 2
            assert result["external_write"] is False
            assert result["fact_ids"] == [fact.id]
            latest = db.scalar(select(CoverLetter).where(CoverLetter.application_id == app.id).order_by(CoverLetter.id.desc()))
            assert latest is not None and latest.prompt_version == "style_rag_v1"
            assert approve(db, app).status == "granted"
            assert db.scalar(select(ActionOutbox)) is None
            conversation = Conversation(subject="CRM")
            db.add(conversation)
            db.commit()
            add_message(db, conversation, "Опыт CRM?", direction="inbound", category="unknown", status="classified")
            response = immediate(reply(db, provider, conversation))
            assert response["status"] == "draft_ready" and response["fact_ids"] == [fact.id]
            assert db.scalar(select(Message).where(Message.direction == "outbound_draft")) is not None
            add_message(db, conversation, "Какой оклад?", direction="inbound", category="salary_query", status="classified")
            assert immediate(reply(db, provider, conversation))["status"] == "needs_user"
            cloud = CompatibleLLMProvider(ProviderConfig(model="test", base_url="https://example.com/v1", api_key="synthetic", cloud=True, consent=True))
            with pytest.raises(ModelError):
                immediate(reply(db, cloud, conversation))
    finally:
        engine.dispose()


def test_pilot_plan_recommends_only_current_versions_and_prepares_once(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "queue.sqlite3")
    try:
        migrate(engine)
        with sessions(engine)() as db:
            initialize(db, "UTC")
            profile = SearchProfile(name="CRM", config=ProfileConfig(name="CRM", query="CRM", keywords=["CRM"]).model_dump(mode="json"), enabled=True)
            db.add(profile)
            vacancy = save_vacancy(db, VacancyData(external_id="456", title="CRM", employer="Test", area="Test", description=DESCRIPTION, remote=True, salary_from_net=250000, salary_visibility="published", provenance=Provenance.HH_DERIVED), "hh_ui")
            db.commit()
            assert pilot_plan(db)["rows"][0]["blocked"] is True
            fact = add_fact(db, FactInput(kind="CRM", value="Внедрял CRM", visibility="public"))
            confirm_fact(db, fact)
            family = Resume(family="CRM")
            db.add(family)
            db.commit()
            version = approve_change(db, propose(db, family, ResumeInput(title="CRM", fact_ids=[fact.id])))
            plan = pilot_plan(db)
            assert plan["ready"] == 1
            assert plan["rows"][0]["resume_version_id"] == version.id
            provider = CompatibleLLMProvider(ProviderConfig(model="test", base_url="http://127.0.0.1:11434/v1", cloud=False), httpx.MockTransport(lambda req: response_for(req, fact.id)))
            unconfirmed = PilotPrepare(vacancy_id=vacancy.id, profile_id=profile.id, resume_version_id=version.id)
            with pytest.raises(ModelError):
                immediate(prepare_pilot(db, provider, unconfirmed))
            confirmed = unconfirmed.model_copy(update={"confirmed": True})
            fail = CompatibleLLMProvider(provider.config, httpx.MockTransport(lambda req: httpx.Response(503)))
            failed = immediate(prepare_pilot(db, fail, confirmed))
            assert failed["status"] == "needs_user"
            draft_app = db.get(Application, failed["application_id"])
            assert draft_app is not None and draft_app.technical_state == "rag_pending"
            with pytest.raises(ValueError):
                approve(db, draft_app)
            result = immediate(letter(db, provider, draft_app))
            assert result["status"] == "draft_ready" and result["external_write"] is False
            assert pilot_plan(db)["total"] == 0
            with pytest.raises(ModelError):
                immediate(prepare_pilot(db, provider, confirmed))
            assert db.scalar(select(ActionOutbox)) is None
    finally:
        engine.dispose()


def test_one_click_batch_reuses_ready_and_skips_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('CAREERPILOT_EXCLUDE_1C_SPECIALIZATION', 'true')
    engine = make_engine(tmp_path / 'batch.sqlite3')
    try:
        migrate(engine)
        with sessions(engine)() as db:
            initialize(db, 'UTC')
            db.add(SearchProfile(name='CRM', config=ProfileConfig(name='CRM', query='CRM', keywords=['CRM']).model_dump(mode='json'), enabled=True))
            fact = add_fact(db, FactInput(kind='CRM', value='Внедрял CRM', visibility='public'))
            confirm_fact(db, fact)
            family = Resume(family='CRM')
            db.add(family)
            db.commit()
            version = approve_change(db, propose(db, family, ResumeInput(title='CRM', fact_ids=[fact.id])))
            vacancies = []
            for ext, title, description in [('801', 'CRM', DESCRIPTION), ('802', 'CRM', DESCRIPTION), ('803', 'Внедрение 1С CRM', DESCRIPTION), ('804', 'CRM', 'Короткое описание')]:
                vacancies.append(save_vacancy(db, VacancyData(external_id=ext, title=title, employer=ext, area='Test', description=description, remote=True, salary_from_net=250000, salary_visibility='published', provenance=Provenance.HH_DERIVED), 'hh_ui'))
            db.commit()
            # Existing legacy draft must not require a separate manual action.
            first = prepare(db, PrepareInput(vacancy_id=vacancies[0].id, resume_version_id=version.id))
            provider = CompatibleLLMProvider(ProviderConfig(model='test', base_url='http://127.0.0.1:11434/v1', cloud=False), httpx.MockTransport(lambda req: response_for(req, fact.id)))
            attempted = [vacancies[1].id]
            result = immediate(pilot_batch_step(db, provider, PilotBatchStep(attempted=attempted)))
            assert result['status'] == 'draft_ready' and result['application_id'] == first.id and not result['reused']
            # Re-running the batch preserves valid letters, without calling a model.
            unavailable = CompatibleLLMProvider(provider.config, httpx.MockTransport(lambda _: httpx.Response(503)))
            again = immediate(pilot_batch_step(db, unavailable, PilotBatchStep(attempted=attempted)))
            assert again['status'] == 'draft_ready' and again['reused'] and again['application_id'] == first.id
            # On provider failure the client receives a stop signal, not a fake draft.
            fail = immediate(pilot_batch_step(db, unavailable, PilotBatchStep(attempted=[vacancies[0].id])))
            assert fail['status'] == 'model_error' and fail['vacancy_id'] == vacancies[1].id
            done = immediate(pilot_batch_step(db, provider, PilotBatchStep(attempted=[v.id for v in vacancies[:2]])))
            assert done['status'] == 'exhausted' and done['blocked_count'] == 2
            assert len(list(db.scalars(select(Application)))) == 2
            assert db.scalar(select(ActionOutbox)) is None
    finally:
        engine.dispose()


def test_batch_can_reach_twenty_distinct_mocked_letters(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / 'batch20.sqlite3')
    questions = [
        'Как сейчас распределена ответственность между владельцем системы и командой?',
        'Есть ли внутренняя служба поддержки или сопровождение ведёт подрядчик?',
        'Какие изменения в клиентских процессах должны стать приоритетом?',
        'Как формируется очередь запросов от подразделений и кто её согласовывает?',
        'Планируется ли переход на другой продукт или развитие существующего?',
        'Что сейчас ограничивает удобство работы пользователей с системой?',
        'Как организованы регулярные встречи с внутренними заказчиками?',
        'Где находятся основные трудности с обменом данными между сервисами?',
        'Нужно ли формировать проектную команду или она уже работает?',
        'Кто отвечает за проверку изменений перед их выпуском в эксплуатацию?',
        'Как вы оцениваете пользу реализованных улучшений для пользователей?',
        'На какую самостоятельность в выборе технических решений рассчитана роль?',
        'Ведётся ли единая документация по процессам и правилам их автоматизации?',
        'Насколько стандартизированы процессы между филиалами компании?',
        'Какие решения требуют согласования с руководителями подразделений?',
        'Есть ли потребность в пересмотре организации сопровождения продукта?',
        'Как в команде выявляют причину повторяющихся пользовательских обращений?',
        'Отдельно ли планируется работа с качеством клиентской информации?',
        'На каком этапе находится развитие внутреннего продукта?',
        'Что должно измениться в работе бизнеса по итогам внедрения?',
    ]
    written = 0
    try:
        migrate(engine)
        with sessions(engine)() as db:
            initialize(db, 'UTC')
            db.add(SearchProfile(name='CRM', config=ProfileConfig(name='CRM', query='CRM', keywords=['CRM']).model_dump(mode='json'), enabled=True))
            fact = add_fact(db, FactInput(kind='CRM', value='Внедрял CRM', visibility='public'))
            confirm_fact(db, fact)
            family = Resume(family='CRM')
            db.add(family)
            db.commit()
            approve_change(db, propose(db, family, ResumeInput(title='CRM', fact_ids=[fact.id])))
            for n in range(20):
                save_vacancy(db, VacancyData(external_id=str(900 + n), title='CRM', employer=f'Test {n}', area='Test', description=DESCRIPTION + ' ' + questions[n], remote=True, salary_from_net=250000, salary_visibility='published', provenance=Provenance.HH_DERIVED), 'hh_ui')
            db.commit()

            def handler(req: httpx.Request) -> httpx.Response:
                nonlocal written
                if 'cover_letter_write_edit' in json.loads(req.content)['messages'][0]['content']:
                    text = 'Есть практический опыт внедрения CRM. ' + questions[written]
                    written += 1
                    return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps({'text': text, 'fact_ids': [fact.id]})}}]})
                return response_for(req, fact.id)

            provider = CompatibleLLMProvider(ProviderConfig(model='test', base_url='http://127.0.0.1:11434/v1', cloud=False), httpx.MockTransport(handler))
            attempted: list[int] = []
            ready = set()
            for _ in range(20):
                result = immediate(pilot_batch_step(db, provider, PilotBatchStep(attempted=attempted)))
                assert result['status'] == 'draft_ready', result
                attempted.append(result['vacancy_id'])
                ready.add(result['application_id'])
            assert len(ready) == written == 20
            assert immediate(pilot_batch_step(db, provider, PilotBatchStep(attempted=attempted)))['status'] == 'exhausted'
            assert db.scalar(select(ActionOutbox)) is None
    finally:
        engine.dispose()


def test_reviewed_rag_batch_atomic_and_idempotent(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "review.sqlite3")
    try:
        migrate(engine)
        with sessions(engine)() as db:
            initialize(db, "UTC")
            first = add_fact(db, FactInput(kind="CRM", value="Внедрял CRM", visibility="public"))
            second = add_fact(db, FactInput(kind="CRM", value="Руководил CRM-проектами", visibility="public"))
            private = add_fact(db, FactInput(kind="CRM", value="Секретный CRM-проект", visibility="private"))
            for f in (first, second, private):
                confirm_fact(db, f)
            family = Resume(family="CRM")
            db.add(family)
            db.commit()
            ver = approve_change(db, propose(db, family, ResumeInput(title="CRM", fact_ids=[first.id, second.id])))
            apps = []
            for external_id in ("711", "712"):
                vac = save_vacancy(db, VacancyData(external_id=external_id, title="CRM", employer="Test", area="Test", description=DESCRIPTION, remote=True, provenance=Provenance.HH_DERIVED), "hh_ui")
                db.commit()
                apps.append(prepare(db, PrepareInput(vacancy_id=vac.id, resume_version_id=ver.id)))
            items = [ReviewedLetterInput(application_id=app.id, fact_ids=[first.id, second.id], focus="crm", text=text) for app, text in zip(apps, (LETTER, 'Управлял CRM-проектами и занимался внедрением системы. Предлагаю обсудить задачи управления клиентскими процессами.'), strict=True)]
            result = reviewed_letters(db, ReviewedLetterBatch(items=items))
            assert result["count"] == 2 and not result["committed"]
            assert len(list(db.scalars(select(CoverLetter)))) == 2
            bad = items[1].model_copy(update={"fact_ids": [first.id, private.id]})
            with pytest.raises(ValueError):
                reviewed_letters(db, ReviewedLetterBatch(items=[items[0], bad], confirmed=True))
            assert len(list(db.scalars(select(CoverLetter)))) == 2
            result = reviewed_letters(db, ReviewedLetterBatch(items=items, confirmed=True))
            assert result["committed"] and not result["external_write"]
            assert all("Секретный" not in row["letter"] for row in result["rows"])
            assert len(list(db.scalars(select(CoverLetter)))) == 4
            reviewed_letters(db, ReviewedLetterBatch(items=items, confirmed=True))
            assert len(list(db.scalars(select(CoverLetter)))) == 4
            text = "Здравствуйте! Работал над внедрением CRM и руководил CRM-проектами. Интересны ваши задачи."
            custom = items[0].model_copy(update={"text": text})
            numeric = custom.model_copy(update={"text": text + " Пример с цифрой 5."})
            with pytest.raises(ValueError, match="без цифр"):
                reviewed_letters(db, ReviewedLetterBatch(items=[numeric]))
            preview = reviewed_letters(db, ReviewedLetterBatch(items=[custom]))
            assert preview["rows"][0]["letter"] == text
            assert preview["rows"][0]["method"] == "pilot_curated_rag_v2"
            assert len(preview["rows"][0]["evidence"]) == 2
            assert len(list(db.scalars(select(CoverLetter)))) == 4
            reviewed_letters(db, ReviewedLetterBatch(items=[custom], confirmed=True))
            assert len(list(db.scalars(select(CoverLetter)))) == 5
            edit = StyleFeedback(application_id=apps[0].id, correction='Внедрял CRM и управлял проектами в этом направлении. Интересно обсудить развитие вашей системы.', reason='Убрать лишние вводные', style_rule='Начинать с релевантного опыта', fact_ids=[first.id, second.id], confirmed=True)
            feedback(db, edit)
            db.commit()
            assert style_profile(db)['learned'] == [edit.style_rule]
            assert infer_style_rules('Добрый день! Меня заинтересовала вакансия.', 'Работал с CRM. Как у вас организована поддержка?')
            implicit = edit.model_copy(update={'reason': '', 'style_rule': ''})
            assert feedback(db, implicit)['analysis']['inferred_rules'] is not None
            db.commit()
            assert len(style_profile(db)['learned']) == 2
            assert db.scalar(select(ActionOutbox)) is None
    finally:
        engine.dispose()


def test_style_and_specialization_filters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('CAREERPILOT_EXCLUDE_1C_SPECIALIZATION', 'true')
    monkeypatch.setenv('CAREERPILOT_EXCLUDED_EMPLOYERS', 'Example Employer, Sample Studio')
    engine = make_engine(tmp_path / 'filters.sqlite3')
    try:
        migrate(engine)
        with sessions(engine)() as db:
            initialize(db, 'UTC')
            a = save_vacancy(db, VacancyData(external_id='801', title='Руководитель проектов внедрения 1С', employer='Test', area='Test', description=DESCRIPTION, remote=True), 'hh_ui')
            b = save_vacancy(db, VacancyData(external_id='802', title='Руководитель IT', employer='Test', area='Test', description=DESCRIPTION + ' Интеграции с 1С и CRM.', remote=True), 'hh_ui')
            c = save_vacancy(db, VacancyData(external_id='803', title='Менеджер проектов', employer='Test', area='Test', description='Обязателен опыт внедрения 1С.', remote=True), 'hh_ui')
            assert specialization_block(a) and specialization_block(c)
            assert not specialization_block(b)
            assert not preference_block(b)
            b.employer = 'ООО Example Employer'
            assert preference_block(b) == 'owner_excludes_employer'
            b.employer = 'Sample Studio'
            assert preference_block(b) == 'owner_excludes_employer'
            b.employer = 'Test'
            b.description += ' Работа с CRM в маркетинговой аналитике.'
            assert not preference_block(b)
            assert lint('Работал с CRM. Меня заинтересовала вакансия.')['issues']
            assert lint(LETTER, [LETTER])['issues'] == ['near_duplicate']
    finally:
        engine.dispose()
