# Spec: Mobile Companion PWA via Tailscale Serve

Status: resolved

## Problem Statement

Bandcamp Hub is currently designed for desktop browsers accessed at `127.0.0.1:8000`. When the user is away from home, there is no mobile-friendly way to connect to their home instance, listen through their unlistened **Weekly Digest** or curated **Playlists** one-handed, control playback from the phone lock screen, or mark **Releases** as **Listened** and **Tracks** as **Starred** without fighting a desktop-only **Floating Deck** layout, exposing the unauthenticated local API to the public internet, or migrating personal OAuth/cookie credentials into the cloud.

## Solution

Add a lightweight **Mobile Companion** PWA served directly by the existing FastAPI process at `/m`, exposed privately over HTTPS through `tailscale serve` while keeping the local server strictly bound to `127.0.0.1:8000` (preserving local-first single-user security from ADR-0001 and ADR-0010).

- **Listening-first Studio dark mobile shell**: Single Studio dark theme matching Bandcamp Hub's desktop identity. Opens by default to the latest **Weekly Digest** filtered to unlistened **Releases** (cards collapsed by default, expanding inline on tap or when **Active Release**), with bottom tabs switching between **Weekly** and **Playlists** (including the **Uncategorized Playlist** and the all-starred aggregate view), plus a toggle to include already **Listened** **Releases**.
- **SoundCloud-style 3-band RGB waveform & shared opportunistic analysis**: Renders persisted 3-band `waveform` buckets (`low`, `mid`, `high`) as a SoundCloud-style mirrored vertical bar scrubber on **Now Playing** (bar height = total energy, color = Low rose / Mid emerald / High cyan; flat bar when unanalyzed; no derived `Energy %` badge) and surfaces **Base BPM** and primary key (`K1`). Extracts the existing Web Audio dual-band analyzer into a shared static module so `/m` can non-blockingly auto-analyze unanalyzed **Tracks** during foreground playback (persisting back via `PATCH /api/releases/{id}/tracks/{idx}/analysis` so both devices fill the **Evergreen Vault** faster), with long-track/error guards and a manual analyze/retry button on **Now Playing**.
- **Direct CDN streaming with resilient fallback**: Plays Bandcamp CDN stream URLs directly to preserve native HTTP `206` byte-range seeking on mobile Safari and conserve home upload bandwidth. On expired/erroring streams (`403`/`410`/playback error), transparently calls the existing stream-refresh endpoint once and retries; upgrades the existing stream-proxy endpoint with genuine HTTP `206 Partial Content` byte-range forwarding as a fallback path. Displays a subtle stream-source indicator (`Proxy 備援中` / error) only during fallback or error.
- **Lock-screen & canonical state parity**: Integrates Media Session API metadata and transport controls (play/pause, previous, next, seek), and applies the canonical **Listened** auto-promotion rule driven by audio events (`timeupdate`/`ended`) rather than background timers throttled by mobile browsers.
- **Lightweight curation via Bottom Sheet**: Tapping a **Track**'s `+` / `✓` control opens a Bottom Sheet for toggling **Starred** and assigning the **Track** to existing **Playlists** (preserving the **Uncategorized Playlist** invariant), without exposing **Playlist** structural management, sync/auth settings, manual **Base BPM** / **Dual Key** calibration, **Effective BPM** pitch, or **Starred Export**.
- **App-shell-only PWA & Desktop Studio isolation**: Ships a dedicated manifest (`start_url: "/m"`) and a minimal Service Worker that caches only static app-shell assets (never audio streams or API mutations). **Desktop Studio** (`/`) stays functionally unchanged, adding a subtle narrow-screen link to `/m` and automatic `302` redirection to `/m` for phone User-Agents (excluding iPad and bypassed via `/?desktop=1`, linked back from **Mobile Companion**).

## User Stories

