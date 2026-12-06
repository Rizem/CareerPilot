# CareerPilot

[Русский](README.ru.md) · [Product website](https://rizem.github.io/CareerPilot/) · [Releases](https://github.com/Rizem/CareerPilot/releases) · [Documentation](docs/architecture.md)

**Your career. Intelligent by design.**

AI-powered career management and automation platform for Windows 11.

Current product version: 3.10.11.

![CareerPilot](docs/assets/brand.svg)

![Windows 11](https://img.shields.io/badge/Platform-Windows%2011-107c10) ![Source available](https://img.shields.io/badge/Source-Available-238b75) ![License](https://img.shields.io/badge/License-PolyForm%20Noncommercial-238b75)

CareerPilot brings intelligent agents, personal knowledge management, language models, focused work queues and career analytics together in a local desktop application. It gives a job seeker a structured way to make decisions, prepare tailored applications and track outcomes.

![Native Windows workspace preview](docs/assets/desktop.png)
*Actual desktop interface rendered with example content.*

## Product vision

Career management is a continuous process, not a single vacancy search. CareerPilot connects goals, evidence about professional experience, job opportunities and preparation in one workspace. The user remains in control of facts, external interactions and final decisions.

## Capabilities

| Workspace | Functions |
|---|---|
| Agent | Context-aware assessment, evidence retrieval, clarification questions, draft preparation |
| Knowledge | Career facts, source documents, confirmation, visibility controls, versioned resumes |
| Opportunities | User-defined search profiles, explicit imports, relevance scoring, salary signals, favorites |
| Applications | Prioritization, local cover letters, review gates, batch preparation |
| Analytics | Funnel, invitations, interviews, offers, rejections and salary evidence |
| Integrations | Local models, OpenAI-compatible providers, opt-in local MCP, available read-only integration paths |

## How it works

1. Define career goals, search profiles and constraints.
2. Import selected vacancy information and confirm evidence about your experience.
3. Assess the vacancy using transparent rules and a model with retrieved evidence.
4. Resolve missing evidence, choose a resume version and prepare a draft.
5. Review the draft and complete any external action yourself.
6. Record outcomes and review career analytics.

## AI & knowledge

CareerPilot uses structured language model output, lexical retrieval over confirmed career facts, validation of cited fact IDs and a separate queue of questions. It does not claim vector search. Local and OpenAI-compatible providers are supported; provider setup and availability are user responsibilities.

## Architecture

The WPF desktop consumes a local FastAPI service. SQLAlchemy and SQLite provide persistent storage; Alembic handles migrations. An offline web interface and explicit stdio MCP integration provide additional interfaces. Cloud processing is conditional on consent and provenance. External application submission and employer messaging are not automated.

See [system architecture](docs/architecture.md), [decisions](docs/adr/README.md), [data and integrations](docs/data-integrations.md) and [product case study](docs/case-study.md).

## Technology stack

- C# / WPF / .NET 10, Windows 11
- Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic
- SQLite, DPAPI, APScheduler
- JavaScript / HTML / CSS; React / TypeScript source
- Local Ollama-compatible model and cloud OpenAI-compatible integration
- MCP, Pytest, Ruff, mypy, .NET self-tests

## Installation & quick start

Windows 11 x64, .NET 10 Desktop Runtime and Python 3.12 via uv are required. Use a clean extraction folder, not the temporary download location. See the [installation and configuration guide](docs/installation.md) for the current release procedure and requirements.

For development, install uv and the .NET 10 SDK. Run `uv sync --locked --python 3.12` inside backend, then `Build_Desktop.cmd`. Use `Start_CareerPilot_Agent.cmd` to start the application. A browser workspace can be opened with `Start_CareerPilot_Web.cmd`.

## Security & privacy

Data is kept in local SQLite and credentials use Windows DPAPI. The service is designed for loopback access. Only permitted user-supplied information can be passed to cloud models after consent; review provider terms before enabling. CareerPilot does not bypass platform restrictions, scrape private sessions or send applications on the user's behalf. See [privacy](PRIVACY.md) and [security](SECURITY.md).

## Documentation

- [Installation and configuration](docs/installation.md)
- [Architecture](docs/architecture.md)
- [Data and integration contracts](docs/data-integrations.md)
- [Architecture decisions](docs/adr/README.md)
- [Product case](docs/case-study.md)
- [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md)

## License

Source Available — [PolyForm Noncommercial License 1.0.0](LICENSE). Third-party components keep their own licenses. See [commercial licensing](COMMERCIAL_LICENSING.md) and [contribution policy](CONTRIBUTING.md).

## Author

**Alexander Inkin — Product Creator & Solution Architect.**

Product design, requirement specification, solution architecture, AI integrations, workflow automation and AI-assisted development.

[GitHub profile](https://github.com/Rizem)
