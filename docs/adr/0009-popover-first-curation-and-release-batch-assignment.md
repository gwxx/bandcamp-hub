# 0009. Popover-First Curation and Release-Level Tri-State Batch Assignment

Left-clicking any `+` / `✓` curation control opens a single, non-blocking anchored **Floating Popover** (replacing the previous left-click instant toggle, right-click context menu, and separate Favorites `📋` button), while the **Floating Deck** header `+` / partial / `✓` control operates in **Release** batch mode over all named **Tracks** of the **Active Release** using a tri-state (`○` / `−` / `✓`) non-destructive diff backed by a single atomic `PUT /api/releases/{id}/playlists` endpoint. For unstarred **Tracks** (or all-unstarred **Releases**), the popover pre-checks the **Uncategorized Playlist** (`📥 未分類`) so committing to Uncategorized remains two clicks (`+` → `完成`) while checking any custom **Playlist** automatically switches away from Uncategorized; creating a new **Playlist** inline persists the empty **Playlist** entity immediately even if the user cancels the assignment draft.

## Considered Options

- **Left-click instant Uncategorized toggle + right-click playlist modal (superseded interaction from ADR-0008)**: Dropped because right-click menus are hidden/undiscoverable (especially on touch/trackpad devices), required a duplicate `📋` button in the Favorites table, and risked accidental single-click unstarring when clicking `✓`.
- **Empty initial draft on unstarred `+` (disabling `完成` until manual check)**: Rejected because forcing three clicks (`+` → check `未分類` → `完成`) adds friction to high-speed weekly triage compared to pre-checking `未分類` while still guaranteeing zero database writes on Cancel/`Esc`/outside-click.
- **Keeping Floating Deck header `+ / ✓` and `▰` at the single-Track level**: Rejected because the Deck header's other controls (`● X/Y` analysis completeness and `○ / ✓` **Listened**) operate on the whole **Release**; aligning all four header controls to the **Release** level while keeping the tracklist below strictly **Track**-level removes mental-model ambiguity without violating ADR-0005's per-**Track** **Starred** persistence.
- **Rolling back inline-created Playlists on Cancel**: Rejected because users who create a new **Playlist** name inline expect the **Playlist** entity itself to exist once confirmed with `Enter`, even if they decide not to assign the current **Track**/**Release** to it.

## Consequences

- Preserves ADR-0008's materialized **Uncategorized Playlist** partition invariant (`未分類` XOR ≥1 custom **Playlist**) and ADR-0005's selective **Listened** promotion (only single-**Track** **Releases** auto-promote **Listened**; multi-**Track** **Releases** never auto-promote even via Deck header batch assignment).
- Unchanged `−` (indeterminate) rows in Release batch mode leave existing per-**Track** memberships intact; clicking `−` cycles `− → ✓` (add all named **Tracks**) `→ ○` (remove all named **Tracks**, without starring previously unstarred **Tracks**).
- Custom **Playlist** rows in the Favorites view show `[✓]` (open popover) alongside `[✕]` (one-click remove from that custom **Playlist** only), while `全部收藏` and `未分類` rows show only `[✓]`.
- In **Floating Deck** **Playlist** queue mode (`activePlaylistQueue`), header controls continue targeting the currently playing **Track**'s parent **Active Release**, while the drawer renders ordered queue rows without column sorting.
