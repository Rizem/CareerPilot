from enum import Enum


class CapabilityStatus(str, Enum):  # noqa: UP042 - compatibility with Python 3.10 diagnostics
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    FORBIDDEN = "forbidden"
    UNTESTED = "untested"
    TEMPORARILY_UNAVAILABLE = "temporarily_unavailable"


class Provenance(str, Enum):  # noqa: UP042 - compatibility with Python 3.10 diagnostics
    USER_SUPPLIED = "USER_SUPPLIED"
    HH_API = "HH_API"
    PUBLIC_EXTERNAL = "PUBLIC_EXTERNAL"
    EMPLOYER_CHAT = "EMPLOYER_CHAT"
    HH_DERIVED = "HH_DERIVED"
    MODEL_DERIVED = "MODEL_DERIVED"
    UNKNOWN = "UNKNOWN"
    DEMO = "DEMO"
