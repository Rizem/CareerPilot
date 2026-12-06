from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VOCANAUT_", env_file=ROOT / ".env", populate_by_name=True)

    # Accept previous settings for in-place upgrades; new names take precedence.
    data_dir: Path = Field(default=ROOT / "data", validation_alias=AliasChoices("VOCANAUT_DATA_DIR", "CAREERPILOT_DATA_DIR"))
    port: int = Field(default=8768, ge=1024, le=65535, validation_alias=AliasChoices("VOCANAUT_PORT", "CAREERPILOT_PORT"))
    timezone: str = Field(default="UTC", validation_alias=AliasChoices("VOCANAUT_TIMEZONE", "CAREERPILOT_TIMEZONE"))
    dry_run: bool = Field(default=True, validation_alias=AliasChoices("VOCANAUT_DRY_RUN", "CAREERPILOT_DRY_RUN"))
    excluded_employers: str = Field(default="", validation_alias=AliasChoices("VOCANAUT_EXCLUDED_EMPLOYERS", "CAREERPILOT_EXCLUDED_EMPLOYERS"))
    exclude_1c_specialization: bool = Field(default=False, validation_alias=AliasChoices("VOCANAUT_EXCLUDE_1C_SPECIALIZATION", "CAREERPILOT_EXCLUDE_1C_SPECIALIZATION"))

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        ZoneInfo(value)
        return value

    @property
    def db_path(self) -> Path:
        directory = self.data_dir if self.data_dir.is_absolute() else ROOT / self.data_dir
        current = directory / "vocanaut.sqlite3"
        legacy = directory / "careerpilot.sqlite3"
        # Preserve the existing SQLite file (including WAL/SHM) in place.
        return legacy if not current.exists() and legacy.exists() else current

    @property
    def origins(self) -> set[str]:
        return {f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}",
                "http://127.0.0.1:5173", "http://localhost:5173"}
