# 03: Unified Global HTTP 429 Rate-Limit Banner & Manual Analysis Retry Fix

**What to build:** Replace the **Floating Deck**-internal HTTP 429 rate-limit banner with a single unified, non-intrusive rate-limit countdown and `立即重試` banner at the top of the main workspace so Bandcamp rate-limit status remains clearly visible whether **Floating Deck** is in `Full Deck`, `Compact Deck`, `Mini Pill`, or closed; and fix manual single-track analysis rate-limiting so clicking `立即重試` or completing the backoff countdown genuinely retries the rate-limited **Track**.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Encountering an upstream Bandcamp HTTP 429 response during audio analysis displays a single non-intrusive banner at the top of the main workspace showing the live stepped backoff countdown (`15s` / `30s` / `60s` or upstream `Retry-After`) and an `立即重試` button.
- [x] The duplicate rate-limit banner inside **Floating Deck** is removed so only one rate-limit indicator appears on screen, remaining visible across `Full Deck`, `Compact Deck`, `Mini Pill`, and closed player states.
- [x] Clicking `立即重試` or letting the countdown reach zero clears the banner and immediately resumes pending analysis work for both automatic preload queue jobs and manually triggered single-track BPM/Key analyses (ensuring a manually triggered 429 enqueues the failed **Track** at the head of the retry queue instead of dropping it).
- [x] End-to-end player harness tests verify top-banner visibility when **Floating Deck** is collapsed or closed, stepped countdown behavior, and successful retry recovery for both queue-driven and manual single-track HTTP 429 events.
