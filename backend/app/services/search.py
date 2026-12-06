import hashlib
import re
from datetime import timedelta
from statistics import median
from typing import Any

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.models import Vacancy, VacancySnapshot, utc_now
from app.db.models_stage2 import SearchProfile, SearchRun, VacancyEvaluation
from app.domain.enums import Provenance
from app.domain.schemas import VacancyData
from app.services.catalog import audit
from app.services.vacancy_preferences import preference_block


class ProfileConfig(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    query: str = Field(min_length=1, max_length=300)
    keywords: list[str] = Field(min_length=1, max_length=25)
    negative_terms: list[str] = Field(default_factory=list, max_length=25)
    salary_net_min: int = Field(default=0, ge=0)
    salary_net_target: int = Field(default=0, ge=0)
    remote_required: bool = False
    missing_salary_fit: int = Field(default=75, ge=0, le=100)
    enabled: bool = True

    @model_validator(mode="after")
    def validate_profile(self) -> "ProfileConfig":
        if self.salary_net_target < self.salary_net_min:
            raise ValueError("Target salary cannot be below minimum")
        if any(not term.strip() for term in self.keywords + self.negative_terms):
            raise ValueError("Keywords cannot be empty")
        return self


def initialize_profiles(db: Session) -> None:
    if db.scalar(select(SearchProfile.id).limit(1)) is None:
        for name, query, words in (("Руководитель IT", "руководитель IT", ["руководитель", "it", "команда"]), ("Автоматизация и CRM", "автоматизация CRM", ["автоматиза", "crm", "интеграц"]), ("IT Delivery и PM", "IT project manager", ["project", "управление", "проект"])):
            config = ProfileConfig(name=name, query=query, keywords=words)
            db.add(SearchProfile(name=name, config=config.model_dump(mode="json"), enabled=True))
        db.commit()


def text_name(value: Any) -> str:
    return str(value.get("name", "")) if isinstance(value, dict) else ""


def mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def normalize_vacancy(raw: dict[str, Any]) -> VacancyData:
    salary = raw.get("salary_range") or raw.get("salary")
    comparable = False
    if isinstance(salary, dict):
        mode = mapping(salary.get("mode"))
        comparable = salary.get("currency") == "RUR" and salary.get("gross") is False and mode.get("id") == "MONTH"
    raw_formats = raw.get("work_format")
    formats = raw_formats if isinstance(raw_formats, list) else []
    ids = {x.get("id") for x in formats if isinstance(x, dict)}
    schedule = mapping(raw.get("schedule"))
    remote = "REMOTE" in ids or schedule.get("id") == "remote"
    remote_known = bool(ids or schedule.get("id"))
    snippet = mapping(raw.get("snippet"))
    description = raw.get("description") or " ".join(str(snippet.get(k) or "") for k in ("requirement", "responsibility"))
    description = re.sub(r"<[^>]*>", " ", str(description))
    def amount(key: str) -> int | None:
        value = salary.get(key) if comparable and isinstance(salary, dict) else None
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
    low, high = amount("from"), amount("to")
    inconsistent = low is not None and high is not None and low > high
    return VacancyData(external_id=str(raw["id"]), title=str(raw.get("name") or "Без названия"), employer=text_name(raw.get("employer")),
                       area=text_name(raw.get("area")), remote=remote, remote_known=remote_known, archived=bool(raw.get("archived")),
                       salary_from_net=None if inconsistent else low, salary_to_net=None if inconsistent else high,
                       salary_raw=salary if isinstance(salary, dict) else None, salary_visibility="inconsistent" if inconsistent else "published" if salary else "missing",
                       description=description, provenance=Provenance.HH_API)


def save_vacancy(db: Session, vacancy: VacancyData, provider: str) -> Vacancy:
    payload = vacancy.model_dump_json()
    sha = hashlib.sha256(payload.encode()).hexdigest()
    row = db.scalar(select(Vacancy).where(Vacancy.provider == provider, Vacancy.external_id == vacancy.external_id))
    fields = vacancy.model_dump(mode="json")
    if row is None:
        row = Vacancy(provider=provider, **fields, content_hash=sha)
        db.add(row)
        db.flush()
    else:
        for key, value in fields.items():
            setattr(row, key, value)
        row.content_hash = sha
    row.last_seen_at = utc_now()
    if db.scalar(select(VacancySnapshot.id).where(VacancySnapshot.vacancy_id == row.id, VacancySnapshot.content_hash == sha)) is None:
        db.add(VacancySnapshot(vacancy_id=row.id, payload=payload, provenance=vacancy.provenance.value, content_hash=sha))
    return row


def tokens(text: str) -> set[str]:
    return set(re.findall(r"[\w]+", text.casefold()))


def term_match(term: str, text: str, *, exact: bool = False) -> bool:
    term = term.casefold().strip()
    if not term:
        return False
    # Short abbreviations and stop words must be actual words, not substrings.
    suffix = r"(?!\w)" if exact or len(term) <= 3 or term.isascii() else ""
    return re.search(r"(?<!\w)" + re.escape(term) + suffix, text.casefold()) is not None


def salary_estimate(row: Vacancy, cohort: list[Vacancy]) -> dict[str, object] | None:
    if row.salary_visibility != "missing":
        return None
    evidence = []
    for candidate in cohort:
        if candidate.id == row.id or candidate.provider != row.provider or candidate.archived:
            continue
        if candidate.salary_from_net is None or candidate.salary_to_net is None:
            continue
        a, b = tokens(row.title), tokens(candidate.title)
        similarity = len(a & b) / max(1, len(a | b))
        if similarity < 0.3:
            continue
        format_match = candidate.remote == row.remote if candidate.remote_known and row.remote_known else False
        area_match = candidate.area == row.area if candidate.area and row.area else False
        evidence.append((candidate.employer == row.employer, similarity, format_match, area_match, candidate.id, candidate.salary_from_net, candidate.salary_to_net))
    evidence.sort(reverse=True)
    evidence = evidence[:15]
    if not evidence:
        return None
    points = [(e[5] + e[6]) // 2 for e in evidence]
    lower, middle, upper = min(e[5] for e in evidence), int(median(points)), max(e[6] for e in evidence)
    if len(evidence) < 5:
        lower = lower * 75 // 100
        upper = upper * 125 // 100
    now = utc_now()
    return {"low_net": lower, "median_net": middle, "high_net": upper, "sample_size": len(evidence),
            "confidence_label": "medium" if len(evidence) >= 5 else "low", "evidence_ids": [e[4] for e in evidence],
            "same_employer_count": sum(e[0] for e in evidence), "format_matches": sum(e[2] for e in evidence),
            "reason_codes": ["title_overlap", "known_net_salary", "same_provider"], "estimated_at": now.isoformat(), "expires_at": (now + timedelta(days=14)).isoformat()}


def evaluate(row: Vacancy, profile: ProfileConfig, cohort: list[Vacancy]) -> dict[str, object]:
    text = (row.title + " " + row.description).casefold()
    matched = [k for k in profile.keywords if term_match(k, text)]
    fit = min(100, round(100 * len(matched) / len(profile.keywords)))
    hard_stops = ["archived"] if row.archived else []
    if blocked := preference_block(row):
        hard_stops.append(blocked)
    if profile.remote_required and row.remote_known and not row.remote:
        hard_stops.append("not_remote")
    if any(term_match(term, text, exact=True) for term in profile.negative_terms):
        hard_stops.append("negative_term")
    if row.salary_to_net is not None and row.salary_to_net < profile.salary_net_min:
        hard_stops.append("salary_below_minimum")
    estimate = salary_estimate(row, cohort)
    salary_signal = "unknown"
    if row.salary_to_net is not None and row.salary_to_net < profile.salary_net_min:
        salary_signal = "confirmed_below"
    elif row.salary_from_net is not None and row.salary_from_net >= profile.salary_net_min:
        salary_signal = "confirmed_meets"
    elif estimate is not None:
        lower, upper = estimate["low_net"], estimate["high_net"]
        if isinstance(lower, int) and isinstance(upper, int):
            salary_signal = "likely_meets" if lower >= profile.salary_net_min else "likely_below" if upper < profile.salary_net_min else "uncertain"
    if hard_stops or fit < 35:
        decision = "skip"
    elif row.salary_from_net is not None and row.salary_from_net >= profile.salary_net_min and fit >= 65 and (not profile.remote_required or row.remote):
        decision = "apply"
    elif row.salary_visibility == "missing" and fit >= profile.missing_salary_fit and salary_signal != "likely_below":
        decision = "favorite"
    else:
        decision = "research"
    return {"fit_score": fit, "interest_score": fit, "career_score": None, "interview_signal_score": None, "risk_score": 100 if hard_stops else 30,
            "confidence": "low", "method": "keyword_profile_match_v1", "matched_terms": matched, "hard_stops": hard_stops, "decision": decision,
            "salary_estimate": estimate, "salary_visibility": row.salary_visibility, "salary_signal": salary_signal,
            "salary_questions": ["Какой бюджет позиции на руки?", "Есть ли фиксированная часть и бонусы?"] if row.salary_visibility == "missing" else [],
            "note": "Совпадение с поисковым профилем, не оценка опыта и не вероятность приглашения"}


def run_search(db: Session, profile: SearchProfile, rows: list[Vacancy], mode: str) -> SearchRun:
    config = ProfileConfig.model_validate(profile.config)
    cohort = list(db.scalars(select(Vacancy).where(Vacancy.provider == mode)))
    for row in rows:
        result = evaluate(row, config, cohort)
        stmt = insert(VacancyEvaluation).values(vacancy_id=row.id, profile_id=profile.id, result=result, created_at=utc_now())
        db.execute(stmt.on_conflict_do_update(index_elements=["vacancy_id", "profile_id"], set_={"result": stmt.excluded.result, "created_at": stmt.excluded.created_at}))
    run = SearchRun(profile_id=profile.id, profile_version=profile.version, mode=mode, result_count=len(rows))
    db.add(run)
    audit(db, "search_run", f"Профиль {profile.id}; {mode}; {len(rows)} вакансий")
    db.commit()
    return run
