from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Vacancy
from app.db.models_stage2 import SearchProfile, VacancyEvaluation
from app.db.models_stage3 import CareerFact
from app.domain.enums import Provenance
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError
from app.services.model_runs import run_model


class LocalAssessment(BaseModel):
    summary: str = Field(max_length=1500)
    fact_ids: list[int] = Field(max_length=20)
    risks: list[str] = Field(max_length=8)
    questions: list[str] = Field(max_length=8)
    career_fit: int | None = Field(ge=0, le=100)


async def assess_local(db: Session, provider: CompatibleLLMProvider, vacancy: Vacancy,
                       profile: SearchProfile, evaluation: VacancyEvaluation) -> dict[str, object]:
    if provider.config.cloud:
        raise ModelError("Оценка вакансий доступна только локальной модели")
    facts = list(db.scalars(select(CareerFact).where(CareerFact.confirmed_at.is_not(None),
                         CareerFact.visibility == "public", CareerFact.provenance == "USER_SUPPLIED").order_by(CareerFact.id).limit(20)))
    result = await run_model(db, provider, "career_fit_local_v1", LocalAssessment,
        {"instruction": "Assess vacancy against confirmed facts only. Cite actual facts by ID. If no evidence, career_fit=null. Provide concise Russian summary, risks and interview questions. Salary estimate is uncertain, not actual pay.",
         "vacancy": {"title": vacancy.title, "description": vacancy.description[:2500], "employer": vacancy.employer},
         "profile": {"name": profile.name, "query": str(profile.config.get("query", ""))[:400]}, "salary_estimate": evaluation.result.get("salary_estimate"),
         "facts": [{"id": f.id, "value": f.value[:150]} for f in facts]},
        frozenset({Provenance(vacancy.provenance), Provenance.USER_SUPPLIED}))
    if not set(result.fact_ids).issubset({f.id for f in facts}):
        raise ModelError("Модель сослалась на неподтвержденные факты")
    if not result.fact_ids:
        result.career_fit = None
    assessment = {**result.model_dump(), "model": provider.config.model, "decision_unchanged": True,
                  "note": "Рекомендация локальной модели, не вероятность приглашения"}
    evaluation.result = {**evaluation.result, "local_assessment": assessment, "career_score": result.career_fit}
    db.commit()
    return assessment
