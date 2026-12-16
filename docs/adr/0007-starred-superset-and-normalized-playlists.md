# 0007. Starred Superset Model and Normalized Playlist Tables

**Starred** remains the master superset of all **Playlist** memberships: adding any **Track** to a **Playlist** automatically marks it **Starred** (and preserves ADR-0005 single-track **Listened** promotion), removing a **Track** from a **Playlist** or deleting a **Playlist** retains **Starred**, and unstarring a **Track** cascades removal from all **Playlists**. **Playlists** are persisted in normalized SQLite tables (`playlists` and `playlist_tracks`) rather than embedded inside `releases.tracks_json`, enabling ordered cross-**Release** queues, case-insensitive unique naming, atomic renames/deletes, and ordered **Starred Export** without scanning every release JSON payload.

## Considered Options

- **Decoupled Playlists independent of Starred**: Rejected because maintaining separate unstarred playlist entries fractures the `⭐` master collection mental model and creates duplicate curation states alongside single-key `S` triage.
- **Replacing flat Starred with mandatory Playlists**: Rejected because forcing a playlist choice on every star breaks high-speed keyboard triage (`S` key) and conflicts with ADR-0005's single-click workflow.
- **Embedding `playlist_ids` inside `releases.tracks_json`**: Rejected because cross-**Release** track ordering, manual reordering, unique playlist naming, and rename/delete operations would require full-table JSON scans and multi-row rewrites.
- **Migrating `releases.tracks_json` into a full normalized `tracks` table**: Rejected as disproportionately invasive; existing analysis cache, waveform storage, and sync-merge pipelines rely on `tracks_json`.

## Consequences

- `playlist_tracks` references a **Track** via `release_id` plus resilient identity metadata (`track_entity_id`, `track_num`, `track_index`, `track_title`) and must reconcile indices whenever `merge_tracks_preserving_metadata` rewrites `tracks_json` during stream refreshes or incremental syncs.
- Unstarring a **Track** that belongs to one or more **Playlists** prompts user confirmation in the UI before cascading removal from those **Playlists**, preventing accidental loss from stray `S` keypresses.
- Database reset (`RESET`) clears `playlists` and `playlist_tracks` alongside `releases` after creating the automatic SQLite backup snapshot.
