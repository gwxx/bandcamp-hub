(() => {
  'use strict';

  const core = window.MobileCore;
  if (!core) return;

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/m/sw.js', { scope: '/m' }).catch(() => {});
    });
  }

  const el = (id) => document.getElementById(id);
  const audio = el('m-audio');

  const state = {
    tab: 'weekly',
    showListened: false,
    weeks: [],
    selectedWeek: null,
    limitWeeks: core.WEEK_LIMIT_STEP,
    totalWeeks: 0,
    displayedWeeks: 0,
    expandedReleaseId: null,
    playlists: [],
    uncategorizedId: null,
    totalStarred: 0,
    activePlaylistId: null, // 'all-starred' | number | null
    playlistDetail: null,
    // Playback
    queueMode: 'weekly', // 'weekly' | 'playlist'
    activeWeek: null,
    activeReleaseId: null,
    activeTrackIndex: 0,
    activePlaylistItemIndex: -1,
    activeRelease: null,
    activeTrack: null,
    attempt: null,
    sourcePill: null,
    errorText: null,
    isPlaying: false,
    trackerByRelease: new Map(),
    listenedInFlight: new Set(),
    curationInFlight: 0,
    pendingAutoAnalyzeKey: null,
    // Curation sheet
    sheetTarget: null, // { releaseId, trackIndex, track, release }
    sheetDraft: [],
    // Analysis worker
    worker: null,
    workerSeq: 1,
    workerPending: new Map(),
    analysisInFlight: new Set(),
    analysisStatusByKey: new Map(),
    // Misc
    isLoading: false,
    lastRefreshVisibleTs: 0,
    toastTimer: null,
    // Waveform render cache (avoid rebuilding 48 nodes per tick/drag)
    wfKey: null,
    wfBars: null,
    wfPlayIdx: -1,
    wfPlayheadEl: null,
    wfBarTopEls: [],
    wfBarBotEls: [],
    // Focus return targets for overlays
    lastFocusByOverlay: {},
  };

  const DESKTOP_SWITCH_LINK_HTML = '<div style="text-align:center;padding:18px 0 6px;"><a href="/?desktop=1" style="font-size:11.5px;color:var(--muted);text-decoration:none;border-bottom:1px dashed rgba(255,255,255,0.2);padding-bottom:2px;">切換至桌面版 (Desktop Studio)</a></div>';

  function getRefreshGuardFlags() {
    return {
      isLoading: state.isLoading,
      listenedInFlightCount: state.listenedInFlight.size,
      curationInFlightCount: state.curationInFlight,
    };
  }

  function showToast(message, options) {
    const toast = el('m-toast');
    if (!toast) return;
    const spec = core.resolveToastSpec(message, options);
    if (state.toastTimer) {
      clearTimeout(state.toastTimer);
      state.toastTimer = null;
    }
    toast.textContent = spec.text;
    toast.classList.toggle('is-error', spec.isError);
    toast.classList.remove('hidden');
    if (!spec.persist && spec.durationMs > 0) {
      state.toastTimer = setTimeout(() => {
        toast.classList.add('hidden');
        state.toastTimer = null;
      }, spec.durationMs);
    }
  }

  function showRefreshError() {
    showToast('更新失敗，請確認網路或主機連線後再試', { isError: true });
  }

  function rememberFocus(overlayId) {
    const active = document.activeElement;
    state.lastFocusByOverlay[overlayId] = (active && typeof active.focus === 'function')
      ? active
      : null;
  }

  function restoreFocus(overlayId) {
    const prev = state.lastFocusByOverlay[overlayId];
    delete state.lastFocusByOverlay[overlayId];
    const inDoc = typeof document.contains === 'function' ? document.contains(prev) : true;
    if (prev && typeof prev.focus === 'function' && inDoc) {
      prev.focus();
    }
  }

  function setWeekTriggerExpanded(expanded) {
    if (typeof document.querySelector !== 'function') return;
    const trigger = document.querySelector('[data-action="open-week-sheet"]');
    if (trigger && typeof trigger.setAttribute === 'function') {
      trigger.setAttribute('aria-expanded', expanded ? 'true' : 'false');
    }
  }

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtTime(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${m}:${String(rem).padStart(2, '0')}`;
  }

  function findRelease(releaseId) {
    const rid = Number(releaseId);
    for (const w of state.weeks) {
      for (const r of (w.releases || [])) {
        if (Number(r.id) === rid) return { week: w.week, release: r };
      }
    }
    if (state.playlistDetail && Array.isArray(state.playlistDetail.items)) {
      for (const item of state.playlistDetail.items) {
        if (Number(item.release_id) === rid && item.release) {
          return { week: item.release.iso_week || '', release: item.release };
        }
      }
    }
    if (state.activeRelease && Number(state.activeRelease.id) === rid) {
      return { week: state.activeWeek || '', release: state.activeRelease };
    }
    return null;
  }

  function forEachMatchingRelease(releaseId, onRelease, onPlaylistItem) {
    const rid = Number(releaseId);
    for (const w of state.weeks) {
      for (const r of (w.releases || [])) {
        if (Number(r.id) === rid) onRelease(r);
      }
    }
    if (state.playlistDetail && Array.isArray(state.playlistDetail.items)) {
      for (const item of state.playlistDetail.items) {
        if (Number(item.release_id) !== rid) continue;
        if (item.release) onRelease(item.release);
        if (onPlaylistItem) onPlaylistItem(item);
      }
    }
    if (state.activeRelease && Number(state.activeRelease.id) === rid) {
      onRelease(state.activeRelease);
    }
  }

  function updateTrackInState(releaseId, trackIndex, updatedTrack, releasePatch) {
    const tidx = Number(trackIndex);
    forEachMatchingRelease(
      releaseId,
      (r) => {
        if (releasePatch) Object.assign(r, releasePatch);
        if (Array.isArray(r.tracks) && r.tracks[tidx]) {
          r.tracks[tidx] = { ...r.tracks[tidx], ...updatedTrack };
        }
      },
      (item) => {
        if (Number(item.track_index) === tidx && item.track) {
          item.track = { ...item.track, ...updatedTrack };
        }
      }
    );
    if (state.activeRelease && Number(state.activeRelease.id) === Number(releaseId) && state.activeTrackIndex === tidx) {
      state.activeTrack = { ...(state.activeTrack || {}), ...updatedTrack };
    }
  }

  function updateReleaseListenedInState(releaseId, isListened) {
    const val = isListened ? 1 : 0;
    forEachMatchingRelease(releaseId, (r) => {
      r.is_listened = val;
    });
  }

  async function apiFetch(url, options) {
    const res = await fetch(url, {
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json', ...((options && options.headers) || {}) },
      ...(options || {}),
    });
    if (!res.ok) {
      const err = new Error(`HTTP ${res.status}`);
      err.status = res.status;
      throw err;
    }
    return res.json();
  }

  async function loadWeekly({ preserveWeek = true } = {}) {
    const filter = state.showListened ? 'all' : 'unlistened';
    const data = await apiFetch(`/api/releases?filter=${filter}&limit_weeks=${state.limitWeeks}`);
    state.weeks = Array.isArray(data.weeks) ? data.weeks : [];
    state.totalWeeks = data.total_weeks != null ? Number(data.total_weeks) : state.weeks.length;
    state.displayedWeeks = data.displayed_weeks != null ? Number(data.displayed_weeks) : state.weeks.length;
    if (data.uncategorized_playlist_id != null) {
      state.uncategorizedId = Number(data.uncategorized_playlist_id);
    }
    const weekExists = preserveWeek && state.weeks.some((w) => w.week === state.selectedWeek);
    if (!weekExists) {
      state.selectedWeek = core.pickInitialIsoWeek(state.weeks);
    }
    renderWeekly();
  }

  async function loadPlaylists({ refreshActiveDetail = true } = {}) {
    const data = await apiFetch('/api/playlists');
    state.playlists = Array.isArray(data.playlists) ? data.playlists : [];
    if (data.uncategorized_playlist_id != null) {
      state.uncategorizedId = Number(data.uncategorized_playlist_id);
    }
    state.totalStarred = Number(data.total_starred_tracks || 0);
    if (refreshActiveDetail && state.activePlaylistId != null) {
      await openPlaylist(state.activePlaylistId, { silent: true });
    }
    renderPlaylists();
  }

  async function openPlaylist(playlistId, { silent = false } = {}) {
    state.activePlaylistId = playlistId;
    const url = playlistId === 'all-starred'
      ? '/api/playlists/all-starred'
      : `/api/playlists/${playlistId}`;
    const data = await apiFetch(url);
    state.playlistDetail = data;
    if (!silent) renderPlaylists();
  }

  async function refreshActiveTab({ userInitiated = false } = {}) {
    if (!core.canRefreshMobileState(getRefreshGuardFlags())) {
      if (userInitiated) showToast('操作處理中，請稍候…');
      return;
    }
    state.isLoading = true;
    const btn = el('m-refresh-btn');
    if (btn) {
      btn.classList.add('is-spinning');
      btn.disabled = true;
    }
    if (userInitiated) showToast('更新中…', { persist: true });
    try {
      if (state.tab === 'weekly') {
        await loadWeekly({ preserveWeek: true });
      } else {
        await loadPlaylists({ refreshActiveDetail: true });
      }
      renderMiniPlayer();
      if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();
      syncWeekSheetIfOpen();
      if (userInitiated) showToast('已更新');
    } catch (_err) {
      // Keep existing UI state on transient offline/network errors.
      if (userInitiated) showRefreshError();
    } finally {
      state.isLoading = false;
      if (btn) {
        btn.classList.remove('is-spinning');
        btn.disabled = false;
      }
    }
  }

  function renderWeekly() {
    const host = el('m-weekly-view');
    const toggleBtn = el('m-toggle-listened');
    toggleBtn.classList.toggle('active', state.showListened);
    toggleBtn.setAttribute('aria-pressed', String(state.showListened));

    if (!state.weeks.length) {
      host.innerHTML = `<div class="m-empty">
        <div>${state.showListened ? '目前還沒有任何發行資料' : '這一批都聽完啦 🎉'}</div>
        ${state.showListened ? '' : '<div style="margin-top:10px;"><button class="m-btn primary" type="button" id="m-empty-show-all">查看已聽發行</button></div>'}
      </div>${DESKTOP_SWITCH_LINK_HTML}`;
      const emptyBtn = el('m-empty-show-all');
      if (emptyBtn) {
        emptyBtn.addEventListener('click', () => applyShowListenedToggle(true));
      }
      return;
    }

    const weekIdx = Math.max(0, state.weeks.findIndex((w) => w.week === state.selectedWeek));
    const currentWeek = state.weeks[weekIdx] || state.weeks[0];
    state.selectedWeek = currentWeek.week;
    const releases = Array.isArray(currentWeek.releases) ? currentWeek.releases : [];

    const cardsHtml = releases.map((rel) => {
      const rid = Number(rel.id);
      const isActive = state.activeReleaseId === rid;
      const isExpanded = isActive || state.expandedReleaseId === rid;
      const degraded = core.isDegradedRelease(rel);
      const playableCount = core.getPlayableTrackIndices(rel).length;
      const sourceCls = rel.source === 'Bandcamp Feed' ? 'm-badge-feed' : 'm-badge-mail';
      const sourceLabel = rel.source === 'Bandcamp Feed' ? 'Feed' : 'Mail';
      const cover = rel.cover_image_url
        ? `<img class="m-cover" src="${esc(rel.cover_image_url)}" width="48" height="48" alt="" loading="lazy">`
        : `<div class="m-cover">${degraded ? 'N/A' : 'LP'}</div>`;

      let tracksHtml = '';
      if (isExpanded && !degraded && Array.isArray(rel.tracks) && rel.tracks.length > 0) {
        const rows = rel.tracks.map((tr, idx) => {
          const isPlayable = Boolean(tr && tr.stream_url);
          const isCurTrack = isActive && state.activeTrackIndex === idx;
          const tk = core.formatTrackTempoKey(tr);
          const metaBadge = tk.analyzed
            ? `<span class="m-badge m-badge-info">${esc([tk.bpmLabel, tk.keyLabel].filter(Boolean).join(' · '))}</span>`
            : `<span class="m-badge m-badge-pending">未分析</span>`;
          const starred = Boolean(tr && tr.is_starred);
          const trackName = tr.title || `Track ${idx + 1}`;
          const starLabel = starred ? `管理「${trackName}」播放清單` : `收藏「${trackName}」或加入播放清單`;
          return `<div class="m-track-row ${isCurTrack ? 'is-active' : ''} ${isPlayable ? '' : 'is-unplayable'}"
                       data-action="play-track" data-release-id="${rid}" data-track-index="${idx}" data-week="${esc(currentWeek.week)}"${isCurTrack ? ' aria-current="true"' : ''}>
            <span class="m-track-num"${isCurTrack ? ' aria-hidden="true"' : ''}>${isCurTrack ? '▸' : (tr.track_num || idx + 1)}</span>
            <div class="m-track-main">
              <div class="m-track-title">${esc(trackName)}</div>
            </div>
            ${metaBadge}
            <span class="m-track-dur">${tr.duration ? fmtTime(tr.duration) : ''}</span>
            <button class="m-star-btn ${starred ? 'is-starred' : ''}" type="button"
                    data-action="open-sheet" data-release-id="${rid}" data-track-index="${idx}"
                    aria-label="${esc(starLabel)}"><span aria-hidden="true">${starred ? '✓' : '＋'}</span></button>
          </div>`;
        }).join('');
        tracksHtml = `<div class="m-tracks">${rows}</div>`;
      }

      const rightCtrl = degraded
        ? (rel.url
          ? `<a class="m-link-pill" href="${esc(rel.url)}" target="_blank" rel="noopener noreferrer" data-stop="1" aria-label="${esc(`在 Bandcamp 開啟 ${rel.title || '此發行'}（新分頁）`)}">BC ↗</a>`
          : `<span class="m-link-pill" aria-disabled="true" style="opacity:0.45;">無連結</span>`)
        : `<button class="m-listened-btn ${rel.is_listened ? 'checked' : ''}" type="button"
                   data-action="toggle-listened" data-release-id="${rid}"
                   aria-pressed="${rel.is_listened ? 'true' : 'false'}"
                   aria-label="${rel.is_listened ? '標記為未聽' : '標記為已聽'}"><span aria-hidden="true">${rel.is_listened ? '✓' : '○'}</span></button>`;

      return `<article class="m-card ${isActive ? 'is-active' : ''} ${rel.is_listened ? 'is-listened' : ''} ${degraded ? 'is-degraded' : ''}">
        <div class="m-card-row" data-action="toggle-expand" data-release-id="${rid}">
          ${cover}
          <div class="m-meta">
            <div class="m-card-title">${esc(rel.title || 'Untitled')}</div>
            <div class="m-card-sub">${esc(rel.artist || 'Unknown')}${rel.release_date ? ` · ${esc(rel.release_date)}` : ''}</div>
            <div class="m-badges">
              <span class="m-badge ${sourceCls}">${sourceLabel}</span>
              ${degraded ? '<span class="m-badge m-badge-muted">無串流音訊</span>' : `<span class="m-badge m-badge-muted">${playableCount}\u00a0首可播</span>`}
            </div>
          </div>
          ${rightCtrl}
        </div>
        ${tracksHtml}
      </article>`;
    }).join('');

    const pickerModel = getWeekPickerModel(currentWeek.week);
    const countLabel = pickerModel.rows[weekIdx].countLabel;
    const weekSheetOpen = !el('m-week-sheet-scrim').classList.contains('hidden');

    host.innerHTML = `
      <div class="m-week-bar">
        <button class="m-icon-btn" type="button" data-action="prev-week" ${weekIdx >= state.weeks.length - 1 ? 'disabled' : ''} aria-label="上一週"><span aria-hidden="true">‹</span></button>
        <button class="m-week-trigger" type="button" data-action="open-week-sheet" ${pickerModel.canOpen ? '' : 'disabled'} aria-haspopup="dialog" aria-expanded="${weekSheetOpen ? 'true' : 'false'}" aria-label="選擇 ISO Week">
          <span>${esc(currentWeek.week)}</span>
          <span class="m-count-chip">${esc(countLabel)}</span>
          ${pickerModel.canOpen ? '<span class="m-week-chevron" aria-hidden="true">▾</span>' : ''}
        </button>
        <button class="m-icon-btn" type="button" data-action="next-week" ${weekIdx <= 0 ? 'disabled' : ''} aria-label="下一週"><span aria-hidden="true">›</span></button>
      </div>
      <div class="m-list">${cardsHtml || '<div class="m-empty">本週沒有符合條件的發行</div>'}</div>
      ${DESKTOP_SWITCH_LINK_HTML}
    `;
  }

  function getWeekPickerModel(selectedWeek = state.selectedWeek) {
    return core.buildWeekPickerModel(state.weeks, {
      selectedWeek,
      activeWeek: state.activeWeek,
      isPlaying: state.isPlaying,
      showListened: state.showListened,
      totalWeeks: state.totalWeeks,
      displayedWeeks: state.displayedWeeks,
    });
  }

  function syncWeekSheetIfOpen() {
    if (!el('m-week-sheet-scrim').classList.contains('hidden')) renderWeekSheet();
  }

  function updateWeekSheetFooter(model) {
    const footerEl = el('m-week-sheet-footer');
    const loadMoreBtn = el('m-week-sheet-load-more');
    if (!footerEl || !loadMoreBtn) return;
    footerEl.classList.toggle('hidden', !model.hasMore);
    if (model.hasMore) {
      loadMoreBtn.disabled = state.isLoading;
      loadMoreBtn.textContent = state.isLoading
        ? '載入中…'
        : `載入更早週次（尚有 ${model.remainingWeeks} 週）`;
    }
  }

  function renderWeekSheet() {
    const listEl = el('m-week-sheet-list');
    if (!listEl) return;
    const model = getWeekPickerModel();
    const html = model.rows.map((row) => `
      <button class="m-week-row ${row.isSelected ? 'is-selected' : ''}" type="button" data-action="select-week" data-week="${esc(row.week)}">
        <div class="m-week-row-main">
          <span class="m-week-row-code">
            <span>${esc(row.week)}</span>
            ${row.isPlayingWeek ? '<span class="m-week-playing-indicator" role="img" title="播放中" aria-label="播放中">▸</span>' : ''}
          </span>
          <span class="m-week-row-range">${esc(row.dateRange)}</span>
        </div>
        <div class="m-week-row-right">
          <span class="m-count-chip">${esc(row.countLabel)}</span>
          <span class="m-week-check" aria-hidden="true">${row.isSelected ? '✓' : ''}</span>
        </div>
      </button>
    `).join('');
    const prevScrollTop = listEl.scrollTop;
    listEl.innerHTML = html;
    listEl.scrollTop = prevScrollTop;
    updateWeekSheetFooter(model);
  }

  async function loadMoreWeeks() {
    if (!core.canRefreshMobileState(getRefreshGuardFlags())) {
      if (!state.isLoading) showToast('操作處理中，請稍候…');
      return;
    }
    const prevLimit = state.limitWeeks;
    const nextLimit = core.computeNextWeekLimit(prevLimit, state.totalWeeks);
    if (nextLimit === prevLimit) return;
    state.limitWeeks = nextLimit;
    state.isLoading = true;
    updateWeekSheetFooter(getWeekPickerModel());
    let loaded = false;
    try {
      await loadWeekly({ preserveWeek: true });
      loaded = true;
    } catch (_err) {
      state.limitWeeks = prevLimit;
      showRefreshError();
    } finally {
      state.isLoading = false;
      if (loaded) renderWeekSheet();
      else updateWeekSheetFooter(getWeekPickerModel());
    }
  }

  function openWeekSheet() {
    if (!el('m-now-playing').classList.contains('hidden')) return;
    if (!el('m-sheet-scrim').classList.contains('hidden')) return;
    rememberFocus('m-week-sheet-scrim');
    renderWeekSheet();
    el('m-week-sheet-scrim').classList.remove('hidden');
    setWeekTriggerExpanded(true);
    const selectedEl = el('m-week-sheet-list').querySelector('.m-week-row.is-selected');
    if (selectedEl && typeof selectedEl.scrollIntoView === 'function') {
      selectedEl.scrollIntoView({ block: 'center' });
    }
    const closeBtn = el('m-week-sheet-close');
    if (closeBtn && typeof closeBtn.focus === 'function') closeBtn.focus();
  }

  function closeWeekSheet() {
    el('m-week-sheet-scrim').classList.add('hidden');
    setWeekTriggerExpanded(false);
    restoreFocus('m-week-sheet-scrim');
  }

  function renderPlaylists() {
    const host = el('m-playlists-view');
    const allCard = `<div class="m-card ${state.activePlaylistId === 'all-starred' ? 'is-active' : ''}">
      <div class="m-card-row" data-action="select-playlist" data-playlist-id="all-starred">
        <div class="m-playlist-icon all" aria-hidden="true">★</div>
        <div class="m-meta">
          <div class="m-card-title">全部收藏</div>
          <div class="m-card-sub">${state.totalStarred}\u00a0首收藏</div>
        </div>
        <span aria-hidden="true" style="color:var(--muted);">›</span>
      </div>
      ${state.activePlaylistId === 'all-starred' ? renderPlaylistQueueHtml() : ''}
    </div>`;

    const playlistCards = state.playlists.map((pl) => {
      const isSystem = Boolean(pl.is_system);
      const isOpen = String(state.activePlaylistId) === String(pl.id);
      const iconCls = isSystem ? 'uncat' : '';
      const iconChar = isSystem ? '📥' : '♪';
      return `<div class="m-card ${isOpen ? 'is-active' : ''}">
        <div class="m-card-row" data-action="select-playlist" data-playlist-id="${esc(pl.id)}">
          <div class="m-playlist-icon ${iconCls}" aria-hidden="true">${iconChar}</div>
          <div class="m-meta">
            <div class="m-card-title">${esc(pl.name)}</div>
            <div class="m-card-sub">${Number(pl.playable_track_count || 0)}\u00a0首可播</div>
          </div>
          <span aria-hidden="true" style="color:var(--muted);">${isOpen ? '⌄' : '›'}</span>
        </div>
        ${isOpen ? renderPlaylistQueueHtml() : ''}
      </div>`;
    }).join('');

    const emptyNotice = state.playlists.length === 0
      ? '<div class="m-empty" style="padding:20px 12px;">目前尚無播放清單，或載入失敗；可點擊右上角「↻」重試</div>'
      : '';

    host.innerHTML = `<div class="m-list">${allCard}${playlistCards}${emptyNotice}</div>${DESKTOP_SWITCH_LINK_HTML}`;
  }

  function renderPlaylistQueueHtml() {
    const items = (state.playlistDetail && Array.isArray(state.playlistDetail.items))
      ? state.playlistDetail.items
      : [];
    if (!items.length) {
      return '<div class="m-tracks"><div class="m-empty" style="padding:16px 8px;">此播放清單目前沒有曲目</div></div>';
    }
    const rows = items.map((item, qIdx) => {
      const tr = item.track || {};
      const rel = item.release || {};
      const isPlayable = Boolean(tr.stream_url);
      const isCur = state.queueMode === 'playlist'
        && state.activeReleaseId === Number(item.release_id)
        && state.activeTrackIndex === Number(item.track_index);
      const tk = core.formatTrackTempoKey(tr);
      const metaBadge = tk.analyzed
        ? `<span class="m-badge m-badge-info">${esc([tk.bpmLabel, tk.keyLabel].filter(Boolean).join(' · '))}</span>`
        : `<span class="m-badge m-badge-pending">未分析</span>`;
      const trackTitle = tr.title || 'Untitled';
      return `<div class="m-track-row ${isCur ? 'is-active' : ''} ${isPlayable ? '' : 'is-unplayable'}"
                   data-action="play-playlist-item" data-item-index="${qIdx}"${isCur ? ' aria-current="true"' : ''}>
        ${rel.cover_image_url
          ? `<img class="m-cover m-cover-sm" src="${esc(rel.cover_image_url)}" width="34" height="34" alt="" loading="lazy">`
          : '<div class="m-cover m-cover-sm" aria-hidden="true">♪</div>'}
        <div class="m-track-main">
          <div class="m-track-title">${esc(trackTitle)}</div>
          <div class="m-track-sub">${esc(rel.artist || '')}</div>
        </div>
        ${metaBadge}
        <span class="m-track-dur">${tr.duration ? fmtTime(tr.duration) : ''}</span>
        <button class="m-star-btn is-starred" type="button"
                data-action="open-sheet" data-release-id="${Number(item.release_id)}" data-track-index="${Number(item.track_index)}"
                aria-label="${esc(`管理「${trackTitle}」播放清單`)}"><span aria-hidden="true">✓</span></button>
      </div>`;
    }).join('');
    return `<div class="m-tracks">${rows}</div>`;
  }

  function setErrorBanner(text) {
    state.errorText = text;
    const bar = el('m-error-bar');
    if (!text) {
      bar.classList.add('hidden');
      return;
    }
    el('m-error-text').textContent = text;
    bar.classList.remove('hidden');
  }

  function getOrCreateTracker(release) {
    const rid = Number(release.id);
    if (!state.trackerByRelease.has(rid)) {
      state.trackerByRelease.set(rid, core.createCompletionTracker(core.getPlayableTrackIndices(release)));
    }
    return state.trackerByRelease.get(rid);
  }

  function updateMediaSession() {
    if (!('mediaSession' in navigator) || !state.activeTrack || !state.activeRelease) return;
    try {
      const meta = core.buildMediaSessionMetadata(state.activeTrack, state.activeRelease);
      navigator.mediaSession.metadata = new MediaMetadata(meta);
      navigator.mediaSession.setActionHandler('play', () => audio.play().catch(() => {}));
      navigator.mediaSession.setActionHandler('pause', () => audio.pause());
      navigator.mediaSession.setActionHandler('previoustrack', () => playAdjacent(-1));
      navigator.mediaSession.setActionHandler('nexttrack', () => playAdjacent(1));
      navigator.mediaSession.setActionHandler('seekto', (details) => {
        if (details && typeof details.seekTime === 'number' && Number.isFinite(audio.duration)) {
          audio.currentTime = Math.max(0, Math.min(audio.duration, details.seekTime));
        }
      });
    } catch (_e) {}
  }

  function updateMediaPosition() {
    if (!('mediaSession' in navigator) || typeof navigator.mediaSession.setPositionState !== 'function') return;
    if (!Number.isFinite(audio.duration) || audio.duration <= 0) return;
    try {
      navigator.mediaSession.setPositionState({
        duration: audio.duration,
        playbackRate: audio.playbackRate || 1,
        position: Math.max(0, Math.min(audio.duration, audio.currentTime || 0)),
      });
    } catch (_e) {}
  }

  function renderMiniPlayer() {
    const mini = el('m-mini-player');
    if (!state.activeTrack || !state.activeRelease) {
      mini.classList.add('hidden');
      return;
    }
    mini.classList.remove('hidden');
    el('m-mini-title').textContent = state.activeTrack.title || state.activeRelease.title || 'Untitled';
    el('m-mini-sub').textContent = `${state.activeRelease.artist || ''} · 點擊展開`;
    const art = el('m-mini-art');
    if (state.activeRelease.cover_image_url) {
      art.src = state.activeRelease.cover_image_url;
      art.style.visibility = 'visible';
    } else {
      art.removeAttribute('src');
      art.style.visibility = 'hidden';
    }
    const miniToggle = el('m-mini-toggle');
    miniToggle.textContent = state.isPlaying ? '❚❚' : '▶';
    miniToggle.setAttribute('aria-label', state.isPlaying ? '暫停' : '播放');
    const ratio = (Number.isFinite(audio.duration) && audio.duration > 0)
      ? Math.max(0, Math.min(1, audio.currentTime / audio.duration))
      : 0;
    el('m-mini-progress-fill').style.transform = `scaleX(${ratio})`;
  }

  function applyWaveformPlayedState(playIdx) {
    if (!state.wfBars || !state.wfBarTopEls.length) return;
    const prevIdx = state.wfPlayIdx;
    if (prevIdx === playIdx) return;
    const start = prevIdx < 0 ? 0 : Math.min(prevIdx, playIdx);
    const end = prevIdx < 0 ? state.wfBars.length : Math.max(prevIdx, playIdx);
    for (let i = start; i < end; i++) {
      const b = state.wfBars[i];
      const topEl = state.wfBarTopEls[i];
      const botEl = state.wfBarBotEls[i];
      if (!b || !topEl || !botEl) continue;
      const played = i < playIdx;
      topEl.style.background = played
        ? `linear-gradient(to top, #f43f5e 0%, #f43f5e ${b.pLow}%, #10b981 ${b.pLow}%, #10b981 ${b.pMid}%, #22d3ee ${b.pMid}%, #22d3ee 100%)`
        : `linear-gradient(to top, rgba(244,63,94,0.34) 0%, rgba(244,63,94,0.34) ${b.pLow}%, rgba(16,185,129,0.34) ${b.pLow}%, rgba(16,185,129,0.34) ${b.pMid}%, rgba(34,211,238,0.34) ${b.pMid}%, rgba(34,211,238,0.34) 100%)`;
      botEl.style.background = played
        ? 'linear-gradient(to bottom, rgba(244,63,94,0.45), rgba(34,211,238,0.18))'
        : 'rgba(255,255,255,0.1)';
    }
    state.wfPlayIdx = playIdx;
  }

  function renderWaveformScrubber() {
    const wfHost = el('m-np-waveform');
    const flatHost = el('m-np-flat-scrub');
    const legend = el('m-wf-legend');
    const bars = core.downsampleWaveformBars(state.activeTrack && state.activeTrack.waveform, 48);
    const ratio = (Number.isFinite(audio.duration) && audio.duration > 0)
      ? Math.max(0, Math.min(1, audio.currentTime / audio.duration))
      : 0;

    if (!bars) {
      wfHost.classList.add('hidden');
      legend.classList.add('hidden');
      flatHost.classList.remove('hidden');
      el('m-np-flat-fill').style.transform = `scaleX(${ratio})`;
      state.wfKey = null;
      state.wfBars = null;
      state.wfPlayIdx = -1;
      state.wfPlayheadEl = null;
      state.wfBarTopEls = [];
      state.wfBarBotEls = [];
      return;
    }

    flatHost.classList.add('hidden');
    wfHost.classList.remove('hidden');
    legend.classList.remove('hidden');

    const wfKey = `${state.activeReleaseId}:${state.activeTrackIndex}:${bars.length}:${bars[0].topPct}:${bars[bars.length - 1].topPct}`;
    const playIdx = Math.floor(bars.length * ratio);
    if (state.wfKey !== wfKey || !state.wfPlayheadEl || state.wfBarTopEls.length !== bars.length) {
      const cols = bars.map((b) => `<div class="m-sc-bar-col">
        <div class="m-sc-bar-top" style="height:${b.topPct}%;"></div>
        <div class="m-sc-bar-bot" style="height:${b.botPct}%;"></div>
      </div>`).join('');
      wfHost.innerHTML = `${cols}<div class="m-sc-playhead" style="left:${ratio * 100}%;"></div>`;
      state.wfKey = wfKey;
      state.wfBars = bars;
      state.wfPlayIdx = -1;
      state.wfPlayheadEl = wfHost.querySelector('.m-sc-playhead');
      state.wfBarTopEls = Array.from(wfHost.querySelectorAll('.m-sc-bar-top'));
      state.wfBarBotEls = Array.from(wfHost.querySelectorAll('.m-sc-bar-bot'));
    }
    applyWaveformPlayedState(playIdx);
    if (state.wfPlayheadEl) {
      state.wfPlayheadEl.style.left = `${ratio * 100}%`;
    }
  }

  function updateWaveformProgressOnly() {
    const wfHost = el('m-np-waveform');
    const ratio = (Number.isFinite(audio.duration) && audio.duration > 0)
      ? Math.max(0, Math.min(1, audio.currentTime / audio.duration))
      : 0;
    el('m-mini-progress-fill').style.transform = `scaleX(${ratio})`;
    if (el('m-now-playing').classList.contains('hidden')) return;
    el('m-np-elapsed').textContent = fmtTime(audio.currentTime);
    if (Number.isFinite(audio.duration) && audio.duration > 0) {
      el('m-np-duration').textContent = fmtTime(audio.duration);
    }
    if (!wfHost.classList.contains('hidden')) {
      if (state.wfBars && state.wfPlayheadEl && state.wfBarTopEls.length === state.wfBars.length) {
        applyWaveformPlayedState(Math.floor(state.wfBars.length * ratio));
        state.wfPlayheadEl.style.left = `${ratio * 100}%`;
      } else {
        renderWaveformScrubber();
      }
    } else {
      el('m-np-flat-fill').style.transform = `scaleX(${ratio})`;
    }
  }

  function renderNowPlaying() {
    if (!state.activeTrack || !state.activeRelease) return;
    const rel = state.activeRelease;
    const tr = state.activeTrack;
    el('m-np-context').textContent = state.queueMode === 'playlist'
      ? (state.playlistDetail && state.playlistDetail.playlist ? state.playlistDetail.playlist.name : 'Playlist')
      : `${state.activeWeek || rel.iso_week || ''} · ${rel.source === 'Bandcamp Feed' ? 'Feed' : 'Mail'}`;
    el('m-np-title').textContent = tr.title || rel.title || 'Untitled';
    el('m-np-sub').textContent = `${rel.artist || 'Unknown'} · ${rel.title || ''}`;
    const art = el('m-np-art');
    if (rel.cover_image_url) art.src = rel.cover_image_url;
    else art.removeAttribute('src');
    el('m-vinyl-disc').classList.toggle('spinning', state.isPlaying);
    const npPlayBtn = el('m-np-play');
    npPlayBtn.textContent = state.isPlaying ? '❚❚' : '▶';
    npPlayBtn.setAttribute('aria-label', state.isPlaying ? '暫停' : '播放');

    const tk = core.formatTrackTempoKey(tr);
    const pills = [];
    if (tk.bpmLabel) pills.push(`<span class="m-np-pill">${esc(tk.bpmLabel)}\u00a0BPM</span>`);
    if (tk.keyLabel) {
      const kTxt = tk.keyMusical ? `${tk.keyLabel} · ${tk.keyMusical}` : tk.keyLabel;
      pills.push(`<span class="m-np-pill key">${esc(kTxt)}</span>`);
    }
    if (state.sourcePill) {
      pills.push(`<span class="m-np-pill fallback">${esc(state.sourcePill)}</span>`);
    }
    el('m-np-pills').innerHTML = pills.join('');

    const starBtn = el('m-np-star');
    starBtn.classList.toggle('starred', Boolean(tr.is_starred));
    starBtn.setAttribute('aria-pressed', tr.is_starred ? 'true' : 'false');
    starBtn.textContent = tr.is_starred ? '✓ 已收藏' : '＋ 收藏';

    const listBtn = el('m-np-listened');
    listBtn.classList.toggle('listened', Boolean(rel.is_listened));
    listBtn.setAttribute('aria-pressed', rel.is_listened ? 'true' : 'false');
    listBtn.textContent = rel.is_listened ? '✓ 已聽' : '○ 標記已聽';

    const bcLink = el('m-np-bc-link');
    const bcUrl = tr.track_url || rel.url || '';
    if (bcUrl) {
      bcLink.href = bcUrl;
      bcLink.removeAttribute('aria-disabled');
      bcLink.style.opacity = '';
      bcLink.style.pointerEvents = '';
      bcLink.setAttribute('aria-label', `在 Bandcamp 開啟 ${tr.title || rel.title || '此曲'}（新分頁）`);
    } else {
      bcLink.removeAttribute('href');
      bcLink.setAttribute('aria-disabled', 'true');
      bcLink.style.opacity = '0.45';
      bcLink.style.pointerEvents = 'none';
      bcLink.setAttribute('aria-label', '無 Bandcamp 連結');
    }
    el('m-np-elapsed').textContent = fmtTime(audio.currentTime);
    el('m-np-duration').textContent = fmtTime(Number.isFinite(audio.duration) ? audio.duration : (tr.duration || 0));

    // Manual analyze/retry button when unanalyzed or previously failed
    const aKey = `${rel.id}:${state.activeTrackIndex}`;
    const aStatus = state.analysisStatusByKey.get(aKey) || '';
    const isComplete = core.isTrackAnalysisComplete(tr);
    const row = el('m-np-analysis-row');
    if (!isComplete || aStatus) {
      row.classList.remove('hidden');
      const btn = el('m-np-analyze-btn');
      btn.disabled = state.analysisInFlight.has(aKey);
      btn.textContent = state.analysisInFlight.has(aKey) ? '分析中…' : (aStatus === 'error' ? '重試分析' : '分析此曲');
      el('m-np-analysis-status').textContent =
        aStatus === 'running' ? '正在背景分析 BPM / Key / 波形…'
        : aStatus === 'error' ? '分析失敗，不影響播放；可點擊「重試分析」再試'
        : aStatus === 'skipped_long' ? '長曲已略過自動分析'
        : '';
    } else {
      row.classList.add('hidden');
    }

    renderWaveformScrubber();
  }

  async function startPlayback(release, trackIndex, { queueMode = 'weekly', week = null, playlistItemIndex = -1 } = {}) {
    const tracks = Array.isArray(release.tracks) ? release.tracks : [];
    const track = tracks[trackIndex];
    if (!track) return;

    state.queueMode = queueMode;
    state.activeWeek = week || release.iso_week || state.selectedWeek;
    state.activeReleaseId = Number(release.id);
    state.activeTrackIndex = Number(trackIndex);
    state.activePlaylistItemIndex = playlistItemIndex;
    state.activeRelease = release;
    state.activeTrack = track;
    state.sourcePill = null;
    setErrorBanner(null);

    const tracker = getOrCreateTracker(release);
    core.setTrackerActiveTrack(tracker, trackIndex);

    state.attempt = core.createPlaybackAttemptState(release.id, trackIndex, track.stream_url || '');
    updateMediaSession();
    renderMiniPlayer();
    if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();
    syncWeekSheetIfOpen();
    if (state.tab === 'weekly') renderWeekly();
    else renderPlaylists();

    if (!track.stream_url) {
      await handlePlaybackFailure();
      return;
    }

    audio.src = track.stream_url;
    try {
      await audio.play();
    } catch (_err) {
      // Autoplay/network failure handled via error listener or fallback
    }
    const knownDur = Number(track.duration) || (Number.isFinite(audio.duration) ? audio.duration : 0);
    if (knownDur > 0) {
      state.pendingAutoAnalyzeKey = null;
      maybeAutoAnalyze(release, trackIndex, false);
    } else {
      state.pendingAutoAnalyzeKey = `${release.id}:${trackIndex}`;
    }
  }

  async function handlePlaybackFailure(errorStatus = null) {
    if (!state.attempt || !state.activeRelease) return;
    const rid = state.attempt.releaseId;
    const tidx = state.attempt.trackIndex;

    let refreshedUrl = '';
    if ((state.attempt.stage === 'direct' || state.attempt.stage === 'direct_empty') && !state.attempt.refreshed) {
      try {
        const res = await apiFetch(`/api/releases/${rid}/refresh-stream`, { method: 'POST' });
        if (Array.isArray(res.tracks)) {
          res.tracks.forEach((freshTr, idx) => updateTrackInState(rid, idx, freshTr));
          const fresh = res.tracks[tidx];
          refreshedUrl = (fresh && fresh.stream_url) || res.stream_url || '';
        }
      } catch (err) {
        errorStatus = err.status || errorStatus;
      }
    } else if (state.attempt.stage === 'proxy' && errorStatus == null) {
      // <audio> error events hide HTTP status; probe 1 byte to surface 429 cleanly.
      try {
        const probe = await fetch(`/api/releases/${rid}/stream-proxy?track_index=${tidx}`, {
          headers: { Range: 'bytes=0-0' },
        });
        if (!probe.ok) errorStatus = probe.status;
      } catch (_probeErr) {}
    }

    const next = core.advancePlaybackAttempt(state.attempt, {
      refreshedUrl,
      errorStatus,
    });
    state.attempt = next.state;
    state.sourcePill = next.sourcePill;

    if (next.action === 'refresh_then_direct' || next.action === 'proxy') {
      audio.src = next.url;
      audio.play().catch(() => {});
    } else if (next.action === 'fail') {
      state.isPlaying = false;
      setErrorBanner(next.errorText);
    }
    renderMiniPlayer();
    if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();
  }

  function playAdjacent(direction) {
    if (state.queueMode === 'playlist' && state.playlistDetail && Array.isArray(state.playlistDetail.items)) {
      const items = state.playlistDetail.items;
      const nextIdx = direction > 0
        ? core.findNextPlayableInPlaylist(items, state.activePlaylistItemIndex)
        : core.findPrevPlayableInPlaylist(items, state.activePlaylistItemIndex);
      if (nextIdx >= 0) {
        const it = items[nextIdx];
        startPlayback(it.release, Number(it.track_index), {
          queueMode: 'playlist',
          playlistItemIndex: nextIdx,
        });
      }
      return;
    }
    const target = direction > 0
      ? core.findNextPlayableInWeekly(state.weeks, state.activeWeek, state.activeReleaseId, state.activeTrackIndex)
      : core.findPrevPlayableInWeekly(state.weeks, state.activeWeek, state.activeReleaseId, state.activeTrackIndex);
    if (!target) return;
    const found = findRelease(target.releaseId);
    if (found) {
      state.selectedWeek = target.week;
      startPlayback(found.release, target.trackIndex, { queueMode: 'weekly', week: target.week });
    }
  }

  async function toggleReleaseListened(releaseId, explicitVal = null, { silent = false } = {}) {
    const found = findRelease(releaseId);
    if (!found) return;
    const rid = Number(releaseId);
    const nextVal = explicitVal != null ? Boolean(explicitVal) : !found.release.is_listened;
    if (state.listenedInFlight.has(rid)) return;
    state.listenedInFlight.add(rid);
    try {
      await apiFetch(`/api/releases/${rid}/listened`, {
        method: 'PATCH',
        body: JSON.stringify({ is_listened: nextVal }),
      });
      updateReleaseListenedInState(rid, nextVal);
      if (state.tab === 'weekly') renderWeekly();
      if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();
      syncWeekSheetIfOpen();
      if (!silent) showToast(nextVal ? '已標記已聽' : '已標記未聽');
    } catch (_e) {
      if (!silent) showToast('更新已聽狀態失敗，請確認連線後再試', { isError: true });
    } finally {
      state.listenedInFlight.delete(rid);
    }
  }

  function processAudioCompletionEvent(eventName) {
    if (!state.activeRelease) return;
    const tracker = getOrCreateTracker(state.activeRelease);
    const res = core.recordPlaybackEvent(tracker, eventName, audio.currentTime, audio.duration, Date.now());
    if (res.allComplete && !state.activeRelease.is_listened) {
      toggleReleaseListened(state.activeRelease.id, true, { silent: true });
    }
  }

  // Bottom Sheet Curation
  function openCurationSheet(releaseId, trackIndex) {
    if (!el('m-week-sheet-scrim').classList.contains('hidden')) return;
    const found = findRelease(releaseId);
    if (!found) return;
    const tr = (found.release.tracks || [])[trackIndex];
    if (!tr) return;
    rememberFocus('m-sheet-scrim');
    state.sheetTarget = { releaseId: Number(releaseId), trackIndex: Number(trackIndex), track: tr, release: found.release };
    state.sheetDraft = core.openCurationDraft(tr, state.uncategorizedId);
    el('m-sheet-title').textContent = tr.title || `Track ${trackIndex + 1}`;
    el('m-sheet-sub').textContent = `${found.release.artist || ''} · 加入播放清單`;
    const art = el('m-sheet-art');
    if (found.release.cover_image_url) {
      art.src = found.release.cover_image_url;
      art.style.visibility = 'visible';
    } else {
      art.removeAttribute('src');
      art.style.visibility = 'hidden';
    }
    const unstarBtn = el('m-sheet-unstar');
    unstarBtn.classList.toggle('hidden', !tr.is_starred);
    unstarBtn.dataset.armed = 'false';
    unstarBtn.textContent = '取消收藏';
    renderSheetList();
    el('m-sheet-scrim').classList.remove('hidden');
    const doneBtn = el('m-sheet-done');
    if (doneBtn && typeof doneBtn.focus === 'function') doneBtn.focus();
  }

  function closeCurationSheet() {
    const unstarBtn = el('m-sheet-unstar');
    if (unstarBtn) {
      unstarBtn.dataset.armed = 'false';
      unstarBtn.textContent = '取消收藏';
    }
    el('m-sheet-scrim').classList.add('hidden');
    state.sheetTarget = null;
    restoreFocus('m-sheet-scrim');
  }

  function renderSheetList() {
    const listEl = el('m-sheet-list');
    if (!state.playlists.length) {
      listEl.innerHTML = '<div class="m-empty" style="padding:18px 8px;">尚無可用的播放清單，請先關閉後重試整理</div>';
      return;
    }
    listEl.innerHTML = state.playlists.map((pl) => {
      const pid = Number(pl.id);
      const checked = state.sheetDraft.includes(pid);
      return `<div class="m-check-row ${checked ? 'checked' : ''}" data-action="toggle-sheet-pl" data-playlist-id="${pid}">
        <span style="display:flex;align-items:center;gap:10px;min-width:0;">
          <span class="m-check-box" aria-hidden="true">${checked ? '✓' : ''}</span>
          ${pl.is_system ? '<span aria-hidden="true">📥</span>' : ''}
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(pl.name)}</span>
        </span>
        <span style="font-size:11px;font-variant-numeric:tabular-nums;color:var(--muted);">${Number(pl.track_count || 0)}</span>
      </div>`;
    }).join('');
  }

  async function commitSheet(unstar) {
    if (!state.sheetTarget) return;
    if (state.curationInFlight > 0) return;
    const { releaseId, trackIndex } = state.sheetTarget;
    const req = core.buildCurationCommit(releaseId, trackIndex, state.sheetDraft, state.uncategorizedId, unstar);
    const doneBtn = el('m-sheet-done');
    const unstarBtn = el('m-sheet-unstar');
    const cancelBtn = el('m-sheet-cancel');
    const prevDoneText = doneBtn.textContent;
    const prevUnstarText = unstarBtn.textContent;
    doneBtn.disabled = true;
    unstarBtn.disabled = true;
    cancelBtn.disabled = true;
    if (unstar) unstarBtn.textContent = '取消收藏中…';
    else doneBtn.textContent = '儲存中…';
    state.curationInFlight += 1;
    try {
      const data = await apiFetch(req.url, {
        method: req.method,
        body: JSON.stringify(req.body),
      });
      if (Array.isArray(data.tracks)) {
        data.tracks.forEach((tr, idx) => updateTrackInState(releaseId, idx, tr, {
          is_starred: data.is_starred,
          is_listened: data.is_listened,
          starred_track_count: data.starred_track_count,
        }));
      }
      closeCurationSheet();
      await loadPlaylists({ refreshActiveDetail: state.tab === 'playlists' });
      if (state.tab === 'weekly') renderWeekly();
      if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();
      syncWeekSheetIfOpen();
      showToast(unstar ? '已取消收藏' : '已更新播放清單');
    } catch (_e) {
      showToast('更新播放清單失敗，請確認連線後再試', { isError: true });
    } finally {
      doneBtn.disabled = false;
      unstarBtn.disabled = false;
      cancelBtn.disabled = false;
      doneBtn.textContent = prevDoneText;
      unstarBtn.textContent = prevUnstarText;
      state.curationInFlight = Math.max(0, state.curationInFlight - 1);
    }
  }

  // Shared Web Audio Analyzer Worker (Ticket 05)
  function getWorker() {
    if (typeof Worker === 'undefined') return null;
    if (!state.worker) {
      try {
        state.worker = new Worker('/static/audio_analyzer_worker.js');
        state.worker.onmessage = (event) => {
          const { jobId, ok, result, error } = event.data || {};
          const pending = state.workerPending.get(jobId);
          if (!pending) return;
          state.workerPending.delete(jobId);
          if (ok) pending.resolve(result);
          else pending.reject(new Error(error || 'Worker analysis failed'));
        };
        state.worker.onerror = (err) => {
          for (const [id, pending] of state.workerPending.entries()) {
            state.workerPending.delete(id);
            pending.reject(err);
          }
          state.worker = null;
        };
      } catch (_e) {
        state.worker = null;
      }
    }
    return state.worker;
  }

  function analyzePcmInWorker(pcm, sampleRate) {
    return new Promise((resolve, reject) => {
      const worker = getWorker();
      if (!worker) {
        reject(new Error('Web Worker unavailable'));
        return;
      }
      const jobId = state.workerSeq++;
      state.workerPending.set(jobId, { resolve, reject });
      const copy = new Float32Array(pcm.length);
      copy.set(pcm);
      worker.postMessage({ jobId, pcm: copy, sampleRate, buckets: 256 });
    });
  }

  async function maybeAutoAnalyze(release, trackIndex, manual) {
    const rid = Number(release.id);
    const tidx = Number(trackIndex);
    const tr = (release.tracks || [])[tidx];
    const key = `${rid}:${tidx}`;
    const dur = Number(tr && tr.duration) || (Number.isFinite(audio.duration) ? audio.duration : 0);

    const ok = core.shouldAutoAnalyzeTrack(tr, {
      isVisible: document.visibilityState === 'visible',
      durationSec: dur,
      inFlightKeys: Array.from(state.analysisInFlight),
      trackKey: key,
      manual,
    });
    if (!ok) {
      if (!manual && dur > 600 && !core.isTrackAnalysisComplete(tr)) {
        state.analysisStatusByKey.set(key, 'skipped_long');
        if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();
      }
      return;
    }

    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;

    state.analysisInFlight.add(key);
    state.analysisStatusByKey.set(key, 'running');
    if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();

    let ctx = null;
    try {
      const res = await fetch(`/api/releases/${rid}/stream-proxy?track_index=${tidx}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const buf = await res.arrayBuffer();
      ctx = new AudioCtx();
      const decoded = await ctx.decodeAudioData(buf);
      const pcm = decoded.getChannelData(0);
      const result = await analyzePcmInWorker(pcm, decoded.sampleRate || 44100);
      // Always mark is_auto=true so server preserves desktop bpm_locked/key_locked overrides.
      const saved = await apiFetch(`/api/releases/${rid}/tracks/${tidx}/analysis`, {
        method: 'PATCH',
        body: JSON.stringify({ ...result, is_auto: true }),
      });
      if (saved && saved.track) {
        updateTrackInState(rid, tidx, saved.track);
      } else {
        updateTrackInState(rid, tidx, result);
      }
      state.analysisStatusByKey.delete(key);
    } catch (_e) {
      state.analysisStatusByKey.set(key, 'error');
    } finally {
      if (ctx && typeof ctx.close === 'function') ctx.close().catch(() => {});
      state.analysisInFlight.delete(key);
      if (state.tab === 'weekly') renderWeekly();
      else renderPlaylists();
      if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();
    }
  }

  function scrubFromClientX(targetEl, clientX, cachedRect) {
    if (!Number.isFinite(audio.duration) || audio.duration <= 0) return;
    const rect = cachedRect || targetEl.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / Math.max(1, rect.width)));
    audio.currentTime = ratio * audio.duration;
    updateWaveformProgressOnly();
    updateMediaPosition();
  }

  function bindScrub(targetEl) {
    let dragging = false;
    let activeRect = null;
    targetEl.addEventListener('pointerdown', (e) => {
      dragging = true;
      activeRect = targetEl.getBoundingClientRect();
      targetEl.setPointerCapture && targetEl.setPointerCapture(e.pointerId);
      scrubFromClientX(targetEl, e.clientX, activeRect);
    });
    targetEl.addEventListener('pointermove', (e) => {
      if (!dragging) return;
      scrubFromClientX(targetEl, e.clientX, activeRect);
    });
    const end = () => {
      dragging = false;
      activeRect = null;
    };
    targetEl.addEventListener('pointerup', end);
    targetEl.addEventListener('pointercancel', end);
  }

  // Audio events
  audio.addEventListener('play', () => {
    state.isPlaying = true;
    processAudioCompletionEvent('play');
    renderMiniPlayer();
    if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();
    syncWeekSheetIfOpen();
  });
  audio.addEventListener('playing', () => {
    state.isPlaying = true;
    processAudioCompletionEvent('playing');
    renderMiniPlayer();
  });
  audio.addEventListener('pause', () => {
    state.isPlaying = false;
    processAudioCompletionEvent('pause');
    renderMiniPlayer();
    if (!el('m-now-playing').classList.contains('hidden')) renderNowPlaying();
    syncWeekSheetIfOpen();
  });
  audio.addEventListener('loadedmetadata', () => {
    if (!state.activeRelease) return;
    const key = `${state.activeRelease.id}:${state.activeTrackIndex}`;
    if (state.pendingAutoAnalyzeKey === key) {
      state.pendingAutoAnalyzeKey = null;
      maybeAutoAnalyze(state.activeRelease, state.activeTrackIndex, false);
    }
    updateMediaPosition();
  });
  audio.addEventListener('seeking', () => processAudioCompletionEvent('seeking'));
  audio.addEventListener('seeked', () => processAudioCompletionEvent('seeked'));
  audio.addEventListener('timeupdate', () => {
    processAudioCompletionEvent('timeupdate');
    updateWaveformProgressOnly();
    updateMediaPosition();
  });
  audio.addEventListener('ended', () => {
    processAudioCompletionEvent('ended');
    playAdjacent(1);
  });
  audio.addEventListener('error', () => {
    handlePlaybackFailure();
  });

  // UI Event Delegation
  el('m-content').addEventListener('click', (e) => {
    if (e.target.closest('[data-stop="1"]')) return;
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const action = btn.dataset.action;

    if (action === 'open-week-sheet') {
      openWeekSheet();
    } else if (action === 'prev-week') {
      const idx = state.weeks.findIndex((w) => w.week === state.selectedWeek);
      if (idx < state.weeks.length - 1) {
        state.selectedWeek = state.weeks[idx + 1].week;
        renderWeekly();
      }
    } else if (action === 'next-week') {
      const idx = state.weeks.findIndex((w) => w.week === state.selectedWeek);
      if (idx > 0) {
        state.selectedWeek = state.weeks[idx - 1].week;
        renderWeekly();
      }
    } else if (action === 'toggle-expand') {
      const rid = Number(btn.dataset.releaseId);
      state.expandedReleaseId = state.expandedReleaseId === rid ? null : rid;
      renderWeekly();
    } else if (action === 'toggle-listened') {
      e.stopPropagation();
      toggleReleaseListened(Number(btn.dataset.releaseId));
    } else if (action === 'open-sheet') {
      e.stopPropagation();
      openCurationSheet(Number(btn.dataset.releaseId), Number(btn.dataset.trackIndex));
    } else if (action === 'play-track') {
      const rid = Number(btn.dataset.releaseId);
      const tidx = Number(btn.dataset.trackIndex);
      const found = findRelease(rid);
      if (found && found.release.tracks[tidx] && found.release.tracks[tidx].stream_url) {
        startPlayback(found.release, tidx, { queueMode: 'weekly', week: btn.dataset.week });
      }
    } else if (action === 'select-playlist') {
      const raw = btn.dataset.playlistId;
      const nextId = raw === 'all-starred' ? 'all-starred' : Number(raw);
      if (String(state.activePlaylistId) === String(nextId)) {
        state.activePlaylistId = null;
        state.playlistDetail = null;
        renderPlaylists();
      } else {
        openPlaylist(nextId).catch(() => {
          showToast('載入播放清單失敗，請確認連線後再試', { isError: true });
        });
      }
    } else if (action === 'play-playlist-item') {
      const qIdx = Number(btn.dataset.itemIndex);
      const item = state.playlistDetail && state.playlistDetail.items && state.playlistDetail.items[qIdx];
      if (item && item.track && item.track.stream_url) {
        startPlayback(item.release, Number(item.track_index), {
          queueMode: 'playlist',
          playlistItemIndex: qIdx,
        });
      }
    }
  });

  function applyShowListenedToggle(nextVal) {
    if (!core.canRefreshMobileState(getRefreshGuardFlags())) {
      showToast('操作處理中，請稍候…');
      return;
    }
    state.showListened = Boolean(nextVal);
    state.isLoading = true;
    showToast('切換中…', { persist: true });
    loadWeekly({ preserveWeek: true })
      .then(() => showToast(state.showListened ? '已顯示已聽發行' : '僅顯示未聽發行'))
      .catch(() => showRefreshError())
      .finally(() => {
        state.isLoading = false;
      });
  }

  // Top Header & Tabs
  el('m-toggle-listened').addEventListener('click', () => applyShowListenedToggle(!state.showListened));
  el('m-refresh-btn').addEventListener('click', () => refreshActiveTab({ userInitiated: true }));

  function switchTab(tab) {
    state.tab = tab;
    const weeklyTab = el('m-tab-weekly');
    const playlistsTab = el('m-tab-playlists');
    weeklyTab.classList.toggle('active', tab === 'weekly');
    playlistsTab.classList.toggle('active', tab === 'playlists');
    if (tab === 'weekly') {
      weeklyTab.setAttribute('aria-current', 'page');
      playlistsTab.removeAttribute('aria-current');
    } else {
      playlistsTab.setAttribute('aria-current', 'page');
      weeklyTab.removeAttribute('aria-current');
    }
    el('m-weekly-view').classList.toggle('hidden', tab !== 'weekly');
    el('m-playlists-view').classList.toggle('hidden', tab !== 'playlists');
    el('m-toggle-listened').classList.toggle('hidden', tab !== 'weekly');
    el('m-header-title').textContent = tab === 'weekly' ? 'Weekly Digest' : 'Playlists';
    if (tab === 'playlists' && state.playlists.length === 0 && core.canRefreshMobileState(getRefreshGuardFlags())) {
      loadPlaylists({ refreshActiveDetail: false }).catch(() => {
        showToast('載入播放清單失敗，請確認連線後再試', { isError: true });
      });
    }
  }
  el('m-tab-weekly').addEventListener('click', () => switchTab('weekly'));
  el('m-tab-playlists').addEventListener('click', () => switchTab('playlists'));

  // Error bar
  el('m-error-retry').addEventListener('click', () => {
    if (state.activeRelease) {
      startPlayback(state.activeRelease, state.activeTrackIndex, {
        queueMode: state.queueMode,
        week: state.activeWeek,
        playlistItemIndex: state.activePlaylistItemIndex,
      });
    }
  });
  el('m-error-skip').addEventListener('click', () => {
    setErrorBanner(null);
    playAdjacent(1);
  });

  // Mini player & Now Playing
  el('m-mini-open').addEventListener('click', (e) => {
    if (e.target.closest('#m-mini-toggle')) return;
    if (!el('m-week-sheet-scrim').classList.contains('hidden')) return;
    rememberFocus('m-now-playing');
    el('m-now-playing').classList.remove('hidden');
    renderNowPlaying();
    const closeBtn = el('m-np-close');
    if (closeBtn && typeof closeBtn.focus === 'function') closeBtn.focus();
  });
  el('m-mini-toggle').addEventListener('click', (e) => {
    e.stopPropagation();
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
  });
  el('m-np-close').addEventListener('click', () => {
    el('m-now-playing').classList.add('hidden');
    restoreFocus('m-now-playing');
  });
  el('m-np-play').addEventListener('click', () => {
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
  });
  el('m-np-prev').addEventListener('click', () => playAdjacent(-1));
  el('m-np-next').addEventListener('click', () => playAdjacent(1));
  el('m-np-star').addEventListener('click', () => {
    if (state.activeRelease) openCurationSheet(state.activeRelease.id, state.activeTrackIndex);
  });
  el('m-np-listened').addEventListener('click', () => {
    if (state.activeRelease) toggleReleaseListened(state.activeRelease.id);
  });
  el('m-np-analyze-btn').addEventListener('click', () => {
    if (state.activeRelease) maybeAutoAnalyze(state.activeRelease, state.activeTrackIndex, true);
  });

  bindScrub(el('m-np-waveform'));
  bindScrub(el('m-np-flat-scrub'));

  // ISO Week Picker Bottom Sheet
  el('m-week-sheet-list').addEventListener('click', (e) => {
    const row = e.target.closest('[data-action="select-week"]');
    if (!row) return;
    const nextWeek = row.dataset.week;
    closeWeekSheet();
    if (!nextWeek || nextWeek === state.selectedWeek) return;
    state.selectedWeek = nextWeek;
    state.expandedReleaseId = null;
    renderWeekly();
    const contentEl = el('m-content');
    if (contentEl) contentEl.scrollTop = 0;
  });
  el('m-week-sheet-load-more').addEventListener('click', loadMoreWeeks);
  el('m-week-sheet-close').addEventListener('click', closeWeekSheet);
  el('m-week-sheet-scrim').addEventListener('click', (e) => {
    if (e.target === el('m-week-sheet-scrim')) closeWeekSheet();
  });

  // Bottom Sheet
  el('m-sheet-list').addEventListener('click', (e) => {
    const row = e.target.closest('[data-action="toggle-sheet-pl"]');
    if (!row) return;
    const pid = Number(row.dataset.playlistId);
    state.sheetDraft = core.toggleCurationPlaylist(state.sheetDraft, pid, state.uncategorizedId);
    renderSheetList();
  });
  el('m-sheet-cancel').addEventListener('click', () => closeCurationSheet());
  el('m-sheet-scrim').addEventListener('click', (e) => {
    if (e.target === el('m-sheet-scrim')) closeCurationSheet();
  });
  el('m-sheet-done').addEventListener('click', () => commitSheet(false));
  el('m-sheet-unstar').addEventListener('click', () => {
    const btn = el('m-sheet-unstar');
    if (btn.dataset.armed !== 'true') {
      btn.dataset.armed = 'true';
      btn.textContent = '再點一次取消收藏';
      showToast('再點一次「取消收藏」將從所有自訂清單移除此曲');
      return;
    }
    btn.dataset.armed = 'false';
    commitSheet(true);
  });

  // Escape closes top-most open overlay / sheet
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (!el('m-sheet-scrim').classList.contains('hidden')) {
      if (state.curationInFlight === 0) closeCurationSheet();
    } else if (!el('m-week-sheet-scrim').classList.contains('hidden')) {
      closeWeekSheet();
    } else if (!el('m-now-playing').classList.contains('hidden')) {
      el('m-now-playing').classList.add('hidden');
      restoreFocus('m-now-playing');
    }
  });

  // Foreground refresh without interrupting playback
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') {
      const now = Date.now();
      if (now - state.lastRefreshVisibleTs > 1500) {
        state.lastRefreshVisibleTs = now;
        refreshActiveTab();
      }
    }
  });

  // Boot
  Promise.all([
    loadWeekly({ preserveWeek: false }).catch(() => {}),
    loadPlaylists({ refreshActiveDetail: false }).catch(() => {}),
  ]);
})();
