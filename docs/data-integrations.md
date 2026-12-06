# Data model and integration boundaries

SQLite stores application data; SQLAlchemy models live in backend/app/db and versioned Alembic migrations in backend/migrations. Tables are created and evolved on startup. Backups preserve local recovery. No private database or session is distributed.

```mermaid
erDiagram
  VACANCIES ||--o{ VACANCY_SNAPSHOTS : versions
  VACANCIES ||--o{ APPLICATIONS : relates
  SEARCH_PROFILES ||--o{ VACANCY_EVALUATIONS : evaluates
  VACANCIES ||--o{ VACANCY_EVALUATIONS : scored
  RESUMES ||--o{ RESUME_VERSIONS : versions
  CAREER_FACTS ||--o{ KNOWLEDGE_QUESTIONS : answers
  VACANCIES ||--o{ AGENT_RUNS : assessed
  APPLICATIONS ||--o{ COVER_LETTERS : drafts
```

This is a domain-level view; consult the SQLAlchemy models for exact optionality and fields.

| Domain | Stored data |
|---|---|
| Opportunities | Vacancy observations, snapshots, provenance, favorites and search results |
| Search | Versioned profile configuration, evaluations, matching terms and salary evidence |
| Knowledge | Documents, facts, confirmation and visibility, questions and agent runs |
| Resumes | Resume families, version content, fact references and approval states |
| Applications | Local draft status, letter versions, review, outcomes, action audit |
| Communications | Locally recorded conversations, messages and draft history |
| Operations | Local jobs, usage budgeting and audit records |

## Integration matrix

| Interface | Mechanism | Boundary |
|---|---|---|
| Desktop and offline web | REST on 127.0.0.1:8768 | Local, Host/Origin policy and local client header |
| Local model | OpenAI-compatible endpoint; Ollama/Qwen-specific structured output support | User configuration; no automatic account access |
| Cloud model | OpenAI-compatible endpoint and a separate authorization implementation | Explicit configuration, consent, provenance checks and budget |
| MCP | Local stdio tools | No external send; public facts only with an additional opt-in |
| Career platforms | Explicit JSON/CSV observation import and existing read-only adapter | User-provided data and authorization; feature availability varies |

The project is independent of the services named above. Consult the current provider terms before connecting: [HH developer agreement](https://dev.hh.ru/admin/developer_agreement) and [OpenAI developer documentation](https://platform.openai.com/docs/overview). A successful authentication handshake alone does not guarantee an authorized capability. Do not use unsupported services or automate any action against platform restrictions.

## API and lifecycle

The FastAPI application defines the API in backend/app/api/v1/. Key domains include health/status, search, resumes, agent, applications, analytics, integrations, inbox and operations. The local OpenAPI document is available from the started service at /docs; endpoint names are defined by the source.

MCP is launched with Start_MCP.cmd after starting the local core. External submissions and employer messaging are explicitly excluded. Imports require preview/review where applicable; decisions and generated drafts are persisted for inspection.

## Operational behavior

Credentials are protected using DPAPI. Restrict the service to loopback; it is not a multi-tenant internet API. Malformed data, model errors and missing credentials should surface locally. A provider can deny a capability, or become unavailable. Avoid retrying actions blindly; review status and provider configuration.
