# Third-party notices

CareerPilot's source is separately licensed under PolyForm Noncommercial. The following independently licensed components are referenced by the build and dependency manifests. No rights over those components are claimed by CareerPilot.

| Component | License family (installed Python distribution metadata where applicable) |
|---|---|
| FastAPI, Pydantic, Pydantic Settings, SQLAlchemy, Alembic, APScheduler | MIT |
| MCP Python SDK, PyJWT, Pytest, Ruff, mypy | MIT |
| Uvicorn, HTTPX, pypdf, ReportLab | BSD family |
| python-docx | MIT |
| python-multipart, tzdata | Apache-2.0 |
| Cryptography | Apache-2.0 OR BSD-3-Clause |
| .NET / WPF | MIT; Microsoft runtime redistribution terms also apply |
| React, React DOM, Radix UI, TanStack Query, Vite, TypeScript | MIT or Apache-2.0 as specified upstream |
| SQLite | Public domain; Python binary packaging has separate terms |

The Python dependency graph is pinned in backend/uv.lock; npm manifests describe the optional web build. Install packages from their original distribution channels, which carry their upstream metadata and license notices. .NET and Python runtimes are prerequisites, not bundled in this release candidate. The application icon is based on the project's existing vector artwork; system fonts are not redistributed. External trademarks belong to their owners.

Before bundling third-party binaries or assets into a new release, review their exact versions and accompanying license files, copy required notices into the distribution, and resolve any incompatible terms. This source dependency inventory is not a blanket relicensing of transitive code.
