import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE_JS = ROOT / "app" / "static" / "mobile_core.js"
MOBILE_JS = ROOT / "app" / "static" / "mobile.js"


def run_node(script: str) -> dict:
    node_bin = shutil.which("node")
    if not node_bin:
        raise unittest.SkipTest("Node.js not available")
    proc = subprocess.run(
        [node_bin, "-e", script],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"Node script failed ({proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return json.loads(proc.stdout.strip())


class TestMobileCompanionBehavior(unittest.TestCase):
    def test_ticket_02_weekly_selection_badges_and_fallback_state_machine(self):
        self.assertTrue(CORE_JS.exists(), "app/static/mobile_core.js must exist")
        script = r"""
const core = require('./app/static/mobile_core.js');

// 1. Initial ISO Week selection prefers latest week with unlistened releases
const weeks = [
  { week: '2026-W52', releases: [{ id: 1, is_listened: 1, tracks: [{ stream_url: 'https://a' }] }] },
  { week: '2026-W51', releases: [{ id: 2, is_listened: 0, tracks: [{ stream_url: 'https://b' }] }] },
];
const picked = core.pickInitialIsoWeek(weeks);

// 2. Degraded release detection
const degraded = core.isDegradedRelease({ id: 9, stream_url: '', tracks: [{ title: 'No Stream', stream_url: '' }] });
const playable = core.isDegradedRelease({ id: 10, stream_url: '', tracks: [{ title: 'Playable', stream_url: 'https://x.mp3' }] });

// 3. Tempo / Key read-only formatting
const analyzedMeta = core.formatTrackTempoKey({ bpm: 127.2, key1: '8A' });
const pendingMeta = core.formatTrackTempoKey({ bpm: null, key1: null });

// 4. Direct -> refresh-stream -> refreshed direct -> stream-proxy -> hard fail (no loop)
const s0 = core.createPlaybackAttemptState(42, 1, 'https://cdn.old/1.mp3');
const step1 = core.advancePlaybackAttempt(s0, { refreshedUrl: 'https://cdn.fresh/1.mp3' });
const step2 = core.advancePlaybackAttempt(step1.state, { proxyUrl: '/api/releases/42/stream-proxy?track_index=1' });
const step3 = core.advancePlaybackAttempt(step2.state, { errorStatus: 429 });
const step4 = core.advancePlaybackAttempt(step3.state, { errorStatus: 429 });

// 5. Empty direct URL jumps cleanly to refresh / proxy without looping
const emptyState = core.createPlaybackAttemptState(42, 0, '');
const emptyStep1 = core.advancePlaybackAttempt(emptyState, { refreshedUrl: '' });

console.log(JSON.stringify({
  picked,
  degraded,
  playable,
  analyzedMeta,
  pendingMeta,
  s0,
  step1,
  step2,
  step3,
  step4,
  emptyStep1,
}));
"""
        out = run_node(script)
        self.assertEqual(out["picked"], "2026-W51")
        self.assertTrue(out["degraded"])
        self.assertFalse(out["playable"])
        self.assertEqual(out["analyzedMeta"], {"bpmLabel": "127", "keyLabel": "8A", "keyMusical": "Am", "analyzed": True})
        self.assertEqual(out["pendingMeta"], {"bpmLabel": None, "keyLabel": None, "keyMusical": None, "analyzed": False})

        self.assertEqual(out["s0"]["stage"], "direct")
        self.assertEqual(out["step1"]["action"], "refresh_then_direct")
        self.assertEqual(out["step1"]["state"]["stage"], "refreshed_direct")
        self.assertEqual(out["step1"]["url"], "https://cdn.fresh/1.mp3")

        self.assertEqual(out["step2"]["action"], "proxy")
        self.assertEqual(out["step2"]["state"]["stage"], "proxy")
        self.assertEqual(out["step2"]["url"], "/api/releases/42/stream-proxy?track_index=1")
        self.assertEqual(out["step2"]["sourcePill"], "Proxy 備援中")

        self.assertEqual(out["step3"]["action"], "fail")
        self.assertEqual(out["step3"]["state"]["stage"], "failed")
        self.assertIn("429", out["step3"]["errorText"])
        self.assertEqual(out["step4"]["action"], "noop")

        self.assertEqual(out["emptyStep1"]["action"], "proxy")

    def test_ticket_03_completion_tracker_queues_and_media_session(self):
        script = r"""
const core = require('./app/static/mobile_core.js');

// 1. Multi-track completion: 30s accumulated unpaused playback (paused time MUST NOT count)
let t = core.createCompletionTracker([0, 2]); // track index 1 is unplayable
let r1 = core.recordPlaybackEvent(t, 'play', 0, 200, 1000);
r1 = core.recordPlaybackEvent(r1.tracker, 'timeupdate', 10, 200, 11000);
r1 = core.recordPlaybackEvent(r1.tracker, 'pause', 10, 200, 11000);
// 60 seconds pass while paused -> must NOT count toward 30s threshold
r1 = core.recordPlaybackEvent(r1.tracker, 'timeupdate', 10, 200, 71000);
const pausedDidNotComplete = r1.trackCompleted;
// Resume for 20 more seconds -> reaches 30s total -> completes track 0 only
r1 = core.recordPlaybackEvent(r1.tracker, 'playing', 10, 200, 71000);
r1 = core.recordPlaybackEvent(r1.tracker, 'timeupdate', 30, 200, 91000);
const after30s = { completed: r1.trackCompleted, all: r1.allComplete };

// 2. Track index 2 reaches 80% progress -> completes release!
core.setTrackerActiveTrack(r1.tracker, 2);
let r2 = core.recordPlaybackEvent(r1.tracker, 'timeupdate', 160, 200, 95000);
const after80pct = { completed: r2.trackCompleted, all: r2.allComplete };

// 3. Natural ended completes immediately even on short track
let shortTracker = core.createCompletionTracker([0]);
let rShort = core.recordPlaybackEvent(shortTracker, 'ended', 12, 12, 5000);

// 4. Weekly queue progression skips degraded release & advances across tracks/releases
const weeks = [{
  week: '2026-W52',
  releases: [
    { id: 1, title: 'R1', artist: 'A1', tracks: [{ stream_url: 'https://1a' }, { stream_url: '' }, { stream_url: 'https://1c' }] },
    { id: 2, title: 'Deg', artist: 'D', stream_url: '', tracks: [{ stream_url: '' }] },
    { id: 3, title: 'R3', artist: 'A3', tracks: [{ stream_url: 'https://3a' }] },
  ]
}];
const wNext1 = core.findNextPlayableInWeekly(weeks, '2026-W52', 1, 0);
const wNext2 = core.findNextPlayableInWeekly(weeks, '2026-W52', 1, 2);
const wPrev1 = core.findPrevPlayableInWeekly(weeks, '2026-W52', 3, 0);

// 5. Playlist queue progression skips unplayable items
const items = [
  { release_id: 1, track_index: 0, track: { title: 'T1', stream_url: 'https://p1' }, release: { title: 'R1', artist: 'A1' } },
  { release_id: 2, track_index: 0, track: { title: 'NoStream', stream_url: '' }, release: { title: 'R2', artist: 'A2' } },
  { release_id: 3, track_index: 1, track: { title: 'T3', stream_url: 'https://p3' }, release: { title: 'R3', artist: 'A3' } },
];
const pNext = core.findNextPlayableInPlaylist(items, 0);
const pPrev = core.findPrevPlayableInPlaylist(items, 2);

// 6. Media Session metadata shape
const msMeta = core.buildMediaSessionMetadata(
  { title: 'Submersion' },
  { title: 'On Board 10', artist: 'Luigi Tozzi', cover_image_url: 'https://f4.bcbits.com/img/a1.jpg' }
);

console.log(JSON.stringify({ pausedDidNotComplete, after30s, after80pct, rShort, wNext1, wNext2, wPrev1, pNext, pPrev, msMeta }));
"""
        out = run_node(script)
        self.assertFalse(out["pausedDidNotComplete"])
        self.assertEqual(out["after30s"], {"completed": True, "all": False})
        self.assertEqual(out["after80pct"], {"completed": True, "all": True})
        self.assertTrue(out["rShort"]["trackCompleted"])
        self.assertTrue(out["rShort"]["allComplete"])
        self.assertEqual(out["wNext1"], {"week": "2026-W52", "releaseId": 1, "trackIndex": 2})
        self.assertEqual(out["wNext2"], {"week": "2026-W52", "releaseId": 3, "trackIndex": 0})
        self.assertEqual(out["wPrev1"], {"week": "2026-W52", "releaseId": 1, "trackIndex": 2})
        self.assertEqual(out["pNext"], 2)
        self.assertEqual(out["pPrev"], 0)
        self.assertEqual(out["msMeta"]["title"], "Submersion")
        self.assertEqual(out["msMeta"]["artist"], "Luigi Tozzi")
        self.assertEqual(out["msMeta"]["album"], "On Board 10")
        self.assertEqual(out["msMeta"]["artwork"][0]["src"], "https://f4.bcbits.com/img/a1.jpg")

    def test_ticket_04_curation_sheet_invariants_and_waveform_bars(self):
        script = r"""
const core = require('./app/static/mobile_core.js');
const UNCAT = 1;

// 1. Unstarred track opens with Uncategorized pre-checked
const d0 = core.openCurationDraft({ is_starred: false, playlist_ids: [] }, UNCAT);
// 2. Checking custom playlist (10) clears Uncategorized (1)
const d1 = core.toggleCurationPlaylist(d0, 10, UNCAT);
// 3. Checking another custom (20) keeps both custom playlists
const d2 = core.toggleCurationPlaylist(d1, 20, UNCAT);
// 4. Unchecking both restores Uncategorized (1)
const d3 = core.toggleCurationPlaylist(d2, 10, UNCAT);
const d4 = core.toggleCurationPlaylist(d3, 20, UNCAT);
// 5. Commit payload for custom playlist assignment
const commitCustom = core.buildCurationCommit(5, 2, d1, UNCAT, false);
// 6. Commit payload for unstar
const commitUnstar = core.buildCurationCommit(5, 2, d1, UNCAT, true);
// 7. Checking Uncategorized explicitly clears custom playlists
const d5 = core.toggleCurationPlaylist(d2, UNCAT, UNCAT);

// 8. SoundCloud 3-band waveform downsampling & flat fallback (never fake bars)
const missingWf = core.downsampleWaveformBars(null, 48);
const emptyWf = core.downsampleWaveformBars({ low: [], mid: [], high: [] }, 48);
const bars = core.downsampleWaveformBars({
  low: [0, 50, 100, 150, 200, 100],
  mid: [0, 40, 80, 120, 100, 50],
  high: [0, 20, 40, 60, 40, 20],
}, 3);

console.log(JSON.stringify({ d0, d1, d2, d4, d5, commitCustom, commitUnstar, missingWf, emptyWf, bars }));
"""
        out = run_node(script)
        self.assertEqual(out["d0"], [1])
        self.assertEqual(out["d1"], [10])
        self.assertEqual(sorted(out["d2"]), [10, 20])
        self.assertEqual(out["d4"], [1])
        self.assertEqual(out["d5"], [1])
        self.assertEqual(out["commitCustom"], {
            "method": "PUT",
            "url": "/api/releases/5/tracks/2/playlists",
            "body": {"playlist_ids": [10]},
        })
        self.assertEqual(out["commitUnstar"], {
            "method": "PATCH",
            "url": "/api/releases/5/tracks/2/star",
            "body": {"is_starred": False},
        })
        self.assertIsNone(out["missingWf"])
        self.assertIsNone(out["emptyWf"])
        self.assertEqual(len(out["bars"]), 3)
        self.assertGreater(out["bars"][2]["energy"], out["bars"][0]["energy"])
        self.assertGreater(out["bars"][2]["pLow"], 0)
        self.assertGreaterEqual(out["bars"][2]["pMid"], out["bars"][2]["pLow"])

    def test_ticket_05_auto_analysis_guards_and_payload(self):
        script = r"""
const core = require('./app/static/mobile_core.js');

const unanalyzed = { bpm: null, key1: null, waveform: null, analysis_status: 'pending' };
const analyzed = { bpm: 127, key1: '8A', waveform: { low: [10], mid: [10], high: [10] }, analysis_status: 'complete' };

const okAuto = core.shouldAutoAnalyzeTrack(unanalyzed, { isVisible: true, durationSec: 280, inFlightKeys: [], trackKey: '1:0' });
const skipHidden = core.shouldAutoAnalyzeTrack(unanalyzed, { isVisible: false, durationSec: 280, inFlightKeys: [], trackKey: '1:0' });
const skipLong = core.shouldAutoAnalyzeTrack(unanalyzed, { isVisible: true, durationSec: 900, inFlightKeys: [], trackKey: '1:0' });
const skipDup = core.shouldAutoAnalyzeTrack(unanalyzed, { isVisible: true, durationSec: 280, inFlightKeys: ['1:0'], trackKey: '1:0' });
const skipDone = core.shouldAutoAnalyzeTrack(analyzed, { isVisible: true, durationSec: 280, inFlightKeys: [], trackKey: '1:0' });
const allowManualLong = core.shouldAutoAnalyzeTrack(unanalyzed, { isVisible: true, durationSec: 900, inFlightKeys: [], trackKey: '1:0', manual: true });

console.log(JSON.stringify({ okAuto, skipHidden, skipLong, skipDup, skipDone, allowManualLong }));
"""
        out = run_node(script)
        self.assertTrue(out["okAuto"])
        self.assertFalse(out["skipHidden"])
        self.assertFalse(out["skipLong"])
        self.assertFalse(out["skipDup"])
        self.assertFalse(out["skipDone"])
        self.assertTrue(out["allowManualLong"])

    def test_mobile_js_wiring_contracts_for_locks_refresh_and_badges(self):
        src = MOBILE_JS.read_text(encoding="utf-8")
        css = (ROOT / "app" / "static" / "mobile.css").read_text(encoding="utf-8")
        # Mobile auto-analysis must set is_auto: true to preserve desktop manual locks
        self.assertIn("is_auto: true", src)
        # Long-track deferral waits for loadedmetadata when duration is initially unknown
        self.assertIn("loadedmetadata", src)
        self.assertIn("pendingAutoAnalyzeKey", src)
        # Proxy 429 status probe surfaces rate-limit message
        self.assertIn("Range: 'bytes=0-0'", src)
        # Playlists queue displays 未分析 badge consistently with Weekly
        self.assertGreaterEqual(src.count("未分析"), 2)
        # Desktop escape hatch appears on Weekly and Playlists
        self.assertIn("DESKTOP_SWITCH_LINK_HTML", src)
        # Auto-Listened promotion stays silent (no unexpected toast while locked)
        self.assertIn("toggleReleaseListened(state.activeRelease.id, true, { silent: true })", src)
        # Spinner stays fully opaque when disabled & toast truncates cleanly
        self.assertIn(".m-icon-btn.is-spinning:disabled", css)
        self.assertIn("text-overflow: ellipsis;", css)

    def test_refresh_guards_and_toast_resolution_behavior(self):
        script = r"""
const core = require('./app/static/mobile_core.js');
console.log(JSON.stringify({
  okIdle: core.canRefreshMobileState({ isLoading: false, listenedInFlightCount: 0, curationInFlightCount: 0 }),
  blockLoading: core.canRefreshMobileState({ isLoading: true, listenedInFlightCount: 0, curationInFlightCount: 0 }),
  blockListened: core.canRefreshMobileState({ isLoading: false, listenedInFlightCount: 1, curationInFlightCount: 0 }),
  blockCuration: core.canRefreshMobileState({ isLoading: false, listenedInFlightCount: 0, curationInFlightCount: 1 }),
  toastDefault: core.resolveToastSpec('已更新'),
  toastPersist: core.resolveToastSpec('更新中…', { persist: true }),
  toastError: core.resolveToastSpec('更新失敗，請稍後再試', { isError: true }),
}));
"""
        out = run_node(script)
        self.assertTrue(out["okIdle"])
        self.assertFalse(out["blockLoading"])
        self.assertFalse(out["blockListened"])
        self.assertFalse(out["blockCuration"])
        self.assertEqual(out["toastDefault"], {"text": "已更新", "isError": False, "persist": False, "durationMs": 1800, "visible": True})
        self.assertEqual(out["toastPersist"], {"text": "更新中…", "isError": False, "persist": True, "durationMs": 0, "visible": True})
        self.assertEqual(out["toastError"], {"text": "更新失敗，請稍後再試", "isError": True, "persist": False, "durationMs": 1800, "visible": True})

    def test_iso_week_range_and_picker_model(self):
        script = r"""
const core = require('./app/static/mobile_core.js');

const w52 = core.getIsoWeekRange('2026-W52');
const w01 = core.getIsoWeekRange('2026-W01');
const w53Valid = core.getIsoWeekRange('2020-W53');
const w53Invalid = core.getIsoWeekRange('2025-W53');
const trailingGarbage = core.getIsoWeekRange('2026-W1abc');
const bad = core.getIsoWeekRange('invalid');
const empty = core.getIsoWeekRange('');

const singleNoMore = core.buildWeekPickerModel(
  [{ week: '2026-W52', releases: [{ id: 1, is_listened: 0 }] }],
  { selectedWeek: '2026-W52', showListened: false, totalWeeks: 1, displayedWeeks: 1 }
);

const singleWithMore = core.buildWeekPickerModel(
  [{ week: '2026-W52', releases: [{ id: 1, is_listened: 0 }] }],
  { selectedWeek: '2026-W52', showListened: false, totalWeeks: 5, displayedWeeks: 1 }
);

const multiUnlistened = core.buildWeekPickerModel(
  [
    { week: '2026-W52', releases: [{ id: 1, is_listened: 0 }, { id: 2, is_listened: 1 }] },
    { week: '2026-W51', releases: [{ id: 3, is_listened: 0 }] },
    { week: '2026-W50', releases: [{ id: 4, is_listened: 0 }, { id: 5, is_listened: 0 }] },
  ],
  {
    selectedWeek: '2026-W52',
    activeWeek: '2026-W50',
    isPlaying: true,
    showListened: false,
    totalWeeks: 3,
    displayedWeeks: 3,
  }
);

const multiAll = core.buildWeekPickerModel(
  [
    { week: '2026-W52', releases: [{ id: 1, is_listened: 0 }, { id: 2, is_listened: 1 }] },
    { week: '2026-W51', releases: [{ id: 3, is_listened: 1 }] },
  ],
  {
    selectedWeek: '2026-W52',
    activeWeek: '2026-W52',
    isPlaying: true,
    showListened: true,
    totalWeeks: 2,
    displayedWeeks: 2,
  }
);

console.log(JSON.stringify({ w52, w01, w53Valid, w53Invalid, trailingGarbage, bad, empty, singleNoMore, singleWithMore, multiUnlistened, multiAll }));
"""
        out = run_node(script)
        self.assertEqual(out["w52"], {
            "start": "2026-12-21",
            "end": "2026-12-27",
            "full": "2026-12-21 ~ 2026-12-27",
            "compact": "12/21 ~ 12/27",
        })
        # Year-boundary ISO week 2026-W01 spans Dec 29, 2025 -> Jan 4, 2026
        self.assertEqual(out["w01"], {
            "start": "2025-12-29",
            "end": "2026-01-04",
            "full": "2025-12-29 ~ 2026-01-04",
            "compact": "12/29 ~ 01/04",
        })
        self.assertEqual(out["w53Valid"], {
            "start": "2020-12-28",
            "end": "2021-01-03",
            "full": "2020-12-28 ~ 2021-01-03",
            "compact": "12/28 ~ 01/03",
        })
        self.assertEqual(out["w53Invalid"]["compact"], "")
        self.assertEqual(out["trailingGarbage"]["compact"], "")
        self.assertEqual(out["bad"]["compact"], "")
        self.assertEqual(out["empty"]["compact"], "")

        self.assertFalse(out["singleNoMore"]["canOpen"])
        self.assertFalse(out["singleNoMore"]["hasMore"])
        self.assertTrue(out["singleWithMore"]["canOpen"])
        self.assertTrue(out["singleWithMore"]["hasMore"])
        self.assertEqual(out["singleWithMore"]["remainingWeeks"], 4)

        rows = out["multiUnlistened"]["rows"]
        self.assertTrue(out["multiUnlistened"]["canOpen"])
        self.assertFalse(out["multiUnlistened"]["hasMore"])
        self.assertEqual(rows[0]["countLabel"], "1 未聽")
        self.assertTrue(rows[0]["isSelected"])
        self.assertFalse(rows[0]["isPlayingWeek"])
        self.assertFalse(rows[1]["isPlayingWeek"])
        self.assertEqual(rows[2]["countLabel"], "2 未聽")
        self.assertFalse(rows[2]["isSelected"])
        self.assertTrue(rows[2]["isPlayingWeek"])

        all_rows = out["multiAll"]["rows"]
        self.assertEqual(all_rows[0]["countLabel"], "2 張")
        self.assertFalse(all_rows[0]["isPlayingWeek"])  # same as selected week
        self.assertEqual(all_rows[1]["countLabel"], "1 張")

    def test_week_picker_sheet_wiring_contracts(self):
        html = (ROOT / "app" / "templates" / "mobile.html").read_text(encoding="utf-8")
        src = MOBILE_JS.read_text(encoding="utf-8")
        css = (ROOT / "app" / "static" / "mobile.css").read_text(encoding="utf-8")

        self.assertIn('id="m-week-sheet-scrim"', html)
        self.assertIn('id="m-week-sheet-list"', html)
        self.assertIn('id="m-week-sheet-close"', html)
        self.assertIn('data-action="open-week-sheet"', src)
        self.assertIn('data-action="select-week"', src)
        self.assertIn("scrollIntoView({ block: 'center' })", src)
        self.assertIn("expandedReleaseId = null", src)
        self.assertIn("scrollTop = 0", src)
        # Toggling 顯示已聽 must always preserve selectedWeek when still present
        self.assertNotIn("preserveWeek: nextVal ? false : true", src)
        self.assertIn("preserveWeek: true", src)
        self.assertIn(".m-week-trigger", css)

    def test_week_limit_pagination_helper_and_contracts(self):
        script = r"""
const core = require('./app/static/mobile_core.js');
console.log(JSON.stringify({
  step: core.WEEK_LIMIT_STEP,
  inc1: core.computeNextWeekLimit(16, 40),
  inc2: core.computeNextWeekLimit(32, 40),
  incDone: core.computeNextWeekLimit(40, 40),
  incInvalid: core.computeNextWeekLimit(0, 25),
}));
"""
        out = run_node(script)
        self.assertEqual(out["step"], 16)
        self.assertEqual(out["inc1"], 32)
        self.assertEqual(out["inc2"], 40)
        self.assertEqual(out["incDone"], 40)
        self.assertEqual(out["incInvalid"], 25)

        html = (ROOT / "app" / "templates" / "mobile.html").read_text(encoding="utf-8")
        src = MOBILE_JS.read_text(encoding="utf-8")
        self.assertIn('id="m-week-sheet-load-more"', html)
        self.assertIn("limit_weeks=${state.limitWeeks}", src)
        self.assertIn("state.totalWeeks", src)
        self.assertIn("state.displayedWeeks", src)
        self.assertIn("載入更早週次", src)
        self.assertIn("載入中…", src)
        self.assertIn("prevLimit", src)
        self.assertIn("syncWeekSheetIfOpen", src)

    def test_mobile_js_week_picker_orchestration_behavior(self):
        script = r"""
const fs = require('fs');
const vm = require('vm');
const core = require('./app/static/mobile_core.js');
const src = fs.readFileSync('./app/static/mobile.js', 'utf8');

function makeClassList(initial = []) {
  const set = new Set(initial);
  return {
    add: (...cs) => cs.forEach((c) => set.add(c)),
    remove: (...cs) => cs.forEach((c) => set.delete(c)),
    toggle: (c, force) => {
      const next = force !== undefined ? Boolean(force) : !set.has(c);
      if (next) set.add(c); else set.delete(c);
      return next;
    },
    contains: (c) => set.has(c),
  };
}

function makeEl(id, hidden = false) {
  const listeners = {};
  return {
    id,
    innerHTML: '',
    textContent: '',
    disabled: false,
    scrollTop: 0,
    style: {},
    classList: makeClassList(hidden ? ['hidden'] : []),
    attributes: {},
    setAttribute(k, v) { this.attributes[k] = String(v); },
    addEventListener(evt, fn) { (listeners[evt] ||= []).push(fn); },
    dispatch(evt, eventObj) { (listeners[evt] || []).forEach((fn) => fn(eventObj || {})); },
    querySelector(sel) {
      if (sel === '.m-week-row.is-selected') return { scrollIntoView(opts) { this._scrolled = opts; } };
      return null;
    },
    closest() { return null; },
    removeAttribute() {},
    paused: false,
    play() { this.paused = false; return Promise.resolve(); },
    pause() { this.paused = true; this._pauseCalls = (this._pauseCalls || 0) + 1; },
  };
}

const hiddenIds = new Set(['m-now-playing', 'm-sheet-scrim', 'm-week-sheet-scrim', 'm-week-sheet-footer', 'm-toast', 'm-error-bar', 'm-mini-player', 'm-playlists-view']);
const els = new Map();
const getEl = (id) => {
  if (!els.has(id)) els.set(id, makeEl(id, hiddenIds.has(id)));
  return els.get(id);
};

const fetchCalls = [];
let nextFail = false;
let mockTotalWeeks = 24;
const weeksData = [
  { week: '2026-W52', releases: [{ id: 1, title: 'R1', is_listened: 0, tracks: [{ title: 'T1', stream_url: 'https://a' }] }] },
  { week: '2026-W51', releases: [{ id: 2, title: 'R2', is_listened: 0, tracks: [{ title: 'T2', stream_url: 'https://b' }] }] },
];

const sandbox = {
  window: { MobileCore: core, addEventListener() {} },
  navigator: {},
  document: {
    visibilityState: 'visible',
    getElementById: getEl,
    addEventListener() {},
  },
  fetch: async (url) => {
    fetchCalls.push(url);
    if (nextFail) throw new Error('network down');
    if (url.startsWith('/api/playlists')) {
      return { ok: true, json: async () => ({ playlists: [], uncategorized_playlist_id: 1, total_starred_tracks: 0 }) };
    }
    const m = /limit_weeks=(\d+)/.exec(url);
    const lim = m ? Number(m[1]) : 16;
    const isAll = url.includes('filter=all');
    const weeks = isAll
      ? [...weeksData, { week: '2026-W50', releases: [{ id: 3, title: 'R3', is_listened: 1, tracks: [] }] }]
      : weeksData;
    return {
      ok: true,
      json: async () => ({
        weeks,
        total_weeks: lim >= 24 ? weeks.length : mockTotalWeeks,
        displayed_weeks: weeks.length,
        uncategorized_playlist_id: 1,
      }),
    };
  },
  setTimeout,
  clearTimeout,
  console,
};

vm.runInNewContext(src, sandbox);

(async () => {
  await new Promise((r) => setTimeout(r, 20));
  const initialUrl = fetchCalls.find((u) => u.startsWith('/api/releases'));

  // 1. Mutual exclusion: opening week sheet blocked when Now Playing is open
  getEl('m-now-playing').classList.remove('hidden');
  getEl('m-content').dispatch('click', {
    target: { closest: (s) => (s === '[data-action]' ? { dataset: { action: 'open-week-sheet' } } : null) },
  });
  const blockedByNowPlaying = getEl('m-week-sheet-scrim').classList.contains('hidden');

  // 2. Open week sheet cleanly when overlays are closed
  getEl('m-now-playing').classList.add('hidden');
  getEl('m-content').dispatch('click', {
    target: { closest: (s) => (s === '[data-action]' ? { dataset: { action: 'open-week-sheet' } } : null) },
  });
  const opened = !getEl('m-week-sheet-scrim').classList.contains('hidden');

  // 3. Mini-player click is blocked while week sheet is open
  getEl('m-mini-open').dispatch('click', { target: { closest: () => null } });
  const miniBlockedBySheet = getEl('m-now-playing').classList.contains('hidden');

  // 4. Selecting a different week closes sheet, scrolls content to 0, never pauses audio
  getEl('m-content').scrollTop = 420;
  getEl('m-week-sheet-list').dispatch('click', {
    target: { closest: () => ({ dataset: { week: '2026-W51' } }) },
  });
  const switched = {
    sheetHidden: getEl('m-week-sheet-scrim').classList.contains('hidden'),
    scrollTop: getEl('m-content').scrollTop,
    pauseCalls: getEl('m-audio')._pauseCalls || 0,
    showsW51: getEl('m-weekly-view').innerHTML.includes('2026-W51'),
  };

  // 5. Re-selecting same week closes sheet without resetting scrollTop
  getEl('m-content').dispatch('click', {
    target: { closest: (s) => (s === '[data-action]' ? { dataset: { action: 'open-week-sheet' } } : null) },
  });
  getEl('m-content').scrollTop = 250;
  getEl('m-week-sheet-list').dispatch('click', {
    target: { closest: () => ({ dataset: { week: '2026-W51' } }) },
  });
  const sameWeekScrollPreserved = getEl('m-content').scrollTop;

  // 6. Toggling 顯示已聽 preserves selectedWeek (2026-W51)
  getEl('m-toggle-listened').dispatch('click');
  await new Promise((r) => setTimeout(r, 20));
  const preservedAfterToggle = getEl('m-weekly-view').innerHTML.includes('2026-W51');

  // 7. loadMoreWeeks failure shows error toast and rolls back limit_weeks to 16
  getEl('m-content').dispatch('click', {
    target: { closest: (s) => (s === '[data-action]' ? { dataset: { action: 'open-week-sheet' } } : null) },
  });
  getEl('m-week-sheet-list').scrollTop = 180;
  nextFail = true;
  getEl('m-week-sheet-load-more').dispatch('click');
  await new Promise((r) => setTimeout(r, 20));
  const failedState = {
    toastError: getEl('m-toast').classList.contains('is-error'),
    scrollTop: getEl('m-week-sheet-list').scrollTop,
    stillHasW51: getEl('m-weekly-view').innerHTML.includes('2026-W51'),
  };

  // 8. Retry loadMoreWeeks succeeds with rolled-back 16 -> 24 (clamped to total_weeks)
  nextFail = false;
  getEl('m-week-sheet-load-more').dispatch('click');
  await new Promise((r) => setTimeout(r, 20));
  const releaseUrls = fetchCalls.filter((u) => u.startsWith('/api/releases'));
  const lastUrl = releaseUrls[releaseUrls.length - 1];
  const footerHiddenWhenDone = getEl('m-week-sheet-footer').classList.contains('hidden');

  console.log(JSON.stringify({
    initialUrl,
    blockedByNowPlaying,
    opened,
    miniBlockedBySheet,
    switched,
    sameWeekScrollPreserved,
    preservedAfterToggle,
    failedState,
    lastUrl,
    footerHiddenWhenDone,
  }));
})();
"""
        out = run_node(script)
        self.assertIn("limit_weeks=16", out["initialUrl"])
        self.assertTrue(out["blockedByNowPlaying"])
        self.assertTrue(out["opened"])
        self.assertTrue(out["miniBlockedBySheet"])
        self.assertEqual(out["switched"], {
            "sheetHidden": True,
            "scrollTop": 0,
            "pauseCalls": 0,
            "showsW51": True,
        })
        self.assertEqual(out["sameWeekScrollPreserved"], 250)
        self.assertTrue(out["preservedAfterToggle"])
        self.assertEqual(out["failedState"], {
            "toastError": True,
            "scrollTop": 180,
            "stillHasW51": True,
        })
        self.assertIn("limit_weeks=24", out["lastUrl"])
        self.assertTrue(out["footerHiddenWhenDone"])


if __name__ == "__main__":
    unittest.main()
