# 05: Release List View Typography Scaling, 6-Column Grid Alignment, and Album View Label

**What to build:** Enlarge **Base BPM** and primary `KEY` typography by two steps (`16px` bold monospace) inside expanded **Release List View** track rows with a finalized non-wrapping 6-column grid layout across both playable and `無試聽 🔒` rows, and rename the top browse view-mode switcher label for **Release Card View** from「卡片」to「專輯」（`專輯版面`）while keeping domain terminology guardrails aligned with the updated glossary.

**Blocked by:** 02 (Dual Key Clarity), 03 (Track-Level Starred Core)

**Status:** resolved

- [x] Inside **Release List View** expanded track rows, **Base BPM** and primary `KEY` badges render at `16px` bold monospace (`text-base font-bold`) with crisp contrast, while **Floating Deck** track table rows and **Release Card View** inline track rows retain their compact font sizes.
- [x] **Release List View** column headers, playable track rows, and unplayable (`無試聽 🔒`) track rows share a consistent 6-column grid (`[Track Title | BPM 76px | 3-Band Waveform | KEY 88px | Duration 56px | Star 32px]`) so enlarged `16px` BPM values and primary keys (including Musical notation like `C#m` plus `🔒`) never wrap or clip.
- [x] The top navigation browse view-mode switcher renders `⊞ 專輯` with `title="專輯版面"` alongside `☰ 清單` (`title="清單版面"`), preserving internal `card` / `list` mode persistence and **Release** terminology in all other UI copy.
- [x] Existing UI refinement contract tests and behavioral harness tests are updated to verify the intentional「專輯」view-switcher label, continue guarding barred legacy copy (`drawer-album-title`, `ITEM:`, etc.), and assert the `16px` bold List View BPM/KEY classes and 6-column structure.
