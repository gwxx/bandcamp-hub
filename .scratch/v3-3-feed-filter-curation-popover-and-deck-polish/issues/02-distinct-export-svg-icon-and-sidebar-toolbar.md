# 02: Distinct Violet-to-Cyan Export SVG Icon & Sidebar Toolbar Layout

**What to build:** Visually separate **Starred Export**（「匯出」CSV）from the system **Uncategorized Playlist**（「未分類」）across the entire curation interface. Keep `📥` exclusively for「未分類」(adding complete `title` and `aria-label` accessibility attributes) and replace all CSV export triggers with a crisp, transparent-background inline SVG faithfully matching the approved violet-to-cyan diagonal gradient rounded-document icon (with a translucent folded top-right corner and a bold right-pointing arrow exiting an open right-side gap, driven by dual-theme CSS variables `--icon-export-start` / `--icon-export-end`) paired with the short「匯出」label. Reorganize the desktop playlist sidebar header so `📋 播放清單` sits on its own title line above an equal-width two-button toolbar (`[SVG 匯出]` and `[＋ 新增]`) with no crowding or wrapping, and synchronize the updated icon across the narrow/mobile playlist bar and the multi-playlist export modal.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Dual-theme CSS variables (`--icon-export-start` and `--icon-export-end`) tune the violet-to-cyan gradient for clear contrast in both Dark Studio and Light Deck themes.
- [ ] Export triggers render a crisp `14px–16px` inline SVG (`flex-shrink: 0`, rounded caps and joins, folded corner with translucent inner fill, open right gap with right-pointing arrow, transparent background) paired with「匯出」and accessible `title="匯出播放清單 CSV"` / `aria-label`.
- [ ] Desktop playlist sidebar displays `📋 播放清單` on a dedicated title row above an equal-width two-button action bar (`匯出` and `＋ 新增`) without clipping or text wrap at standard `240px` sidebar width.
- [ ] Narrow/mobile playlist bar export button and the multi-playlist export modal header/confirm button use the updated inline SVG consistently.
- [ ] The system **Uncategorized Playlist**（「未分類」）retains `📥` across desktop sidebar, narrow bar, and export modal checklist with `title="未分類（預設清單）"` and matching `aria-label`.
- [ ] Behavioral UI tests verify the distinct export SVG, accessibility attributes, and export modal flow, and repository hygiene checks pass.
