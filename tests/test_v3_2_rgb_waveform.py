import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import config, database
from app.main import app
from tests.test_floating_deck_behavior import DeckHarnessSession


class TestRgbWaveformAndSleeplessAccuracy(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_rgb_wf.db"
        self.patcher_config = patch.object(config, "DB_PATH", self.test_db)
        self.patcher_db = patch.object(database, "DB_PATH", self.test_db)
        self.patcher_config.start()
        self.patcher_db.start()
        database.init_db()
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_db.stop()
        self.patcher_config.stop()
        self.tmpdir.cleanup()

    def _run_node(self, script: str) -> dict:
        proc = subprocess.run(
            ["node", "-e", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if proc.returncode != 0:
            self.fail(f"Node script failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
        return json.loads(proc.stdout.strip())

    def _seed_release(self, title="Sleepless", artist="Zorphyx", tracks=None):
        now = "2026-12-20T12:00:00+00:00"
        with database.get_db_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO releases (
                    url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    f"https://example.bandcamp.com/album/{title.lower()}",
                    title,
                    artist,
                    "https://f4.bcbits.com/img/a001.jpg",
                    tracks[0]["stream_url"],
                    json.dumps(tracks, ensure_ascii=False),
                    "2026-W51",
                    "2026-12-17",
                    now,
                    now,
                    0,
                    0,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def test_worker_biquad_p98_preserves_mid_high_in_bassless_sleepless_breakdown_and_gates_silence(self):
        res = self._run_node("""
            const mod = require('./app/static/audio_analyzer_worker.js');
            const sr = 22050;
            // 12s synthetic track modeled after Sleepless - Zorphyx:
            //   0..4s: heavy 80 Hz sub-bass (0.85) + 1000 Hz mid (0.24) + 6000 Hz high (0.14)
            //   4..8s: bassless breakdown (0 bass, 1000 Hz mid 0.24 + 6000 Hz high 0.14) — simulates 01:10-01:19
            //   8..12s: pure digital silence (0.0)
            const totalSamples = sr * 12;
            const pcm = new Float32Array(totalSamples);
            for (let i = 0; i < sr * 4; i++) {
                pcm[i] = 0.85 * Math.sin(2 * Math.PI * 80 * i / sr)
                       + 0.24 * Math.sin(2 * Math.PI * 1000 * i / sr)
                       + 0.14 * Math.sin(2 * Math.PI * 6000 * i / sr);
            }
            for (let i = sr * 4; i < sr * 8; i++) {
                pcm[i] = 0.24 * Math.sin(2 * Math.PI * 1000 * i / sr)
                       + 0.14 * Math.sin(2 * Math.PI * 6000 * i / sr);
            }
            const wf = mod.computeThreeBandWaveform(pcm, sr);
            const avgSlice = (arr, a, b) => {
                let s = 0;
                for (let i = a; i < b; i++) s += arr[i];
                return s / Math.max(1, b - a);
            };
            // Interior slices avoiding transition edge buckets
            const introStart = 12, introEnd = 74;
            const breakStart = 96, breakEnd = 160;
            const silentStart = 186, silentEnd = 250;
            console.log(JSON.stringify({
                v: wf.v,
                buckets: wf.low.length,
                introLow: avgSlice(wf.low, introStart, introEnd),
                introMid: avgSlice(wf.mid, introStart, introEnd),
                introHigh: avgSlice(wf.high, introStart, introEnd),
                breakLow: avgSlice(wf.low, breakStart, breakEnd),
                breakMid: avgSlice(wf.mid, breakStart, breakEnd),
                breakHigh: avgSlice(wf.high, breakStart, breakEnd),
                silentLow: avgSlice(wf.low, silentStart, silentEnd),
                silentMid: avgSlice(wf.mid, silentStart, silentEnd),
                silentHigh: avgSlice(wf.high, silentStart, silentEnd),
                maxSum: Math.max(...wf.low.map((v, i) => v + wf.mid[i] + wf.high[i])),
            }));
        """)
        self.assertEqual(res["v"], 3)
        self.assertEqual(res["buckets"], 256)
        self.assertLessEqual(res["maxSum"], 255)
        self.assertGreater(res["introLow"], 100)
        # In v3 global stacked energy normalization:
        #   intro (bass + mid + high) has higher total energy than bassless breakdown (mid + high only)
        intro_total = res["introLow"] + res["introMid"] + res["introHigh"]
        break_total = res["breakLow"] + res["breakMid"] + res["breakHigh"]
        self.assertGreater(intro_total, break_total * 1.5)
        # Breakdown has no sub-bass: low drops sharply while mid & high remain clearly readable
        self.assertLess(res["breakLow"], 25)
        self.assertGreater(res["breakMid"], 15)
        self.assertGreater(res["breakHigh"], 10)
        # Silence stays gated near zero
        self.assertLessEqual(res["silentLow"], 5)
        self.assertLessEqual(res["silentMid"], 5)
        self.assertLessEqual(res["silentHigh"], 5)

    def test_api_persists_v2_256_bucket_waveform_and_rejects_invalid_version(self):
        rel_id = self._seed_release(
            tracks=[{"track_num": 1, "title": "Sleepless", "stream_url": "https://t4.bcbits.com/stream/sleepless", "duration": 305}]
        )
        wf_v2 = {
            "v": 2,
            "low": [20] * 256,
            "mid": [190] * 256,
            "high": [210] * 256,
        }
        resp = self.client.patch(
            f"/api/releases/{rel_id}/tracks/0/analysis",
            json={"bpm": 129, "key1": "12B", "waveform": wf_v2, "analysis_status": "complete"},
        )
        self.assertEqual(resp.status_code, 200)
        saved_wf = resp.json()["track"]["waveform"]
        self.assertEqual(saved_wf["v"], 2)
        self.assertEqual(len(saved_wf["low"]), 256)

        bad_resp = self.client.patch(
            f"/api/releases/{rel_id}/tracks/0/analysis",
            json={"waveform": {"v": "bad", "low": [1], "mid": [1], "high": [1]}},
        )
        self.assertEqual(bad_resp.status_code, 400)

        float_v3_resp = self.client.patch(
            f"/api/releases/{rel_id}/tracks/0/analysis",
            json={"waveform": {"v": 3, "low": [0.4], "mid": [0.3], "high": [0.2]}},
        )
        self.assertEqual(float_v3_resp.status_code, 400)

    def _make_fake_stream_proxy_client(self):
        class _Resp:
            status_code = 200
            headers = {"content-type": "audio/mpeg"}
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            async def aiter_bytes(self, chunk_size=65536):
                yield b"ID3fakeaudio"
        class _Client:
            def __init__(self, *a, **kw): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            def stream(self, *a, **kw): return _Resp()
        return _Client()

    def test_deck_draws_three_layer_rgb_area_and_v1_track_auto_upgrades_preserving_locks(self):
        # Seed a legacy v1 track with manually locked BPM & Key (like Sleepless prior to v3.2)
        v1_wf = {
            "low": [250] * 60 + [40] * 60 + [240] * 60,
            "mid": [120] * 60 + [84] * 60 + [110] * 60,
            "high": [45] * 60 + [44] * 60 + [42] * 60,
        }
        rel_id = self._seed_release(
            tracks=[{
                "track_num": 1,
                "title": "Sleepless",
                "stream_url": "https://t4.bcbits.com/stream/sleepless",
                "duration": 305,
                "bpm": 129,
                "bpm_locked": True,
                "bpm_confidence": "high",
                "key1": "12B",
                "key_locked": True,
                "key1_confidence": "high",
                "waveform": v1_wf,
                "analysis_status": "complete",
            }]
        )

        # Fake stream-proxy so worker analysis succeeds during playback
        with patch("app.routers.api._refresh_release_stream_preserving_cache", return_value=None), \
             patch("app.routers.api.httpx.AsyncClient") as mock_http:
            mock_http.return_value = self._make_fake_stream_proxy_client()

            session = DeckHarnessSession(
                self.client,
                mock_worker_config={
                    "defaultResult": {
                        "bpm": 140,
                        "bpm_confidence": "high",
                        "key1": "8A",
                        "key1_confidence": "high",
                        "key2": "8B",
                        "key2_confidence": "medium",
                        "waveform": {
                            "v": 3,
                            "low": [120] * 256,
                            "mid": [70] * 256,
                            "high": [45] * 256,
                        },
                        "analysis_status": "complete",
                        "analysis_error": None,
                    }
                },
            )
            try:
                state = session.act("click_card", releaseId=rel_id)
                # Background v1 -> v3 upgrade should have run & persisted v3 waveform
                resp = self.client.get("/api/releases?filter=all")
                tracks = resp.json()["weeks"][0]["releases"][0]["tracks"]
                tr = tracks[0]
                self.assertEqual(tr["waveform"].get("v"), 3)
                self.assertEqual(len(tr["waveform"]["low"]), 256)
                # Locked BPM & Key MUST remain untouched!
                self.assertEqual(tr["bpm"], 129)
                self.assertTrue(tr["bpm_locked"])
                self.assertEqual(tr["key1"], "12B")
                self.assertTrue(tr["key_locked"])

                # Deck canvas should have used smooth layered RGB area fill ops
                fill_styles = state.get("waveformPathFills", [])
                self.assertGreaterEqual(len(fill_styles), 3, f"Expected >=3 RGB area fill ops, got {fill_styles}")
                joined = " ".join(str(c).lower() for c in fill_styles)
                self.assertIn("244, 63, 94", joined)   # Red (Low)
                self.assertIn("34, 197, 94", joined)   # Green (Mid)
                self.assertIn("56, 189, 248", joined)  # Cyan/Blue (High)
            finally:
                session.close()

    def test_v2_waveform_auto_upgrades_to_v3_preserving_locks(self):
        v2_wf = {"v": 2, "low": [180] * 256, "mid": [140] * 256, "high": [100] * 256}
        rel_id = self._seed_release(
            title="LegacyV2",
            tracks=[{
                "track_num": 1,
                "title": "LegacyV2",
                "stream_url": "https://t4.bcbits.com/stream/legacyv2",
                "duration": 300,
                "bpm": 145,
                "bpm_locked": True,
                "bpm_confidence": "high",
                "key1": "8A",
                "key_locked": True,
                "key1_confidence": "high",
                "waveform": v2_wf,
                "analysis_status": "complete",
            }]
        )
        with patch("app.routers.api._refresh_release_stream_preserving_cache", return_value=None), \
             patch("app.routers.api.httpx.AsyncClient") as mock_http:
            mock_http.return_value = self._make_fake_stream_proxy_client()

            session = DeckHarnessSession(
                self.client,
                mock_worker_config={
                    "defaultResult": {
                        "bpm": 73,
                        "bpm_confidence": "low",
                        "key1": "5B",
                        "key1_confidence": "low",
                        "waveform": {"v": 3, "low": [100] * 256, "mid": [65] * 256, "high": [35] * 256},
                        "analysis_status": "complete",
                        "analysis_error": None,
                    }
                },
            )
            try:
                session.act("click_card", releaseId=rel_id)
                resp = self.client.get("/api/releases?filter=all")
                tr = resp.json()["weeks"][0]["releases"][0]["tracks"][0]
                self.assertEqual(tr["waveform"].get("v"), 3)
                self.assertEqual(tr["bpm"], 145)
                self.assertTrue(tr["bpm_locked"])
                self.assertEqual(tr["key1"], "8A")
                self.assertTrue(tr["key_locked"])
            finally:
                session.close()

    def test_v3_stacked_ribbon_geometry_and_silence_zero_height(self):
        html = Path("app/templates/index.html").read_text(encoding="utf-8")
        fn_start = html.index("function traceSmoothBandEdge(")
        fn_end = html.index("function drawThreeBandWaveformCanvas(")
        helpers_js = html[fn_start:fn_end]
        res = self._run_node(f"""
            {helpers_js}
            const makeCtx = () => {{
                const ops = [];
                return {{
                    ops,
                    fillStyle: '',
                    beginPath() {{ ops.push(['begin']); }},
                    moveTo(x, y) {{ ops.push(['move', x, y]); }},
                    lineTo(x, y) {{ ops.push(['line', x, y]); }},
                    quadraticCurveTo(cx, cy, x, y) {{ ops.push(['quad', cx, cy, x, y]); }},
                    closePath() {{ ops.push(['close']); }},
                    fill() {{ ops.push(['fill', this.fillStyle]); }},
                }};
            }};
            // Pure silence -> every point stays strictly at bottomY (56) with zero 0.5px slivers
            const silent = new Float32Array([0, 0, 0, 0]);
            const sCtx = makeCtx();
            fillStackedRgbBandRibbon(sCtx, silent, silent, 100, 56, 50, 'cyan');
            const silentYs = sCtx.ops.filter(o => o[0] === 'move' || o[0] === 'line' || o[0] === 'quad').map(o => o[o.length - 1]);
            // Disjoint stacked layers: low=0.4, mid=0.3 (->0.7), high=0.2 (->0.9)
            const midTop = new Float32Array([0.7, 0.7, 0.7]);
            const highTop = new Float32Array([0.9, 0.9, 0.9]);
            const hCtx = makeCtx();
            fillStackedRgbBandRibbon(hCtx, midTop, highTop, 100, 56, 50, 'cyan');
            const highYs = hCtx.ops.filter(o => o[0] === 'move' || o[0] === 'line' || o[0] === 'quad').map(o => o[o.length - 1]);
            console.log(JSON.stringify({{
                silentAllZeroHeight: silentYs.every(y => Math.abs(y - 56) < 1e-6),
                highMinY: Math.min(...highYs),
                highMaxY: Math.max(...highYs),
            }}));
        """)
        self.assertTrue(res["silentAllZeroHeight"])
        self.assertAlmostEqual(res["highMinY"], 56 - 0.9 * 50, places=3)
        self.assertAlmostEqual(res["highMaxY"], 56 - 0.7 * 50, places=3)


if __name__ == "__main__":
    unittest.main()
