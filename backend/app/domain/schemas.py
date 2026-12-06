from pydantic import BaseModel, Field, model_validator

from app.domain.enums import Provenance


class VacancyData(BaseModel):
    external_id: str
    title: str
    employer: str
    area: str
    remote: bool
    salary_from_net: int | None = Field(default=None, ge=0)
    salary_to_net: int | None = Field(default=None, ge=0)
    description: str
    provenance: Provenance = Provenance.DEMO
    remote_known: bool = True
    archived: bool = False
    salary_raw: dict[str, object] | None = None
    salary_visibility: str = "unknown"

    @model_validator(mode="after")
    def salary_status(self) -> "VacancyData":
        if self.salary_visibility == "unknown" and self.provenance == Provenance.DEMO:
            self.salary_visibility = "published" if self.salary_from_net is not None or self.salary_to_net is not None else "missing"
        return self


class MockScore(BaseModel):
    fit_score: int = Field(ge=0, le=100)
    explanation: str


class VacancyView(VacancyData):
    id: int
    fit_score: int | None
    explanation: str | None
    favorite: bool


class StatusView(BaseModel):
    mode: str
    dry_run: bool
    paused: bool
    timezone: str
    vacancies: int
    favorites: int
    external_writes_enabled: bool
    hh_provider: str
    llm_provider: str
