# Spec: Active Release Identity Anchoring and Multi-Track Listened Gate

Status: implemented

## Problem Statement

During continuous music curation, two playback and state-tracking defects disrupt the listening workflow:

1. **Cross-Release Progression Highlight Drift and Skipped Releases**:
   - The timeline conflates the **Active Release** (currently playing in the docked player) and the **Selected Release** (the timeline browsing cursor) into a single mutable numeric array index.
   - When **Release A** finishes playing and auto-advances to **Release B**, the deferred **Listened** commit archives **Release A** in the background and refetches the timeline.
   - In both the unlistened view (where **Release A** is filtered out) and the all-releases view (where **Release A** sinks below unlistened **Releases** within its **ISO Week**), **Release B** shifts forward to index `0` and **Release C** shifts into index `1`.
   - Because the interface reapplies the stale numeric index `1` after re-rendering, the visual highlight jumps ahead to **Release C** while audio is actually playing **Release B**. When **Release B** subsequently finishes, progression steps from index `1` to index `2`, skipping **Release C** altogether.
   - Clicking the **Starred** control on an **Active Release** during playback triggers an immediate timeline refetch (since **Starred** implicitly promotes **Listened** per ADR-0004), causing the **Active Release** card to vanish mid-playback in the unlistened view.

2. **Premature Multi-Track Release Listened Promotion and Timer Flaws**:
   - Starting any **Track** arms a fixed 30-second wall-clock timer that promotes the entire parent **Release** to pending **Listened**. On a multi-track **Release**, listening to the first **Track** for 30 seconds prematurely marks the entire **Release** as **Listened** and dims the card to 55% opacity while the remaining **Tracks** have never been audited.
   - Because the timer measures wall-clock elapsed time rather than unpaused playback duration, pausing immediately after starting playback still marks the **Release** as **Listened** 30 seconds later.
   - Conversely, short playable **Tracks** under 30 seconds never reach the 30-second mark before ending and advancing, failing to promote even when audited from start to finish.
   - Manually resetting a previously **Listened** multi-track **Release** back to unlistened leaves prior **Audition History** entries intact, which would cause re-listening to trigger premature **Listened** promotion after the first **Track**.

## Solution

1. **ID-Anchored Active Release & Selected Release Separation**:
   - Separate **Active Release** and **Selected Release** into two independent states anchored by **Release** identifier rather than mutable array positions.
   - Render an electric-cyan glowing card highlight on the **Active Release** and a subtle light focus border on the **Selected Release**, with the **Active Release** highlight taking visual precedence when both target the same **Release**.
   - Anchor cross-release transport progression (auto-advance, next, previous) strictly to the **Active Release**. If the **Active Release** is absent from the current filtered or searched view, advance cleanly to the first playable **Release** in the current view.
   - On automatic cross-release advance, follow and smoothly scroll to the new **Active Release** only when the browsing cursor had not been moved elsewhere; never hijack scroll when the user is inspecting another card.
   - Defer timeline removal and keep the **Active Release** card at 100% brightness whenever the **Active Release** becomes pending **Listened** or is manually toggled via **Starred** or **Listened** controls during playback, updating only its action icons in place until playback transitions to another **Release** or the player closes.

2. **Full-Release Audition Gate & Effective Playback Timer**:
   - Promote a **Release** to pending **Listened** automatically only when **both** conditions hold:
     1. The currently playing **Track** satisfies the effective playback threshold; and
     2. Every playable **Track** (excluding unstreamable locked **Tracks**) in the **Release** has been recorded in **Audition History**.
   - Measure the playback threshold using cumulative actual unpaused audio playback time reaching 30 seconds on the current **Track**, preserving accumulated seconds across cue jumps and progress-bar seeks without counting skipped audio segments or paused intervals.
   - Grant natural track-end completion for short playable **Tracks** whose total duration is under 30 seconds, provided the **Track** was genuinely played rather than scrubbed directly to its tail end.
   - When a user manually resets a **Release** from **Listened** back to unlistened, clear all **Audition History** entries belonging to that **Release** so its **Tracks** visually undim and require a fresh full-release audit.

## User Stories

