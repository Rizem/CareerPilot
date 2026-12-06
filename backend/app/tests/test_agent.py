import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.database import make_engine, migrate, sessions
from app.db.models_stage3 import CareerFact
from app.integrations.llm.compatible import CompatibleLLMProvider, ProviderConfig
from app.main import create_app
from app.services.agent import analyze, retrieve
from app.services.catalog import initialize
from app.tests.test_stage1 import immediate

HEADERS = {"X-CareerPilot-Client": "local"}


def test_question_answer_retrieval_and_stale(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://127.0.0.1:8768") as c:
        ask = {"query": "Опыт управления Salesforce", "provider": "rules"}
        first = c.post("/api/v1/agent/ask", headers=HEADERS, json=ask).json()
        assert first["evidence"] == []
        qid = first["result"]["question_ids"][0]
        again = c.post("/api/v1/agent/ask", headers=HEADERS, json=ask).json()
        assert again["result"]["question_ids"] == [qid]
        assert c.post(f"/api/v1/agent/questions/{qid}/answer", headers=HEADERS, json={"answer": "Salesforce", "confirmed": False}).status_code == 422
        body = {"answer": "Руководил внедрением Salesforce", "visibility": "private", "confirmed": True}
        answer = c.post(f"/api/v1/agent/questions/{qid}/answer", headers=HEADERS, json=body).json()
        assert c.post(f"/api/v1/agent/questions/{qid}/answer", headers=HEADERS, json=body).json()["fact_id"] == answer["fact_id"]
        assert c.post(f"/api/v1/agent/questions/{qid}/answer", headers=HEADERS, json={**body, "answer": "Другой ответ"}).status_code == 409
        third = c.post("/api/v1/agent/ask", headers=HEADERS, json=ask).json()
        assert third["evidence"][0]["id"] == answer["fact_id"]
        assert third["result"]["question_ids"] == []
        assert c.post("/api/v1/agent/mcp-memory", headers=HEADERS, json={"query": "Salesforce"}).status_code == 403
        assert c.post("/api/v1/agent/mcp-consent", headers=HEADERS, json={"public_facts_enabled": True}).status_code == 200
        assert c.post("/api/v1/agent/mcp-memory", headers=HEADERS, json={"query": "Salesforce"}).json()["evidence"] == []
        runs = c.get("/api/v1/agent/runs").json()
        assert runs[0]["stale"] is False and runs[-1]["stale"] is True
        assert c.post("/api/v1/agent/ask", headers=HEADERS, json={**ask, "provider": "cloud"}).status_code == 403
        c.post("/api/v1/settings/pause", headers=HEADERS)
        assert c.post("/api/v1/agent/ask", headers=HEADERS, json=ask).status_code == 409
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://127.0.0.1:8768") as c:
        assert c.get("/api/v1/agent/dashboard").json()["questions_answered"] == 1


def test_intake_and_assess(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://127.0.0.1:8768") as c:
        item = {"url": "https://hh.ru/vacancy/123456", "title": "Test Salesforce lead", "employer": "Test", "format": "remote", "salary_visibility": "missing", "description": "Salesforce management"}
        preview = c.post("/api/v1/agent/intake", headers=HEADERS, json={"items": [item, item]}).json()
        assert preview["rows"][1]["status"] == "duplicate_in_batch"
        assert c.get("/api/v1/agent/dashboard").json()["real_vacancies"] == 0
        result = c.post("/api/v1/agent/intake", headers=HEADERS, json={"items": [item], "confirm": True}).json()
        vid = result["rows"][0]["vacancy_id"]
        duplicate = c.post("/api/v1/agent/intake", headers=HEADERS, json={"items": [{**item, "description": ""}], "confirm": True}).json()
        assert duplicate["rows"][0]["vacancy_id"] == vid
        assert c.get("/api/v1/agent/dashboard").json()["real_vacancies"] == 1
        csv_payload = 'url,title,employer,format\nhttps://hh.ru/vacancy/123456,Test Salesforce lead,Test,remote'
        assert c.post("/api/v1/agent/intake", headers=HEADERS, json={"csv_text": csv_payload}).json()["rows"][0]["status"] == "existing"
        assert c.post("/api/v1/agent/intake", headers=HEADERS, json={"csv_text": "url,title,employer\nhttps://hh.ru/vacancy/1,A,B\ninvalid,X,Y", "confirm": True}).status_code == 422
        assert c.get("/api/v1/agent/dashboard").json()["real_vacancies"] == 1
        assert next(v for v in c.get("/api/v1/vacancies").json() if v["id"] == vid)["description"] == "Salesforce management"
        assert c.post("/api/v1/agent/intake", headers=HEADERS, json={"items": [{**item, "url": "https://evil.example/vacancy/1"}], "confirm": True}).status_code == 422
        profile = c.get("/api/v1/search-profiles").json()[0]["id"]
        ranked = c.post("/api/v1/agent/triage", headers=HEADERS, json={"profile_id": profile}).json()
        assert ranked["total"] == 1 and ranked["rows"][0]["vacancy_id"] == vid and ranked["external_write"] is False
        assessed = c.post(f"/api/v1/agent/assess/{vid}", headers=HEADERS, json={"profile_id": profile, "provider": "rules"}).json()
        assert assessed["result"]["external_write"] is False
        assert assessed["result"]["ranking"]["salary_signal"] == "unknown"
        assert c.get("/api/v1/status").json()["external_writes_enabled"] is False


def test_llm_citations_and_public_scope(tmp_path: Path) -> None:
    e = make_engine(tmp_path / "agent.sqlite3")
    try:
        migrate(e)
        with sessions(e)() as db:
            initialize(db, "UTC")
            from app.db.models import utc_now
            fact = CareerFact(kind="CRM", value="Salesforce deployment", visibility="public", evidence="owner", confidence="confirmed", provenance="USER_SUPPLIED", confirmed_at=utc_now())
            secret = CareerFact(kind="CRM", value="Salesforce private detail", visibility="private", evidence="owner", confidence="confirmed", provenance="USER_SUPPLIED", confirmed_at=utc_now())
            db.add_all([fact, secret])
            db.commit()
            assert len(retrieve(db, "Salesforce")) == 2
            assert len(retrieve(db, "Salesforce", public_only=True)) == 1
            assert not retrieve(db, "Unmatched", public_only=True)
            assert [hit['id'] for hit in retrieve(db, "Unmatched", public_only=True, include_unmatched=True)] == [fact.id]
            config = ProviderConfig(model="synthetic", base_url="http://127.0.0.1:11434/v1", cloud=False)

            def provider(ids: list[int]) -> CompatibleLLMProvider:
                output = {"summary": "Synthetic", "fact_ids": ids, "risks": [], "missing_questions": [{"topic": "CRM", "question": "Какая была команда?", "reason": "Требуется уточнение"}], "career_fit": 75}
                return CompatibleLLMProvider(config, httpx.MockTransport(lambda _r: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(output)}}]})))

            valid = immediate(analyze(db, "Salesforce", provider([fact.id])))
            assert valid.provider == "local" and valid.result["career_fit"] == 75
            invalid = immediate(analyze(db, "Salesforce", provider([99999])))
            assert invalid.provider == "rules" and invalid.result["warning"]
    finally:
        e.dispose()
