# 01: Active and Selected Release Identity Anchoring & Continuous Progression

**What to build:**
Separate **Active Release** (the **Release** currently loaded in the player for audio audition) and **Selected Release** (the timeline browsing cursor) into two independent states tracked by **Release** identity rather than mutable array indices, eliminating cross-release highlight drift and skipped **Releases** during continuous playback. Render an electric-cyan glowing card highlight on the **Active Release** and a distinct subtle light focus border on the **Selected Release**, ensuring the **Active Release** card always remains at 100% full brightness while loaded. Anchor cross-release transport progression (auto-advance, next, and previous) strictly to the **Active Release**'s position in the current list—continuing from the first playable **Release** in view if the **Active Release** is absent after a filter or search change—and smoothly scroll into view on auto-advance only when the browsing cursor was not moved away to another card. Defer timeline removal when clicking **Starred** or **Listened** on the **Active Release** during playback, updating badges and icons immediately while keeping the card mounted at 100% brightness until transitioning to another **Release** or closing the player, backed by an end-to-end behavioral test harness bridging client playback execution with live curation endpoints.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] **Active Release** and **Selected Release** maintain their identity by **Release** ID across timeline refetches and re-renders in both unlistened and all-releases views, preventing highlight drift onto the next card when a prior **Release** is archived or reordered
- [x] Sequential auto-advance and next/previous transport visit every playable **Release** in order without skipping the **Release** that shifted into the archived **Release**'s slot
- [x] **Active Release** displays the electric-cyan glowing card highlight and stays at 100% full brightness while loaded, while **Selected Release** displays a subtle light border when targeting a different card
- [x] Automatic cross-release advance moves **Selected Release** and smoothly scrolls into view when the cursor had not wandered elsewhere, and preserves cursor/scroll position without hijacking focus when browsing another card
- [x] Clicking **Starred** or **Listened** on the **Active Release** updates star and checkmark indicators immediately on both card and docked player while keeping the card mounted in place at 100% brightness until leaving the **Release** or closing the player
- [x] Switching filter tabs or entering a search query that excludes the **Active Release** allows subsequent auto-advance to continue from the first playable **Release** in the currently displayed list
- [x] End-to-end behavioral tests and existing UI/state-machine regression suites pass cleanly
