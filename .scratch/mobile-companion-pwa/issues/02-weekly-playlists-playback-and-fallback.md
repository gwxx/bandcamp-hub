# 02: Weekly & Playlists Browsing with Direct CDN Playback & Resilient Fallback

**What to build:**
Deliver a usable listening companion on `/m` where users land directly on the latest **Weekly Digest** containing unlistened **Releases**, can switch **ISO Weeks** or toggle `顯示已聽`, inspect **Degraded Releases** via direct external Bandcamp links, and browse **Playlists** (`全部收藏`, **Uncategorized Playlist**, and custom **Playlists** in persisted desktop order). Wire a single HTML5 `<audio>` player that streams directly from Bandcamp CDN URLs first, transparently refreshes expired stream URLs once on playback failure and retries direct, falls back once to the stream-proxy endpoint if the refreshed direct URL fails, and surfaces a concise inline error state with retry and skip-next controls on persistent failure or `429` without looping.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] `/m` uses a single **Studio dark theme** matching desktop Bandcamp Hub (no light-mode toggle)
- [ ] `/m` defaults to the **Weekly** tab filtered to unlistened **Releases**, anchored on the latest **ISO Week** with unlistened items (or displays a clear all-caught-up state with a quick toggle to show **Listened** **Releases**)
- [ ] **Weekly** **Release** cards default to collapsed compact rows and expand inline track rows on tap or when becoming the **Active Release**
- [ ] **Weekly** tab displays artwork, title, artist, **Release Date**, **Release Source** badge, and playable **Track** count; inline **Track** rows display concise read-only **Base BPM** and `K1` when analyzed (`未分析` otherwise); **Degraded Releases** show a direct external Bandcamp link instead of a broken play button
- [ ] **Playlists** tab lists `全部收藏`, **Uncategorized Playlist**, and custom **Playlists** in desktop order with playable **Track** counts and opens each **Playlist** as an ordered playable queue
- [ ] Playback attempts direct Bandcamp CDN `stream_url` first with zero refresh or proxy requests on healthy streams
- [ ] On direct playback failure, the player calls `POST /api/releases/{id}/refresh-stream` once, updates in-memory URLs for that **Release**, and retries direct CDN playback; on second failure, it falls back once to `GET /api/releases/{id}/stream-proxy?track_index={idx}`
- [ ] On final failure (including `429`), the player displays an inline error banner with retry and skip-next actions and never enters an infinite retry loop
- [ ] A Node.js behavior harness verifies the playback fallback state machine across healthy direct, refresh-recovered, proxy-fallback, and hard-failure paths
