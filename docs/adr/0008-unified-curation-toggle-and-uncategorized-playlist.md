# 0008. Unified Curation Toggle and Materialized Uncategorized Playlist

Per-**Track** curation consolidates starring and playlist collection into a single `+` / `✓` toggle backed by a permanent, system-managed **Uncategorized Playlist**（「未分類」）persisted in SQLite (`playlists` and `playlist_tracks`). Clicking `+` marks a **Track** **Starred** (preserving ADR-0005 single-track **Listened** promotion) and inserts it into the **Uncategorized Playlist**; assigning the **Track** to one or more custom **Playlists** (via drag-and-drop or the multi-select checklist popover) automatically evicts it from the **Uncategorized Playlist**, while removing its last custom **Playlist** membership (or deleting that custom **Playlist**) automatically restores it to the **Uncategorized Playlist**. Clicking `✓` removes **Starred** immediately when the **Track** resides only in the **Uncategorized Playlist**, or prompts confirmation before cascading removal when it belongs to any custom **Playlist**.

## Considered Options

- **Separate `⭐` Starred and `+` Add-to-Playlist controls with unassigned Starred tracks (superseded ADR-0007)**: Previously, **Starred** tracks could exist outside all **Playlists**, requiring two adjacent buttons per **Track** and an add-only playlist popup. We dropped this because maintaining two per-track curation buttons cluttered dense track tables and left unassigned favorites without a dedicated triage queue, manual ordering, or per-list added timestamps.
- **Virtual query-computed Uncategorized view (not persisted in `playlists` / `playlist_tracks`)**: Rejected because the **Uncategorized Playlist** requires persistent drag-and-drop **Track** ordering (`position`), explicit `added_at` timestamps (including historical migration backfill from `first_synced_at`), **Floating Deck** queue playback, and uniform multi-playlist **Starred Export** alongside custom **Playlists**.

## Consequences

- The **Uncategorized Playlist** (`is_system = 1`, non-renamable and non-deletable) and all custom **Playlists** (with user-defined sidebar `position` ordering) partition the entire **Starred** set: every **Starred** **Track** belongs either to the **Uncategorized Playlist** alone or to one or more custom **Playlists**, never neither and never both.
- Existing **Starred** **Tracks** without any `playlist_tracks` membership migrate idempotently into the **Uncategorized Playlist** using parent `releases.first_synced_at` as their initial `added_at` timestamp.
- **Starred Export** expands into a 14-column UTF-8 BOM CSV (`Playlist` prepended as column 1) across user-checked **Playlists** (including the **Uncategorized Playlist**), emitting one row per (**Playlist**, **Track**) membership in each **Playlist**'s `position` order.
