# Contributing

Install Python 3.12 via uv, .NET 10 SDK and Node.js for the optional React workspace. Run `uv sync --locked --python 3.12` in backend. Run `python -m pytest`, `python -m ruff check app`, `python -m mypy app` in backend using its virtual environment. Check the offline web workspace with `node --check frontend/offline/app.js`. Build and run desktop self-tests before proposing desktop changes.

Use small PRs, explain tradeoffs, add regression tests, and preserve provenance and explicit review boundaries. Never include real resumes, applicant data, secrets, local databases or private employer communication.

External contributions require a separate contributor permission agreement sufficient for maintaining the project and its possible dual licensing. Submitting a PR does not automatically transfer copyright. Agree terms with the maintainer before substantial contributions are accepted.
