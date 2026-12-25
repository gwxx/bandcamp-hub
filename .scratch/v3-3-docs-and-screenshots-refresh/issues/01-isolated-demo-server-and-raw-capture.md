# 01: Isolated synthetic `v3.3.0` demo server & raw capture pipeline

**What to build:** Provide a privacy-isolated temporary **Evergreen Vault** demonstration instance seeded with synthetic `v3.3.0` **Releases**, **Tracks**, `v3` 256-bucket stacked waveforms, **Release Dates**, **Release Sources** (`Bandcamp Feed` and `Mail`), **Playlists** (including the **Uncategorized Playlist**), local cover artwork/audio stubs, and toggleable mocked authentication states, paired with automated headless-browser raw capture of **Desktop Studio**, **Mobile Companion** (`/m`), and the live public GitHub repository page.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Runs purely in temporary storage with zero reads or writes against real user databases, OAuth credentials, or operating-system keyring entries
- [x] Seeds multi-week synthetic **Releases** covering all four **Analysis Completeness** states (`complete`, `partial`, `pending`, `failed`), a **Degraded Release**, a named unplayable **Track**, locked **Base BPM** / **Dual Key (`K1` / `K2`)** fields, and `v3` stacked RGB waveforms
- [x] Captures raw high-resolution screenshots of **Desktop Studio** views, **Mobile Companion** (`/m`) views, and the live GitHub repository page with the `Code → Download ZIP` dropdown open
- [x] Keeps all helper capture scripts outside the repository and shuts down the temporary server cleanly after capture

## Comments

- Implemented using a temporary SQLite-backed FastAPI server and Node.js CDP headless Chromium capture scripts stored strictly in conversation scratch space; zero real user data was accessed and the temporary daemon was terminated upon completion.
