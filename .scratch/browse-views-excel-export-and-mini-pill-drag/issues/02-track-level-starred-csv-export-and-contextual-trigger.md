# 02: Track-Level Starred CSV Export & Contextual Starred Export Trigger

**What to build:** Upgrade **Starred Export** end-to-end so exporting **Starred** **Releases** produces a UTF-8 (with BOM) CSV flattened to one row per **Track**—retaining a single `(No preview tracks)` row for each **Starred** **Degraded Release** and formatting **Dual Key (`K1` / `K2`)** in the user's active **Floating Deck** notation (`Camelot` or `Musical`)—and surface a direct `📥 匯出 CSV` button at the top of the `⭐ 收藏` (**Starred**) browse view alongside the existing Settings modal trigger.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Requesting **Starred Export** returns a UTF-8 CSV prefixed with a UTF-8 BOM (`\ufeff`) containing the exact header columns: `ISO Week`, `Artist`, `Release`, `Track #`, `Track Title`, `BPM`, `Key (K1)`, `Key (K2)`, `Duration`, `Listened`, `Bandcamp URL`, `First Synced At`.
- [x] Every **Starred** **Release** with playable **Tracks** emits one row per **Track** ordered by `ISO Week` descending (newest first) and `track_num` ascending within each **Release**, excluding non-starred **Releases** and preserving **Release**-level **Starred** semantics without schema changes.
- [x] Passing `key_notation=camelot` (default) outputs canonical Camelot codes (`1A–12B`) for `Key (K1)` and `Key (K2)`, whereas `key_notation=musical` outputs musical key names (`A minor`, `C major`, etc.); `Duration` formats as `M:SS`, `BPM` outputs numeric **Base BPM** when analyzed, and `Listened` outputs `Yes` / `No`.
- [x] Every **Starred** **Degraded Release** (zero playable preview streams) still emits exactly 1 row in the CSV with `Track Title` set to `(No preview tracks)` and `Track #` empty so vinyl-only or restricted picks are never omitted.
- [x] Switching to the `⭐ 收藏` (**Starred**) filter displays a prominent `📥 匯出 CSV` button at the top of the workspace (hidden on `未聽優先` and `全部發行`), and both this contextual button and the Settings modal CSV export button pass the user's active **Floating Deck** key notation (`camelot` or `musical`).
- [x] Automated HTTP API tests and end-to-end player harness tests verify UTF-8 BOM output, multi-track flattening, Camelot/Musical notation conversion, **Degraded Release** placeholder rows, and contextual button visibility/URL parameters.
