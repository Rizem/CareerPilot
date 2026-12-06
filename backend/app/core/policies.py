from dataclasses import dataclass

from app.domain.enums import Provenance


@dataclass(frozen=True)
class Decision:
    permitted: bool
    reason: str


def authorize_external_write(*, dry_run: bool, paused: bool) -> Decision:
    """Fail closed until the executor, grants and capability probes are implemented."""
    if paused:
        return Decision(False, "paused")
    if dry_run:
        return Decision(False, "dry_run")
    return Decision(False, "live_write_not_implemented")


def authorize_cloud(sources: frozenset[Provenance], *, consent: bool) -> Decision:
    # Reject unknown/mixed lineage by default. No exception for transformed HH data.
    if not sources or not sources <= {Provenance.USER_SUPPLIED}:
        return Decision(False, "restricted_or_unknown_lineage")
    if not consent:
        return Decision(False, "cloud_consent_required")
    return Decision(True, "user_supplied_with_consent")


def derived_lineage(*sources: frozenset[Provenance]) -> frozenset[Provenance]:
    parents: frozenset[Provenance] = frozenset().union(*sources) if sources else frozenset({Provenance.UNKNOWN})
    return parents | {Provenance.MODEL_DERIVED} | (
        {Provenance.HH_DERIVED} if parents & {Provenance.HH_API, Provenance.EMPLOYER_CHAT}
        else set()
    )
