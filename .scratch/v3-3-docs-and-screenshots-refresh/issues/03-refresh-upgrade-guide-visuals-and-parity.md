# 03: Refresh Upgrade Guide visuals, truthful GitHub capture, and launch parity

**What to build:** Refresh all five stale visuals in the standalone version upgrade guide to accurately represent **Studio Edition v3.3.0**, including a real live capture of the public GitHub repository with an honest note explaining the current `Releases` tag lag, updated dual-OS migration and startup diagrams reflecting hash-based dependency checking and single-instance detection, and a live `v3.3.0` post-upgrade verification screen.

**Blocked by:** 01: Isolated synthetic `v3.3.0` demo server & raw capture pipeline

**Status:** resolved

- [x] GitHub download visual uses a real live capture with `<> Code → Download ZIP` open and truthfully notes that the latest published GitHub Release tag currently remains `v3.0.0 - Studio Edition`
- [x] Upgrade guide step 1 prose directs users upgrading to `v3.3.0` to use `Download ZIP` or `git pull origin main` rather than implying a published `v3.3.0` release archive exists
- [x] Windows and macOS copy diagrams carry `v3.3.0 新版` labels, highlight skipping the virtual environment, and note **ADR 0006** OS credential preservation
- [x] Dual-OS startup diagram illustrates SHA-256 dependency stamp checks, single-instance detection, and automatic smooth schema migration (**ADR 0005**, **ADR 0008**, **ADR 0003** watermark handling, and lazy `v3` waveform upgrades)
- [x] Post-upgrade verification screenshot displays live `v3.3.0` UI highlighting the three verification checkpoints (`v3.3.0` badge and controls, preserved **ISO Week** history, and connected account status)

## Comments

- Confirmed via GitHub API that the latest published Release tag is `v3.0.0 - Studio Edition`, captured the live repository page cleanly, regenerated the four remaining upgrade visuals, and synced step 1 text in the upgrade guide.
