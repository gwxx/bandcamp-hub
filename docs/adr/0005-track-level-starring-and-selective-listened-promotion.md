# 0005. Track-Level Starring and Selective Listened Promotion

**Starred** is persisted per individual **Track** (inside `tracks_json`, with `releases.is_starred` maintained as a derived summary flag) rather than per whole **Release**. Starring the sole **Track** of a single-track **Release** implicitly promotes the parent **Release** to **Listened** (`is_listened = 1`), whereas starring a **Track** inside a multi-track **Release** does not auto-promote **Listened**; unstarring always retains **Listened**, and resetting **Listened** to unlistened always retains **Starred** tracks.

## Considered Options

- **Release-level starring with unconditional Listened promotion (dropped ADR-0004)**: Previously, `is_starred` lived solely on `releases`, and starring any Release immediately set `is_listened = 1`. We dropped this because DJ curation on Bandcamp regularly selects 1–2 standout tracks from a multi-track EP or compilation; starring the whole Release polluted **Starred Export** with unwanted tracks and prematurely archived half-audited multi-track Releases out of the Unlistened view.
- **Unconditional decoupling (never promote Listened on star)**: Rejected because single-track Releases have no remaining tracks to audit—requiring a second click to mark a starred single as Listened adds friction during high-speed triage.
- **Dual Release + Track starring**: Rejected because maintaining two independent star layers creates ambiguity in the `⭐` filter view, keyboard shortcut `S`, and CSV export scope.

## Consequences

- Existing starred Releases migrate cleanly by promoting their Tracks to `track.is_starred = true`, preserving zero data loss while keeping `releases.is_starred` as a fast SQL filter index.
- Named unplayable **Tracks** (`無試聽 🔒`) can still be starred for purchase tracking, while trackless **Degraded Releases** cannot be starred.
- Backend `tracks_json` writers (metadata stream refresh and Gmail incremental sync upserts) must preserve existing per-track `is_starred` state alongside analysis metadata.
