# 04: Expandable Now Playing Sheet, Bottom Sheet Curation, Foreground Refresh & Docs Sync

**What to build:**
Complete the **Mobile Companion** listening & curation UI with a docked persistent mini-player bar that expands into a full-screen **Now Playing** sheet (square cover art with peeking vinyl disc motif, **Base BPM** and `K1` pills with no derived `Energy %` badge, SoundCloud-style mirrored 3-band RGB energy bar waveform scrubber rendered from persisted `waveform` buckets with flat bar fallback when unanalyzed, fallback-only stream source pill, prev/play-pause/next transport, and single-row `已收藏` / `標記已聽` / `BC ↗` actions) and a thumb-friendly Bottom Sheet for **Track**-level **Starred** toggling and multi-**Playlist** assignment obeying the **Uncategorized Playlist** invariant and single-track vs multi-track **Listened** promotion rules—strictly omitting **Playlist** structural management, sync/auth settings, manual **Base BPM** / **Dual Key** calibration, **Effective BPM** pitch, and **Starred Export**. Add manual refresh and automatic foreground re-fetching on `visibilitychange` without interrupting active playback, and sync user-facing docs (README, upgrade guide with `tailscale serve` HTTPS instructions, and changelog).

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] Persistent mini-player bar docked above the bottom tabs shows active **Track**, play/pause toggle, and progress indicator, and opens the full-screen Now Playing sheet when tapped
- [ ] Now Playing sheet displays square cover art with peeking vinyl disc motif, **Track** / **Release** metadata, **Base BPM** and `K1` pills (no derived `Energy %` badge), fallback-only stream source pill (hidden during healthy direct CDN playback), transport controls, and single-row `已收藏` / `標記已聽` / `BC ↗` actions
- [ ] Now Playing scrubber renders a SoundCloud-style mirrored vertical bar waveform from persisted `waveform: {low, mid, high}` buckets (bar height = total energy; Low rose / Mid emerald / High cyan; interactive tap/drag seeking), and renders a flat subtle progress bar when unanalyzed (never fake energy bars)
- [ ] Opening the Bottom Sheet on an unstarred **Track** pre-checks **Uncategorized Playlist**; checking any custom **Playlist** clears **Uncategorized Playlist**; unchecking the last custom **Playlist** restores **Uncategorized Playlist** unless explicitly unstarring
- [ ] Committing **Playlist** assignment calls `PUT /api/releases/{id}/tracks/{idx}/playlists` atomically; unstarring calls `PATCH /api/releases/{id}/tracks/{idx}/star` (removing the **Track** from all **Playlists** while retaining **Listened**)
- [ ] Starring the sole **Track** of a single-track **Release** promotes the parent **Release** to **Listened**, whereas starring a **Track** in a multi-track **Release** does not
- [ ] No **Playlist** create/rename/delete/reorder, sync, OAuth/cookie, manual **Base BPM** / **Dual Key** calibration, **Effective BPM** pitch, or **Starred Export** controls appear on `/m`
- [ ] Manual refresh and returning to the foreground (`document.visibilityState === "visible"`) re-fetch active tab data without pausing or resetting active audio playback
- [ ] User-facing docs (README, upgrade guide with one-time `tailscale serve` setup, browser home-screen install note, and PC sleep-prevention reminder without OS autostart scripts, and changelog) are updated to document `/m`
- [ ] Node.js behavior harness tests verify Bottom Sheet curation invariants, single-track vs multi-track **Listened** promotion, and foreground refresh behavior; repo hygiene and full test suite pass