1. As a listener away from home, I want to open `/m` on my phone over my private Tailscale HTTPS address, so that I can reach my home Bandcamp Hub securely without exposing it to the public internet or entering login credentials.
2. As a listener using an iPhone or Android device, I want `/m` to be installable to my home screen as a standalone PWA, so that it feels like a dedicated listening companion without browser chrome.
3. As a listener opening `/m`, I want to land directly on the latest **Weekly Digest** that still has unlistened **Releases**, so that I can immediately start triaging new music without extra navigation.
4. As a listener browsing the **Weekly** tab, I want a clear toggle to show or hide **Listened** **Releases**, so that I can either focus on new unlistened items or revisit ones I already audited.
5. As a listener browsing the **Weekly** tab, I want to navigate between **ISO Weeks** and see each **Release**'s artwork, title, artist, **Release Date**, **Release Source** badge, and playable **Track** count, so that I can quickly decide what to play next.
6. As a listener encountering a **Degraded Release** (no playable stream), I want it clearly marked with a direct external Bandcamp link instead of a broken play button, so that I do not get stuck on unplayable entries.
7. As a listener opening the **Playlists** tab, I want to see the all-starred aggregate view, the **Uncategorized Playlist**, and all custom **Playlists** in their existing desktop order with playable **Track** counts, so that I can pick any curated queue to listen to on the go.
8. As a listener tapping a **Track** or **Release** play action, I want audio to begin streaming directly from Bandcamp's CDN, so that playback starts quickly, seeking works smoothly on mobile Safari, and my home internet uplink is not saturated.
9. As a listener playing an older **Release** whose signed Bandcamp stream URL has expired, I want the player to automatically request a refreshed URL once and retry playback seamlessly, so that stale URLs do not interrupt my listening session.
10. As a listener whose direct CDN stream still fails after a refresh attempt, I want the player to fall back to the backend stream-proxy endpoint with proper HTTP `206 Partial Content` byte-range support, so that I can still play and scrub audio on mobile Safari and Chrome.
11. As a listener encountering a Bandcamp rate limit (`429`) or hard playback failure, I want a clear inline error state with the option to retry or skip to the next playable **Track**, so that the queue never stalls silently.
12. As a listener locking my phone screen or switching to another app while listening, I want lock-screen and headset Media Session controls showing the current **Track** title, artist, **Release** title, and cover art alongside play/pause, previous, next, and seek actions, so that I can control auditioning without unlocking my phone.
13. As a listener letting a queue play while my phone screen is locked, I want playback to advance automatically to the next playable **Track** (and next **Release** in the **Weekly Digest** or next row in the active **Playlist** queue), so that continuous hands-free listening works outdoors.
14. As a listener auditioning a **Track**, I want it to count as audited once it hits the canonical completion threshold (natural end, 80% progress, or 30 seconds of accumulated unpaused playback) driven by audio playback events, so that mobile browser background timer throttling never breaks progress tracking.
15. As a listener finishing every playable **Track** in a **Release**, I want the **Release** to automatically promote to **Listened** and persist to the local database, so that the desktop view reflects my outdoor auditioning accurately.
16. As a listener who wants to quickly dismiss a **Release** without finishing every **Track**, I want a manual **Listened** toggle on each **Release**, so that I can triage swiftly on my phone.
17. As a listener who hears a standout **Track** on my phone, I want to tap the **Track**'s `+` / `✓` button to open a **Playlist** assignment Bottom Sheet, so that I can star and organize the **Track** comfortably with one thumb.
18. As a listener using the Bottom Sheet on an unstarred **Track**, I want the **Uncategorized Playlist** pre-checked by default (consistent with desktop popover behavior) and switching to any custom **Playlist** to automatically clear **Uncategorized Playlist**, so that the canonical curation invariant stays intact.
19. As a listener using the Bottom Sheet on a **Starred** **Track**, I want to add/remove it from multiple custom **Playlists** or unstar it completely (removing it from all **Playlists** while keeping **Listened** unchanged), so that mobile curation matches desktop semantics.
20. As a listener starring the sole **Track** of a single-track **Release**, I want the parent **Release** to auto-promote to **Listened** (while starring a **Track** in a multi-track **Release** does not), so that state rules remain 100% consistent across client surfaces.
21. As a listener using the **Mobile Companion** after updating states on desktop (or vice versa), I want pull-to-refresh / explicit refresh and automatic re-fetching when the page returns to the foreground (`visibilitychange`), so that I see up-to-date **Listened**, **Starred**, and **Playlist** states without needing WebSocket infrastructure.
22. As a listener using the mini-player bar docked above the bottom tabs, I want to see the active **Track**, play/pause toggle, progress indicator, and tap it to expand a full-screen Now Playing sheet with scrubbing, prev/next, **Starred** / **Playlist** curation, **Listened** toggle, and a Bandcamp link, so that I can manage playback comfortably on small screens.
23. As a listener opening `/` on a phone browser, I want to be redirected automatically to `/m` (excluding iPad and desktop browsers), with a `/?desktop=1` escape hatch linked from **Mobile Companion** so I can still access **Desktop Studio** when needed.
24. As a listener installing `/m` as a PWA, I want the Service Worker to cache only static app-shell assets and never cache audio streams or mutate/cache API responses offline, so that I never see stale **Listened** / **Starred** data or fill up phone storage with audio files.
25. As a security-conscious single user, I want the backend to remain bound strictly to `127.0.0.1:8000` with no LAN or public exposure and no Gmail OAuth callback changes, so that my credentials and local database remain protected exclusively behind my private Tailscale tailnet.
26. As a listener auditing electronic music on my phone, I want **Now Playing** to display a SoundCloud-style mirrored vertical bar scrubber colored by the existing 3-band RGB frequency palette (Low rose, Mid emerald, High cyan, with bar height representing energy and a flat bar when unanalyzed—no fake bars and no derived `Energy %` badge), so that I can visually read drops and breaks while scrubbing.
27. As a DJ browsing **Weekly** and **Playlists** on my phone, I want analyzed **Tracks** to display concise read-only **Base BPM** and primary key (`K1`) labels (and `未分析` when pending), so that I can evaluate tempo and key compatibility on the go.
28. As a user with unlimited mobile data, I want `/m` to automatically and non-blockingly analyze unanalyzed **Tracks** during foreground playback using the same shared Web Audio analyzer as desktop and save results back via `PATCH /api/releases/{id}/tracks/{idx}/analysis` (with a manual analyze/retry trigger on **Now Playing** and safe guards for long tracks/errors), so that both desktop and mobile jointly accelerate **Evergreen Vault** analysis without interrupting playback.

