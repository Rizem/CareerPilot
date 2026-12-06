# System architecture

CareerPilot is a local-first, single-user application. The system boundary is the Windows installation; the model provider and career platform are external, user-authorized systems.

## System context

```mermaid
flowchart TB
  U["Job seeker"] --> CP["CareerPilot"]
  CP --> L["Local LLM"]
  CP -->|"Consent-gated requests"| C["Cloud LLM"]
  U -->|"Review and external actions"| HH["Career platform"]
  HH -->|"Selected observations"| U
```

## Containers and deployment

```mermaid
flowchart TB
  subgraph PC["Windows 11 workstation"]
    W["WPF desktop"]
    B["Browser workspace"]
    M["Local MCP client"]
    API["FastAPI service on loopback"]
    DB[("SQLite")]
    S["DPAPI secret store"]
    W --> API
    B --> API
    M --> API
    API --> DB
    API --> S
  end
  API -->|"Configured endpoint"| L["Local model"]
  API -->|"Allowed context and consent"| C["Cloud provider"]
```

The native desktop discovers the installation root from its executable location, manages an owned local service if needed, and uses its local API. The web workspace is served from the backend. No remote server is needed for local functionality. The update manager builds, tests, fingerprints and activates immutable desktop releases and retains a recoverable predecessor.

## Components

| Component | Source | Responsibility |
|---|---|---|
| Desktop | desktop/ | WPF screens, Fluent styling, client, local release validation |
| Web | frontend/offline/ | Primary offline web UI |
| REST | backend/app/api/v1/ | Validation and orchestration at boundaries |
| Agent | services/agent.py, pilot.py | Questions, retrieval, assessment, shortlist and local batch workflow |
| Writing | letter_generation.py, writing_style.py | Evidence-grounded generation, review and feedback |
| Search | search.py, manual_hh.py | Profile scoring, observation imports and salary evidence |
| Knowledge | resumes.py | Sources, facts, confirmation and resume versions |
| Analytics | analytics.py | Provenance-aware outcomes and aggregates |
| Storage | db/, migrations/ | SQLite, schema evolution and backups |
| Provider adapters | integrations/ | Model, HH read paths, MCP |

## Agent task lifecycle

```mermaid
sequenceDiagram
  actor U as User
  participant A as Agent
  participant K as Knowledge store
  participant L as Model
  U->>A: Select vacancy and profile
  A->>K: Retrieve confirmed evidence
  K-->>A: Facts and provenance
  A->>L: Structured assessment request
  L-->>A: Assessment and evidence references
  A->>A: Validate response and constraints
  alt Missing evidence
    A-->>U: Clarification questions
    U->>K: Confirm new fact
  else Sufficient evidence
    A-->>U: Reviewable draft and rationale
  end
```

Assessment is bounded orchestration, not autonomous browser control. Deterministic checks decide eligibility; model output is validated. A model failure cannot be treated as a successfully prepared letter.

## Knowledge retrieval and data flow

```mermaid
flowchart TB
  I["Imported document or user answer"] --> F["Candidate facts"]
  F --> R{"Owner confirmation"}
  R -->|Confirmed| K[("Career facts")]
  R -->|Unconfirmed| Q["Review queue"]
  K --> T["Lexical relevance retrieval"]
  T --> P{"Visibility and provenance policy"}
  P -->|Allowed| L["Structured model request"]
  L --> V["Validate cited evidence"]
  V --> O["Assessment or draft"]
  O --> Q
```

Facts and sources are explicit. Retrieval uses relevance scoring and confirmed evidence; no embedding/vector index is claimed. The local model may use eligible local context, but cloud and MCP access have separate privacy policies. Review controls keep model suggestions separate from owner-confirmed facts.

See [data and integrations](data-integrations.md) and [ADR catalogue](adr/README.md).
