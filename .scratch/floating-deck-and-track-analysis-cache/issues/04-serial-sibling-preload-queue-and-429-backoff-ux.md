# 04: Serial Sibling Preload Queue, Priority Cut-In & Bandcamp 429 Backoff UX

**What to build:** Add intelligent, rate-limit-safe background preloading for multi-track **Releases**: opening a **Release** analyzes the active **Track** first and then serially preloads remaining playable unanalyzed **Tracks** of that same **Release** with inter-track throttling. Clicking any queued **Track** promotes it immediately to the head of the queue, switching to another **Release** immediately cancels unstarted preloads for the outgoing **Release**, and hitting Bandcamp HTTP `429` automatically pauses background preloading with an exponential backoff countdown (`15s → 30s → 60s`) inside a non-blocking amber Deck banner—never interrupting live audio playback. Provide per-track failure retry buttons and Deck settings controls for disabling background preload and manually re-analyzing the current **Track** or entire **Release**.

**Blocked by:** 02 (Active-Track Auto-Analysis Tracer Bullet (Local WASM Worker, Proxy Resilience & SQLite Cache))

**Status:** resolved

- [x] Opening or playing a multi-track **Release** queues the active **Track** first and then serially preloads remaining unanalyzed playable **Tracks** (ignoring locked unstreamable **Tracks**) with concurrency fixed at `1` and an inter-track throttle delay, showing subtle `···` queued indicators on waiting rows.
- [x] Clicking a queued **Track** inside the **Active Release** immediately promotes that **Track** to the front of the queue ahead of unplayed siblings.
- [x] Switching to a new **Release** immediately cancels all unstarted sibling preload jobs (and aborts any in-flight non-active preload fetch) belonging to the outgoing **Release** so network requests serve only the new **Active Release**.
- [x] When the stream proxy returns HTTP `429`, background preloading pauses automatically with exponential backoff (`15s → 30s → 60s`) and displays a non-blocking amber status bar inside the Deck showing the live countdown alongside `[立即重試]` and `[關閉預載]` controls, without modal alerts or playback interruption.
- [x] Individual **Tracks** that fail download or analysis display a failed state with a one-click retry control on the **Track** row.
- [x] The Deck settings menu (`🔧`) provides a persisted toggle to disable background sibling preloading (analyzing only the actively playing **Track**) plus manual actions to re-analyze the current **Track** or re-analyze the entire **Release** (respecting manually locked fields unless explicitly unlocked).
- [x] Verified end-to-end in the unified `TestClient` + SQLite + Node `vm` player harness covering serial ordering, click cut-in, **Release**-switch cancellation, `429` exponential backoff pause/resume/disable, per-track retry, and active-track-only mode.
