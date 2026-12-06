# Architecture decision records

Retrospective analysis of the current implementation, not a fabricated historical decision log.

| Decision | Context and alternatives | Current solution | Benefits and tradeoffs |
|---|---|---|---|
| ADR-01 Desktop | Browser-only, Electron or native UI | WPF/.NET 10 | Windows-native layout and visuals; Windows-specific deployment |
| ADR-02 Backend | Single desktop process vs separate API | Python FastAPI on loopback | Clear contracts, AI ecosystem, independent tests; additional runtime |
| ADR-03 Models | One provider vs adapters | Local and compatible cloud providers | Choice and resilience; configuration and privacy complexity |
| ADR-04 Knowledge | Free text vs explicit evidence | Structured facts, sources, questions and visibility | Traceability and owner control; confirmation overhead |
| ADR-05 Retrieval | Vector index vs lexical retrieval | Confirmed fact relevance and structured responses | Simple reproducible storage; semantic recall limitations |
| ADR-06 Workflow | Autonomous external actions vs review | Local batch drafting and explicit user decisions | Controlled external effects; manual final interactions |
| ADR-07 Storage | Hosted DB vs embedded | SQLite + SQLAlchemy/Alembic | Local ownership, migration and backup; single-user scope |
| ADR-08 Analytics | Single global aggregate vs provenance-aware events | Local funnel and outcome-derived reporting | Explainability; requires reliable status recording |
| ADR-09 Integrations | Implicit reuse of sessions vs explicit credentials | User-configured providers and local MCP | Clear boundaries; setup and provider limitations |
| ADR-10 Security | Remote-facing API vs loopback | Local access, policy checks, DPAPI credentials | Limits exposure; not a sandbox from all local processes |
| ADR-11 License | Permissive open source vs restricted source | PolyForm Noncommercial | Study/modification and noncommercial access; commercial rights reserved |
| ADR-12 Updates | Overwrite active executable vs immutable releases | Fingerprints, self-test, verified activation and rollback | Recovery and integrity; needs build/runtime prerequisites |

These conclusions describe observable implementation patterns. They can be revisited when product scope or deployment requirements evolve.
