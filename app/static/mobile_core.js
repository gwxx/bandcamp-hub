/* Bandcamp Hub Mobile Companion core logic (UMD).
 * Shared by /m browser UI (/static/mobile.js) and Node.js behavior tests.
 */
(function (root) {
  'use strict';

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
    '12A': 'C#m', '12B': 'E',
  };

  function getPlayableTrackIndices(release) {
    const tracks = (release && Array.isArray(release.tracks)) ? release.tracks : [];
    const out = [];
    for (let i = 0; i < tracks.length; i += 1) {
      if (tracks[i] && tracks[i].stream_url) out.push(i);
    }
    return out;
  }

  function isDegradedRelease(release) {
    if (!release) return true;
    const playable = getPlayableTrackIndices(release);
    if (playable.length > 0) return false;
    return !release.stream_url;
  }

  function pickInitialIsoWeek(weeks) {
    if (!Array.isArray(weeks) || weeks.length === 0) return null;
    for (const w of weeks) {
      if (w && Array.isArray(w.releases) && w.releases.some((r) => !r.is_listened)) {
        return w.week;
      }
    }
    return weeks[0].week || null;
  }

  function formatTrackTempoKey(track) {
    const bpmRaw = track && track.bpm != null && !Number.isNaN(Number(track.bpm))
      ? Number(track.bpm)
      : null;
    const keyRaw = track && track.key1 ? String(track.key1).trim().toUpperCase() : null;
    const bpmLabel = bpmRaw != null ? String(Math.round(bpmRaw)) : null;
    const keyLabel = keyRaw || null;
    const keyMusical = keyLabel ? (CAMELOT_TO_MUSICAL[keyLabel] || null) : null;
    return {
      bpmLabel,
      keyLabel,
      keyMusical,
      analyzed: Boolean(bpmLabel || keyLabel),
    };
  }

  function createPlaybackAttemptState(releaseId, trackIndex, directUrl) {
    return {
      releaseId: Number(releaseId),
      trackIndex: Number(trackIndex),
      directUrl: String(directUrl || ''),
      stage: directUrl ? 'direct' : 'direct_empty',
      refreshed: false,
      proxied: false,
    };
  }

  function advancePlaybackAttempt(state, outcome) {
    const opts = outcome || {};
    const proxyUrl = opts.proxyUrl || `/api/releases/${state.releaseId}/stream-proxy?track_index=${state.trackIndex}`;
    if (state.stage === 'failed') {
      return { action: 'noop', url: '', sourcePill: null, errorText: null, state };
    }
    if (state.stage === 'direct' || state.stage === 'direct_empty') {
      if (!state.refreshed) {
        const refreshedUrl = String(opts.refreshedUrl || '');
        if (refreshedUrl) {
          const next = { ...state, stage: 'refreshed_direct', refreshed: true, directUrl: refreshedUrl };
          return { action: 'refresh_then_direct', url: refreshedUrl, sourcePill: null, errorText: null, state: next };
        }
        const next = { ...state, stage: 'proxy', refreshed: true, proxied: true };
        return { action: 'proxy', url: proxyUrl, sourcePill: 'Proxy 備援中', errorText: null, state: next };
      }
    }
    if (state.stage === 'refreshed_direct' && !state.proxied) {
      const next = { ...state, stage: 'proxy', proxied: true };
      return { action: 'proxy', url: proxyUrl, sourcePill: 'Proxy 備援中', errorText: null, state: next };
    }
    const status = opts.errorStatus ? Number(opts.errorStatus) : null;
    const errorText = status === 429
      ? 'Bandcamp 限速 (429)，請稍後重試或跳過'
      : '音訊串流暫時無法播放，請重試或跳過';
    const next = { ...state, stage: 'failed' };
    return { action: 'fail', url: '', sourcePill: '串流失敗', errorText, state: next };
  }

  function createCompletionTracker(playableIndices) {
    const playable = Array.from(new Set((playableIndices || []).map((i) => Number(i))));
    return {
      playableIndices: playable,
      completedIndices: [],
      activeTrackIndex: playable.length > 0 ? playable[0] : 0,
      isPlaying: false,
      lastTickMs: null,
      accumulatedSecByTrack: {},
    };
  }

  function setTrackerActiveTrack(tracker, trackIndex) {
    tracker.activeTrackIndex = Number(trackIndex);
    tracker.lastTickMs = null;
    return tracker;
  }

  function recordPlaybackEvent(tracker, eventName, currentTime, duration, nowMs) {
    const idx = Number(tracker.activeTrackIndex);
    const ts = typeof nowMs === 'number' ? nowMs : Date.now();
    const cur = Number(currentTime) || 0;
    const dur = Number(duration) || 0;

    const flushElapsed = () => {
      if (tracker.isPlaying && typeof tracker.lastTickMs === 'number' && ts > tracker.lastTickMs) {
        const rawDeltaSec = Math.max(0, (ts - tracker.lastTickMs) / 1000);
        const applied = Math.min(rawDeltaSec, 60);
        tracker.accumulatedSecByTrack[idx] = (tracker.accumulatedSecByTrack[idx] || 0) + applied;
      }
      tracker.lastTickMs = tracker.isPlaying ? ts : null;
    };

    if (eventName === 'play' || eventName === 'playing') {
      tracker.isPlaying = true;
      tracker.lastTickMs = ts;
    } else if (eventName === 'pause') {
      flushElapsed();
      tracker.isPlaying = false;
      tracker.lastTickMs = null;
    } else if (eventName === 'seeking' || eventName === 'seeked') {
      tracker.lastTickMs = tracker.isPlaying ? ts : null;
    } else if (eventName === 'timeupdate') {
      flushElapsed();
    } else if (eventName === 'ended') {
      flushElapsed();
      tracker.isPlaying = false;
      tracker.lastTickMs = null;
    }

    const accum = tracker.accumulatedSecByTrack[idx] || 0;
    const hitEnded = eventName === 'ended';
    const hitPct = dur > 0 && (cur / dur) >= 0.8;
    const hitSec = accum >= 30;

    if ((hitEnded || hitPct || hitSec) && tracker.playableIndices.includes(idx)) {
      if (!tracker.completedIndices.includes(idx)) {
        tracker.completedIndices.push(idx);
      }
    }

    const trackCompleted = tracker.completedIndices.includes(idx);
    const allComplete =
      tracker.playableIndices.length > 0 &&
      tracker.playableIndices.every((pi) => tracker.completedIndices.includes(pi));

    return { tracker, trackCompleted, allComplete, accumulatedSec: accum };
  }

  function findAdjacentPlayableInWeekly(weeks, activeWeek, activeReleaseId, activeTrackIndex, direction) {
    const flat = [];
    for (const w of (weeks || [])) {
      for (const rel of (w.releases || [])) {
        const playable = getPlayableTrackIndices(rel);
        for (const ti of playable) {
          flat.push({ week: w.week, releaseId: Number(rel.id), trackIndex: Number(ti) });
        }
      }
    }
    if (flat.length === 0) return null;
    const curPos = flat.findIndex(
      (entry) =>
        entry.week === activeWeek &&
        entry.releaseId === Number(activeReleaseId) &&
        entry.trackIndex === Number(activeTrackIndex)
    );
    if (curPos === -1) {
      return direction > 0 ? flat[0] : flat[flat.length - 1];
    }
    const targetPos = curPos + direction;
    if (targetPos < 0 || targetPos >= flat.length) return null;
    return flat[targetPos];
  }

  function findNextPlayableInWeekly(weeks, activeWeek, activeReleaseId, activeTrackIndex) {
    return findAdjacentPlayableInWeekly(weeks, activeWeek, activeReleaseId, activeTrackIndex, 1);
  }

  function findPrevPlayableInWeekly(weeks, activeWeek, activeReleaseId, activeTrackIndex) {
    return findAdjacentPlayableInWeekly(weeks, activeWeek, activeReleaseId, activeTrackIndex, -1);
  }

  function findAdjacentPlayableInPlaylist(items, activeItemIndex, direction) {
    const list = Array.isArray(items) ? items : [];
    let pos = Number(activeItemIndex) + direction;
    while (pos >= 0 && pos < list.length) {
      const it = list[pos];
      if (it && it.track && it.track.stream_url) return pos;
      pos += direction;
    }
    return -1;
  }

  function findNextPlayableInPlaylist(items, activeItemIndex) {
    return findAdjacentPlayableInPlaylist(items, activeItemIndex, 1);
  }

  function findPrevPlayableInPlaylist(items, activeItemIndex) {
    return findAdjacentPlayableInPlaylist(items, activeItemIndex, -1);
  }

  function buildMediaSessionMetadata(track, release) {
    const title = (track && track.title) || (release && release.title) || 'Untitled';
    const artist = (release && release.artist) || 'Unknown Artist';
    const album = (release && release.title) || '';
    const cover = (release && release.cover_image_url) || '';
    return {
      title,
      artist,
      album,
      artwork: cover ? [{ src: cover, sizes: '512x512', type: 'image/jpeg' }] : [],
    };
  }

  function openCurationDraft(track, uncategorizedId) {
    const uncat = Number(uncategorizedId);
    const ids = (track && Array.isArray(track.playlist_ids))
      ? track.playlist_ids.map((id) => Number(id)).filter((id) => !Number.isNaN(id))
      : [];
    if (!track || !track.is_starred || ids.length === 0) {
      return [uncat];
    }
    const customs = ids.filter((id) => id !== uncat);
    return customs.length > 0 ? Array.from(new Set(customs)) : [uncat];
  }

  function toggleCurationPlaylist(draft, playlistId, uncategorizedId) {
    const uncat = Number(uncategorizedId);
    const pid = Number(playlistId);
    const current = Array.isArray(draft) ? draft.map((id) => Number(id)) : [];
    if (pid === uncat) {
      return [uncat];
    }
    const customs = current.filter((id) => id !== uncat);
    const exists = customs.includes(pid);
    const nextCustoms = exists ? customs.filter((id) => id !== pid) : [...customs, pid];
    return nextCustoms.length > 0 ? Array.from(new Set(nextCustoms)) : [uncat];
  }

  function buildCurationCommit(releaseId, trackIndex, draft, uncategorizedId, unstar) {
    const rid = Number(releaseId);
    const tidx = Number(trackIndex);
    if (unstar) {
      return {
        method: 'PATCH',
        url: `/api/releases/${rid}/tracks/${tidx}/star`,
        body: { is_starred: false },
      };
    }
    const uncat = Number(uncategorizedId);
    const ids = Array.isArray(draft) ? Array.from(new Set(draft.map((id) => Number(id)))) : [];
    const customOnly = ids.filter((id) => id !== uncat);
    return {
      method: 'PUT',
      url: `/api/releases/${rid}/tracks/${tidx}/playlists`,
      body: { playlist_ids: customOnly.length > 0 ? customOnly : [uncat] },
    };
  }

  function downsampleWaveformBars(waveform, targetBars) {
    if (!waveform || typeof waveform !== 'object') return null;
    const lowArr = Array.isArray(waveform.low) ? waveform.low : [];
    const midArr = Array.isArray(waveform.mid) ? waveform.mid : [];
    const highArr = Array.isArray(waveform.high) ? waveform.high : [];
    const len = Math.min(lowArr.length, midArr.length, highArr.length);
    if (len === 0) return null;

    const count = Math.max(1, Math.min(Number(targetBars) || 48, len));
    const bucketSize = len / count;
    const raw = [];
    let maxEnergy = 0;

    for (let i = 0; i < count; i += 1) {
      const start = Math.floor(i * bucketSize);
      const end = Math.max(start + 1, Math.floor((i + 1) * bucketSize));
      let lSum = 0;
      let mSum = 0;
      let hSum = 0;
      let n = 0;
      for (let j = start; j < end && j < len; j += 1) {
        lSum += Math.max(0, Number(lowArr[j]) || 0);
        mSum += Math.max(0, Number(midArr[j]) || 0);
        hSum += Math.max(0, Number(highArr[j]) || 0);
        n += 1;
      }
      const low = n ? lSum / n : 0;
      const mid = n ? mSum / n : 0;
      const high = n ? hSum / n : 0;
      const energy = low * 0.5 + mid * 0.35 + high * 0.15;
      if (energy > maxEnergy) maxEnergy = energy;
      raw.push({ low, mid, high, energy });
    }

    const norm = maxEnergy > 0 ? maxEnergy : 1;
    return raw.map(({ low, mid, high, energy }) => {
      const sum = Math.max(1e-6, low + mid + high);
      const pLow = Math.round((low / sum) * 100);
      const pMid = Math.round(((low + mid) / sum) * 100);
      const ratio = Math.min(1, energy / norm);
      return {
        energy: Math.round(ratio * 100),
        topPct: Math.max(10, Math.round(ratio * 66)),
        botPct: Math.max(6, Math.round(ratio * 28)),
        pLow,
        pMid,
      };
    });
  }

  function isTrackAnalysisComplete(track) {
    if (!track) return false;
    const hasBpm = track.bpm != null && !Number.isNaN(Number(track.bpm));
    const hasKey = Boolean(track.key1);
    const hasWf = Boolean(
      track.waveform &&
      Array.isArray(track.waveform.low) &&
      track.waveform.low.length > 0
    );
    return (track.analysis_status === 'complete') || (hasBpm && hasKey && hasWf);
  }

  function shouldAutoAnalyzeTrack(track, opts) {
    const o = opts || {};
    const trackKey = String(o.trackKey || '');
    const inFlight = Array.isArray(o.inFlightKeys) ? o.inFlightKeys : [];
    const maxSec = Number(o.maxDurationSec) > 0 ? Number(o.maxDurationSec) : 600;
    if (!track || !trackKey) return false;
    if (inFlight.includes(trackKey)) return false;
    if (isTrackAnalysisComplete(track)) return false;
    if (o.manual) return true;
    if (!o.isVisible) return false;
    const dur = Number(o.durationSec) || 0;
    if (dur > maxSec) return false;
    return true;
  }

  function canRefreshMobileState(flags) {
    const f = flags || {};
    if (f.isLoading) return false;
    if (Number(f.listenedInFlightCount) > 0) return false;
    if (Number(f.curationInFlightCount) > 0) return false;
    return true;
  }

  function resolveToastSpec(message, options) {
    const opts = options || {};
    const isError = Boolean(opts.isError);
    const persist = Boolean(opts.persist);
    const durationMs = persist ? 0 : (Number(opts.durationMs) > 0 ? Number(opts.durationMs) : 1800);
    return {
      text: String(message || ''),
      isError,
      persist,
      durationMs,
      visible: Boolean(message),
    };
  }

  function getIsoWeekRange(isoWeekStr) {
    if (!isoWeekStr || typeof isoWeekStr !== 'string') {
      return { start: '', end: '', full: '', compact: '' };
    }
    const match = /^(\d{4})-W(\d{2})$/.exec(isoWeekStr.trim());
    if (!match) {
      return { start: '', end: '', full: '', compact: '' };
    }
    const year = Number(match[1]);
    const week = Number(match[2]);
    if (week < 1 || week > 53) {
      return { start: '', end: '', full: '', compact: '' };
    }
    const jan4 = new Date(Date.UTC(year, 0, 4));
    const dayOfWeek = jan4.getUTCDay() || 7;
    const mondayWeek1 = new Date(jan4.getTime() - (dayOfWeek - 1) * 86400000);
    const targetMonday = new Date(mondayWeek1.getTime() + (week - 1) * 7 * 86400000);
    // Reject W53 for 52-week ISO years (where Thursday falls into the next ISO year).
    const targetThursday = new Date(targetMonday.getTime() + 3 * 86400000);
    const thursJan4 = new Date(Date.UTC(targetThursday.getUTCFullYear(), 0, 4));
    const thursWeek1 = new Date(thursJan4.getTime() - ((thursJan4.getUTCDay() || 7) - 1) * 86400000);
    const actualIsoWeek = Math.floor((targetThursday.getTime() - thursWeek1.getTime()) / (7 * 86400000)) + 1;
    if (targetThursday.getUTCFullYear() !== year || actualIsoWeek !== week) {
      return { start: '', end: '', full: '', compact: '' };
    }
    const targetSunday = new Date(targetMonday.getTime() + 6 * 86400000);

    const fmtFull = (d) => {
      const y = d.getUTCFullYear();
      const m = String(d.getUTCMonth() + 1).padStart(2, '0');
      const day = String(d.getUTCDate()).padStart(2, '0');
      return `${y}-${m}-${day}`;
    };
    const fmtCompact = (d) => {
      const m = String(d.getUTCMonth() + 1).padStart(2, '0');
      const day = String(d.getUTCDate()).padStart(2, '0');
      return `${m}/${day}`;
    };

    const sFull = fmtFull(targetMonday);
    const eFull = fmtFull(targetSunday);
    return {
      start: sFull,
      end: eFull,
      full: `${sFull} ~ ${eFull}`,
      compact: `${fmtCompact(targetMonday)} ~ ${fmtCompact(targetSunday)}`,
    };
  }

  function buildWeekPickerModel(weeks, opts) {
    const list = Array.isArray(weeks) ? weeks : [];
    const o = opts || {};
    const showListened = Boolean(o.showListened);
    const selectedWeek = o.selectedWeek || null;
    const activeWeek = o.activeWeek || null;
    const isPlaying = Boolean(o.isPlaying);
    const displayed = o.displayedWeeks != null ? Number(o.displayedWeeks) : list.length;
    const total = o.totalWeeks != null ? Number(o.totalWeeks) : list.length;
    const remainingWeeks = Math.max(0, total - displayed);
    const rows = list.map((w) => {
      const releases = (w && Array.isArray(w.releases)) ? w.releases : [];
      const count = showListened
        ? releases.length
        : releases.filter((r) => !r.is_listened).length;
      const isSelected = Boolean(w && w.week === selectedWeek);
      const isPlayingWeek = Boolean(isPlaying && activeWeek && w && w.week === activeWeek && !isSelected);
      return {
        week: w ? w.week : '',
        dateRange: getIsoWeekRange(w ? w.week : '').compact,
        count,
        countLabel: showListened ? `${count} 張` : `${count} 未聽`,
        isSelected,
        isPlayingWeek,
      };
    });
    return {
      canOpen: list.length > 1 || remainingWeeks > 0,
      remainingWeeks,
      hasMore: remainingWeeks > 0,
      rows,
    };
  }

  const WEEK_LIMIT_STEP = 16;

  function computeNextWeekLimit(currentLimit, totalWeeks, step) {
    const s = Number(step) > 0 ? Math.floor(Number(step)) : WEEK_LIMIT_STEP;
    const cur = Number(currentLimit) > 0 ? Math.floor(Number(currentLimit)) : s;
    const total = totalWeeks != null && !Number.isNaN(Number(totalWeeks))
      ? Math.max(0, Math.floor(Number(totalWeeks)))
      : null;
    if (total != null && cur >= total) return cur;
    const next = cur + s;
    return total != null ? Math.min(next, total) : next;
  }

  const api = {
    CAMELOT_TO_MUSICAL,
    WEEK_LIMIT_STEP,
    getPlayableTrackIndices,
    isDegradedRelease,
    pickInitialIsoWeek,
    getIsoWeekRange,
    buildWeekPickerModel,
    computeNextWeekLimit,
    formatTrackTempoKey,
    createPlaybackAttemptState,
    advancePlaybackAttempt,
    createCompletionTracker,
    setTrackerActiveTrack,
    recordPlaybackEvent,
    findNextPlayableInWeekly,
    findPrevPlayableInWeekly,
    findNextPlayableInPlaylist,
    findPrevPlayableInPlaylist,
    buildMediaSessionMetadata,
    openCurationDraft,
    toggleCurationPlaylist,
    buildCurationCommit,
    downsampleWaveformBars,
    isTrackAnalysisComplete,
    shouldAutoAnalyzeTrack,
    canRefreshMobileState,
    resolveToastSpec,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  } else {
    root.MobileCore = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : this);
