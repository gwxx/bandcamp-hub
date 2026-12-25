# 05: Shared Web Audio Analyzer Extraction & Mobile Auto-Analysis Write-Back

**What to build:**
Allow **Mobile Companion** (`/m`) to jointly accelerate **Evergreen Vault** analysis alongside desktop Bandcamp Hub by extracting the existing client-side Web Audio dual-band BPM, **Dual Key (`K1` / `K2`)**, and 3-band `waveform` analyzer into a single shared static JS module reused by both `/` and `/m`. When `/m` plays an unanalyzed **Track** while in the foreground, trigger analysis asynchronously via `stream-proxy` without blocking audio playback, guard against concurrent runs, backgrounded/locked pages, and overly long tracks (preventing iOS Safari memory spikes), persist results via `PATCH /api/releases/{id}/tracks/{idx}/analysis`, and immediately refresh **Base BPM**, `K1`, and the SoundCloud-style 3-band RGB waveform on `/m`—plus offer a manual analyze/retry button on **Now Playing** for failed or skipped **Tracks**.

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] Existing Web Audio dual-band BPM, **Dual Key**, and 3-band waveform analysis logic lives in a single shared static JS module imported by both desktop `/` and mobile `/m` with zero duplicated DSP code
- [ ] Desktop `/` analysis behavior and existing analysis/UI regression tests remain unchanged and green
- [ ] Playing an unanalyzed **Track** in `/m` while `document.visibilityState === "visible"` triggers non-blocking background analysis via `GET /api/releases/{id}/stream-proxy?track_index={idx}` and never delays or interrupts `<audio>` playback
- [ ] Mobile analysis guards against concurrent duplicate jobs, skips automatic execution when hidden/backgrounded or when a **Track** exceeds a safe duration ceiling, and exposes a manual analyze/retry button on **Now Playing**
- [ ] Successful analysis persists to `PATCH /api/releases/{id}/tracks/{idx}/analysis` and updates the in-memory **Track**'s **Base BPM**, `K1`, and SoundCloud-style 3-band RGB waveform immediately across `/m` views
- [ ] Failed analysis (e.g., decode error, `429`, network drop) leaves playback healthy, keeps the flat progress bar, and surfaces a concise retryable status on **Now Playing**
- [ ] Node.js behavior harness tests verify non-blocking scheduling, duplicate-job suppression, visibility/duration guards, successful persistence + UI state update, and graceful error handling; repo hygiene and full suite pass
