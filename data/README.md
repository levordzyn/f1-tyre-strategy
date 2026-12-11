# Runtime data

This directory holds generated, private runtime data and is ignored by Git.

Expected local files:

- `tyre.db` — main SQLite database (OpenF1 + FastF1 tables)
- `f1.db` — optional read-only reference database
- `backups/` — local database backups

None of these files belong in the public repository. Regenerate the database
with the ingestion commands in the project README.
