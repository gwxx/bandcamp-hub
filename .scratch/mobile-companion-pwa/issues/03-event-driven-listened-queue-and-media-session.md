# 03: Event-Driven Listened Auto-Promotion, Continuous Queue & Media Session Controls

**What to build:**
Make outdoor lock-screen listening reliable and keep audition state consistent with desktop Bandcamp Hub. Track individual **Track** completion strictly from audio playback events (`play`, `playing`, `pause`, `timeupdate`, `seeking`, `seeked`, `ended`) rather than throttled background timers, automatically promote the parent **Release** to **Listened** once every playable **Track** completes, provide a manual **Listened** toggle on each **Release**, advance continuously through **Weekly Digest** and **Playlist** queues, and wire Media Session API metadata, position state, and lock-screen transport handlers.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] A playable **Track** marks complete when reaching natural `ended`, `>= 80%` progress, or `>= 30s` accumulated unpaused playback, tracked strictly via audio events without counting paused duration or relying on `setInterval` timers
- [ ] Once every playable **Track** in the **Active Release** is complete, the player persists **Listened** (`PATCH /api/releases/{id}/listened`) automatically and updates visible state immediately
- [ ] Each **Release** provides a manual **Listened** toggle that persists cleanly to the database
- [ ] Continuous playback advances automatically to the next playable **Track** (and next playable **Release** in **Weekly** mode, or next playable row in **Playlist** mode), skipping **Degraded Releases** and unplayable rows
- [ ] Media Session metadata (`title`, `artist`, `album`, `artwork`), position state (when supported), and transport handlers (`play`, `pause`, `previoustrack`, `nexttrack`, `seekto`) update on **Track** transitions and lock-screen interaction
- [ ] Node.js behavior harness tests verify canonical completion thresholds, paused-time exclusion, multi-track **Listened** auto-promotion, **Weekly** and **Playlist** queue progression, and Media Session wiring
