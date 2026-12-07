# 05: Active ISO Week Indicator (Scroll-Spy & Sticky Week Headers)

**What to build:** Provide continuous orientation for the currently viewed **ISO Week** through dual visual indicators: Scroll-Spy active highlighting in the left `ISO WEEKS` sidebar (with sidebar auto-follow, anti-flicker click locking, bottom-of-page activation, and dynamic recomputation across browsing actions) paired with sticky main-content **ISO Week** headers layered safely underneath top navigation, alert banners, and the **Floating Deck**.

**Blocked by:** 04: Complete ISO Week Date Range Layout

**Status:** resolved

- [x] Scrolling the main workspace continuously highlights the **ISO Week** covering the top reading line below the sticky top navigation bar in the left `ISO WEEKS` sidebar (left cyan accent bar, tinted background/border, highlighted label, `aria-current="true"`, and `data-active-week="true"`), throttled via `requestAnimationFrame`.
- [x] Whenever the newly active sidebar week row falls outside the sidebar list's own scroll viewport, it automatically scrolls into view within the sidebar container (`block: 'nearest'`) without affecting main page scroll.
- [x] Clicking a week link in the left `ISO WEEKS` sidebar highlights that target week immediately and smooth-scrolls to its section while temporarily locking Scroll-Spy updates during smooth scroll so intermediate weeks do not flash active in transit.
- [x] Scrolling near the bottom of the document (within `24px` of max scroll) highlights the final visible **ISO Week** even when that last section is shorter than the viewport height.
- [x] Switching curation filters (`未聽優先`, `全部發行`, `⭐ 收藏`), searching, toggling **Release Card View** / **Release List View**, expanding or collapsing **Releases** in List View, navigating **Selected Release** across weeks via keyboard (`ArrowUp`/`ArrowDown`/`J`/`K`), jumping to **Active Release**, or loading more historical weeks immediately recomputes and synchronizes the active **ISO Week** (and clears active state cleanly without error when results are empty).
- [x] Each main-content **ISO Week** header bar sticks cleanly beneath the top navigation bar with a high-opacity frosted backdrop at `z-20`, strictly underneath the top navigation bar and stacked top notification banners (`z-40`, sync cap toast and global HTTP 429 banner) as well as **Floating Deck** and modals (`z-50`), keeping the current week visible on narrow viewports where the left sidebar is hidden while preserving section scroll margin for anchor jumps.
- [x] Full-stack interactive harness tests (simulating viewport scroll, section bounding boxes, sidebar week clicks, and sidebar scroll logs) verify Scroll-Spy transitions, click anti-flicker lock, sidebar auto-follow, bottom-of-page activation, keyboard and filter/view/load-more recomputation, and sticky week header z-index layering contracts.
