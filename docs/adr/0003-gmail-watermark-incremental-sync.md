# 0003. Gmail Watermark Incremental Synchronization

Email sync queries against the Gmail API utilize a Unix timestamp watermark boundary (`after:<timestamp>`) stored in SQLite to achieve efficient, non-redundant incremental scanning.

## Context
A user's Gmail mailbox may contain years of historical emails. Fetching all matching emails on every sync run would exhaust Gmail API quotas, degrade response times, and redundantly re-parse already ingested releases.

## Decision
We maintain a singleton table `sync_watermark` recording `last_successful_sync` (Unix timestamp string) alongside `updated_at` (UTC ISO-8601 timestamp). Routine sync queries validate and normalize `last_successful_sync` into a positive Unix timestamp and append `after:{watermark}` to the Gmail search query string (falling back safely to `newer_than:30d` when the table is empty or holds legacy unparseable values). Full historical rescanning is supported as an explicit opt-in parameter (`force_rescan=true`), which ignores the watermark and falls back to a 30-day default window (`newer_than:30d`).

To guarantee lossless in-place upgrades across historical SQLite schemas, `init_db()` idempotently inspects `sync_watermark` via `PRAGMA table_info`, adds any missing `last_successful_sync` or `updated_at` columns, backfills `last_successful_sync` from legacy `last_synced_timestamp` values when present, and normalizes legacy ISO datetime strings into Unix timestamps. Local SQLite `sync_watermark` read/write boundaries are isolated from remote Gmail API query/authentication error handling so local persistence anomalies never misreport as Gmail API errors, never revoke OAuth credentials, and never discard already-committed **Release** counts.

## Consequences
- **Minimal API Footprint**: Typical incremental sync cycles inspect only a handful of newly arrived messages.
- **Seamless Legacy Schema Upgrade**: Existing databases from earlier versions upgrade in place without manual table resets or repeated 30-day fallback scans.
- **Concurrency & Fault Isolation**: Background sync is guarded by an in-memory `asyncio.Lock` to prevent race conditions during watermark updates, while local watermark persistence errors surface dedicated `sync_watermark_error` diagnostics independently of Gmail OAuth health.
