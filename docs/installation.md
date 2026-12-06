# Installation and configuration

## Requirements

- Windows 11 x64 and .NET 10 Desktop Runtime (SDK for source builds).
- uv and Python 3.12; network access is needed for first dependency installation.
- Optional: a local LLM provider such as Ollama, with a supported model chosen for the machine's available memory.

## Source setup

Clone or extract the source into a writable, permanent directory. Keep the entire installation tree together.

1. Install uv and .NET 10 Desktop SDK from the official vendors.
2. From backend execute `uv sync --locked --python 3.12`.
3. From the root run `Build_Desktop.cmd`. The build includes tests and a desktop self-test before activation.
4. Launch via `Start_CareerPilot_Agent.cmd`.
5. Configure profiles, import your own facts and set up a model provider from Integrations.

Without a model, rule-based matching and local data management remain available; some generated outputs require a configured and working model.

## Configuration

Copy .env.example to .env if you require settings beyond defaults. Keep it private. The desktop expects port 8768; leave the default unless you operate the local web core independently.

| Setting | Description |
|---|---|
| CAREERPILOT_DATA_DIR | Writable local data directory for independently launched backend; the desktop uses installation data/ |
| CAREERPILOT_TIMEZONE | IANA timezone, default UTC |
| CAREERPILOT_PORT | Local API port, 8768 for desktop |
| CAREERPILOT_DRY_RUN | Keep enabled |
| CAREERPILOT_EXCLUDED_EMPLOYERS | Optional comma-separated names |
| CAREERPILOT_EXCLUDE_1C_SPECIALIZATION | Optional specialist-role exclusion |

The application uses its own UI for model endpoints, account setup and secrets. Review [privacy](../PRIVACY.md) before granting cloud data consent. Model availability depends on the chosen provider.

## Release downloads

Use [GitHub Releases](https://github.com/Rizem/CareerPilot/releases) for verified assets when available. Verify provided SHA-256 hashes using `Get-FileHash -Algorithm SHA256`. A framework-dependent Windows binary requires the Desktop Runtime and its full installation directory, not just the EXE. Unsigned releases may trigger Windows SmartScreen; no signing status is implied.

For the Windows x64 ZIP package, extract all files to a permanent writable directory, install the prerequisites, run Install_CareerPilot.cmd, and launch with Launch_CareerPilot.cmd. To uninstall, close the application and remove the extracted program directory only after backing up or relocating any data you want to keep. This is a portable package with dependency bootstrap, not a signed MSI installer.

## Updating and removing

The source updater performs a local validated desktop rebuild and retains the preceding executable. Use Update_CareerPilot.cmd and its rollback command if appropriate. Back up the data directory before installing a new version; executable rollback does not reverse database migrations. Close the program before moving or removing its files. Remove or retain the data directory deliberately, and revoke provider permissions separately.
