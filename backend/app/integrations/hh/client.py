import json
from pathlib import Path
from typing import Protocol

from app.domain.schemas import VacancyData


class HHClient(Protocol):
    async def search_vacancies(self, query: str = "") -> list[VacancyData]: ...


class FakeHHClient:
    """Reads synthetic fixture data only. It has no HTTP client or write methods."""

    def __init__(self, fixture: Path) -> None:
        self.fixture = fixture

    async def search_vacancies(self, query: str = "") -> list[VacancyData]:
        items = [VacancyData.model_validate(item) for item in json.loads(self.fixture.read_text(encoding="utf-8"))]
        needle = query.casefold().strip()
        return [item for item in items if needle in f"{item.title} {item.description}".casefold()]
