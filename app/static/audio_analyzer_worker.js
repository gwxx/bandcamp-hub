/* Bandcamp Hub Local Audio Analyzer Worker (Essentia.js WASM + Pure-JS Fallback)
 * Works both as a browser Web Worker (/static/audio_analyzer_worker.js)
 * and as a CommonJS module for contract tests in Node.
 */
(function (root) {
    'use strict';

    const MUSICAL_TO_CAMELOT = {
        'Ab minor': '1A', 'G# minor': '1A', 'B major': '1B', 'Cb major': '1B',
        'Eb minor': '2A', 'D# minor': '2A', 'F# major': '2B', 'Gb major': '2B',
        'Bb minor': '3A', 'A# minor': '3A', 'Db major': '3B', 'C# major': '3B',
        'F minor': '4A',  'Ab major': '4B', 'G# major': '4B',
        'C minor': '5A',  'Eb major': '5B', 'D# major': '5B',
        'G minor': '6A',  'Bb major': '6B', 'A# major': '6B',
        'D minor': '7A',  'F major': '7B',
        'A minor': '8A',  'C major': '8B',
        'E minor': '9A',  'G major': '9B',
        'B minor': '10A', 'D major': '10B',
        'F# minor': '11A', 'Gb minor': '11A', 'A major': '11B',
        'C# minor': '12A', 'Db minor': '12A', 'E major': '12B'
    };

    const CAMELOT_TO_MUSICAL = {
        '1A': 'Abm',  '1B': 'B',
        '2A': 'Ebm',  '2B': 'F#',
        '3A': 'Bbm',  '3B': 'Db',
        '4A': 'Fm',   '4B': 'Ab',
        '5A': 'Cm',   '5B': 'Eb',
        '6A': 'Gm',   '6B': 'Bb',
        '7A': 'Dm',   '7B': 'F',
        '8A': 'Am',   '8B': 'C',
        '9A': 'Em',   '9B': 'G',
        '10A': 'Bm',  '10B': 'D',
        '11A': 'F#m', '11B': 'A',
        '12A': 'C#m', '12B': 'E'
    };

    const RELATIVE_CAMELOT = {
        '1A': '1B', '1B': '1A', '2A': '2B', '2B': '2A',
        '3A': '3B', '3B': '3A', '4A': '4B', '4B': '4A',
        '5A': '5B', '5B': '5A', '6A': '6B', '6B': '6A',
        '7A': '7B', '7B': '7A', '8A': '8B', '8B': '8A',
        '9A': '9B', '9B': '9A', '10A': '10B', '10B': '10A',
        '11A': '11B', '11B': '11A', '12A': '12B', '12B': '12A'
    };

    function musicalToCamelot(keyName, scale) {
        if (!keyName) return null;
        const cleanKey = String(keyName).trim();
        const cleanScale = String(scale || '').trim().toLowerCase();
        const normalizedScale = cleanScale.startsWith('min') ? 'minor' : (cleanScale.startsWith('maj') ? 'major' : cleanScale);
        const lookup = normalizedScale ? `${cleanKey} ${normalizedScale}` : cleanKey;
        return MUSICAL_TO_CAMELOT[lookup] || null;
    }

    function camelotToMusical(code) {
        if (!code) return null;
        const norm = String(code).trim().toUpperCase();
        return CAMELOT_TO_MUSICAL[norm] || null;
    }

    function camelotSortIndex(code) {
        if (!code) return 999;
        const m = String(code).trim().toUpperCase().match(/^(\d{1,2})([AB])$/);
        if (!m) return 999;
        const num = parseInt(m[1], 10);
        if (num < 1 || num > 12) return 999;
        return (num - 1) * 2 + (m[2] === 'B' ? 1 : 0);
    }

    function classifyConfidence(score) {
        const s = Number(score);
        if (isNaN(s) || s <= 0) return 'low';
        if (s >= 0.72) return 'high';
        if (s >= 0.42) return 'medium';
        return 'low';
    }

    function createLowPassBiquad(cutoffHz, sampleRate) {
        const sr = Math.max(1000, sampleRate || 44100);
        const fc = Math.max(20, Math.min(sr * 0.45, cutoffHz));
        const omega = (2.0 * Math.PI * fc) / sr;
        const cosW = Math.cos(omega);
        const sinW = Math.sin(omega);
        const alpha = sinW / (2.0 * Math.SQRT1_2); // Butterworth Q = 0.7071 (12 dB/oct)
        const a0 = 1.0 + alpha;
        return {
            b0: ((1.0 - cosW) * 0.5) / a0,
            b1: (1.0 - cosW) / a0,
            b2: ((1.0 - cosW) * 0.5) / a0,
            a1: (-2.0 * cosW) / a0,
            a2: (1.0 - alpha) / a0,
            z1: 0.0,
            z2: 0.0
        };
    }

    function createHighPassBiquad(cutoffHz, sampleRate) {
        const sr = Math.max(1000, sampleRate || 44100);
        const fc = Math.max(20, Math.min(sr * 0.45, cutoffHz));
        const omega = (2.0 * Math.PI * fc) / sr;
        const cosW = Math.cos(omega);
        const sinW = Math.sin(omega);
        const alpha = sinW / (2.0 * Math.SQRT1_2); // Butterworth Q = 0.7071 (12 dB/oct)
        const a0 = 1.0 + alpha;
        return {
            b0: ((1.0 + cosW) * 0.5) / a0,
            b1: (-(1.0 + cosW)) / a0,
            b2: ((1.0 + cosW) * 0.5) / a0,
            a1: (-2.0 * cosW) / a0,
            a2: (1.0 - alpha) / a0,
            z1: 0.0,
            z2: 0.0
        };
    }

    function stepBiquad(f, x) {
        const y = f.b0 * x + f.z1;
        f.z1 = f.b1 * x - f.a1 * y + f.z2;
        f.z2 = f.b2 * x - f.a2 * y;
        return y;
    }

    function normalizeBandEnvelopeP98(rawArr, outArr, noiseFloor = 0.004, gateThreshold = 0.001, gamma = 0.65) {
        const len = rawArr.length;
        if (len === 0) return;
        const sorted = Float32Array.from(rawArr);
        sorted.sort();
        const p98Idx = Math.min(len - 1, Math.floor(0.98 * (len - 1)));
        const ref = Math.max(sorted[p98Idx] || 0, noiseFloor);
        for (let b = 0; b < len; b++) {
            const v = rawArr[b];
            if (v <= gateThreshold) {
                outArr[b] = 0;
                continue;
            }
            const ratio = Math.max(0, Math.min(1, v / ref));
            outArr[b] = Math.max(0, Math.min(255, Math.round(Math.pow(ratio, gamma) * 255)));
        }
    }

    function normalizeStackedBandsGlobalP98(rawLow, rawMid, rawHigh, lowOut, midOut, highOut, noiseFloor = 0.004, gateThreshold = 0.001, gamma = 1.0) {
        const len = rawLow.length;
        if (len === 0) return;
        const totals = new Float32Array(len);
        for (let b = 0; b < len; b++) {
            totals[b] = rawLow[b] + rawMid[b] + rawHigh[b];
        }
        const sorted = Float32Array.from(totals);
        sorted.sort();
        const p98Idx = Math.min(len - 1, Math.floor(0.98 * (len - 1)));
        const ref = Math.max(sorted[p98Idx] || 0, noiseFloor);
        for (let b = 0; b < len; b++) {
            const sum = totals[b];
            if (sum <= gateThreshold) {
                lowOut[b] = 0;
                midOut[b] = 0;
                highOut[b] = 0;
                continue;
            }
            const ratio = Math.max(0, Math.min(1, sum / ref));
            const totalScaled = Math.pow(ratio, gamma) * 255;
            lowOut[b] = Math.max(0, Math.min(255, Math.round(totalScaled * (rawLow[b] / sum))));
            midOut[b] = Math.max(0, Math.min(255, Math.round(totalScaled * (rawMid[b] / sum))));
            highOut[b] = Math.max(0, Math.min(255, Math.round(totalScaled * (rawHigh[b] / sum))));
        }
    }

    function computeThreeBandWaveform(pcm, sampleRate, bucketCount = 256) {
        const safeBuckets = Math.max(16, Math.min(512, Math.floor(bucketCount || 256)));
        const n = pcm ? pcm.length : 0;
        const sr = sampleRate || 44100;
        const lowOut = new Array(safeBuckets).fill(0);
        const midOut = new Array(safeBuckets).fill(0);
        const highOut = new Array(safeBuckets).fill(0);
        if (n === 0) return { v: 3, low: lowOut, mid: midOut, high: highOut };

        // True 2nd-order 12 dB/oct Butterworth crossover (no phase-subtraction bleed):
        //   Low  = LPF(250 Hz)
        //   Mid  = HPF(250 Hz) -> LPF(2500 Hz)
        //   High = HPF(2500 Hz)
        const lowLpf = createLowPassBiquad(250.0, sr);
        const midHpf = createHighPassBiquad(250.0, sr);
        const midLpf = createLowPassBiquad(2500.0, sr);
        const highHpf = createHighPassBiquad(2500.0, sr);

        const rawLow = new Float32Array(safeBuckets);
        const rawMid = new Float32Array(safeBuckets);
        const rawHigh = new Float32Array(safeBuckets);
        const samplesPerBucket = Math.max(1, Math.floor(n / safeBuckets));

        for (let b = 0; b < safeBuckets; b++) {
            const start = b * samplesPerBucket;
            const end = b === safeBuckets - 1 ? n : Math.min(n, start + samplesPerBucket);
            let sumLow = 0;
            let sumMid = 0;
            let sumHigh = 0;
            let peakLow = 0;
            let peakMid = 0;
            let peakHigh = 0;
            let count = 0;
            for (let i = start; i < end; i++) {
                const x = pcm[i];
                const low = stepBiquad(lowLpf, x);
                const mid = stepBiquad(midLpf, stepBiquad(midHpf, x));
                const high = stepBiquad(highHpf, x);

                const absLow = low < 0 ? -low : low;
                const absMid = mid < 0 ? -mid : mid;
                const absHigh = high < 0 ? -high : high;
                if (absLow > peakLow) peakLow = absLow;
                if (absMid > peakMid) peakMid = absMid;
                if (absHigh > peakHigh) peakHigh = absHigh;

                sumLow += low * low;
                sumMid += mid * mid;
                sumHigh += high * high;
                count++;
            }
            if (count > 0) {
                rawLow[b] = 0.65 * Math.sqrt(sumLow / count) + 0.35 * peakLow;
                rawMid[b] = 0.65 * Math.sqrt(sumMid / count) + 0.35 * peakMid;
                rawHigh[b] = 0.65 * Math.sqrt(sumHigh / count) + 0.35 * peakHigh;
            }
        }

        normalizeStackedBandsGlobalP98(rawLow, rawMid, rawHigh, lowOut, midOut, highOut);
        return { v: 3, low: lowOut, mid: midOut, high: highOut };
    }

    function estimateBpmPureJs(pcm, sampleRate) {
        if (!pcm || pcm.length < sampleRate * 2) return null;
        const sr = sampleRate || 22050;
        // Pick highest-RMS 30s window
        const windowSamples = Math.min(pcm.length, Math.floor(30 * sr));
        let bestStart = 0;
        if (pcm.length > windowSamples) {
            let maxRms = -1;
            const step = Math.floor(5 * sr);
            for (let s = 0; s <= pcm.length - windowSamples; s += step) {
                let sum = 0;
                let cnt = 0;
                for (let i = s; i < s + windowSamples; i += 64) {
                    const v = pcm[i];
                    sum += v * v;
                    cnt++;
                }
                const rms = cnt > 0 ? Math.sqrt(sum / cnt) : 0;
                if (rms > maxRms) {
                    maxRms = rms;
                    bestStart = s;
                }
            }
        }

        const hopSize = Math.max(1, Math.floor(sr / 200));
        const numFrames = Math.floor(windowSamples / hopSize);
        if (numFrames < 300) return null;

        const dt = 1.0 / sr;
        const alphaLow = dt / ((1.0 / (2 * Math.PI * 180)) + dt);
        let lp = 0;
        const energyLow = new Float32Array(numFrames);
        const energyFull = new Float32Array(numFrames);

        for (let f = 0; f < numFrames; f++) {
            const base = bestStart + f * hopSize;
            let sLow = 0;
            let sFull = 0;
            for (let j = 0; j < hopSize; j++) {
                const x = pcm[base + j];
                lp = lp + alphaLow * (x - lp);
                sLow += lp * lp;
                sFull += x * x;
            }
            energyLow[f] = Math.sqrt(sLow / hopSize);
            energyFull[f] = Math.sqrt(sFull / hopSize);
        }

        const onset = new Float32Array(numFrames);
        for (let i = 1; i < numFrames; i++) {
            const dLow = Math.max(0, energyLow[i] - energyLow[i - 1]);
            const dFull = Math.max(0, energyFull[i] - energyFull[i - 1]);
            onset[i] = 0.65 * dLow + 0.35 * dFull;
        }

        const corrMinLag = 30;
        const corrMaxLag = 342;
        const minLag = 60;  // 200 BPM
        const maxLag = 171; // 70 BPM
        const rawCorr = new Float32Array(corrMaxLag + 1);
        for (let lag = corrMinLag; lag <= corrMaxLag; lag++) {
            let corr = 0;
            for (let i = 0; i < numFrames - lag; i++) {
                corr += onset[i] * onset[i + lag];
            }
            rawCorr[lag] = corr;
        }

        let bestLag = 0;
        let maxCombScore = -1;
        for (let lag = minLag; lag <= maxLag; lag++) {
            let score = rawCorr[lag];
            if (lag * 2 <= corrMaxLag) score += 0.35 * rawCorr[lag * 2];
            const halfLag = Math.round(lag / 2);
            if (halfLag >= corrMinLag) score += 0.35 * rawCorr[halfLag];
            const sub34 = Math.round(lag * 0.75);
            if (sub34 >= corrMinLag && rawCorr[sub34] > 0.4 * rawCorr[lag]) score *= 0.65;
            const sub43 = Math.round(lag * 4 / 3);
            if (sub43 <= corrMaxLag && rawCorr[sub43] > 0.4 * rawCorr[lag]) score *= 0.65;
            if (score > maxCombScore) {
                maxCombScore = score;
                bestLag = lag;
            }
        }
        if (bestLag === 0 || maxCombScore <= 0) return null;
        let bpm = (60 * 200) / bestLag;
        while (bpm < 70) bpm *= 2;
        while (bpm > 200) bpm /= 2;
        return Math.round(bpm);
    }

    let essentiaInstancePromise = null;

    async function loadEssentiaWasm() {
        if (essentiaInstancePromise) return essentiaInstancePromise;
        essentiaInstancePromise = (async () => {
            // essentia-wasm.web.js expects `document.currentScript` even inside Web Workers
            if (typeof document === 'undefined' && typeof self !== 'undefined') {
                self.document = {
                    currentScript: { src: '/static/vendor/essentia/essentia-wasm.web.js' },
                    title: ''
                };
            }
            if (typeof importScripts === 'function') {
                importScripts('/static/vendor/essentia/essentia-wasm.web.js');
                importScripts('/static/vendor/essentia/essentia.js-core.js');
            }
            const wasmFactory = (typeof EssentiaWASM !== 'undefined') ? EssentiaWASM : null;
            const EssentiaCtor = (typeof Essentia !== 'undefined') ? Essentia : null;
            if (!wasmFactory || !EssentiaCtor) {
                throw new Error('Essentia WASM runtime unavailable');
            }
            const wasmModule = typeof wasmFactory === 'function'
                ? await wasmFactory({ locateFile: (file) => `/static/vendor/essentia/${file}` })
                : wasmFactory;
            return new EssentiaCtor(wasmModule);
        })().catch((err) => {
            essentiaInstancePromise = null;
            throw err;
        });
        return essentiaInstancePromise;
    }

    async function analyzePcmWithFallback(pcm, sampleRate, options = {}) {
        const buckets = options.buckets || 256;
        const sr = sampleRate || 44100;

        try {
            if (options.forceWasmError) {
                throw new Error('Forced WASM failure');
            }
            const essentia = options.essentia || await loadEssentiaWasm();

            // Slice representative up to 90s segment for fast WASM execution
            const maxSamples = Math.min(pcm.length, Math.floor(90 * sr));
            const offset = pcm.length > maxSamples ? Math.floor((pcm.length - maxSamples) * 0.25) : 0;
            const slice = (offset === 0 && maxSamples === pcm.length) ? pcm : pcm.subarray(offset, offset + maxSamples);

            const audioVector = essentia.arrayToVector(slice);
            let bpm = null;
            let bpmConfidence = 'medium';
            try {
                const bpmOut = essentia.PercivalBpmEstimator(audioVector, 1024, 2048, 128, 128, 210, 50, sr);
                if (bpmOut && typeof bpmOut.bpm === 'number' && !isNaN(bpmOut.bpm) && bpmOut.bpm >= 40 && bpmOut.bpm <= 300) {
                    bpm = Math.round(bpmOut.bpm);
                    bpmConfidence = 'high';
                }
            } catch (e) {}

            if (!bpm) {
                const fallbackBpm = estimateBpmPureJs(pcm, sr);
                if (fallbackBpm) {
                    bpm = fallbackBpm;
                    bpmConfidence = 'medium';
                }
            }

            let key1 = null;
            let key1Conf = null;
            let key2 = null;
            let key2Conf = null;
            try {
                const kPrimary = essentia.KeyExtractor(audioVector, true, 4096, 4096, 12, 3500, 60, 25, 0.2, 'bgate', sr, 0.0001, 440, 'cosine', 'hann');
                const kAlt = essentia.KeyExtractor(audioVector, true, 4096, 4096, 12, 3500, 60, 25, 0.2, 'edma', sr, 0.0001, 440, 'cosine', 'hann');

                const c1 = kPrimary ? musicalToCamelot(kPrimary.key, kPrimary.scale) : null;
                const s1 = kPrimary && typeof kPrimary.strength === 'number' ? kPrimary.strength : 0;
                const c2 = kAlt ? musicalToCamelot(kAlt.key, kAlt.scale) : null;
                const s2 = kAlt && typeof kAlt.strength === 'number' ? kAlt.strength : 0;

                if (c1 && s1 >= 0.22) {
                    key1 = c1;
                    key1Conf = classifyConfidence(s1);
                    if (c2 && c2 !== c1 && s2 >= 0.22) {
                        key2 = c2;
                        key2Conf = classifyConfidence(s2 * 0.9);
                    } else if (s1 < 0.78 && RELATIVE_CAMELOT[c1]) {
                        key2 = RELATIVE_CAMELOT[c1];
                        key2Conf = 'medium';
                    }
                } else if (c2 && s2 >= 0.22) {
                    key1 = c2;
                    key1Conf = classifyConfidence(s2);
                }
            } catch (e) {}

            if (audioVector && typeof audioVector.delete === 'function') {
                audioVector.delete();
            }

            const waveform = computeThreeBandWaveform(pcm, sr, buckets);
            const hasComplete = Boolean(bpm && waveform);
            return {
                bpm,
                bpm_confidence: bpm ? bpmConfidence : null,
                key1,
                key1_confidence: key1 ? key1Conf : null,
                key2,
                key2_confidence: key2 ? key2Conf : null,
                waveform,
                analysis_status: hasComplete ? 'complete' : 'partial',
                analysis_error: null
            };
        } catch (wasmErr) {
            const fallbackBpm = estimateBpmPureJs(pcm, sr);
            return {
                bpm: fallbackBpm,
                bpm_confidence: fallbackBpm ? 'medium' : null,
                key1: null,
                key1_confidence: null,
                key2: null,
                key2_confidence: null,
                waveform: null,
                analysis_status: fallbackBpm ? 'partial' : 'failed',
                analysis_error: fallbackBpm ? 'wasm_fallback' : 'decode_failed'
            };
        }
    }

    const api = {
        MUSICAL_TO_CAMELOT,
        CAMELOT_TO_MUSICAL,
        musicalToCamelot,
        camelotToMusical,
        camelotSortIndex,
        classifyConfidence,
        computeThreeBandWaveform,
        estimateBpmPureJs,
        loadEssentiaWasm,
        analyzePcmWithFallback
    };

    if (typeof module !== 'undefined' && module.exports) {
        module.exports = api;
    } else if (typeof self !== 'undefined' && typeof self.postMessage === 'function') {
        self.onmessage = async (event) => {
            const { jobId, pcm, sampleRate, buckets } = event.data || {};
            try {
                const samples = pcm instanceof Float32Array ? pcm : new Float32Array(pcm || []);
                const result = await analyzePcmWithFallback(samples, sampleRate || 44100, { buckets: buckets || 256 });
                self.postMessage({ jobId, ok: true, result });
            } catch (err) {
                self.postMessage({ jobId, ok: false, error: String(err && err.message || err) });
            }
        };
    }
})(typeof globalThis !== 'undefined' ? globalThis : this);
