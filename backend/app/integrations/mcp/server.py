"""Local stdio MCP. Raw HH-derived records deliberately do not leave CareerPilot."""
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

from app.core.config import Settings

mcp = FastMCP("CareerPilot local")


def call(path: str, method: str = "GET", body: dict[str, object] | None = None) -> Any:
    with httpx.Client(base_url=f"http://127.0.0.1:{Settings().port}/api/v1", timeout=180, trust_env=False, follow_redirects=False) as client:
        response = client.request(method, path, json=body, headers={"X-CareerPilot-Client": "local"})
        response.raise_for_status()
        return response.json()


@mcp.tool()
def career_get_status() -> dict[str, object]:
    """Operational state only: pause and externally disabled writes."""
    raw = call("/status")
    return {k: raw[k] for k in ("dry_run", "paused", "external_writes_enabled", "timezone")}


@mcp.tool()
def career_get_capabilities() -> list[dict[str, object]]:
    """Read registry flags, not HH raw records."""
    return [{k: item[k] for k in ("feature", "enabled", "status", "fallback")} for item in call("/capabilities")]


@mcp.tool()
def vacancies_search(query: str = "") -> list[dict[str, object]]:
    """Search synthetic fixtures. Real HH data stays in the local UI."""
    from urllib.parse import urlencode
    rows = call("/vacancies?" + urlencode({"q": query, "limit": 100}))
    return [item for item in rows if item.get("provenance") == "DEMO"]


@mcp.tool()
def applications_summary(days: int = 30) -> dict[str, object]:
    """Synthetic analytics only; no HH-derived data exported to an unknown model."""
    return call(f"/analytics/overview?provider=mock&days={max(1, min(days, 365))}")["overview"]


@mcp.tool()
def application_prepare(vacancy_id: int, resume_version_id: int) -> dict[str, object]:
    """Prepare local proposal only. No external send and no personal/HH-derived text returned."""
    result = call("/applications/prepare", "POST", {"vacancy_id": vacancy_id, "resume_version_id": resume_version_id})
    return {"proposal_id": result["id"], "requires_approval": True, "summary": "Локальный черновик: проверить в GUI", "external_write": False}


@mcp.tool()
def career_pause() -> dict[str, object]:
    """Pause through the same local REST policy used by the GUI."""
    return call("/settings/pause", "POST")


@mcp.tool()
def career_agent_dashboard() -> dict[str, object]:
    """Minimal operational counts only; no private text or HH records."""
    raw = call("/agent/dashboard")
    return {k: raw[k] for k in ("questions_open", "questions_answered", "confirmed_facts", "unconfirmed_facts", "external_write")}


@mcp.tool()
def career_request_knowledge(topic: str, question: str, reason: str = "Нужен факт для персонализации") -> dict[str, object]:
    """Create a knowledge question for manual owner confirmation in CareerPilot. Never supply/confirm answers yourself."""
    result = call("/agent/questions", "POST", {"topic": topic, "question": question, "reason": reason})
    return {"question_id": result["id"], "status": result["status"], "owner_review": True}


@mcp.tool()
def career_agent_assess(vacancy_id: int, profile_id: int) -> dict[str, object]:
    """Run local-only RAG on an already imported observation; inspect output in local GUI."""
    result = call(f"/agent/assess/{vacancy_id}", "POST", {"profile_id": profile_id, "provider": "local"})
    return {"run_id": result["id"], "questions": len(result["result"]["question_ids"]), "external_write": False}


@mcp.tool()
def career_memory_lookup(query: str, top_k: int = 8) -> dict[str, object]:
    """Retrieve only confirmed public user-owned facts after the owner enables MCP disclosure in the GUI. No private, NDA or HH-derived records."""
    return call("/agent/mcp-memory", "POST", {"query": query, "top_k": max(1, min(top_k, 8))})


@mcp.tool()
def career_intake_preview(items: list[dict[str, Any]]) -> dict[str, object]:
    """Validate explicitly supplied HH observations, without visiting URLs or persisting anything. Review and commit in the local GUI."""
    result = call("/agent/intake", "POST", {"items": items, "confirm": False})
    return {"total": len(result["rows"]), "new": sum(row["status"] == "new" for row in result["rows"]), "existing": sum(row["status"] == "existing" for row in result["rows"]), "committed": False}


if __name__ == "__main__":
    mcp.run(transport="stdio")
