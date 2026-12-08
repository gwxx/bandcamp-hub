# 01: Annotated Upgrade Visual Assets (GitHub, Dual-OS Steps & Isolated v3.0.0 Verification)

**What to build:** Produce all six step-by-step annotated visual assets for the upgrade guide—real annotated browser captures of the public GitHub download screen and an isolated synthetic-data Bandcamp Hub v3.0.0 verification screen (with zero personal data exposure), plus clean dual-OS annotated diagrams for stopping the old server, Windows File Explorer copying, macOS Finder hidden-folder copying, and first-launch environment rebuilding.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Real annotated GitHub repository screenshot clearly highlights both the green Code → Download ZIP path and the Releases sidebar alternative.
- [x] Dual-OS server shutdown diagram clearly shows how to stop the running Windows and macOS servers so SQLite WAL flushes before copying.
- [x] Windows and macOS copy diagrams clearly highlight copying the database and OAuth folders while skipping the virtual environment, with the macOS visual showing the hidden-folder reveal shortcut.
- [x] Dual-OS first-launch diagram clearly communicates Windows double-click launch, macOS execute-permission / Gatekeeper steps, and the 1–2 minute first-launch environment rebuild wait.
- [x] Real annotated Bandcamp Hub v3.0.0 verification screenshot is captured against an isolated synthetic demo dataset (zero personal releases, emails, or credentials exposed) and clearly highlights all three post-upgrade checkpoints.
- [x] All six PNG assets are visually inspected for legibility, alignment, and absence of overlapping callouts or missing glyphs.
