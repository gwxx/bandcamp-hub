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

    def test_real_essentia_wasm_boots_in_worker_sandbox_without_document(self):
        res = self._run_node("""
            const fs = require('fs');
            const path = require('path');
            const vm = require('vm');

            // Simulate a real browser Web Worker global scope (NO document global, native VM intrinsics!)
            const workerGlobal = {
                console,
                TextDecoder,
                WebAssembly,
                setTimeout,
                clearTimeout,
                setInterval,
                clearInterval,
                location: { href: 'http://127.0.0.1:8000/static/audio_analyzer_worker.js' },
                fetch: async (url) => {
                    const localPath = path.join(process.cwd(), 'app', url.replace(/^\\//, ''));
                    const bytes = fs.readFileSync(localPath);
                    return {
                        ok: true,
                        status: 200,
                        arrayBuffer: async () => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)
                    };
                },
                postMessage() {}
            };
            workerGlobal.self = workerGlobal;
            const ctx = vm.createContext(workerGlobal);
            workerGlobal.importScripts = (...urls) => {
                for (const u of urls) {
                    const localPath = path.join(process.cwd(), 'app', u.replace(/^\\//, ''));
                    vm.runInContext(fs.readFileSync(localPath, 'utf8'), ctx);
                }
            };

            const workerSrc = fs.readFileSync('./app/static/audio_analyzer_worker.js', 'utf8');
            vm.runInContext(workerSrc, ctx);

            // Feed a 4-second synthetic 128 BPM + A minor chord PCM buffer through self.onmessage
            const sr = 22050;
            const pcm = new Float32Array(sr * 4);
            const beatSamples = Math.round(sr * 60 / 128);
            for (let i = 0; i < pcm.length; i++) {
                // A minor triad (A3=220, C4=261.63, E4=329.63) + 128 BPM kick
                const chord = 0.25 * (Math.sin(2*Math.PI*220*i/sr) + Math.sin(2*Math.PI*261.63*i/sr) + Math.sin(2*Math.PI*329.63*i/sr));
                const beatPhase = i % beatSamples;
                const kick = beatPhase < 350 ? 0.6 * Math.exp(-beatPhase / 80) * Math.sin(2*Math.PI*90*beatPhase/sr) : 0;
                pcm[i] = chord + kick;
            }
            workerGlobal.postMessage = (msg) => {
                console.log(JSON.stringify({
                    ok: msg.ok,
                    status: msg.result && msg.result.analysis_status,
                    error: msg.result && msg.result.analysis_error,
                    hasWaveform: Boolean(msg.result && msg.result.waveform && msg.result.waveform.low.length === 180),
                    hasBpm: Boolean(msg.result && msg.result.bpm >= 40 && msg.result.bpm <= 300),
                    key1: msg.result && msg.result.key1
                }));
            };
            workerGlobal.onmessage({ data: { jobId: 1, pcm, sampleRate: sr, buckets: 180 } });
        """)
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "complete")
        self.assertIsNone(res["error"])
        self.assertTrue(res["hasWaveform"])
        self.assertTrue(res["hasBpm"])

    def test_index_html_inline_scripts_valid_javascript_syntax(self):
        res = self._run_node("""
            const fs = require('fs');
            const vm = require('vm');
            const html = fs.readFileSync('./app/templates/index.html', 'utf8');
            const scriptRe = /<script\\b([^>]*)>([\\s\\S]*?)<\\/script>/gi;
            let checked = 0;
            let match;
            while ((match = scriptRe.exec(html)) !== null) {
                const attrs = match[1] || '';
                const code = match[2] || '';
                if (/\\bsrc\\s*=/.test(attrs) || !code.trim()) continue;
                new vm.Script(code, { filename: `index.html#script-${checked}` });
                checked++;
            }
            console.log(JSON.stringify({ checked }));
        """)
        self.assertGreaterEqual(res["checked"], 1)

    def test_camelot_to_musical_tables_in_sync_across_backend_frontend_and_worker(self):
        from app.routers.api import CAMELOT_TO_MUSICAL as backend_map

        res = self._run_node("""
            const fs = require('fs');
            const vm = require('vm');
            const worker = require('./app/static/audio_analyzer_worker.js');
            const html = fs.readFileSync('./app/templates/index.html', 'utf8');
            const m = html.match(/const\\s+CAMELOT_TO_MUSICAL_UI\\s*=\\s*(\\{[\\s\\S]*?\\});/);
            if (!m) throw new Error('CAMELOT_TO_MUSICAL_UI not found in index.html');
            const uiMap = vm.runInNewContext('(' + m[1] + ')');
            const workerMap = {};
            for (const key of Object.keys(uiMap)) {
                workerMap[key] = worker.camelotToMusical(key);
            }
            console.log(JSON.stringify({ uiMap, workerMap }));
        """)
        self.assertEqual(len(backend_map), 24)
        self.assertEqual(res["uiMap"], backend_map)
        self.assertEqual(res["workerMap"], backend_map)


if __name__ == "__main__":
    unittest.main()
