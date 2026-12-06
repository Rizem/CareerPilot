from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.domain.enums import Provenance
from app.domain.schemas import MockScore

T = TypeVar("T", bound=BaseModel)


class LLMProvider(Protocol):
    async def structured_generate(self, task: str, schema: type[T], inputs: dict[str, object],
                                  provenance: frozenset[Provenance]) -> T: ...


class MockLLMProvider:
    async def structured_generate(self, task: str, schema: type[T], inputs: dict[str, object],
                                  provenance: frozenset[Provenance]) -> T:
        if task != "demo_score_v1" or schema is not MockScore or provenance != {Provenance.DEMO}:
            raise ValueError("Mock provider supports only synthetic demo scoring")
        text = str(inputs.get("title", "")).casefold()
        fit = 50 + 15 * sum(term in text for term in ("руководитель", "it", "автоматиза"))
        return schema.model_validate({"fit_score": fit, "explanation": "Синтетическая эвристика для проверки интерфейса; не оценка вашего опыта."})
