"""Optional user-configured exclusions; incidental integrations are not specializations."""
import re

from app.core.config import Settings
from app.db.models import Vacancy


def specialization_block(vacancy: Vacancy) -> str | None:
    title = vacancy.title.casefold().replace('ё', 'е')
    description = vacancy.description.casefold().replace('ё', 'е')
    platform = r'(?<!\w)1[сc](?!\w)'
    if re.search(platform, title):
        return 'owner_excludes_1c_specialization'
    # Only a concrete specialization obligation, not incidental integration with 1С.
    patterns = (
        rf'(?:руководств\w*|управлен\w*)\s+(?:проектами?\s+)?(?:по\s+)?(?:внедрен\w*|разработк\w*|сопровожд\w*)\s+(?:систем\w*\s+)?{platform}',
        rf'(?:опыт|стаж)\s+(?:работы\s+)?(?:по\s+)?(?:внедрен\w*|разработк\w*|программирован\w*)\s+(?:систем\w*\s+)?{platform}',
        rf'(?:обязательно|обязателен|обязательна)\s+(?:практический\s+)?(?:опыт\s+)?(?:работы\s+)?(?:внедрения\s+)?{platform}',
        rf'сертификат\w*\s+{platform}\s*[:–-]?\s*(?:эксперт|специалист|эксплуататор)',
    )
    if any(re.search(p, description) for p in patterns):
        return 'owner_excludes_1c_specialization'
    return None


def preference_block(vacancy: Vacancy) -> str | None:
    employer = re.sub(r'[^а-яa-z0-9]+', ' ', vacancy.employer.casefold().replace('ё', 'е')).strip()
    settings = Settings()
    for name in settings.excluded_employers.split(','):
        normalized = re.sub(r'[^а-яa-z0-9]+', ' ', name.casefold().replace('ё', 'е')).strip()
        if normalized and re.search(r'(?<!\w)' + re.escape(normalized) + r'(?!\w)', employer):
            return 'owner_excludes_employer'
    return specialization_block(vacancy) if settings.exclude_1c_specialization else None


def preference_reason(vacancy: Vacancy) -> str | None:
    block = preference_block(vacancy)
    if block == 'owner_excludes_employer':
        return 'Работодатель исключён владельцем'
    if block:
        return 'Специализация на 1С исключена владельцем'
    return None