## Implementation Decisions

### Architecture & Routing
- Serve the **Mobile Companion** from the existing FastAPI application inside the same repository as a dedicated `/m` route rendering a lightweight mobile HTML template backed by modular static assets (JS, CSS, manifest, icons, service worker).
- Keep the server startup host binding strictly at `127.0.0.1:8000` (remote HTTPS access is provisioned externally via `tailscale serve`, with no new login/auth middleware and no changes to Gmail OAuth callback URLs).
- Leave **Desktop Studio** (`/`) template and its JavaScript behavior intact, adding a subtle narrow-screen link to `/m` and automatic `302` redirection to `/m` for phone User-Agents (excluding iPad, with `Vary: User-Agent` and `/?desktop=1` escape hatch).

### Backend API Reuse & Stream-Proxy Upgrade
- Reuse existing REST endpoints without schema changes:
  - `GET /api/releases` (`filter=unlistened|all`, `limit_weeks`) for **Weekly Digest** browsing
  - `PATCH /api/releases/{id}/listened` for **Listened** updates
  - `GET /api/playlists`, `GET /api/playlists/all-starred`, `GET /api/playlists/{id}` for **Playlists** browsing (including **Uncategorized Playlist**)
  - `PATCH /api/releases/{id}/tracks/{idx}/star` and `PUT /api/releases/{id}/tracks/{idx}/playlists` for **Track** curation and the **Uncategorized Playlist** invariant
  - `POST /api/releases/{id}/refresh-stream` for expired Bandcamp URL refresh
- Upgrade `GET /api/releases/{id}/stream-proxy` to genuinely honor HTTP `Range` request headers (`bytes=start-end`, returning `206 Partial Content` with `Content-Range`, `Content-Length`, `Accept-Ranges: bytes`, and `416 Range Not Satisfiable` on invalid ranges) so that iOS Safari playback and scrubbing work reliably whenever fallback proxying is triggered. Preserve the existing transparent single-retry refresh on upstream `403`/`410` and `429` passthrough behavior.
- Add minimal routes/static serving for the mobile web app manifest (`start_url: "/m"`, `scope: "/m"`) and Service Worker script scoped to `/m` (with `Service-Worker-Allowed` header if served from static path, or served directly from `/m/sw.js`).

