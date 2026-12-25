# 01: Legacy `sync_watermark` Schema Auto-Migration & Timestamp Normalization

**What to build:** Ensure users upgrading an existing local SQLite database (**Evergreen Vault**) from earlier versions—covering both the pre-v2.1.0 schema missing `updated_at` and the older `last_synced_timestamp` schema missing both `last_successful_sync` and `updated_at`—automatically gain the required `sync_watermark` columns during idempotent database initialization without losing existing rows or legacy columns. Normalize valid legacy ISO datetime strings and numeric timestamps into positive Unix epoch seconds (falling back safely to `newer_than:30d` when blank or unparseable) so routine `Mail` **Release Source** syncs transition cleanly from `newer_than:30d` to `after:<watermark>`.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Idempotent database initialization checks `sync_watermark` columns and adds missing `last_successful_sync` and `updated_at` columns non-destructively while preserving extra legacy columns (e.g. `last_sync_count`, `sync_status`).
- [x] When a legacy `last_synced_timestamp` column exists and `last_successful_sync` is empty, existing timestamps are backfilled without loss so incremental sync preserves its boundary on the first run after upgrade.
- [x] Valid stored numeric or ISO datetime **Sync Watermark** values normalize into positive Unix timestamp strings for `after:<watermark>` queries; empty, non-positive, or unparseable values safely fall back to `newer_than:30d`.
- [x] Automated integration tests over real temporary legacy SQLite databases verify repeated initialization idempotency, backfill/normalization, and the first-to-second cycle shift from `newer_than:30d` to `after:<watermark>`.
