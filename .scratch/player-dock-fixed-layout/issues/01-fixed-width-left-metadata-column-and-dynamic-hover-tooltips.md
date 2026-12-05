# 01: Fixed-Width Left Metadata Column and Dynamic Full-Text Hover Tooltips

**What to build:** Lock the left metadata column in the bottom-docked player to a fixed horizontal width of `320px` so that the central transport controls and Play/Pause button stay anchored in the exact same horizontal position regardless of Track title length, Release title length, artist name length, or whether the multi-track counter badge (`1/N`) is displayed. When a Track or Release title or artist name exceeds the available width, truncate it cleanly on a single line with an ellipsis (`...`) and dynamically populate native hover tooltips with the full, untruncated Track/Release title and artist name alongside the existing action hints. Verify all structural and behavioral invariants in the automated UI refinements test suite.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Left metadata text container in the bottom-docked player enforces a fixed width of `320px` alongside its maximum width ceiling and minimum-width shrink guard (`w-80 max-w-xs min-w-0`), never shrinking on short titles or expanding on long titles
- [x] Inner title row enforces `min-w-0` so showing or hiding the `flex-shrink-0` multi-track counter badge (`1/N`) only adjusts the available truncation width of the title button inside the fixed `320px` container without changing the outer column width
- [x] Overflowing Track/Release titles and artist names remain truncated on a single line with an ellipsis (`...`)
- [x] Loading any Track dynamically updates the dock title button's hover tooltip (`title` attribute) to display the complete Track/Release display title followed by the drawer/scroll action hint
- [x] Loading any Track dynamically updates the dock artist link's hover tooltip (`title` attribute) to display the complete artist name followed by the external navigation hint
- [x] Automated tests in the UI refinements test suite verify the fixed-width metadata container classes, inner flex shrink guards, and dynamic full-text tooltip synchronization
