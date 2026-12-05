# 02: Effective Unpaused Playback Timer & Short-Track Audition Completion

**What to build:**
Replace the fixed 30-second wall-clock timeout with an accurate per-track effective playback timer that counts only actual unpaused audio playback duration toward the **Listened** audition threshold. Pause time accumulation whenever playback is paused and resume when playing, while preserving accumulated listening seconds across fractional cue jumps (`1/3`, `1/2`, `2/3`), relative seeks (`±10s`), and progress-bar drags without counting skipped audio segments. Allow genuinely played short playable **Tracks** whose total duration is under 30 seconds to satisfy the audition threshold upon natural track end, while preventing near-end scrubs on longer **Tracks** (`>= 30s`) from falsely triggering completion. When the threshold is reached during playback, update the docked player and card **Listened** checkmark indicators while keeping the **Active Release** card at 100% brightness until transitioning to another **Release** or closing the player.

**Blocked by:** 01-active-and-selected-release-identity-anchoring

**Status:** resolved

- [x] Threshold timing accumulates only while audio is actively playing (unpaused and not ended); pausing playback halts accumulation so paused idle time never triggers pending **Listened**
- [x] Jumping via fractional cue controls (`1/3`, `1/2`, `2/3`), relative `±10s` buttons, or progress-bar scrubbing retains prior accumulated unpaused playback seconds on that **Track** without counting skipped audio duration, triggering threshold completion once cumulative unpaused listening reaches 30 seconds
- [x] Playable **Tracks** shorter than 30 seconds satisfy the audition threshold on natural track end when genuinely played (covering at least half of their duration), whereas scrubbing near the end of a `>= 30s` **Track** and letting it end with `< 30s` of actual playback does not trigger pending **Listened**
- [x] Reaching pending **Listened** updates the card and docked player **Listened** checkmark icons while keeping the **Active Release** card at 100% brightness until playback moves to a different **Release** or the player closes
- [x] End-to-end behavioral tests verify pause halting, multi-cue cumulative listening, short-track natural completion, long-track tail-scrub rejection, and clean pass of the full test suite
