# Privacy

CareerPilot is a local application for one user. It processes intentionally imported vacancy descriptions, resumes, professional facts, evidence documents, search settings, drafts, status events and usage records. SQLite and associated files live in the installation's data directory when started from the desktop; an independently started backend can use CAREERPILOT_DATA_DIR. Backups and logs can contain personal information. Do not commit or share this directory.

API secrets and authorization sessions are stored through Windows DPAPI for the current Windows user. Database content is not claimed to be encrypted at rest; protect the device and backups using OS security.

The local API binds to loopback. Its Host/Origin checks and client header reduce inadvertent cross-origin interactions; they do not establish protection against every other process running under the same account.

Local model processing stays on the configured local host. Cloud provider access is opt-in and subject to policy, provenance and provider configuration. Authorized requests can disclose the permitted context to that provider. Imported career-platform material and restricted career facts are not intended for cloud processing. Provider privacy terms remain applicable.

MCP is opt-in for public confirmed facts and is not an external action executor. External platform integration may transmit authentication requests when explicitly configured. No user-wide subscription quota is inferred from local usage counters.

To remove data: close the application and its local core, back up anything you intend to keep, then remove the configured data directory using the OS. Revoke linked account permissions with providers separately. Deleting local data does not delete copies already held by third parties.
