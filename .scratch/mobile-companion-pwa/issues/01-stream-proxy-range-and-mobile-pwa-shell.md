# 01: Stream Proxy HTTP 206 Byte-Range Support & Mobile Companion PWA Shell

**What to build:**
Make the backend audio proxy genuinely support HTTP byte-range seeking (`206 Partial Content` and `416 Range Not Satisfiable`) while preserving single transparent refresh retry on expired upstream URLs and `429` rate-limit passthrough, and serve the installable `/m` **Mobile Companion** PWA shell (scoped manifest, icons, and an app-shell-only Service Worker that never caches `/api/` or external audio origins). Keep the server strictly bound to `127.0.0.1:8000` for `tailscale serve` HTTPS access per ADR-0010, and add only a subtle narrow-screen link to `/m` on the desktop `/` view without redirecting desktop users.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] `GET /api/releases/{id}/stream-proxy` returns `200` with full audio bytes and `Accept-Ranges: bytes` when no `Range` header is sent
- [x] `GET /api/releases/{id}/stream-proxy` returns `206 Partial Content` with the exact sliced byte range, `Content-Range: bytes start-end/total`, and accurate `Content-Length` for valid closed (`bytes=start-end`) and open-ended (`bytes=start-`) requests
- [x] `GET /api/releases/{id}/stream-proxy` returns `416 Range Not Satisfiable` with `Content-Range: bytes */total` for malformed or out-of-bounds range headers
- [x] Upstream `403`/`410` still triggers one transparent stream-refresh retry and `429` preserves `Retry-After` whether or not a `Range` header was supplied
- [x] `GET /m` returns `200` HTML loading the mobile shell with bottom `Weekly` / `Playlists` navigation, a subtle `APP_VERSION` readout, and links to the `/m`-scoped manifest and Service Worker
- [x] Web app manifest (`start_url: "/m"`, `scope: "/m"`, `display: "standalone"`) and `/m/sw.js` return valid content types; the Service Worker caches only static app-shell assets and explicitly bypasses `/api/` and external audio CDN origins
- [x] Desktop `/` stays functionally unchanged, showing only a subtle narrow-viewport link to `/m` with zero forced redirect
- [x] Local startup remains strictly bound to `127.0.0.1:8000` with no Gmail OAuth callback changes
- [x] FastAPI `TestClient` tests cover all stream-proxy range/error paths and `/m` shell/manifest/Service Worker routes; repo hygiene passes
