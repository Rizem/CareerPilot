from pathlib import Path

import pytest

from app.core.config import Settings


def test_existing_database_is_preserved(tmp_path: Path) -> None:
    legacy = tmp_path / "careerpilot.sqlite3"
    legacy.touch()
    assert Settings(data_dir=tmp_path).db_path == legacy
    new = tmp_path / "vocanaut.sqlite3"
    new.touch()
    assert Settings(data_dir=tmp_path).db_path == new


def test_settings_legacy_compatibility(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREERPILOT_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VOCANAUT_DATA_DIR", raising=False)
    assert Settings().data_dir == tmp_path
    new = tmp_path / "new"
    monkeypatch.setenv("VOCANAUT_DATA_DIR", str(new))
    assert Settings().data_dir == new
