# 03: Automated Upgrade Guide & Asset Contract Regression Tests

**What to build:** Add a focused automated contract regression test suite at the existing document-contract testing seam verifying the upgrade guide's required dual-OS coverage, canonical terminology and active ADR compliance, resolution of all six embedded PNG assets, and primary user guide entry links, alongside passing repository hygiene checks.

**Blocked by:** 02: Standalone Upgrade Guide & Primary User Guide Entry Points

**Status:** resolved

- [x] Automated test verifies the standalone upgrade guide exists and covers Windows and macOS side-by-side migration, stopping the old server before copy, copying database and OAuth folders while skipping the virtual environment, macOS hidden-folder disclosure, all three verification checkpoints, all four upgrade FAQs, and the Git pull appendix.
- [x] Automated test parses all Markdown image links in the upgrade guide and verifies every referenced PNG asset exists on disk and is non-empty.
- [x] Automated test verifies the primary user guide links cleanly to the standalone upgrade guide from its table of contents and relevant FAQ entries.
- [x] Automated test verifies absence of retired ADR references and barred glossary terms in the upgrade guide.
- [x] Full unit test suite and repository hygiene check pass cleanly.
