from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

H = {"X-CareerPilot-Client": "local"}


def test_work_handoff_public_only(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://127.0.0.1:8768") as c:
        for visibility in ("private", "public"):
            fact = c.post("/api/v1/career-facts", headers=H, json={"kind": "CRM", "value": f"CRM {visibility}", "visibility": visibility}).json()
            assert c.post(f"/api/v1/career-facts/{fact['id']}/confirm", headers=H).status_code == 200
        body = {"query": "CRM", "own_material": True}
        assert c.post("/api/v1/agent/work/prepare", headers=H, json={**body, "own_material": False}).status_code == 422
        packet = c.post("/api/v1/agent/work/prepare", headers=H, json=body).json()
        assert len(packet["facts"]) == 1 and packet["facts"][0]["value"] == "CRM public"
        result = {**body, "context_hash": packet["context_hash"], "reviewed": True,
                  "output": {"summary": "CRM", "fact_ids": [packet["facts"][0]["id"]], "risks": [], "missing_questions": []}}
        assert c.post("/api/v1/agent/work/import", headers=H, json={**result, "reviewed": False}).status_code == 422
        assert c.post("/api/v1/agent/work/import", headers=H, json={**result, "context_hash": "x"*64}).status_code == 409
        assert c.post("/api/v1/agent/work/import", headers=H, json={**result, "output": {**result["output"], "fact_ids": [999]}}).status_code == 422
        saved = c.post("/api/v1/agent/work/import", headers=H, json=result)
        assert saved.status_code == 200 and saved.json()["provider"] == "work"
        assert c.post("/api/v1/agent/work/import", headers=H, json=result).json()["id"] == saved.json()["id"]


def test_hh_history_observations_separate(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://127.0.0.1:8768") as c:
        row = {"vacancy": {"url": "https://hh.ru/vacancy/123456", "title": "CRM Lead", "employer": "Test"}, "status": "interview", "displayed_date": "сегодня"}
        assert c.post("/api/v1/integrations/hh/ui-history", headers=H, json={"items": [row]}).json()["committed"] is False
        assert c.get("/api/v1/integrations/hh/ui-history").json() == []
        result = c.post("/api/v1/integrations/hh/ui-history", headers=H, json={"items": [row, row], "confirm": True}).json()
        assert result["rows"][1]["status"] == "duplicate_in_batch"
        assert len(c.get("/api/v1/integrations/hh/ui-history").json()) == 1
        report = c.get("/api/v1/analytics/overview?provider=hh").json()
        assert report["overview"]["applications_submitted"] == 0
        assert report["hh_ui_history_states"] == {"interview": 1}
        profile = c.get("/api/v1/search-profiles").json()[0]["id"]
        ranked = c.post("/api/v1/agent/triage", headers=H, json={"profile_id": profile}).json()
        assert ranked["rows"][0]["prior_application"] is True
        assert ranked["rows"][0]["decision"] == "skip"
        assert 0 <= ranked["rows"][0]["priority_score"] <= 100
        assert "evidence_fact_ids" in ranked["rows"][0]
        assert c.post("/api/v1/integrations/hh/ui-history", headers=H, json={"items": [{**row,"status":"rejection"}], "confirm": True}).status_code == 200
        assert c.get("/api/v1/analytics/overview?provider=hh").json()["hh_ui_history_states"] == {"rejection": 1}
        fact = c.post("/api/v1/career-facts", headers=H, json={"kind":"CRM", "value":"CRM projects", "visibility":"public"}).json()
        c.post(f"/api/v1/career-facts/{fact['id']}/confirm", headers=H)
        resume = c.post("/api/v1/resumes", headers=H, json={"family":"CRM"}).json()
        change = c.post(f"/api/v1/resumes/{resume['id']}/propose-changes", headers=H, json={"title":"CRM", "fact_ids":[fact["id"]]}).json()
        version = c.post(f"/api/v1/resume-changes/{change['id']}/approve", headers=H).json()["id"]
        request = {"vacancy_id":ranked["rows"][0]["vacancy_id"], "resume_version_id":version}
        assert c.post("/api/v1/applications/prepare", headers=H, json=request).status_code == 400
        record = {**request, "event_date":date.today().isoformat(), "user_confirmed":True}
        assert c.post("/api/v1/applications/record-history", headers=H, json={**record,"user_confirmed":False}).status_code == 422
        assert c.post("/api/v1/applications/record-history", headers=H, json=record).json()["technical_state"] == "manual_recorded"
        assert c.get("/api/v1/analytics/overview?provider=hh").json()["overview"]["applications_submitted"] == 1
