# 02: Dual Key (K1 / K2) Clarity, Editor Alternate Suggestion, and CSV Key Headers

**What to build:** Eliminate visual confusion between primary (`K1`) and secondary alternate (`K2`) keys across browse views, the **Floating Deck**, and **Starred Export**. Consolidate **Release List View** and the **Floating Deck** track table to a single clear `KEY` column displaying only the primary key (with `🔒` when locked and any unlocked alternate tucked into the hover tooltip); refine the **Floating Deck** summary bar so the primary key stands out as a prominent pill while the secondary candidate appears only while unlocked as a dot-free muted `次選 <KEY> ↗` promote chip; add an inline algorithmic alternate suggestion row inside the manual Key editor panel; and rename CSV key headers to `Primary Key` and `Alt Key` (emitting blank `Alt Key` when locked).

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] **Release List View** expanded track rows display only a single primary key badge (no side-by-side `K2` pill); manually locked keys append a `🔒` indicator, and hovering an unlocked track's key displays both primary and secondary reference (e.g., `主調性: 8A (A minor)｜次選參考: 8B (C major)`), while locked or single-estimate tracks omit secondary reference in the tooltip.
- [x] The **Floating Deck** track table merges the separate `K1` and `K2` columns into a single sortable `KEY` column showing only the primary key (with `🔒` when locked and unlocked alternate info in the tooltip), keeping track sorting by key functional.
- [x] The **Floating Deck** summary bar renders the primary key button as an accented pill (showing `🔒` when locked) and displays the secondary key button as a muted, dot-free `次選 <KEY> ↗` chip **only** when `!key_locked && Boolean(key2)`; clicking it promotes `key2` to `key1`, locks the key, and automatically hides the secondary chip.
- [x] Opening the **Floating Deck** manual Key editor panel renders an inline「演算法次選建議: `<KEY>`（一鍵套用）」row above the manual key selector whenever `key2` exists (even if the track's key is currently locked), and clicking its apply button promotes and locks `key2` cleanly.
- [x] Switching key notation between Camelot and Musical live-updates primary key badges, the Deck summary `次選` chip, hover tooltips, and the Key editor alternate suggestion banner.
- [x] **Starred Export** (CSV) renames the key column headers from `Key (K1)` / `Key (K2)` to `Primary Key` and `Alt Key`, and outputs an empty `Alt Key` cell whenever `key_locked` is true while retaining formatted `Alt Key` for unlocked tracks.
- [x] Backend API/CSV tests and end-to-end behavioral harness tests verify every unlocked, locked, promote, notation-switch, and tooltip scenario.
