from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CAREERPILOT_", env_file=ROOT / ".env")

    data_dir: Path = ROOT / "data"
    port: int = Field(default=8768, ge=1024, le=65535)
    timezone: str = "UTC"
    dry_run: bool = True
    excluded_employers: str = ""
    exclude_1c_specialization: bool = False

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        ZoneInfo(value)
        return value

    @property
    def db_path(self) -> Path:
        directory = self.data_dir if self.data_dir.is_absolute() else ROOT / self.data_dir
        return directory / "careerpilot.sqlite3"

    @property
    def origins(self) -> set[str]:
        return {f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}",
                "http://127.0.0.1:5173", "http://localhost:5173"}