### Mobile Playback & Resilience State Machine
- Use a single HTML5 `<audio>` element with `preload="metadata"`.
- Playback attempt flow per **Track**:
  1. Attempt direct Bandcamp CDN `stream_url` first.
  2. On media error / load failure, if not yet retried for this load attempt, call `POST /api/releases/{id}/refresh-stream`, update the in-memory **Track** URLs for that **Release**, and retry direct CDN playback once.
  3. If the refreshed direct URL also fails, fall back once to `GET /api/releases/{id}/stream-proxy?track_index={idx}`.
  4. If the proxy also fails (including `429`), surface a concise inline error banner with retry and skip-next controls; avoid infinite retry loops.
- Track completion & **Listened** auto-promotion:
  - Track accumulated unpaused playback duration using monotonic time deltas driven by audio events (`play`, `playing`, `pause`, `timeupdate`, `seeking`, `seeked`, `ended`) rather than `setInterval` timers.
  - Mark a playable **Track** complete when any canonical threshold is met: natural `ended`, `currentTime / duration >= 0.8`, or accumulated unpaused playback `>= 30` seconds.
  - When all playable **Tracks** in the **Active Release** are complete and the **Release** is not yet **Listened**, send `PATCH /api/releases/{id}/listened` with `is_listened: true` and update local state.
- Continuous queue progression:
  - Support two queue modes: **Weekly Digest** progression (next playable **Track** in **Active Release**, then next playable **Release** in the visible **ISO Week** list) and **Playlist** queue progression (next playable row in the loaded **Playlist** order).
- Lock-screen integration:
  - Update `navigator.mediaSession.metadata` (`title`, `artist`, `album`, `artwork`) on **Track** change and register handlers for `play`, `pause`, `previoustrack`, `nexttrack`, and `seekto`. Update `setPositionState` on metadata load and progress updates when supported.

### Mobile UI, Waveform & Curation Flows
- **Theme & card density**: Single **Studio dark theme** matching desktop Bandcamp Hub (no light-mode toggle). **Weekly** **Release** cards default to collapsed compact rows and expand inline track rows on tap or when becoming the **Active Release**.
- **Navigation shell**: Top sticky header (context title + refresh button + `顯示已聽` chip on **Weekly** tab), scrollable main content area, docked persistent mini-player bar, and fixed bottom tab bar (`Weekly` / `Playlists`).
- **Default view**: **Weekly** tab loads unlistened **Releases** (`filter=unlistened`), expands/highlights the latest **ISO Week** with unlistened items (or shows a friendly all-caught-up state with a quick toggle to show listened **Releases**). Track rows show concise read-only **Base BPM** and `K1` when analyzed (`未分析` otherwise).
- **Playlists view**: Lists `全部收藏` (all-starred aggregate), **Uncategorized Playlist** (`未分類`), and custom **Playlists** in persisted order; tapping one opens its ordered playable **Track** queue with **Base BPM** / `K1` badges.
- **Now Playing expandable sheet**: Opens when tapping the mini-player bar; provides square cover art with peeking vinyl disc motif, **Track** / **Release** title and artist, **Base BPM** and `K1` pills (plus optional musical shorthand, no derived `Energy %` badge), a **SoundCloud-style mirrored vertical bar scrubber** driven by persisted 3-band `waveform: {low, mid, high}` buckets (top primary bars + softened bottom reflection; height encodes energy; Low rose / Mid emerald / High cyan; flat subtle track when unanalyzed), fallback-only stream source pill (`Proxy 備援中` / error, hidden during healthy direct playback), transport buttons (prev, play/pause, next), single-row secondary actions (`已收藏` Bottom Sheet trigger, `標記已聽` toggle, `BC ↗` Bandcamp link), and a manual analyze/retry trigger when unanalyzed or failed.
- **Shared opportunistic Web Audio analysis**: Extract the existing dual-band BPM / Dual Key / 3-band waveform analyzer logic into a shared static JS module consumed by both desktop `/` and mobile `/m` (preserving identical desktop behavior). When `/m` plays an unanalyzed **Track** while the page is visible, kick off analysis asynchronously via `GET /api/releases/{id}/stream-proxy?track_index={idx}` without blocking `<audio>` playback; guard against concurrent runs, background/locked pages, and overly long tracks (to avoid iOS Safari memory spikes); persist results via `PATCH /api/releases/{id}/tracks/{idx}/analysis` and immediately update the in-memory UI waveform and **Base BPM** / `K1` badges.
- **Bottom Sheet curation**: Displays a checkbox list of existing **Playlists** (including **Uncategorized Playlist**). Opening on an unstarred **Track** pre-checks **Uncategorized Playlist**; checking any custom **Playlist** clears **Uncategorized Playlist**, and unchecking the last custom **Playlist** restores **Uncategorized Playlist** unless the user explicitly chooses to unstar. Commits atomically via `PUT /api/releases/{id}/tracks/{idx}/playlists` (or `PATCH .../star` when unstarring). No create/rename/delete/reorder **Playlist** controls appear on mobile.
- **State freshness**: Expose a manual refresh action (and pull-to-refresh gesture or top button) and automatically re-fetch active tab data when `document.visibilityState` transitions back to `visible` (without interrupting an actively playing `<audio>` element).

