# Coding Standards

Review-stage judgement rules for Bandcamp Hub. Mechanical checks (`.scratch/` layout and issue `Status:` values) are enforced by `scripts/check_repo_hygiene.py`, `.git/hooks/pre-commit`, and `.github/workflows/ci.yml` — do not duplicate them here.

## Domain Glossary (Ubiquitous Language)

- Use the canonical domain terms defined in `CONTEXT.md` across all new code, UI labels, API fields, and test identifiers (e.g., `Release`, `Track`, `Listened`, `Starred`, `Audition History`).
- Legacy persistence keys pinned for backward compatibility (such as `localStorage` key `bc_hub_played_tracks`) remain unchanged; new runtime helpers and test APIs use `auditionHistory` / `audition_history`.

## Architectural Overrides (Smell Baseline Exceptions)

These intentional architecture choices override the default Fowler smell baseline during `/code-review`:

- **Single-file frontend (`app/templates/index.html`)**: Per `docs/adr/0001-local-first-web-app.md`, the UI intentionally ships as a single local-first HTML/JS/CSS template with zero frontend build step. Do **not** flag edits to `app/templates/index.html` as **Divergent Change** unless the spec explicitly calls for modularization.
- **Standalone test fixtures**: Independent `unittest.TestCase` classes setting up isolated temp SQLite files with `DB_PATH` patches are acceptable when keeping test files self-contained.

## Playback & Curation Invariants

- **Track-level starring & selective promotion**: Per `docs/adr/0005-track-level-starring-and-selective-listened-promotion.md`, `Starred` lives per `Track` inside `tracks_json` (`releases.is_starred` is a derived summary flag); starring the sole track of a single-track `Release` promotes `Listened`, starring a track in a multi-track `Release` does not, unstarring preserves `Listened`, and unlistening preserves starred tracks.
- **Active Release anchoring**: Defer timeline removal of the `Active Release` in `unlistened` view (when marked `Listened`) and `starred` view (when its final starred track is unstarred) until playback transitions to another Release or the player closes.
- **Server-authoritative analysis sync**: After audio analysis persists, update UI readouts from the server-merged `Release` track record (`rel.tracks[idx]`) so manual `bpm_locked` / `key_locked` overrides stay authoritative over raw worker output.
- **Lazy observer invalidation**: When `IntersectionObserver` defers off-screen canvas/DOM updates, invalidate cached drawn state (`dataset.wfDrawn = 'false'`) on track switch, re-analysis, or viewport resize so returning rows redraw cleanly.
- **Keyboard & popover focus isolation**: Guard global `keydown` shortcuts against `input`, `textarea`, `select`, open top modals (`isAnyTopModalOpen()`), and collapsed `Mini Pill` state; local form-control `keydown` handlers that blur synchronously call `stopPropagation()` to prevent double-firing on `window`; `Esc` inside an inline Deck popover's form control blurs and closes that popover; and deck collapse/close transitions (`minimizeDeckToMini`, `closePlayer`) close all inline Deck popovers.
- **Filtered/sorted DOM index & payload shape**: When a browse view or table filters or reorders tracks (e.g., `starred` view or sorted tracklists), derive the underlying `rel.tracks` index from `dataset.origTrackIdx` rather than DOM child position; read and construct `releasesData` week groups with `{ week, releases }` (while individual Release records carry `rel.iso_week`).
- **Behavioral verification**: Client playback/curation logic changes must include executable behavioral tests through `tests/js_player_harness.js` rather than relying solely on HTML substring assertions.

## Documentation & Copy Fidelity

- **Verify documented behavior against live code**: When reviewing edits to `README.md`, `CHANGELOG.md`, or in-app help markup (`#help-modal`), cross-check quoted UI button labels, persistence/lock triggers, and state-machine thresholds directly against `app/templates/index.html` and `app/routers/api.py`.
- **Keep version surfaces in lockstep**: Match the declared `FastAPI(version=...)` in `app/main.py`, the primary `README.md` heading, and the top `CHANGELOG.md` release entry across version bumps.
