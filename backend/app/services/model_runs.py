import json
from datetime import datetime, timezone
from typing import TypeVar

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import utc_now
from app.db.models_stage7 import ModelRun
from app.domain.enums import Provenance
from app.integrations.llm.compatible import CompatibleLLMProvider, ModelError

T = TypeVar("T", bound=BaseModel)
UTC = timezone.utc  # noqa: UP017


def chatgpt_budget_status(db: Session, daily_limit: int, monthly_limit: int, *, now: datetime | None = None) -> dict[str, object]:
    """Report the same UTC counters used by run_model; these are not plan quotas."""
    today = (now or utc_now()).astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    month = today.replace(day=1)
    records = list(db.scalars(select(ModelRun).where(ModelRun.provider == "chatgpt", ModelRun.created_at >= month)))
    daily = [r for r in records if r.created_at.replace(tzinfo=UTC) >= today]

    def period(rows: list[ModelRun], limit: int) -> dict[str, int]:
        counted = sum(r.budget_tokens for r in rows)
        return {"limit": limit, "counted": counted, "remaining": max(0, limit - counted),
                "requests": len(rows), "actual_tokens": sum(r.usage.get("total_tokens", 0) for r in rows),
                "estimated_requests": sum("total_tokens" not in r.usage for r in rows)}

    return {"scope": "careerpilot_only", "timezone": "UTC", "daily": period(daily, daily_limit), "monthly": period(records, monthly_limit)}


async def run_model(db: Session, provider: CompatibleLLMProvider, task: str, schema: type[T], inputs: dict[str, object], provenance: frozenset[Provenance]) -> T:  # noqa: UP047
    cfg = provider.config
    name = getattr(provider, "provider_name", "cloud" if cfg.cloud else "local")
    # Conservative input bound, not a claim about tokenizer count.
    reserve = len(json.dumps(inputs, ensure_ascii=False).encode()) + len(json.dumps(schema.model_json_schema()).encode()) + 1000 + cfg.max_output_tokens
    now = utc_now()
    daily_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = daily_start.replace(day=1)
    records = list(db.scalars(select(ModelRun).where(ModelRun.provider == name, ModelRun.created_at >= month_start)))
    daily = [r for r in records if r.created_at.replace(tzinfo=UTC) >= daily_start]
    if cfg.cloud and (sum(r.budget_tokens for r in daily) + reserve > cfg.daily_token_budget or sum(r.budget_tokens for r in records) + reserve > cfg.monthly_token_budget):
        raise ModelError("Достигнут бюджет токенов облака")
    if cfg.cloud and (cfg.daily_cost_cap_microusd is not None or cfg.monthly_cost_cap_microusd is not None):
        if cfg.input_price_microusd_per_million is None or cfg.output_price_microusd_per_million is None or any(r.cost_microusd is None for r in records):
            raise ModelError("Для денежного бюджета нужны тарифы и известные затраты")
        cap_cost = (reserve * max(cfg.input_price_microusd_per_million, cfg.output_price_microusd_per_million) + 999999) // 1000000
        if (cfg.daily_cost_cap_microusd is not None and sum(r.cost_microusd or 0 for r in daily) + cap_cost > cfg.daily_cost_cap_microusd) or (cfg.monthly_cost_cap_microusd is not None and sum(r.cost_microusd or 0 for r in records) + cap_cost > cfg.monthly_cost_cap_microusd):
            raise ModelError("Достигнут денежный бюджет облака")
    run = ModelRun(provider=name, model=cfg.model, prompt_version=task, provenance=sorted(p.value for p in provenance), status="pending", usage={}, budget_tokens=reserve, cost_microusd=None)
    db.add(run)
    db.commit()
    try:
        result = await provider.structured_generate(task, schema, inputs, provenance)
        run.status = "success"
        return result
    except ModelError:
        run.status = "failed_or_blocked"
        raise
    finally:
        run.usage = provider.usage
        if isinstance(provider.usage.get("total_tokens"), int):
            run.budget_tokens = provider.usage["total_tokens"]
        if cfg.input_price_microusd_per_million is not None and cfg.output_price_microusd_per_million is not None and "prompt_tokens" in provider.usage and "completion_tokens" in provider.usage:
            run.cost_microusd = (provider.usage["prompt_tokens"] * cfg.input_price_microusd_per_million + provider.usage["completion_tokens"] * cfg.output_price_microusd_per_million + 999999) // 1000000
        db.commit()
