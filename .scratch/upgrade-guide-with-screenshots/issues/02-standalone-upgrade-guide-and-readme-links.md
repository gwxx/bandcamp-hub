# 02: Standalone Upgrade Guide & Primary User Guide Entry Points

**What to build:** Deliver the complete Traditional Chinese standalone version upgrade guide built around the zero-risk side-by-side ZIP migration workflow for Windows and macOS (embedding all six annotated visuals, directory comparison table, three verification checkpoints, four upgrade FAQs, and a Git pull appendix) and link to it prominently from the primary user guide's table of contents and relevant FAQ entries.

**Blocked by:** 01: Annotated Upgrade Visual Assets (GitHub, Dual-OS Steps & Isolated v3.0.0 Verification)

**Status:** resolved

- [x] Standalone upgrade guide leads with a direct answer explaining what GitHub ZIP downloads include and why user data and OAuth credentials must be migrated.
- [x] Guide documents all five side-by-side migration steps for both Windows and macOS, embedding all six annotated step visuals via working relative links.
- [x] Guide includes the three post-upgrade verification checkpoints and safe folder-renaming / cleanup guidance.
- [x] Guide includes all four upgrade FAQs: automatic v2 → v3.0.0 **Track**-level **Starred** migration under **ADR 0005**, 7-day Google OAuth Testing-mode reconnection without re-uploading credentials, first-launch virtual environment rebuild wait time, and instant rollback via the untouched old folder.
- [x] Guide includes a concise Git pull appendix for clone-based installations.
- [x] Primary user guide links to the standalone upgrade guide from its table of contents, backup/migration FAQ, and v2 → v3.0.0 migration FAQ.
- [x] All prose strictly follows canonical domain glossary terminology and references only active ADRs.
