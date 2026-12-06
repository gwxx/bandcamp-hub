# 06: Sortable Deck Tracklist (`#` / `BPM` / `K1`) Preserving Audition History & Listened Gate

**What to build:** Enable clicking column headers inside the floating Deck **Track** table to sort multi-track **Releases** (especially VA compilations) by `#` (original track order), `BPM`, or `K1` (Camelot clockwise order `1A, 1B, 2A, 2B ... 12B`) with unanalyzed **Tracks** always pinned to the bottom. Previous and next **Track** transport controls step along the visible sorted order while stream proxy requests, `tracks_json` persistence, **Audition History** dimming, and the full-release **Listened** completeness gate remain strictly anchored to each **Track**'s canonical original index.

**Blocked by:** 02 (Active-Track Auto-Analysis Tracer Bullet (Local WASM Worker, Proxy Resilience & SQLite Cache))

**Status:** resolved

- [x] Clicking the `#`, `BPM`, or `K1` column headers in the floating Deck **Track** table sorts displayed rows (with active direction indicator), using numeric order for `#` and `BPM` and Camelot clockwise order (`1A` through `12B`) for `K1`.
- [x] **Tracks** lacking an analyzed value for the active sort column (`BPM` or `K1`) always remain pinned at the bottom of the list regardless of ascending or descending sort direction.
- [x] Previous and next **Track** actions (`[` / `]` and Deck transport buttons) advance through **Tracks** in the currently visible sorted order while correctly loading each **Track**'s canonical audio stream and cached analysis data.
- [x] **Audition History** recording/dimming, per-track persistence updates, and the multi-track full-release **Listened** promotion gate continue tracking every **Track** by its canonical original index so sorting never misattributes played state or causes premature/missed **Listened** promotion.
- [x] Switching to a different **Release** resets or applies sort order predictably without breaking active **Track** highlighting, verified end-to-end in the unified player harness.
