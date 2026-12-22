# Coding Standards

Review-stage judgement rules for Bandcamp Hub. Mechanical checks (`.scratch/` layout, issue `Status:` values, Harness action/`inspectState()` key indexing and usage, `index.html` `Section Map` anchors, ADR references, inline JS syntax + undeclared assignments + dead top-level functions, domain glossary banned terms in UI/API copy, version lockstep, and unused imports) are enforced by `scripts/check_repo_hygiene.py`, `.git/hooks/pre-commit`, and `.github/workflows/ci.yml` — do not duplicate them here.

## Domain Glossary (Ubiquitous Language)

- Use the canonical domain terms defined in `CONTEXT.md` across all new code, UI labels, API fields, and test identifiers (e.g., `Release`, `Track`, `Listened`, `Starred`, `Audition History`).
- Use「發行」across UI copy and comments in `app/templates/index.html`, reserving「專輯」strictly for `#btn-view-card` (`專輯版面`) per `CONTEXT.md`.
- Legacy persistence keys pinned for backward compatibility (such as `localStorage` key `bc_hub_played_tracks`) remain unchanged; new runtime helpers and test APIs use `auditionHistory` / `audition_history`.

## Architectural Overrides (Smell Baseline Exceptions)

These intentional architecture choices override the default Fowler smell baseline during `/code-review`:

- **Single-file frontend (`app/templates/index.html`)**: Per `docs/adr/0001-local-first-web-app.md`, the UI intentionally ships as a single local-first HTML/JS/CSS template with zero frontend build step. Do **not** flag edits to `app/templates/index.html` as **Divergent Change** unless the spec explicitly calls for modularization.
- **Standalone test fixtures**: Independent `unittest.TestCase` classes setting up isolated temp SQLite files with `DB_PATH` patches are acceptable when keeping test files self-contained.

## Playback & Curation Invariants

- **Track-level starring & selective promotion**: Per `docs/adr/0005-track-level-starring-and-selective-listened-promotion.md`, `Starred` lives per `Track` inside `tracks_json` (`releases.is_starred` is a derived summary flag); starring the sole track of a single-track `Release` promotes `Listened`, starring a track in a multi-track `Release` does not, unstarring preserves `Listened`, and unlistening preserves starred tracks.
- **Unified curation toggle & Uncategorized partition**: Per `docs/adr/0008-unified-curation-toggle-and-uncategorized-playlist.md`, every backend endpoint returning `tracks` (`releases`, `star`, `analysis`, `refresh-stream`, `playlists`) must attach `playlist_ids`; every starred `Track` belongs exclusively to either the system `未分類` playlist or one or more custom playlists (never both, never neither); client track-state mutations (`star`, `analysis`, playlist add/remove/delete, cross-tab sync) must propagate across all four in-memory copies (`releasesData`, `activeRelease`, `activePlaylistDetail.items`, `activePlaylistQueue.items`); and `404`/delete handlers must isolate viewed playlist (`activeStarredPlaylistId`) from playing queue (`activePlaylistQueue.playlistId`).
- **Active Release anchoring**: Defer timeline removal of the `Active Release` in `unlistened` view (when marked `Listened`) until playback transitions to another Release or the player closes; in flat `⭐` Favorites views, removing a track immediately updates the table while keeping currently playing audio uninterrupted.
- **Mutation-before-refresh & boot payload completeness**: Serialize deferred or immediate list refreshes (`fetchReleases`, `fetchCurrentStarredView`) behind any in-flight state-mutating `PATCH`/`PUT`/`DELETE` promise so refreshes never race uncommitted writes; embed boot-critical system IDs (`uncategorized_playlist_id`) in the primary list payload instead of assuming a parallel boot fetch resolves first.
- **Uniform system-playlist policy**: Every mutating endpoint accepting a `playlist_id` (`PATCH`, `DELETE`, `POST /tracks`, `PUT /order`, `PUT /tracks/order`) must explicitly validate and enforce its policy for `is_system = 1` (`未分類`).
- **Server-authoritative analysis sync**: After audio analysis persists, update UI readouts from the server-merged `Release` track record (`rel.tracks[idx]`) so manual `bpm_locked` / `key_locked` overrides stay authoritative over raw worker output.
- **Lazy observer invalidation**: Gate mini-waveform observers, playback sync, and resize invalidation on active mini-waveform views (`isMiniWaveformViewActive()` — both Release List View and flat `⭐` Favorites View, never raw `browseViewMode === 'list'`), and invalidate cached drawn state (`dataset.wfDrawn = 'false'`) on track switch, re-analysis, or viewport resize so returning rows redraw cleanly.
- **Keyboard & popover focus isolation**: Guard global `keydown` shortcuts against `input`, `textarea`, `select`, open top modals (`isAnyTopModalOpen()`), and collapsed `Mini Pill` state; local form-control `keydown` handlers that blur synchronously call `stopPropagation()` to prevent double-firing on `window`; `Esc` inside an inline Deck popover's form control blurs and closes that popover; and deck collapse/close transitions (`minimizeDeckToMini`, `closePlayer`) close all inline Deck popovers.
- **Filtered/sorted DOM index & payload shape**: When a browse view or table filters or reorders tracks (e.g., `starred` view or sorted tracklists), derive the underlying `rel.tracks` index from `dataset.origTrackIdx` rather than DOM child position; read and construct `releasesData` week groups with `{ week, releases }` (while individual Release records carry `rel.iso_week`).
- **Behavioral verification**: Client playback/curation logic changes must include executable behavioral tests through `tests/js_player_harness.js` rather than relying solely on HTML substring assertions.
- **Non-destructive fallback merge & monotonic provenance**: When merging an `is_fallback` or empty-track scrape result into an existing `Release`, preserve existing `tracks_json`, per-track `is_starred`, and locked analysis metadata; cross-source upserts update in place preserving `releases.id`, `iso_week`, and `first_synced_at` while enforcing monotonic `Release Source` priority (`Bandcamp Feed` > `Mail`).
- **Fail-closed Bandcamp error payloads & partial-commit accounting**: Treat HTTP `200` `{"error": true}` responses and login/CAPTCHA/2FA redirects on authenticated Bandcamp endpoints as explicit auth/sync errors rather than empty success results, and preserve already-committed `added`/`updated` counts in the final SSE `complete` summary when aborting mid-run.

## Documentation & Copy Fidelity

- **Verify documented behavior against live code**: When reviewing edits to `README.md`, `CHANGELOG.md`, or in-app help markup (`#help-modal`), cross-check quoted UI button labels, persistence/lock triggers, and state-machine thresholds directly against `app/templates/index.html` and `app/routers/api.py`.
- **Keep version surfaces in lockstep**: Match the declared `FastAPI(version=...)` in `app/main.py`, the primary `README.md` heading, and the top `CHANGELOG.md` release entry across version bumps.
