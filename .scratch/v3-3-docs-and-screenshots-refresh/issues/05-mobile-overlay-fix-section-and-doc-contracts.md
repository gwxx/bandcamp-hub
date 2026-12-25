# 05: Fix Mobile Companion Now Playing overlay, publish `/m` section & verify doc contracts

**What to build:** Fix the translucent **Mobile Companion** (`/m`) **Now Playing** overlay background so underlying **Weekly Digest** content never bleeds through, produce a three-phone **Mobile Companion** walkthrough visual (**Weekly Digest**, **ISO Week** picker Bottom Sheet, and opaque **Now Playing** with mirrored 3-band RGB waveform), add a dedicated Chapter 4 subsection for **Mobile Companion** (**ADR 0010**) in the primary user guide (and embed the visual in the upgrade guide's remote-listening section), and update automated documentation-contract tests to guard the complete 14-asset set.

**Blocked by:** 01: Isolated synthetic `v3.3.0` demo server & raw capture pipeline, 02: Refresh Feed setup & dual-source walkthrough visuals and prose, 03: Refresh Upgrade Guide visuals, truthful GitHub capture, and launch parity, 04: Add flagship `v3.3.0` Desktop Studio guide visuals & list-view prose

**Status:** resolved

- [x] **Now Playing** overlay keeps the solid dark base layer beneath the top cyan radial glow so zero **Weekly Digest** text shows faintly through
- [x] Three-phone **Mobile Companion** visual is re-captured post-fix and embedded in both the primary user guide's new §4.10 subsection and the upgrade guide's §4 remote-listening section
- [x] Primary user guide §4.10 accurately summarizes **Mobile Companion** capabilities, desktop-only scope boundary, `/?desktop=1` escape hatch, and links to the upgrade guide for `tailscale serve` setup while keeping the in-app `?` shortcut modal strictly **Desktop Studio**
- [x] Automated documentation-contract tests verify 8 valid PNGs in the primary user guide (plus new section/feature tokens) and 7 valid PNGs in the upgrade guide while keeping all terminology, 14-column CSV order, version-lockstep, and active-ADR checks passing
- [x] Repository hygiene check passes cleanly

## Comments

- Fixed the `.m-now-playing` CSS shorthand background override by layering `var(--bg)` beneath the radial gradient, re-captured and visually confirmed the opaque **Now Playing** phone preview, synced documentation contracts (12/12 tests passing in 0.144s), and verified `check_repo_hygiene.py` passed.