1. As a listener letting music auto-advance from one **Release** to the next, I want the playing highlight to stay locked onto the **Release** currently playing in my ears even after the previous **Release** is archived as **Listened**, so that the on-screen card always matches the audio.
2. As a listener using continuous auto-play across a **Weekly Digest**, I want sequential playback to visit every playable **Release** in order without skipping the next **Release** after a list refresh, so that I never miss new music.
3. As a listener in the all-releases filter where newly **Listened** **Releases** sink within their **ISO Week**, I want the **Active Release** highlight to remain anchored by **Release** identity after reordering, so that list sorting never shifts the active highlight onto the wrong card.
4. As a listener distinguishing playback from browsing, I want the **Active Release** card to display an electric-cyan glowing border while a separate browsing cursor displays a subtle light border, so that I can always tell which **Release** is playing versus selected.
5. As a listener playing music primarily with the mouse, I want automatic cross-release transitions to smoothly keep the newly playing **Release** in view when I have not moved focus elsewhere, so that I can follow along effortlessly.
6. As a listener inspecting another card down the page, I want automatic cross-release transitions to update the **Active Release** without yanking my scroll position away from what I am reading.
7. As a listener clicking the **Starred** button on the **Active Release** in the unlistened view, I want the star badge and **Listened** checkmark to light up immediately while the card stays 100% bright and mounted in place until playback moves on, so that starring a favorite never makes the card vanish mid-playback.
8. As a listener clicking the **Listened** button on the **Active Release** during playback, I want the checkmark icon to update while the card remains at 100% brightness until I switch to another **Release**, so that **Active Release** cards do not look disabled while playing.
9. As a listener who switches filter tabs (such as to **Starred**) or enters a search query while an unstarred **Release** is playing, I want auto-advance at the end of that **Release** to continue from the first playable **Release** in the currently displayed list, so that playback transitions predictably into my active view.
10. As a listener auditing a multi-track **Release**, I want finishing or passing 30 seconds on the first **Track** to dim only that **Track** in **Audition History** without marking the entire **Release** as **Listened**, so that multi-track **Releases** are not prematurely archived before I hear the remaining **Tracks**.
11. As a listener playing through all playable **Tracks** of a multi-track **Release** sequentially, I want the **Release** to automatically become pending **Listened** once the final playable **Track** reaches 30 seconds of playback (or ends if under 30 seconds), so that fully audited multi-track **Releases** archive cleanly on transition.
12. As a DJ rapidly sampling **Tracks** 1, 2, and 3 of a 4-track **Release** and then listening to **Track** 4 for 30 seconds, I want the **Release** to qualify as **Listened** because all playable **Tracks** entered **Audition History** and the active **Track** met the threshold.
13. As a DJ clicking directly on the last **Track** (such as a closing remix) of a 4-track **Release** without sampling **Tracks** 1–3, I want the **Release** to remain unlistened even after **Track** 4 finishes, so that the unheard **Tracks** stay in my unlistened **Weekly Digest**.
14. As a listener playing a multi-track **Release** where some **Tracks** are locked without preview streams, I want locked **Tracks** excluded from the **Audition History** completeness check, so that Bandcamp streaming restrictions never block automatic **Listened** promotion.
15. As a listener who pauses playback 2 seconds into a **Track** and steps away for a minute, I want the listening timer to pause while audio is paused, so that silent paused time never falsely marks a **Release** as **Listened**.
16. As a DJ using the `1/3`, `1/2`, and `2/3` cue buttons to audition three 10-second segments of a 6-minute **Track**, I want those actual unpaused listening intervals to accumulate to 30 seconds and satisfy the threshold without resetting on seek or counting skipped audio.
17. As a listener playing a 20-second intro or short single **Release** from start to finish, I want natural playback completion to satisfy the threshold even though total duration is under 30 seconds.
18. As a listener who drags the progress bar to the last 3 seconds of a 4-minute **Track** and lets it end, I want the system to recognize that fewer than 30 seconds were actually heard on a `>= 30s` **Track** and refrain from falsely marking it **Listened**.
19. As a listener enjoying an **Active Release** that has just met the automatic **Listened** criteria, I want the card body to remain 100% bright while updating only the **Listened** checkmark icon until playback leaves that **Release**, so that the card does not abruptly dim mid-playback.
20. As a listener who manually marks a previously **Listened** multi-track **Release** back to unlistened for another listen, I want all **Audition History** records for that **Release** cleared immediately so its **Tracks** undim and will not re-trigger **Listened** after just the first **Track**.

## Implementation Decisions

### 1. Dual Identity State Model (Active Release vs. Selected Release)
- Replace reliance on a single mutable array index with identity-based tracking:
  - **Active Release** tracks the **Release** currently loaded in the player by its unique identifier.
  - **Selected Release** tracks the timeline browsing cursor by **Release** identifier, deriving its array offset dynamically only when stepping the cursor up or down.