### PWA Shell & Service Worker
- Web app manifest scoped to `/m` with `display: "standalone"`, `start_url: "/m"`, app name, theme/background colors matching the mobile dark listening UI, and home-screen icons.
- Display a subtle read-only `APP_VERSION` label on `/m` (reusing the existing backend version constant) so the user can confirm immediately when the phone has loaded an updated server release.
- Zero app-store packaging or OS-level autostart/scheduler scripts: the upgrade guide documents one-time `tailscale serve` HTTPS setup, installing `/m` to the home screen (Android Chrome / iOS Safari), and keeping the home PC awake while out.
- Minimal Service Worker caches only static app-shell assets (HTML/CSS/JS/icons/manifest) using a network-first strategy for `/m` navigation and cache-first for versioned static shell assets. Requests under `/api/` and any external Bandcamp CDN origins are explicitly bypassed (network-only, never cached).

### Docs Sync
- When implementing, keep user-facing docs (`README.md`, `docs/UPGRADE.md` tailscale serve setup note, `CHANGELOG.md`) aligned with the new `/m` companion entry point.

## Testing Decisions

- **What makes a good test**:
  - Test strictly at the highest external seams—HTTP API/route responses and observable client state/behavior—rather than internal helper names, CSS class strings, or DOM implementation minutiae.
  - Reuse existing repository test harnesses instead of inventing parallel frameworks.
- **Proposed Testing Seams** (minimal, reusing existing repo patterns):
  1. **FastAPI `TestClient` HTTP seam** (existing pattern used by backend API tests such as the track analysis & proxy test suite):
     - `GET /m` returns `200` HTML referencing the mobile manifest and app shell; `GET /` serves **Desktop Studio** for desktop/iPad User-Agents (with narrow-screen `/m` link) and `302`-redirects phone User-Agents to `/m` unless `?desktop=1` is passed (with `Vary: User-Agent`).
     - Manifest (`start_url: "/m"`, `scope: "/m"`) and Service Worker (`/m/sw.js`) return valid content types and explicitly exclude `/api/` and external audio caching.
     - `GET /api/releases/{id}/stream-proxy` correctly handles: no `Range` header (`200` full audio + `Accept-Ranges: bytes`), valid single `Range` (`bytes=start-end` → `206 Partial Content`, exact slice, accurate `Content-Range` and `Content-Length`), open-ended range (`bytes=start-`), invalid/out-of-bounds range (`416`), upstream `403`/`410` single transparent refresh retry, and `429` passthrough with `Retry-After`.
  2. **Lightweight Node.js behavior harness seam** (following the existing JS player harness pattern used by floating-deck & playback curation behavior tests):
     - Playback fallback state machine: direct CDN succeeds (zero proxy/refresh calls) → direct CDN fails once then `refresh-stream` succeeds and retries direct → refreshed direct fails and falls back once to `stream-proxy` → proxy fails surfaces error state with no retry loop.
     - Canonical **Listened** completion thresholds driven purely by audio events (`ended`, `80%` progress, `30s` accumulated unpaused playback) promoting the parent **Release** only once every playable **Track** completes (and never counting paused duration).
     - Bottom Sheet **Playlist** curation draft transitions: unstarred pre-checks **Uncategorized Playlist**, checking a custom **Playlist** clears **Uncategorized Playlist**, unchecking last custom restores **Uncategorized Playlist**, unstarring removes from all **Playlists** and preserves **Listened**, single-track **Release** starring promotes **Listened** while multi-track does not.
     - Media Session metadata/action handler wiring and queue progression across both **Weekly Digest** and **Playlist** queues.
  3. **Repo hygiene & existing regression suite**:
     - Ensure existing API, UI, and hygiene checks continue passing untouched (in particular confirming desktop `/` behavior and existing **Uncategorized Playlist** invariants are unaffected).
