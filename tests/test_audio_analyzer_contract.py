import json
import subprocess
import unittest
from pathlib import Path


class TestAudioAnalyzerContract(unittest.TestCase):
    """Auxiliary Pure Analyzer Contract Seam: exercises the standalone audio analyzer worker module in Node."""

    def _run_node(self, script: str) -> dict:
        proc = subprocess.run(
            ["node", "-e", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if proc.returncode != 0:
            self.fail(f"Node analyzer contract script failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
        return json.loads(proc.stdout.strip())

    def test_camelot_and_musical_mapping_and_confidence_tiers(self):
        res = self._run_node("""
            const mod = require('./app/static/audio_analyzer_worker.js');
            const out = {
                aMinorToCamelot: mod.musicalToCamelot('A', 'minor'),
                dMajorToCamelot: mod.musicalToCamelot('D', 'major'),
                camelot8AToMusical: mod.camelotToMusical('8A'),
                camelot10BToMusical: mod.camelotToMusical('10B'),
                camelotOrder8A: mod.camelotSortIndex('8A'),
                camelotOrder1A: mod.camelotSortIndex('1A'),
                camelotOrder12B: mod.camelotSortIndex('12B'),
                confHigh: mod.classifyConfidence(0.85),
                confMed: mod.classifyConfidence(0.55),
                confLow: mod.classifyConfidence(0.20),
            };
            console.log(JSON.stringify(out));
        """)
        self.assertEqual(res["aMinorToCamelot"], "8A")
        self.assertEqual(res["dMajorToCamelot"], "10B")
        self.assertEqual(res["camelot8AToMusical"], "A minor")
        self.assertEqual(res["camelot10BToMusical"], "D major")
        self.assertLess(res["camelotOrder1A"], res["camelotOrder8A"])
        self.assertLess(res["camelotOrder8A"], res["camelotOrder12B"])
        self.assertEqual(res["confHigh"], "high")
        self.assertEqual(res["confMed"], "medium")
        self.assertEqual(res["confLow"], "low")

    def test_three_band_waveform_downsampling_bounds_and_frequency_separation(self):
        res = self._run_node("""
            const mod = require('./app/static/audio_analyzer_worker.js');
            const sr = 22050;
            const len = sr * 2;
            const lowTone = new Float32Array(len);
            const midTone = new Float32Array(len);
            const highTone = new Float32Array(len);
            for (let i = 0; i < len; i++) {
                lowTone[i] = Math.sin(2 * Math.PI * 80 * i / sr);
                midTone[i] = Math.sin(2 * Math.PI * 1000 * i / sr);
                highTone[i] = Math.sin(2 * Math.PI * 6000 * i / sr);
            }
            const wfLow = mod.computeThreeBandWaveform(lowTone, sr, 180);
            const wfMid = mod.computeThreeBandWaveform(midTone, sr, 180);
            const wfHigh = mod.computeThreeBandWaveform(highTone, sr, 180);
            const avg = arr => arr.reduce((a, b) => a + b, 0) / arr.length;
            const allInRange = arr => arr.every(v => Number.isInteger(v) && v >= 0 && v <= 255);
            console.log(JSON.stringify({
                buckets: wfLow.low.length,
                validRange: allInRange(wfLow.low) && allInRange(wfLow.mid) && allInRange(wfLow.high),
                lowDominant: avg(wfLow.low) > avg(wfLow.high),
                midDominant: avg(wfMid.mid) > avg(wfMid.low),
                highDominant: avg(wfHigh.high) > avg(wfHigh.low),
            }));
        """)
        self.assertEqual(res["buckets"], 180)
        self.assertTrue(res["validRange"])
        self.assertTrue(res["lowDominant"])
        self.assertTrue(res["midDominant"])
        self.assertTrue(res["highDominant"])

    def test_wasm_failure_gracefully_falls_back_to_pure_js_bpm_and_marks_partial(self):
        res = self._run_node("""
            const mod = require('./app/static/audio_analyzer_worker.js');
            const sr = 22050;
            const seconds = 12;
            const pcm = new Float32Array(sr * seconds);
            // Generate synthetic 128 BPM kick impulses (period = 60/128 = 0.46875s)
            const beatSamples = Math.round(sr * 60 / 128);
            for (let b = 0; b < pcm.length; b += beatSamples) {
                for (let k = 0; k < 400 && (b + k) < pcm.length; k++) {
                    pcm[b + k] = Math.exp(-k / 90) * Math.sin(2 * Math.PI * 100 * k / sr);
                }
            }
            mod.analyzePcmWithFallback(pcm, sr, { forceWasmError: true }).then(result => {
                console.log(JSON.stringify(result));
            });
        """)
        self.assertEqual(res["analysis_status"], "partial")
        self.assertIsNotNone(res["bpm"])
        self.assertGreaterEqual(res["bpm"], 125)
        self.assertLessEqual(res["bpm"], 131)
        self.assertIsNone(res["key1"])
        self.assertIsNone(res["waveform"])


if __name__ == "__main__":
    unittest.main()