- Apply distinct visual styling on timeline cards:
  - **Active Release** renders with the primary electric-cyan border and glow highlight, and always maintains 100% card opacity regardless of **Listened** or pending **Listened** state.
  - **Selected Release** (when targeting a different card than the **Active Release**) renders with a subtle light focus border without overriding the **Active Release** glow.
- Retain minimal, predictable keyboard shortcut behavior: when the player is open, curation shortcuts (`L`, `S`, `O`) act on the **Active Release**; when the player is closed, they act on the **Selected Release**.

### 2. ID-Anchored Progression and Deferred Refetch Discipline
- During cross-release progression (next, previous, or auto-advance on track end):
  - Resolve the **Active Release** position inside the currently rendered card list by **Release** identifier prior to committing or refetching any pending state.
  - Step forward (or backward, or randomly when shuffle is active) from that resolved position to the next **Release** with at least one playable **Track**.
  - When the **Active Release** is absent from the currently rendered list (for example, after switching filter tabs or searching), continue from the first playable **Release** in the current list (or last playable **Release** when stepping backward).
  - Move **Selected Release** along to the incoming **Active Release** and smoothly scroll into nearest view only if **Selected Release** was previously unset or sitting on the outgoing **Active Release**; leave **Selected Release** and scroll position untouched if the cursor had been moved to another card.
- During manual **Starred** and **Listened** toggles on the **Active Release**:
  - Persist the change through the existing curation endpoints (honoring ADR-0004's one-way promotion where **Starred** promotes **Listened**).
  - Update the docked player and **Active Release** card icons in place while keeping the **Active Release** card at 100% brightness and mounted in place.
  - Defer refetching the timeline until playback transitions to a different **Release** or the player closes.

### 3. Effective Unpaused Playback Timer & Short-Track Completion
- Replace the fixed wall-clock timeout with cumulative unpaused playback duration tracking per active **Track**:
  - Accumulate elapsed time only while audio is actively playing (not paused, not ended), halting accumulation on pause and resuming on play, and resetting when loading a new **Track** or **Release**.
  - Preserve accumulated playback time across relative seeks, fractional cue jumps (`1/3`, `1/2`, `2/3`), and progress-bar drags without adding skipped audio time.
  - Trigger threshold completion when either:
    - Cumulative unpaused playback duration on the current **Track** reaches 30 seconds while the document is visible; or
    - Natural track `ended` fires on a short **Track** whose total duration is greater than 0 and under 30 seconds, provided actual unpaused playback covered at least half of the **Track** duration (preventing near-end scrubs from bypassing the threshold).

### 4. Multi-Track Audition Completeness Gate & Unlistened Reset
- Evaluate **Audition History** completeness across all playable **Tracks** of a **Release** (tracks with an available audio stream, ignoring locked unstreamable **Tracks**):
  - Promote the **Active Release** to pending **Listened** upon threshold completion if and only if every playable **Track** of that **Release** is recorded in **Audition History**.
  - Upon pending **Listened** promotion, update the docked player and card **Listened** icons to checked while keeping the **Active Release** card at 100% brightness until transition or player close.
- When a **Release** is manually toggled from **Listened** back to unlistened:
  - Purge all **Audition History** entries associated with that **Release** from both runtime state and persistent client storage, and immediately refresh track-row styling to restore unplayed brightness.

## Testing Decisions

- **Observable Behavior at a Single Unified Seam**: Tests assert user-observable outcomes—which **Release** is playing, which card holds the active highlight versus browsing cursor, whether sequential auto-advance visits every **Release** without skipping, when **Listened** and **Starred** transitions persist, and when **Tracks** dim or reset—rather than coupling to incidental internal implementation details.
- **Modules and Seam Tested**:
  - Within the single `unittest` test runner, execute the real client-side player runtime inside a lightweight Node `vm` environment bridged to FastAPI `TestClient` curation and timeline endpoints, testing end-to-end playback, progression, timer accumulation, and curation state transitions.
  - Retain existing UI refinement and curation state-machine regression suites (including negative domain-glossary assertions and layout guardrails).
- **Prior Art**:
  - Extends existing FastAPI `TestClient` curation state-machine tests and UI refinement regression tests in the repository test suite.

## Out of Scope

- Modifying SQLite database schemas or REST API endpoint contracts.
- Synchronizing per-track **Audition History** to the backend database.
- Adding custom playlist queue reordering or multi-key shortcut modes.
- Altering the Web Audio BPM detection algorithm or pitch-shifting engine.

## Further Notes

- Existing deferred-commit hooks on player close and page unload remain active so any **Release** that legitimately met the full-release **Listened** gate is persisted cleanly when ending a session.
