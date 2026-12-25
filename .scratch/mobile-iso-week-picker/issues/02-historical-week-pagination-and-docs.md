# 02: 歷史 ISO Week 分批載入與文件同步

**What to build:** Enable **Mobile Companion** listeners to reach historical **ISO Weeks** in the **Evergreen Vault** beyond the initial 16-week startup window on demand from inside the **ISO Week** picker **Bottom Sheet**, keep the expanded window intact throughout the session, and sync **ADR-0010** and user-facing docs with the new control.

**Blocked by:** 01: ISO Week 選擇器 Bottom Sheet 與直接跳轉

**Status:** resolved

- [x] Initial weekly load continues requesting `limit_weeks=16` and records `total_weeks` and `displayed_weeks` from the existing releases endpoint response (no backend API or schema changes).
- [x] When `total_weeks > displayed_weeks`, the picker trigger stays enabled even if only one **ISO Week** is currently loaded, and the **Bottom Sheet** displays a「載入更早週次（尚有 X 週）」button showing the exact remaining matching week count.
- [x] Tapping「載入更早週次」expands the requested limit by `+16` weeks, disables the button with a「載入中…」label while in flight (reusing the existing loading guard to prevent duplicate requests), keeps the **Bottom Sheet** open, and renders the newly loaded older weeks immediately.
- [x] Once `displayed_weeks >= total_weeks`, the「載入更早週次」button hides automatically.
- [x] If loading earlier weeks fails due to network or server errors, an error toast is displayed while preserving all previously loaded **ISO Weeks** and rolling back the attempted limit increment.
- [x] Any expanded session `limitWeeks` window is retained across foreground refreshes and `顯示已聽` filter toggles for the remainder of the session (not persisted across full page reloads).
- [x] **ADR-0010** is updated so its Bottom Sheet scope sentence accurately reflects both **Playlist** curation and **ISO Week** selection; `CONTEXT.md` remains untouched because no new domain terms are introduced.
- [x] User-facing documentation (`README.md`, `CHANGELOG.md`, `docs/UPGRADE.md`, and the desktop help modal where `/m` navigation is described) is synced with the **ISO Week** picker control.
- [x] Unit tests in the existing mobile behavior suite cover the `+16` pagination step calculation, remaining-week count, and button visibility rules, alongside wiring checks for session `limitWeeks` tracking, loading guards, and error-rollback preservation; repository hygiene checks pass.
