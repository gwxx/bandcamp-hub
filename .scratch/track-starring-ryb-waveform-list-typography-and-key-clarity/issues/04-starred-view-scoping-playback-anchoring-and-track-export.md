# 04: Starred View Scoping, Playback Targeting, Anchoring, and Track-Only Starred Export

**What to build:** Make the `⭐` (**Starred**) filter view and **Starred Export** (CSV) operate strictly at the **Track** level. Inside the `⭐` view, display only **Starred** **Tracks** beneath matching **Releases**, start playback from the first **Starred** playable **Track** when clicking a card or cover play button, preserve the full parent **Release** tracklist inside the **Floating Deck**, anchor `Active Releases` gracefully when unstarring the final starred **Track** (or when single-track starring promotes `Listened` in Unlistened view), and restrict `filter=starred` CSV export to **Starred** **Tracks** only.

**Blocked by:** 03 (Track-Level Starred Core)

**Status:** resolved

- [x] In the `⭐` filter view, both **Release Card View** inline tracklists and **Release List View** expanded rows render only **Tracks** with `is_starred === true`, preserving each **Track**'s original track number and index so playback and star toggles address the exact underlying **Track**.
- [x] Clicking a **Release** card body or **Release List View** cover play button in `⭐` filter mode starts playback from the **Release**'s first **Starred** playable **Track**; if every starred **Track** in that **Release** is unplayable (`無試聽 🔒`), display an informative HUD warning instead of playing an unstarred sibling **Track**.
- [x] Opening the **Floating Deck** from the `⭐` filter view continues to display the full parent **Release** tracklist inside the Deck track table (with starred **Tracks** clearly marked `⭐`), allowing optional auditioning of sibling **Tracks**.
- [x] Unstarring the last **Starred** **Track** of a **Release** while in `⭐` filter view—or starring the sole **Track** of a single-track **Release** while in Unlistened view—keeps the **Release** anchored on screen if it is the `Active Release` (deferring timeline refresh until release switch or deck close) and removes it immediately if it is not playing.
- [x] `GET /api/export/csv?filter=starred` exports strictly **Starred** **Tracks** (one row per starred **Track**, including starred unplayable **Tracks**, omitting unstarred sibling **Tracks** and trackless **Degraded Releases**), while `filter=all` retains full catalog export including **Degraded Release** placeholder rows.
- [x] Backend CSV export tests and end-to-end behavioral harness tests verify `⭐` view track filtering, first-starred-track playback targeting, unplayable-only warning, Deck full-tracklist visibility, `Active Release` anchoring, and track-only CSV output.
