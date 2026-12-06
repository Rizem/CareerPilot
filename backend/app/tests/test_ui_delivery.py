from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import ROOT, Settings
from app.main import create_app


def test_local_ui_is_served(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path, dry_run=True))
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "CareerPilot" in response.text
        if not (ROOT / "frontend" / "dist" / "index.html").is_file():
            assert client.get("/styles.css").status_code == 200
            assert client.get("/app.js").status_code == 200
        status = client.get("/api/v1/status").json()
        assert status["dry_run"] is True
        assert status["external_writes_enabled"] is False
