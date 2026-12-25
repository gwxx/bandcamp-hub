# 02: Watermark Error-Boundary Isolation, Runtime Self-Heal & ADR/Upgrade Docs Sync

**What to build:** Split the `Mail` synchronization phase into three isolated error boundaries—local **Sync Watermark** read, remote Gmail API query/ingestion, and local **Sync Watermark** write—so local SQLite errors never misreport as `Gmail API 查詢異常` or trigger OAuth credential revocation (even when error text contains `"401"`). Add one-shot runtime schema self-healing when reading or writing against an uninitialized legacy database, degrade watermark read failures safely to `newer_than:30d`, preserve already-committed **Release** `added`/`updated` counts and single-batch cap notices (`gmail_hit_cap`) on persistent single-source watermark write failures with a dedicated `sync_watermark_error` warning code, and synchronize **ADR-0003** and the upgrade guide with this contract.

**Blocked by:** 01: Legacy `sync_watermark` Schema Auto-Migration & Timestamp Normalization

**Status:** resolved

- [x] Local **Sync Watermark** read failures log a dedicated watermark error, append `sync_watermark_error` warnings, and fall back to `newer_than:30d` without aborting the remote Gmail query or subsequent **Bandcamp Feed** scan.
- [x] OAuth invalidation (`invalid_grant` / HTTP `401` calling credential disconnect) is strictly confined to the remote Gmail API boundary; persistent local SQLite errors containing `"401"` never log `Gmail API 查詢異常` and never revoke stored credentials.
- [x] Uninitialized legacy databases encountering missing `sync_watermark` columns during runtime sync self-heal once via the idempotent schema routine and complete the read/write cleanly.
- [x] Persistent watermark write failures on single-source `Mail` sync still emit a `complete` SSE event preserving committed `added`/`updated` **Release** counts, `sync_watermark_error` warning code, and batch-cap reminder text.
- [x] **ADR-0003** and the upgrade guide document `sync_watermark` auto-migration, timestamp normalization, and local-vs-API error isolation, and automated tests plus repository hygiene checks pass.
