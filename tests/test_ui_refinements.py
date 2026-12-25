import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import re
from fastapi.testclient import TestClient

class TestUIRefinements(unittest.TestCase):
    longMessage = False

    def assertHtmlIn(self, needle: str):
        if needle not in self.html_content:
            self.fail(f"Expected substring not found in index.html: {needle!r}")

    def assertHtmlNotIn(self, needle: str):
        if needle in self.html_content:
            self.fail(f"Unexpected substring found in index.html: {needle!r}")

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_refinements.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, first_synced_at, updated_at)
                   VALUES 
                   (1, 'https://test.bandcamp.com/album/1', 'Test Release 1', 'Artist A', '2026-W39', 0, 0, 'https://test.stream/1', '[]', NULL, '2026-09-21', '2026-09-21'),
                   (2, 'https://test.bandcamp.com/album/2', 'Test Release 2', 'Artist B', '2026-W39', 0, 0, 'https://test.stream/2', '[]', NULL, '2026-09-22', '2026-09-22');"""
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    @classmethod
    def setUpClass(cls):
        html_path = Path("app/templates/index.html")
        cls.html_content = html_path.read_text(encoding="utf-8")

    def tearDown(self):
        self.patcher_api_db.stop()
        self.patcher_db.stop()
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_bpm_panel_has_standardized_w80_width(self):
        """[Regression Guardrail]: Verify BPM panel container has fixed w-80 (320px) class."""
        self.assertHtmlIn('id="bpm-panel"')
        bpm_match = re.search(r'<div[^>]*id="bpm-panel"[^>]*>', self.html_content)
        self.assertIsNotNone(bpm_match)
        bpm_tag = bpm_match.group(0)
        self.assertIn('w-80', bpm_tag)
        self.assertNotIn('w-76', bpm_tag)

    def test_transport_seek_buttons_enlarged_two_steps(self):
        """[Regression Guardrail]: Verify rewind 10s and fast-forward 10s buttons are scaled up to h-9 px-3 text-sm."""
        # Check seekRelative(-10) button
        self.assertHtmlIn('onclick="seekRelative(-10)"')
        self.assertHtmlIn('onclick="seekRelative(10)"')
        self.assertHtmlIn('h-9')
        self.assertHtmlIn('px-3')
        self.assertHtmlIn('text-sm font-bold')

    def test_weekly_triage_icon_button(self):
        """Verify weekly header renders icon button with unlistened/listened circle check and circular geometry."""
        # Must contain markWeekAllListened with icon display
        self.assertHtmlIn("markWeekAllListened")
        self.assertHtmlIn("ICON_CHECKED")
        self.assertHtmlIn("ICON_UNCHECKED")
        self.assertHtmlIn('title="將本週全部標記為已聽"')
        # Concentric circular geometry
        self.assertHtmlIn("rounded-full")
        # Plain text '✓ 一鍵已聽' button should be replaced
        self.assertHtmlNotIn('>✓ 一鍵已聽<')

    def test_domain_terminology_harmonization(self):
        """Ticket 02 & Ticket 03: Verify Track (曲目) domain term is used and Release base BPM tooltip is present."""
        # Analysis button copy must specifically designate currently playing track
        self.assertHtmlIn("分析目前播放曲目 BPM")
        # Contextual tooltip must describe Track-level Base BPM (per updated CONTEXT.md)
        self.assertHtmlIn("分析並快取目前播放曲目之基準 BPM")
        self.assertHtmlNotIn("此 BPM 將作為此 Release 之基準節奏")
        # No Chinese '歌曲' should appear in UI strings
        self.assertHtmlNotIn("首歌曲")
        self.assertHtmlNotIn("這首歌曲")
        self.assertHtmlNotIn("分析目前歌曲")
        # '曲目' must be present
        self.assertHtmlIn("曲目")
        # HUD notice must say LISTENED, not COMPLETED
        self.assertHtmlIn(": LISTENED")
        self.assertHtmlNotIn(": COMPLETED")
        # Sidebar ISO WEEKS standard
        self.assertHtmlIn("ISO WEEKS")
        self.assertHtmlNotIn("RELEASE WEEKS")
        # Strict negative assertions against barred glossary synonyms (CONTEXT.md)
        # Note: '專輯' is intentionally permitted strictly as the UI view-switcher label (btn-view-card = 專輯版面)
        self.assertHtmlNotIn("ITEM:")
        self.assertHtmlNotIn("drawer-album-title")
        self.assertHtmlIn('id="btn-view-card"')
        self.assertHtmlIn('title="專輯版面"')
        html_without_view_btn = re.sub(r'<button id="btn-view-card"[\s\S]*?</button>', '', self.html_content)
        if "專輯" in html_without_view_btn:
            self.fail("Unexpected '專輯' found in index.html outside #btn-view-card")
        self.assertHtmlIn("RELEASE:")
        # PLY-02: duplicate #drawer-release-title removed in v3.2.0
        self.assertHtmlNotIn("drawer-release-title")

    def test_bpm_normalization_and_state_machine_templates(self):
        """Verify 70-200 normalization loop, 40-300 BPM validation bounds, and unified single-step Base BPM save UI."""
        # 70-200 BPM normalization loop
        self.assertHtmlIn("while (bpm < 70) bpm *= 2;")
        self.assertHtmlIn("while (bpm > 200) bpm /= 2;")
        # Unified single-step Base BPM save model (legacy two-step save button removed)
        self.assertHtmlNotIn('id="btn-save-staged-bpm"')
        self.assertHtmlIn('id="btn-apply-custom-bpm"')
        # Shared client-side 40-300 validation helper
        self.assertHtmlIn("function validateBpm(rawVal)")
        self.assertHtmlIn("val < 40 || val > 300")

    def test_dual_band_web_audio_engine_and_harmonic_comb_filtering(self):
        """Ticket 01 & 03: Verify dual-band filters, 200 Hz frame rate, harmonic comb penalties, and RMS peak segment search."""
        # 1. RMS peak window search
        self.assertHtmlIn("findRmsPeakOffset")
        # 2. Dual-band filter separation: Low (180 Hz) and Mid/High (200~2500 Hz) with Q=1.0
        self.assertHtmlIn("lowFilter.frequency.value = 180")
        self.assertHtmlIn("midFilter.frequency.value = 1000")
        self.assertHtmlIn("midFilter.Q.value = 1.0")
        self.assertHtmlNotIn("midFilter.Q.value = 0.7")
        # 3. 200 Hz frame rate (5ms hop)
        self.assertHtmlIn("sampleRate / 200")
        # 4. Extended autocorrelation lag boundaries (30 to 342)
        self.assertHtmlIn("corrMinLag = 30")
        self.assertHtmlIn("corrMaxLag = 342")
        # 5. Harmonic comb filtering with 3:4 and 4:3 cross-beat penalties
        self.assertHtmlIn("combScore")
        self.assertHtmlIn("subLag34")
        self.assertHtmlIn("subLag43")
        # 6. Self-documenting variable names (no mysterious abbreviations)
        self.assertHtmlIn("sampleLow")
        self.assertHtmlIn("sampleMid")
        self.assertHtmlIn("diffLow")
        self.assertHtmlIn("diffMid")
        self.assertIsNone(re.search(r'\b(diffL|diffM|sL|sM)\b', self.html_content))

    def test_bpm_edit_mode_and_tap_tempo_integration(self):
        """Ticket 02/03: Verify Tap tempo controls, octave buttons (÷2 / ×2), and focus trap prevention (behavioral Tap/T-key verified in harness)."""
        self.assertHtmlIn('id="btn-tap-tempo"')
        self.assertHtmlIn('handleTapTempo')
        self.assertHtmlIn('tapResetTimer')
        self.assertHtmlIn('>÷2<')
        self.assertHtmlIn('>×2<')
        self.assertHtmlNotIn('customInput.focus()')
        self.assertHtmlIn('function clampBpm(val)')
        self.assertHtmlIn("setupCustomBpmInputDefense")

    def test_bulk_listened_api_contract(self):
        """[Regression Guardrail]: Verify POST /api/releases/bulk-listened marks all releases in the specified week as listened."""
        resp = self.client.post("/api/releases/bulk-listened", json={"iso_week": "2026-W39"})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")

        from app.database import get_db_connection
        with get_db_connection() as conn:
            rows = conn.execute("SELECT is_listened FROM releases WHERE iso_week = '2026-W39';").fetchall()
            self.assertEqual(len(rows), 2)
            for r in rows:
                self.assertEqual(r["is_listened"], 1)

    def test_sync_limit_selector_present_and_configured(self):
        """Verify sync popover integrates Mail limit selector and Feed date range while Settings removes Feed range scan."""
        self.assertHtmlIn('id="sync-popover"')
        self.assertHtmlIn('id="sync-limit-select"')
        self.assertHtmlIn('value="20"')
        self.assertHtmlIn('value="50"')
        self.assertHtmlIn('value="100"')
        self.assertHtmlIn('value="200"')
        self.assertHtmlIn('bandcamp_hub_sync_limit')
        self.assertHtmlIn('id="sync-source-mail"')
        self.assertHtmlIn('id="sync-source-feed"')
        self.assertHtmlIn('id="sync-submit-btn"')
        self.assertHtmlIn('FEED 個人動態連結')
        self.assertNotIn('id="bc-feed-range-section"', self.html_content)
        self.assertNotIn('id="bc-feed-scan-btn"', self.html_content)

    def test_sync_popover_toggles_dismissal_and_source_query_routing(self):
        """Verify sync popover source toggles, outside-click/Escape dismissal, and query parameter routing."""
        from unittest.mock import MagicMock, patch
        from tests.test_floating_deck_behavior import DeckHarnessSession

        fake_bandcamp_status = {
            "bandcamp_connected": True,
            "bandcamp_username": "dj_test",
            "bandcamp_fan_id": "1001",
            "bandcamp_keyring_available": True,
        }
        with patch("app.routers.api.get_credentials", return_value=MagicMock()), \
             patch("app.services.bandcamp_auth_service.get_bandcamp_auth_status", return_value=fake_bandcamp_status):
            s = DeckHarnessSession(self.client, initial_storage={"bc_hub_auto_preload": "false"})
            try:
                # Clicking header sync button opens popover without firing sync immediately
                before = len(s.state["fetchLog"])
                st = s.act("click_sync")
                self.assertTrue(st["syncPopoverOpen"])
                self.assertTrue(st["syncMailChecked"])
                self.assertTrue(st["syncFeedChecked"])
                self.assertFalse(st["syncSubmitDisabled"])
                self.assertEqual([u for u in st["fetchLog"][before:] if "/api/sync/stream" in str(u)], [])

                # Unchecking Mail disables limit select; unchecking Feed too disables submit button
                st_no_mail = s.act("toggle_sync_mail")
                self.assertFalse(st_no_mail["syncMailChecked"])
                self.assertTrue(st_no_mail["syncLimitDisabled"])
                self.assertFalse(st_no_mail["bcFeedStartDisabled"])
                self.assertFalse(st_no_mail["syncSubmitDisabled"])

                st_none = s.act("toggle_sync_feed")
                self.assertFalse(st_none["syncFeedChecked"])
                self.assertTrue(st_none["bcFeedStartDisabled"])
                self.assertTrue(st_none["syncSubmitDisabled"])

                # Escape inside a popover form control blurs and closes the popover
                s.act("toggle_sync_mail")
                s.act("focus_element", id="sync-limit-select")
                st_esc_input = s.act("press_key", key="Escape")
                self.assertFalse(st_esc_input["syncPopoverOpen"])

                # Reopening popover restores all connected sources to checked
                st_reopen = s.act("click_sync")
                self.assertTrue(st_reopen["syncPopoverOpen"])
                self.assertTrue(st_reopen["syncMailChecked"])
                self.assertTrue(st_reopen["syncFeedChecked"])

                # Clicking outside closes popover
                st_outside = s.act("click_outside_sync_popover")
                self.assertFalse(st_outside["syncPopoverOpen"])

                # Mail-only submission sends source=mail&limit=100 without Feed dates
                s.act("click_sync")
                s.act("set_sync_limit", limit="100")
                s.act("toggle_sync_feed")
                before_submit = len(s.state["fetchLog"])
                async def _empty_stream(**kwargs):
                    yield 'data: {"status": "complete", "added": 0, "updated": 0, "warnings": [], "warning_codes": [], "message": "ok"}\n\n'
                with patch("app.routers.api.run_sync_pipeline", side_effect=lambda **kw: _empty_stream(**kw)):
                    st_after = s.act("click_sync_submit")
                self.assertFalse(st_after["syncPopoverOpen"])
                sync_urls = [str(u) for u in st_after["fetchLog"][before_submit:] if "/api/sync/stream" in str(u)]
                self.assertEqual(len(sync_urls), 1)
                self.assertIn("source=mail", sync_urls[0])
                self.assertIn("limit=100", sync_urls[0])
                self.assertNotIn("start_date=", sync_urls[0])
            finally:
                s.close()

    def test_player_dock_floating_deck_layout(self):
        """Verify player dock uses the translucent floating Deck anchored bottom-right instead of a full-width bottom bar."""
        self.assertHtmlIn('id="player-dock"')
        dock_match = re.search(r'<footer[^>]*id="player-dock"[^>]*>', self.html_content)
        self.assertIsNotNone(dock_match)
        dock_tag = dock_match.group(0)
        self.assertIn('bottom-6', dock_tag)
        self.assertIn('right-6', dock_tag)
        self.assertNotIn('inset-x-0', dock_tag)
        self.assertIn('data-deck-mode="full"', dock_tag)
        self.assertIn('data-deck-theme="dark"', dock_tag)
        self.assertHtmlIn('id="deck-mini-pill"')
        self.assertHtmlIn('id="bpm-panel"')
        self.assertHtmlIn('id="bpm-tab-tempo"')
        self.assertHtmlIn('id="bpm-tab-calibrate"')

    def test_sync_toast_banner_structure_and_behavior(self):
        """Verify #sync-toast-banner, openSettings link, close button, and showSyncToast handler."""
        self.assertHtmlIn('id="sync-toast-banner"')
        self.assertHtmlIn('showSyncToast')
        self.assertHtmlIn('closeSyncToast')
        self.assertHtmlIn('closeToast')
        self.assertHtmlIn('openSettings();')

    def test_progressive_escape_hierarchy_and_popover_cleanup(self):
        """Verify closePlayer cleans up floating popovers and Escape dismisses layers in strict tiered order."""
        from tests.test_floating_deck_behavior import DeckHarnessSession

        s = DeckHarnessSession(self.client)
        try:
            # Open player, unified Tempo & BPM panel, and settings popover
            s.act("click_card", releaseId=1)
            s.act("click_bpm_toggle")
            st = s.act("click_deck_settings")
            self.assertTrue(st["dockOpen"])
            self.assertTrue(st["deckSettingsOpen"])
            self.assertTrue(st["bpmPanelOpen"])

            # Tiered Escape hierarchy: deck-settings-menu -> unified bpm-panel -> player-dock
            st1 = s.act("press_key", key="Escape")
            self.assertTrue(st1["lastKeyDefaultPrevented"])
            self.assertFalse(st1["deckSettingsOpen"])
            self.assertTrue(st1["bpmPanelOpen"])
            self.assertTrue(st1["dockOpen"])

            st2 = s.act("press_key", key="Escape")
            self.assertFalse(st2["bpmPanelOpen"])
            self.assertTrue(st2["dockOpen"])

            st3 = s.act("press_key", key="Escape")
            self.assertFalse(st3["dockOpen"])

            # Closing player directly via closePlayer() cleans up all open popovers at once
            s.act("click_card", releaseId=1)
            s.act("click_bpm_toggle")
            s.act("click_deck_settings")
            st_closed = s.act("click_deck_close")
            self.assertFalse(st_closed["dockOpen"])
            self.assertFalse(st_closed["deckSettingsOpen"])
            self.assertFalse(st_closed["bpmPanelOpen"])
            self.assertFalse(st_closed["keyEditorOpen"])
        finally:
            s.close()

    def test_absolute_bpm_pitch_stepper_and_fallback(self):
        """Ticket 03: Verify absolute BPM pitch stepper [-1 BPM]/[+1 BPM], 120 fallback, and absence of %."""
        # Stepper buttons must use BPM units
        self.assertHtmlIn('>-1 BPM<')
        self.assertHtmlIn('>+1 BPM<')
        self.assertHtmlIn('原速 (1.0x)')
        self.assertHtmlIn('nudgeBpmPitch')
        # Pitch stepper must not contain % labels
        self.assertHtmlNotIn('>-1%<')
        self.assertHtmlNotIn('>+1%<')
        self.assertHtmlNotIn('-20%')
        self.assertHtmlNotIn('+20%')
        # 120 fallback baseline for unset base BPM
        self.assertHtmlIn('120')
        self.assertHtmlIn('(以 120 為基準)')

    def test_deferred_listened_commit_and_anchor_stabilization(self):
        """Ticket 04 / SYS-02: Verify immediate idempotent auto-listened persistence, Active Release anchor, and closePlayer/unload hooks."""
        self.assertHtmlIn('persistReleaseAutoListened')
        self.assertHtmlIn('commitPendingListened')
        self.assertHtmlIn('pendingTimelineRefresh = true')
        self.assertHtmlIn('beforeunload')

    def test_player_dock_header_truncation_and_dynamic_tooltips(self):
        """Verify floating Deck header maintains flex shrink guards, truncation, and dynamic full-text hover tooltips."""
        title_match = re.search(r'<button[^>]*id="dock-title-link"[^>]*class="([^"]*)"', self.html_content)
        self.assertIsNotNone(title_match)
        title_btn_classes = title_match.group(1)
        self.assertIn("min-w-0", title_btn_classes)
        self.assertIn("truncate", title_btn_classes)

        artist_match = re.search(r'<button[^>]*id="dock-artist-link"[^>]*class="([^"]*)"', self.html_content)
        self.assertIsNotNone(artist_match)
        self.assertIn("truncate", artist_match.group(1))

        # playTrack must dynamically update hover tooltips (title attributes) with full Track/Release and Artist names
        self.assertHtmlIn("const fullDisplayTitle = tracks.length > 1 ? `${track.title} (${rel.title})` : rel.title;")
        self.assertHtmlIn("titleLink.title = `${fullDisplayTitle} — 點擊展開全曲目清單並捲動至卡片`;")
        self.assertHtmlIn("artistLink.title = `${rel.artist} — 點擊展開全曲目清單並捲動至卡片`;")

        # Artist and vinyl cover are internal jump buttons (no external href/target); Bandcamp logo stays sole external link
        artist_tag = re.search(r'<button[^>]*id="dock-artist-link"[^>]*>', self.html_content)
        self.assertIsNotNone(artist_tag)
        self.assertIn('onclick="jumpToActiveReleaseCard()"', artist_tag.group(0))
        self.assertNotIn("href=", artist_tag.group(0))
        self.assertNotIn("target=", artist_tag.group(0))

        vinyl_tag = re.search(r'<button[^>]*id="dock-vinyl-link"[^>]*>', self.html_content)
        self.assertIsNotNone(vinyl_tag)
        self.assertIn('onclick="jumpToActiveReleaseCard()"', vinyl_tag.group(0))
        self.assertNotIn("href=", vinyl_tag.group(0))
        self.assertNotIn("target=", vinyl_tag.group(0))

        cover_link_tag = re.search(r'<a[^>]*id="dock-cover-link"[^>]*>', self.html_content)
        self.assertIsNotNone(cover_link_tag)
        self.assertIn('target="_blank"', cover_link_tag.group(0))

        # Floating Deck tracklist header uses ⭐ to match Release List View while row buttons stay +/✓
        drawer_match = re.search(r'<div id="multi-track-drawer"[^>]*>.*?</div>', self.html_content, re.S)
        self.assertIsNotNone(drawer_match)
        self.assertIn("⭐", drawer_match.group(0))
        self.assertNotIn("＋/✓", drawer_match.group(0))

    def test_player_dock_right_utility_toggles_fixed_dimensions(self):
        """Ticket 02: Verify Mute and Starred utility buttons maintain fixed w-8 h-8 square geometry across initial markup and runtime state updates."""
        # 1. Mute button (#btn-mute) must have fixed w-8 h-8 flex items-center justify-center flex-shrink-0
        mute_match = re.search(r'<button[^>]*id="btn-mute"[^>]*class="([^"]*)"', self.html_content)
        self.assertIsNotNone(mute_match)
        mute_classes = mute_match.group(1)
        for cls_token in ("w-8", "h-8", "flex", "items-center", "justify-center", "flex-shrink-0"):
            self.assertIn(cls_token, mute_classes)

        # 2. Starred button (#dock-btn-star) initial markup must have fixed w-8 h-8 flex items-center justify-center flex-shrink-0 and text-lg
        star_match = re.search(r'<button[^>]*id="dock-btn-star"[^>]*class="([^"]*)"', self.html_content)
        self.assertIsNotNone(star_match)
        star_classes = star_match.group(1)
        expected_star_classes = ("w-8", "h-8", "flex", "items-center", "justify-center", "flex-shrink-0", "text-lg")
        for cls_token in expected_star_classes:
            self.assertIn(cls_token, star_classes)

        # 3. Runtime updates to starBtn.className must preserve w-8 h-8 flex items-center justify-center flex-shrink-0 and text-lg without reverting to p-1 text-base
        star_class_assignments = re.findall(r'starBtn\.className\s*=\s*([^;]+);', self.html_content)
        self.assertGreaterEqual(len(star_class_assignments), 1)
        for expr in star_class_assignments:
            quoted_branches = re.findall(r'"([^"]+)"', expr)
            self.assertGreaterEqual(len(quoted_branches), 1)
            for branch in quoted_branches:
                for cls_token in expected_star_classes:
                    self.assertIn(cls_token, branch)
                self.assertNotIn("text-base", branch)

if __name__ == "__main__":
    unittest.main()

