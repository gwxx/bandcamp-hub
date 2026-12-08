# 01: App Version Alignment & In-App Help Modal Synchronization

**What to build:** Expose `3.0.0` as the declared version in the local FastAPI application metadata (keeping the title `Bandcamp-Hub`), and synchronize the in-app keyboard shortcut modal (`?`) with all live `v3.0.0` shortcuts and visual color cues. Keep the modal compact and single-column without introducing any occurrence of 「專輯」 outside the browse view switcher so the existing UI terminology guardrail remains strict and unmodified. Update the shortcut descriptions to add `T` (Tap Tempo inside the Base BPM calibration tab), refine `[ / ]` (sequential previous/next **Track** respecting current sort order and advancing across **Releases**), refine `S` (**Track**-level **Starred** toggle on the active **Track** or sole **Track** of a single-track **Selected Release**), and refine `Esc` (hierarchical dismissal across search, top modals, Deck settings, Tempo & BPM panel, Key editor, and **Floating Deck**). Append a compact two-line visual legend at the bottom of the modal explaining the Studio RYB 3-band waveform colors (`低頻=紅 · 中頻=黃 · 高頻=青`) and 4-state **Analysis Completeness** dots (`綠=完整 · 琥珀=部分 · 灰=未分析 · 紅=失敗`). Cover both the OpenAPI version metadata and the rendered `/` HTML modal contract with focused automated regression tests.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Querying the FastAPI OpenAPI metadata endpoint returns application title `Bandcamp-Hub` and version `3.0.0`.
- [x] Requesting the web app root endpoint renders the in-app keyboard shortcut modal (`?`) containing synchronized entries for `Space`, `[ / ]`, `← / →`, `1 / 2 / 3`, `↑ / ↓ / J / K`, `Enter`, `L`, `S`, `O`, `M`, `T`, `Esc`, and `?`.
- [x] The in-app shortcut modal includes a compact two-line visual legend covering both the Studio RYB 3-band waveform color key (`低頻=紅 · 中頻=黃 · 高頻=青`) and the 4-state **Analysis Completeness** indicator key (`綠=完整 · 琥珀=部分 · 灰=未分析 · 紅=失敗`).
- [x] The in-app shortcut modal introduces zero occurrences of 「專輯」 so existing strict UI terminology regression checks pass without modification.
- [x] Automated regression tests verify the FastAPI version contract and rendered in-app shortcut modal contract, and the full test suite plus repository hygiene check pass.