- **Prior art**:
  - Track analysis & proxy API tests (`TestClient` with temp SQLite DB patching `DB_PATH` and mocked `httpx` upstream streams).
  - Playback curation & floating-deck behavior tests (Node.js harness exercising external player/curation actions and asserting resulting state transitions and API payloads).

## Out of Scope

- Native iOS or Android application packaging, App Store / Play Store distribution, OS-level autostart/daemon scripts (Windows Task Scheduler / macOS launchd), or separate repository split.
- Public internet exposure, Cloudflare Tunnel / reverse proxy setup, custom login/user accounts, or multi-user access control.
- Cloud hosting, remote database replication, or moving Gmail OAuth tokens / Bandcamp cookies off the home PC.
- Offline audio downloads, client-side audio caching, or offline mutation queueing.
- Real-time cross-device push synchronization (WebSocket / SSE live sync between desktop and phone).
- Gmail / Bandcamp Feed syncing, backfill scanning, OAuth/Cookie setup, or database reset on mobile.
- **Base BPM** / **Dual Key (`K1` / `K2`)** manual calibration/editing, Tap Tempo, or **Effective BPM** pitch / `Key Lock` controls on mobile. (Displaying read-only **Base BPM** / `K1` / 3-band waveform and running shared non-blocking auto-analysis that writes back via `PATCH /api/releases/{id}/tracks/{idx}/analysis` ARE in scope.)
- **Playlist** structural management on mobile (create, rename, delete, reorder **Playlists**, or reorder **Tracks** inside a **Playlist**).
- **Starred Export** (CSV export) on mobile.
- Changing `run.py` to bind to `0.0.0.0` or altering the Gmail OAuth callback address.

## Further Notes

- **Related decisions & glossary**: Grounded in ADR-0001 (local-first web app), ADR-0005 (track-level starring & selective listened promotion), ADR-0008 (unified curation & materialized **Uncategorized Playlist**), ADR-0009 (popover-first curation), ADR-0010 (**Mobile Companion** PWA via `tailscale serve`), and the **Mobile Companion** entry in `CONTEXT.md`.
- **Operational prerequisite (outside app code)**: The user runs `tailscale serve` on the home PC to expose local `http://127.0.0.1:8000` over private tailnet HTTPS (`https://<machine>.ts.net`), and keeps the home PC powered on during outdoor listening.
- **Natural vertical-slice breakdown for ticketing** (5 tickets in `.scratch/mobile-companion-pwa/issues/`):
  1. `stream-proxy` HTTP `206 Partial Content` byte-range support + `/m` PWA shell routes (manifest, SW, icons, narrow-screen link on `/`).
  2. **Weekly** & **Playlists** browsing (Studio dark theme, collapsed-by-default cards, `Base BPM`/`K1` read-only badges) + direct-CDN playback with `refresh-stream` / `stream-proxy` fallback.
  3. Event-driven **Listened** auto-promotion + continuous queue + Media Session lock-screen controls.
  4. Expandable **Now Playing** sheet (peeking vinyl, SoundCloud-style mirrored 3-band RGB waveform, single-row actions, fallback-only source pill) + Bottom Sheet curation + foreground `visibilitychange` refresh + docs sync.
  5. Shared Web Audio analyzer module extraction (reused by `/` and `/m`) + non-blocking mobile auto-analysis write-back via `PATCH /api/releases/{id}/tracks/{idx}/analysis`.
