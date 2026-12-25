// Lightweight deterministic browser/DOM/audio host for testing index.html behavior in Node vm
// Supported actions (action -> params):
//   Card & List Views:
//     click_view_card | click_view_list | click_filter { filter: 'unlistened'|'all'|'starred' } | set_source_filter { source: 'all'|'feed'|'mail' }
//     click_card { releaseId } | click_track { releaseId, trackIndex }
//     click_card_track_star { releaseId, trackIndex } | click_list_track_star { releaseId, trackIndex } | click_deck_track_star { trackIndex }
//     contextmenu_card_track_star { releaseId, trackIndex } | contextmenu_list_track_star { releaseId, trackIndex } | contextmenu_deck_track_star { trackIndex } | contextmenu_dock_star
//     click_playlist_popup_item { playlistId } | set_playlist_popup_create_input { value, submitEnter? } | click_playlist_popup_create | click_playlist_popup_close | click_outside_playlist_popup
//     click_playlist_popup_done | click_playlist_popup_cancel | click_playlist_popup_unstar | set_playlist_popup_search { value } | click_playlist_popup_search_create | click_playlist_popup_inline_create_toggle | click_playlist_row_star { releaseId, trackIndex }
//     click_playlist_nav_all | click_playlist_nav_item { playlistId } | click_sidebar_create_playlist | click_playlist_rename { playlistId } | click_playlist_delete { playlistId }
//     click_sidebar_export_playlists | click_export_select_all | click_export_deselect_all | toggle_export_playlist_checkbox { playlistId } | click_export_confirm
//     drag_playlist_row { sourceItemId, targetItemId } | drag_playlist_row_to_sidebar { itemId, targetPlaylistId } | drag_sidebar_playlist { sourcePlaylistId, targetPlaylistId }
//     set_playlist_name_input { value, submitEnter? } | click_playlist_name_submit | click_playlist_name_cancel
//     click_playlist_remove_item { itemId }
//     click_playlist_play_all | click_playlist_row_play { itemId } | click_playlist_row { itemId } | click_deck_queue_item { itemId }
//     set_next_confirm { result } | trigger_broadcast { payload }
//     click_card_star { releaseId } | click_card_listen { releaseId }
//     click_list_header { releaseId } | click_list_expand { releaseId } | click_list_cover_play { releaseId }
//     click_week_expand_all { week } | click_list_track { releaseId, trackIndex }
//     click_list_waveform { releaseId, trackIndex, pct } | trigger_waveform_intersect { releaseId, trackIndex, isIntersecting }
//   Floating Deck & Transport:
//     click_dock_star | click_dock_listen | click_play_pause | click_next | click_prev
//     click_deck_compact | click_deck_minimize | click_deck_restore | click_deck_close | click_mini_play_pause
//     click_deck_settings | toggle_deck_theme | click_bpm_toggle | click_tempo_tab { tab } | toggle_key_notation | click_settings_key_notation { mode }
//     toggle_key_lock | set_tempo_range { mode } | set_pitch { value } | click_pitch_nudge { delta } | click_pitch_reset
//     click_bpm_octave { op } | click_bpm_nudge { delta } | set_custom_bpm_input { value, submitEnter?, pressKey? } | click_apply_custom_bpm | click_tap_tempo
//     click_key_editor_toggle | click_promote_key2 | click_adopt_alt_key | click_unlock_key | click_reanalyze_key | click_dock_title | click_dock_artist | click_dock_vinyl | click_load_more | open_settings
//     click_inside_deck { targetId? } | click_outside_deck | click_deck_track_bc_link { trackIndex }
//     set_bc_cookie_input { value } | click_bc_connect | click_bc_disconnect | set_bc_feed_dates { startDate?, endDate? } | click_feed_preset { days } | click_feed_calendar_toggle | click_feed_calendar_day { date }
//     click_manual_analyze_btn | click_reanalyze_track | click_reanalyze_release | click_sync | click_sync_submit | click_sync_open_settings | click_backfill_release_dates
//     toggle_sync_mail | toggle_sync_feed | set_sync_limit { limit } | click_outside_sync_popover | click_sync_toast_action
//     click_ratelimit_retry | click_ratelimit_disable
//     click_deck_track { trackIndex } | click_sort_column { col } | click_deck_completeness_retry | click_deck_track_retry { trackIndex, releaseId? }
//     click_seek_forward | click_seek_backward | click_cue { cueLabel } | seek_to_pct { pct, duration? }
//     click_mini_progress { pct, duration? } | drag_mini_progress { startPct, endPct, duration? } | hover_mini_progress { pct, leave? }
//   Browser / Timing / Input:
//     drag_deck { targetId?, selector?, startX, startY, endX, endY } | set_mock_full_deck_height { height }
//     resize_window { width, height } | focus_element { id } | press_key { key, code? }
//     advance_time { ms, duration? } | set_duration { duration } | dispatch_loadedmetadata { duration? } | audio_ended
//     set_document_hidden { hidden } | clear_scroll_log | beforeunload
//     set_mock_week_layout { weeks, scrollHeight?, sidebarHeight? } | scroll_window { scrollY } | wheel_window | click_sidebar_week { week } | set_search { query }
// State keys (inspectState() return fields):
//   deckPlaylistBadgeVisible | deckPlaylistBadgeText | hasSettingsExportBtn | starredExportTargetValue | starredExportTargetOptions
//   starredExportBtnDisabled | drawerTitleText | hasDrawerReleaseTitle | dockCoverHref | deckFocused | reanalyzeKeyBtnDisabled
//   keyReanalyzeFeedback | deckQueueRows | viewModeSwitcherVisible | sidebarPlaylistsPanelVisible | mobilePlaylistsBarVisible
//   timelineWeeksVisible | sidebarPlaylistItems | mobilePlaylistItems | playlistNameModalOpen | playlistNameFeedback
//   playlistViewActive | playlistViewTitle | playlistHeaderHasRenameBtn | playlistHeaderHasDeleteBtn | hasStarredExportBar
//   favoritesHasListenedToggle | exportModalOpen | exportModalItems | exportConfirmDisabled | sidebarAllStarredCount | playlistTrackRows
//   playlistEmptyStateText | dockHasPlaylistBtn | dockPlaylistCount | playlistPopupOpen | playlistPopupTrackLabel
//   playlistPopupMode | playlistPopupTitle | playlistPopupDoneDisabled | playlistPopupUnstarVisible | playlistPopupInlineCreateOpen
//   playlistPopupSearchCreateVisible | playlistPopupSearchCreateText | playlistPopupHasBackdrop | dockStarState | dockStarDisabled | dockStarText
//   sidebarExportBtn | mobileExportBtn | exportModalHeading | exportModalConfirmHasSvg | listColumnHeaders
//   playlistPopupFeedback | playlistPopupEmptyText | playlistPopupItems | playlistPopupCreateInputValue | confirms | broadcastMessages
//   hudText | sourceFilterValue | sourceFilterFeedOptionText | settingsModalOpen | bcAuthBadgeText | bcAuthFeedbackText
//   backfillDatesFeedbackText | backfillDatesProgressVisible | backfillDatesProgressWidth | backfillDatesBtnDisabled
//   bcCookieInputValue | bcCookieInputType | bcConnectFormVisible | bcDisconnectVisible | syncPopoverOpen | syncBtnDisabled
//   syncMailChecked | syncMailDisabled | syncMailStatusText | syncFeedChecked | syncFeedDisabled | syncFeedStatusText | syncLimitValue
//   syncLimitDisabled | syncSubmitDisabled | syncUnconnectedNoticeVisible | bcFeedStartDate | bcFeedEndDate | bcFeedStartDisabled
//   bcFeedEndDisabled | bcFeedRangeFeedbackText | feedCalendarOpen | hasProgressOverviewCard | syncToastVisible | syncToastText
//   syncToastActionText | syncBtnText | alerts | viewCardBtnText | viewCardBtnTitle | audioSrc | audioPaused | audioCurrentTime
//   audioPlaybackRate | audioPreservesPitch | dockOpen | dockClasses | deckMode | deckTheme | deckPosition | deckTracklistVisible
//   deckMiniPillVisible | miniTimeText | miniMetaText | miniProgressFillWidth | miniProgressNoDrag | miniHoverTooltipVisible
//   miniHoverTooltipText | miniHoverTooltipPlacement | deckSettingsOpen | bpmPanelOpen | bpmPanelActiveTab | bpmTempoTabVisible
//   bpmCalibrateTabVisible | hasStandaloneTempoBtn | hasLegacyTempoDrawer | hasLegacySaveStagedBtn | bpmToggleChevron | bpmToggleTooltip
//   dockBpmPitched | customBpmInputValue | tapTempoLabel | keyEditorOpen | keyLock | tempoRange | pitchSliderMin | pitchSliderMax
//   dockBpmText | analyzeBtnText | analyzeBtnTooltip | baseBpmText | deckKey1Text | deckKey1Tooltip | deckKey2Text | deckKey2BtnText
//   deckKey2Visible | deckKey2HasDot | deckKey2Tooltip | keyEditorAltVisible | keyEditorAltText | deckTrackHeaderText | deckBpmDotClass
//   deckKey1DotClass | deckKey2DotClass | deckStageVisible | deckStageText | waveformCanvasVisible | waveformDrawOps
//   waveformFillStyles | waveformPathFills | waveformRects | deckWaveformTooltip | fallbackProgressVisible | rateLimitBannerVisible
//   hasDeckInternalRateLimitBanner | rateLimitBannerText | deckSummaryCompletenessState | deckSummaryCompletenessTitle | deckSummaryCompletenessClickable | deckSummaryCompletenessText | deckTrackHeaderClasses | deckSortDisabled | deckTrackRows
//   fetchLog | dockTitle | dockTitleTooltip | dockArtistTooltip | dockVinylTooltip | dockChecked | dockStarred | cards | scrollLog | openedUrls
//   locationHref | starredExportBarVisible | workspaceClasses | sidebarClasses | firstGridClasses | browseViewMode | listReleases
//   weekExpandButtons | sidebarWeekItems | activeSidebarWeek | activeSidebarWeeks | weekHeaders | topHeaderClasses
//   topBannersStackClasses | lastKeyDefaultPrevented | auditionHistory | localStorageSnapshot
// Browser-stub contracts:
//   - matchesSelector supports comma-separated selector lists and whitespace descendant combinators; ElementNode supports closest() and contains(); dispatchEvent bubbles 'click' and 'mousedown' up the DOM tree (reaching document) and bubbles unstopped 'keydown' to window.
//   - Standard Web globals exposed in the VM sandbox include URLSearchParams, URL, and encodeURIComponent.
//   - parseHTMLInto preserves mixed leading/interleaved text alongside child elements in innerText order.
//   - ElementNode.scrollIntoView() records scroll entries without mutating window.scrollY (preserving async real-browser smooth-scroll fidelity).
//   - Multiple isolated VM sessions may share one Node worker process via sessionId (init / action / close).
//   - IntersectionObserver auto-intersects the first 4 observed canvases (_viewportVisibleLimit = 4); off-screen canvases wait for trigger_waveform_intersect.
//   - EventSource bridges GET SSE streams over callPythonFetch, delivering 'data:' frames sequentially to onmessage.
//   - mockWorkerConfig.deferAudioMetadata = true leaves audio.duration as NaN on src change until dispatch_loadedmetadata fires.
//   - window.confirm() records messages in _confirms and shifts deterministic boolean results from _confirmQueue (set via set_next_confirm, default true); BroadcastChannel records outgoing payloads in _broadcastMessages and supports inbound simulation via trigger_broadcast.
//   - ElementNode.setAttribute/removeAttribute reflect HTML boolean 'disabled' and 'checked' properties.
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const readline = require('readline');

const VOID_TAGS = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr']);

function decodeEntities(str) {
    return String(str || '')
        .replace(/&amp;/g, '&')
        .replace(/&lt;/g, '<')
        .replace(/&gt;/g, '>')
        .replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'");
}

class ClassList {
    constructor(el) { this.el = el; }
    _set() {
        return new Set(String(this.el._className || '').split(/\s+/).filter(Boolean));
    }
    _sync(s) {
        this.el._className = Array.from(s).join(' ');
    }
    add(...tokens) {
        const s = this._set();
        tokens.forEach(t => { if (t) s.add(t); });
        this._sync(s);
    }
    remove(...tokens) {
        const s = this._set();
        tokens.forEach(t => s.delete(t));
        this._sync(s);
    }
    contains(token) {
        return this._set().has(token);
    }
    toggle(token, force) {
        const s = this._set();
        const shouldHave = force !== undefined ? Boolean(force) : !s.has(token);
        if (shouldHave) s.add(token); else s.delete(token);
        this._sync(s);
        return shouldHave;
    }
}

class ElementNode {
    constructor(tagName, ownerDocument) {
        this.tagName = String(tagName || 'div').toUpperCase();
        this.ownerDocument = ownerDocument;
        this.id = '';
        this._className = '';
        this.classList = new ClassList(this);
        this.dataset = {};
        this.style = {};
        this.attributes = {};
        this.children = [];
        this.parentNode = null;
        this._text = '';
        this.value = '';
        this.src = '';
        this.href = '';
        this.title = '';
        this.disabled = false;
        this.checked = false;
        this.onclick = null;
        this._listeners = {};
        this._canvasOps = [];
        this.width = 300;
        this.height = 64;
    }

    getContext(kind) {
        if (kind !== '2d') return null;
        const ops = this._canvasOps;
        return {
            _ops: ops,
            fillStyle: '#000',
            strokeStyle: '#000',
            shadowColor: 'transparent',
            shadowBlur: 0,
            lineWidth: 1,
            globalAlpha: 1,
            setTransform() {},
            scale() {},
            clearRect(...a) { ops.push(['clearRect', ...a]); },
            fillRect(...a) { ops.push(['fillRect', ...a, this.fillStyle]); },
            rect(...a) { ops.push(['rect', ...a]); },
            clip() { ops.push(['clip']); },
            beginPath() { ops.push(['beginPath']); },
            moveTo(...a) { ops.push(['moveTo', ...a]); },
            lineTo(...a) { ops.push(['lineTo', ...a]); },
            quadraticCurveTo(...a) { ops.push(['quadraticCurveTo', ...a]); },
            closePath() { ops.push(['closePath']); },
            fill() { ops.push(['fill', this.fillStyle]); },
            stroke() { ops.push(['stroke', this.strokeStyle]); },
            save() {},
            restore() {}
        };
    }

    getAttribute(name) {
        if (name === 'id') return this.id || null;
        if (name === 'class') return this._className || null;
        if (name === 'title') return this.title || null;
        if (name.startsWith('data-')) {
            const camel = name.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
            return this.dataset[camel] !== undefined ? String(this.dataset[camel]) : null;
        }
        return this.attributes[name] !== undefined ? this.attributes[name] : null;
    }

    closest(selector) {
        let cur = this;
        while (cur && cur.tagName) {
            if (matchesSelector(cur, selector)) return cur;
            cur = cur.parentNode;
        }
        return null;
    }

    contains(node) {
        let cur = node;
        while (cur) {
            if (cur === this) return true;
            cur = cur.parentNode;
        }
        return false;
    }

    get className() { return this._className; }
    set className(val) { this._className = String(val || ''); }

    get innerText() {
        if (this.children.length === 0) return this._text;
        return this.children.map(c => c.innerText).join('');
    }
    set innerText(val) {
        this.children = [];
        this._text = String(val ?? '');
    }

    get textContent() { return this.innerText; }
    set textContent(val) { this.innerText = val; }

    get innerHTML() { return this._rawInnerHTML || this.innerText; }
    set innerHTML(html) {
        this._rawInnerHTML = String(html ?? '');
        this._text = '';
        this.children = [];
        parseHTMLInto(this._rawInnerHTML, this, this.ownerDocument);
    }

    setAttribute(name, val) {
        const v = decodeEntities(val);
        this.attributes[name] = v;
        if (name === 'id') this.id = v;
        else if (name === 'class') this._className = v;
        else if (name === 'title') this.title = v;
        else if (name === 'value') this.value = v;
        else if (name === 'src') this.src = v;
        else if (name === 'href') this.href = v;
        else if (name === 'checked') this.checked = true;
        else if (name === 'disabled') this.disabled = true;
        else if (name.startsWith('data-')) {
            const camel = name.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
            this.dataset[camel] = v;
        } else if (name === 'onclick') {
            this._inlineOnclick = v;
        } else if (name === 'oncontextmenu') {
            this._inlineOncontextmenu = v;
        } else if (name === 'ondragstart') {
            this._inlineOndragstart = v;
        } else if (name === 'ondragover') {
            this._inlineOndragover = v;
        } else if (name === 'ondrop') {
            this._inlineOndrop = v;
        } else if (name === 'oninput') {
            this._inlineOninput = v;
        } else if (name === 'onchange') {
            this._inlineOnchange = v;
        }
    }

    removeAttribute(name) {
        delete this.attributes[name];
        if (name === 'disabled') this.disabled = false;
        if (name === 'checked') this.checked = false;
        if (name.startsWith('data-')) {
            const camel = name.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
            delete this.dataset[camel];
        }
    }

    appendChild(child) {
        child.parentNode = this;
        this.children.push(child);
        return child;
    }

    addEventListener(type, fn) {
        if (!this._listeners[type]) this._listeners[type] = [];
        this._listeners[type].push(fn);
    }

    removeEventListener(type, fn) {
        if (!this._listeners[type]) return;
        this._listeners[type] = this._listeners[type].filter(f => f !== fn);
    }

    dispatchEvent(type, extra = {}) {
        let stopped = false;
        let defaultPrevented = false;
        const originalTarget = extra._originalTarget || this;
        const evt = Object.assign({
            type,
            target: originalTarget,
            currentTarget: this,
            stopPropagation() { stopped = true; },
            preventDefault() { defaultPrevented = true; }
        }, extra, { target: originalTarget, currentTarget: this });

        if (type === 'click') {
            if (typeof this.onclick === 'function') {
                this.ownerDocument._runWithEvent(evt, () => this.onclick(evt));
            } else if (this._inlineOnclick) {
                this.ownerDocument._evalInline(this._inlineOnclick, this, evt);
            }
        } else if (type === 'contextmenu') {
            if (typeof this.oncontextmenu === 'function') {
                this.ownerDocument._runWithEvent(evt, () => this.oncontextmenu(evt));
            } else if (this._inlineOncontextmenu) {
                this.ownerDocument._evalInline(this._inlineOncontextmenu, this, evt);
            }
        } else if (type === 'dragstart' && this._inlineOndragstart) {
            this.ownerDocument._evalInline(this._inlineOndragstart, this, evt);
        } else if (type === 'dragover' && this._inlineOndragover) {
            this.ownerDocument._evalInline(this._inlineOndragover, this, evt);
        } else if (type === 'drop' && this._inlineOndrop) {
            this.ownerDocument._evalInline(this._inlineOndrop, this, evt);
        } else if (type === 'input' && this._inlineOninput) {
            this.ownerDocument._evalInline(this._inlineOninput, this, evt);
        } else if (type === 'change' && this._inlineOnchange) {
            this.ownerDocument._evalInline(this._inlineOnchange, this, evt);
        }

        const list = this._listeners[type] || [];
        for (const fn of list) {
            this.ownerDocument._runWithEvent(evt, () => fn.call(this, evt));
        }

        if ((type === 'click' || type === 'mousedown' || type === 'pointerdown') && !stopped && this.parentNode && this.parentNode.dispatchEvent) {
            this.parentNode.dispatchEvent(type, Object.assign({}, extra, { _originalTarget: originalTarget }));
        } else if ((type === 'click' || type === 'mousedown' || type === 'pointerdown') && !stopped && !this.parentNode && this.ownerDocument && this.ownerDocument.dispatchEvent) {
            this.ownerDocument.dispatchEvent(type, Object.assign({}, extra, { target: originalTarget, currentTarget: this.ownerDocument }));
        } else if (type === 'keydown' && !stopped && this.ownerDocument && this.ownerDocument._window) {
            const winNotPrevented = this.ownerDocument._window.dispatchEvent('keydown', Object.assign({}, extra, { target: originalTarget }));
            if (!winNotPrevented) defaultPrevented = true;
        }
        return !defaultPrevented;
    }

    click() {
        this.dispatchEvent('click');
    }

    focus() {
        this.ownerDocument.activeElement = this;
    }

    blur() {
        if (this.ownerDocument.activeElement === this) {
            this.ownerDocument.activeElement = this.ownerDocument.body;
        }
    }

    getBoundingClientRect() {
        const winW = (this.ownerDocument && this.ownerDocument._window && this.ownerDocument._window.innerWidth) || 1280;
        const winH = (this.ownerDocument && this.ownerDocument._window && this.ownerDocument._window.innerHeight) || 800;
        if (this.id === 'player-dock') {
            if (this.classList.contains('hidden')) {
                return { left: 0, top: 0, width: 0, height: 0, right: 0, bottom: 0 };
            }
            const mode = this.dataset.deckMode || 'full';
            const customH = this.ownerDocument && this.ownerDocument._mockFullDeckHeight;
            const width = mode === 'mini' ? 300 : 400;
            const height = mode === 'mini' ? 56 : (mode === 'compact' ? 240 : (customH || 460));
            const hasLeft = this.style.left !== undefined && this.style.left !== '';
            const hasTop = this.style.top !== undefined && this.style.top !== '';
            const left = hasLeft ? parseFloat(this.style.left) : Math.max(0, winW - width - 24);
            const top = hasTop ? parseFloat(this.style.top) : Math.max(0, winH - height - 24);
            return { left, top, width, height, right: left + width, bottom: top + height };
        }
        if (this.id === 'deck-mini-progress-container') {
            const dock = this.ownerDocument && this.ownerDocument.getElementById('player-dock');
            const dockRect = dock ? dock.getBoundingClientRect() : { left: 956, top: 720, width: 300, height: 56 };
            const left = dockRect.left + 84;
            const top = dockRect.top + 34;
            const width = 180;
            const height = 18;
            return { left, top, width, height, right: left + width, bottom: top + height };
        }
        if (this.id && this.id.startsWith('week-')) {
            const weekKey = this.id.slice(5);
            const layout = this.ownerDocument && this.ownerDocument._mockWeekLayout;
            const winScrollY = (this.ownerDocument && this.ownerDocument._window && this.ownerDocument._window.scrollY) || 0;
            if (layout && layout[weekKey]) {
                const top = layout[weekKey].top - winScrollY;
                const height = layout[weekKey].height;
                return { left: 264, top, width: 960, height, right: 1224, bottom: top + height };
            }
            const main = this.ownerDocument && this.ownerDocument.getElementById('main-content');
            const sections = main ? main.querySelectorAll('section').filter(s => s.id && s.id.startsWith('week-')) : [];
            const idx = Math.max(0, sections.indexOf(this));
            const top = 80 + idx * 600 - winScrollY;
            const height = 560;
            return { left: 264, top, width: 960, height, right: 1224, bottom: top + height };
        }
        if (this.id === 'timeline-weeks-scroll') {
            const sbH = (this.ownerDocument && this.ownerDocument._mockSidebarHeight) || 300;
            return { left: 24, top: 200, width: 240, height: sbH, right: 264, bottom: 200 + sbH };
        }
        if (this.classList.contains('timeline-week-link')) {
            const list = this.ownerDocument && this.ownerDocument.getElementById('timeline-weeks');
            const idx = list ? list.children.indexOf(this) : 0;
            const top = 200 + Math.max(0, idx) * 52;
            return { left: 32, top, width: 224, height: 48, right: 256, bottom: top + 48 };
        }
        if (this.classList.contains('list-track-waveform-slot') || this.classList.contains('list-mini-waveform-canvas')) {
            return { left: 0, top: 0, width: 240, height: 28, right: 240, bottom: 28 };
        }
        return { left: 0, top: 0, width: 300, height: 16, right: 300, bottom: 16 };
    }

    scrollIntoView(opts) {
        this.ownerDocument._lastScrolledElement = this;
        this.ownerDocument._scrollEntries.push({
            element: this,
            id: this.dataset.id ? Number(this.dataset.id) : (this.dataset.weekLink || this.id),
            isSidebarWeek: Boolean(this.classList && this.classList.contains('timeline-week-link')),
            opts: opts || {}
        });
    }

    querySelectorAll(selector) {
        const results = [];
        const walk = (node) => {
            for (const child of node.children) {
                if (matchesSelector(child, selector)) results.push(child);
                walk(child);
            }
        };
        walk(this);
        return results;
    }

    querySelector(selector) {
        return this.querySelectorAll(selector)[0] || null;
    }
}

function splitSelectorTokensOutsideBrackets(str, delimiterChar) {
    const parts = [];
    let cur = '';
    let bracketDepth = 0;
    let quoteChar = null;
    for (let i = 0; i < str.length; i++) {
        const ch = str[i];
        if (quoteChar) {
            cur += ch;
            if (ch === quoteChar) quoteChar = null;
            continue;
        }
        if (ch === '"' || ch === "'") {
            quoteChar = ch;
            cur += ch;
            continue;
        }
        if (ch === '[') {
            bracketDepth++;
            cur += ch;
            continue;
        }
        if (ch === ']') {
            bracketDepth = Math.max(0, bracketDepth - 1);
            cur += ch;
            continue;
        }
        const isDelim = delimiterChar === ' ' ? /\s/.test(ch) : ch === delimiterChar;
        if (isDelim && bracketDepth === 0) {
            if (cur.trim()) parts.push(cur.trim());
            cur = '';
        } else {
            cur += ch;
        }
    }
    if (cur.trim()) parts.push(cur.trim());
    return parts;
}

function matchesSimpleSelector(el, selector) {
    // Support patterns used in index.html: #id, .cls, .cls[data-id="X"], tag[attr*="Y"]
    let rest = selector.trim();
    if (!rest) return false;
    let tagPart = null;
    const tagMatch = rest.match(/^([a-zA-Z0-9_-]+)/);
    if (tagMatch && !rest.startsWith('.') && !rest.startsWith('#') && !rest.startsWith('[')) {
        tagPart = tagMatch[1].toUpperCase();
        rest = rest.slice(tagMatch[0].length);
    }
    if (tagPart && el.tagName !== tagPart) return false;

    const idMatch = rest.match(/#([a-zA-Z0-9_-]+)/);
    if (idMatch && el.id !== idMatch[1]) return false;

    const classMatches = [...rest.matchAll(/\.([a-zA-Z0-9_-]+)/g)];
    for (const m of classMatches) {
        if (!el.classList.contains(m[1])) return false;
    }

    const attrMatches = [...rest.matchAll(/\[([a-zA-Z0-9_-]+)(?:(\*=|=)"([^"]*)")?\]/g)];
    for (const m of attrMatches) {
        const [, attrName, op, expected] = m;
        let actual = el.attributes[attrName];
        if (attrName === 'title') actual = el.title;
        else if (attrName === 'id') actual = el.id;
        else if (attrName.startsWith('data-')) {
            const camel = attrName.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
            actual = el.dataset[camel];
        }
        if (!op) {
            if (actual === undefined || actual === null) return false;
            continue;
        }
        actual = String(actual ?? '');
        if (op === '=' && actual !== expected) return false;
        if (op === '*=' && !actual.includes(expected)) return false;
    }
    return true;
}

function matchesSelector(el, selector) {
    selector = String(selector || '').trim();
    if (!selector) return false;
    const branches = splitSelectorTokensOutsideBrackets(selector, ',');
    if (branches.length > 1) {
        return branches.some(part => matchesSelector(el, part));
    }
    const chain = splitSelectorTokensOutsideBrackets(branches[0], ' ');
    if (chain.length === 0) return false;
    if (!matchesSimpleSelector(el, chain[chain.length - 1])) return false;
    if (chain.length === 1) return true;
    let idx = chain.length - 2;
    let ancestor = el.parentNode;
    while (ancestor && ancestor.tagName && idx >= 0) {
        if (matchesSimpleSelector(ancestor, chain[idx])) {
            idx--;
        }
        ancestor = ancestor.parentNode;
    }
    return idx < 0;
}

function parseHTMLInto(html, rootEl, doc) {
    // Strip HTML comments and script/style blocks when parsing markup
    const cleaned = html.replace(/<!--[\s\S]*?-->/g, '');
    const tokenRe = /<\/?([a-zA-Z0-9:-]+)((?:\s+[a-zA-Z0-9_:-]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*(\/?)>|([^<]+)/g;
    const attrRe = /([a-zA-Z0-9_:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g;
    const stack = [rootEl];
    let match;

    while ((match = tokenRe.exec(cleaned)) !== null) {
        const [full, rawTag, rawAttrs, selfClose, textNode] = match;
        const current = stack[stack.length - 1];
        if (textNode !== undefined) {
            const trimmed = decodeEntities(textNode);
            if (trimmed.trim()) {
                if (current.children.length === 0) {
                    current._text += trimmed;
                } else {
                    const span = new ElementNode('#text', doc);
                    span._text = trimmed;
                    current.appendChild(span);
                }
            }
            continue;
        }

        const isClosing = full.startsWith('</');
        const tagLower = rawTag.toLowerCase();

        if (isClosing) {
            for (let i = stack.length - 1; i > 0; i--) {
                if (stack[i].tagName.toLowerCase() === tagLower) {
                    stack.length = i;
                    break;
                }
            }
            continue;
        }

        const el = tagLower === 'audio' ? doc._createAudioElement() : new ElementNode(rawTag, doc);
        if (rawAttrs) {
            let am;
            while ((am = attrRe.exec(rawAttrs)) !== null) {
                const name = am[1];
                const val = am[2] ?? am[3] ?? am[4] ?? '';
                el.setAttribute(name, val);
            }
        }
        if (current.children.length === 0 && current._text) {
            const leadingText = new ElementNode('#text', doc);
            leadingText._text = current._text;
            current._text = '';
            current.appendChild(leadingText);
        }
        current.appendChild(el);

        const isSvgChild = ['svg', 'path', 'circle', 'rect'].includes(tagLower) && selfClose;
        if (!selfClose && !VOID_TAGS.has(tagLower) && !isSvgChild) {
            stack.push(el);
        }
    }
}

// Synchronous/Promise IPC bridge to Python TestClient
const pendingRpcs = new Map();
let nextRpcId = 1;

function sendOutput(obj) {
    process.stdout.write(JSON.stringify(obj) + '\n');
}

function callPythonFetch(url, options = {}, targetFetchLog = null) {
    const rpcId = nextRpcId++;
    const signal = options && options.signal;
    return new Promise((resolve, reject) => {
        if (signal && signal.aborted) {
            const err = new Error('Aborted');
            err.name = 'AbortError';
            reject(err);
            return;
        }
        const onAbort = () => {
            if (pendingRpcs.has(rpcId)) {
                pendingRpcs.delete(rpcId);
                const err = new Error('Aborted');
                err.name = 'AbortError';
                reject(err);
            }
        };
        if (signal && typeof signal.addEventListener === 'function') {
            signal.addEventListener('abort', onAbort, { once: true });
        }
        pendingRpcs.set(rpcId, { resolve, reject, url: String(url), method: (options.method || 'GET').toUpperCase(), fetchLog: targetFetchLog });
        sendOutput({
            type: 'http_request',
            rpcId,
            url: String(url),
            method: (options.method || 'GET').toUpperCase(),
            body: options.body || null,
            headers: options.headers || {}
        });
    });
}

const sessions = new Map();
const compiledScriptCache = new Map();

function getCompiledScript(code) {
    let compiled = compiledScriptCache.get(code);
    if (!compiled) {
        compiled = new vm.Script(code);
        compiledScriptCache.set(code, compiled);
    }
    return compiled;
}

function createSession(htmlSource, initialAuditionHistory = null, initialStorage = null, mockWorkerConfig = null) {
    let nowMs = 1000000;
    let nextTimerId = 1;
    const timers = new Map();
    const fetchLog = [];
    const workerConfig = Object.assign({
        delayMs: 0,
        resultsByTrackKey: {},
        defaultResult: {
            bpm: 127,
            bpm_confidence: 'high',
            key1: '8A',
            key1_confidence: 'high',
            key2: '10B',
            key2_confidence: 'medium',
            waveform: { v: 2, low: [120, 180, 210, 160], mid: [90, 140, 170, 110], high: [50, 80, 95, 60] },
            analysis_status: 'complete',
            analysis_error: null
        }
    }, mockWorkerConfig || {});

    const storageMap = new Map();
    if (initialStorage && typeof initialStorage === 'object') {
        for (const [k, v] of Object.entries(initialStorage)) {
            storageMap.set(k, String(v));
        }
    }
    if (Array.isArray(initialAuditionHistory)) {
        storageMap.set('bc_hub_played_tracks', JSON.stringify(initialAuditionHistory));
    }
    const localStorage = {
        getItem: (k) => (storageMap.has(k) ? storageMap.get(k) : null),
        setItem: (k, v) => storageMap.set(k, String(v)),
        removeItem: (k) => storageMap.delete(k),
        clear: () => storageMap.clear()
    };

    let audioEl = null;
    const docListeners = {};
    const doc = {
        hidden: false,
        body: null,
        documentElement: { scrollTop: 0, scrollHeight: 2400 },
        activeElement: null,
        _scrollEntries: [],
        _lastScrolledElement: null,
        _mockWeekLayout: null,
        _mockSidebarHeight: 300,
        _vmContext: null,
        addEventListener(type, fn) {
            if (!docListeners[type]) docListeners[type] = [];
            docListeners[type].push(fn);
        },
        removeEventListener(type, fn) {
            if (!docListeners[type]) return;
            docListeners[type] = docListeners[type].filter(f => f !== fn);
        },
        dispatchEvent(type, extra = {}) {
            const evt = Object.assign({ type }, extra);
            for (const fn of (docListeners[type] || [])) {
                fn(evt);
            }
        },
        _createAudioElement() {
            const el = new ElementNode('audio', doc);
            el.paused = true;
            el.ended = false;
            el.currentTime = 0;
            el.duration = workerConfig.deferAudioMetadata ? NaN : 180;
            el.volume = 0.8;
            el.playbackRate = 1.0;
            el.preservesPitch = true;
            if (workerConfig.deferAudioMetadata) {
                let rawSrc = '';
                Object.defineProperty(el, 'src', {
                    get() { return rawSrc; },
                    set(v) {
                        rawSrc = String(v || '');
                        el.currentTime = 0;
                        el.duration = NaN;
                    },
                    configurable: true,
                    enumerable: true
                });
            }
            el.play = () => {
                if (!el.src) return Promise.reject(new Error('No audio src'));
                el.paused = false;
                el.ended = false;
                el.dispatchEvent('play');
                return Promise.resolve();
            };
            el.pause = () => {
                if (!el.paused) {
                    el.paused = true;
                    el.dispatchEvent('pause');
                }
            };
            audioEl = el;
            return el;
        },
        _runWithEvent(evt, cb) {
            const prev = doc._vmContext.event;
            doc._vmContext.event = evt;
            try { cb(); } finally { doc._vmContext.event = prev; }
        },
        _evalInline(code, thisArg, evt) {
            doc._runWithEvent(evt, () => {
                const fn = vm.runInContext(`(function(event){ ${code} })`, doc._vmContext);
                fn.call(thisArg, evt);
            });
        },
        createElement(tag) {
            return new ElementNode(tag, doc);
        },
        getElementById(id) {
            const walk = (node) => {
                for (const c of node.children) {
                    if (c.id === id) return c;
                    const found = walk(c);
                    if (found) return found;
                }
                return null;
            };
            return walk(doc.body);
        },
        querySelectorAll(sel) {
            return doc.body.querySelectorAll(sel);
        },
        querySelector(sel) {
            return doc.body.querySelector(sel);
        }
    };

    doc.body = new ElementNode('body', doc);
    doc.activeElement = doc.body;

    // Extract body HTML without scripts, loading local /static/*.js scripts and inline scripts in order
    const bodyMatch = htmlSource.match(/<body[^>]*>([\s\S]*?)<\/body>/i);
    const bodyFull = bodyMatch ? bodyMatch[1] : htmlSource;
    const scripts = [];
    const repoRoot = path.resolve(__dirname, '..');
    const bodyWithoutScripts = bodyFull.replace(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi, (_, attrs, code) => {
        const srcMatch = attrs && attrs.match(/\bsrc=["']([^"']+)["']/i);
        if (srcMatch && srcMatch[1].startsWith('/static/')) {
            const localFile = path.join(repoRoot, 'app', srcMatch[1].replace(/^\//, ''));
            if (fs.existsSync(localFile)) {
                scripts.push(fs.readFileSync(localFile, 'utf8'));
            }
        } else if (code && code.trim()) {
            scripts.push(code);
        }
        return '';
    });
    parseHTMLInto(bodyWithoutScripts, doc.body, doc);

    const winListeners = {};
    const windowObj = {
        document: doc,
        localStorage,
        innerWidth: 1280,
        innerHeight: 800,
        scrollY: 0,
        devicePixelRatio: 1,
        navigator: { onLine: true },
        location: { port: '8000', href: 'http://127.0.0.1:8000/' },
        performance: { now: () => nowMs },
        Date: Object.assign(function(...args) { return new Date(...args); }, {
            now: () => nowMs,
            UTC: Date.UTC
        }),
        Math,
        JSON,
        Set,
        Map,
        Array,
        Object,
        String,
        Number,
        Boolean,
        RegExp,
        Error,
        Promise,
        Float32Array,
        Uint8Array,
        ArrayBuffer,
        AbortController: typeof AbortController !== 'undefined' ? AbortController : class {
            constructor() { this.signal = { aborted: false, addEventListener() {} }; }
            abort() { this.signal.aborted = true; }
        },
        AudioContext: class {
            async decodeAudioData() {
                return {
                    sampleRate: 22050,
                    duration: 180,
                    numberOfChannels: 1,
                    getChannelData: () => new Float32Array(22050 * 2)
                };
            }
            async close() {}
        },
        Worker: class {
            constructor(scriptUrl) {
                this.scriptUrl = scriptUrl;
                this.onmessage = null;
                this.onerror = null;
            }
            postMessage(payload) {
                const { jobId, trackKey } = payload || {};
                const cfg = workerConfig;
                const deliver = () => {
                    if (cfg.failWorker) {
                        if (this.onmessage) {
                            this.onmessage({ data: { jobId, ok: true, result: { bpm: 126, bpm_confidence: 'medium', key1: null, key1_confidence: null, key2: null, key2_confidence: null, waveform: null, analysis_status: 'partial', analysis_error: 'wasm_fallback' } } });
                        }
                        return;
                    }
                    const chosen = (trackKey && cfg.resultsByTrackKey && cfg.resultsByTrackKey[trackKey]) || cfg.defaultResult;
                    if (this.onmessage) {
                        this.onmessage({ data: { jobId, ok: true, result: JSON.parse(JSON.stringify(chosen)) } });
                    }
                };
                if (cfg.delayMs > 0) {
                    windowObj.setTimeout(deliver, cfg.delayMs);
                } else {
                    Promise.resolve().then(deliver);
                }
            }
            terminate() {}
        },
        requestAnimationFrame: (fn) => windowObj.setTimeout(() => fn(nowMs), 16),
        cancelAnimationFrame: (id) => windowObj.clearTimeout(id),
        _intersectionObservers: [],
        _viewportVisibleLimit: 4,
        IntersectionObserver: class {
            constructor(cb, options = {}) {
                this._cb = cb;
                this._options = options;
                this._observed = [];
                this._disconnected = false;
                windowObj._intersectionObservers.push(this);
            }
            observe(el) {
                if (this._disconnected || !el) return;
                this._observed.push(el);
                const idx = this._observed.length - 1;
                if (idx < windowObj._viewportVisibleLimit) {
                    Promise.resolve().then(() => {
                        if (!this._disconnected) {
                            this._cb([{ target: el, isIntersecting: true }]);
                        }
                    });
                }
            }
            unobserve(el) {
                this._observed = this._observed.filter(x => x !== el);
            }
            disconnect() {
                this._disconnected = true;
                this._observed = [];
            }
        },
        parseInt,
        parseFloat,
        isNaN,
        encodeURIComponent,
        URLSearchParams,
        URL,
        console: { log() {}, error() {}, warn() {} },
        alert: (msg) => { windowObj._alerts.push(msg); },
        confirm: (msg) => {
            windowObj._confirms.push(String(msg || ''));
            if (windowObj._confirmQueue.length > 0) {
                return Boolean(windowObj._confirmQueue.shift());
            }
            return true;
        },
        open: (url) => { windowObj._openedUrls.push(url); },
        _alerts: [],
        _confirms: [],
        _confirmQueue: [],
        _openedUrls: [],
        _broadcastMessages: [],
        _broadcastChannels: [],
        BroadcastChannel: class {
            constructor(name) {
                this.name = name;
                this.onmessage = null;
                windowObj._broadcastChannels.push(this);
            }
            postMessage(payload) {
                windowObj._broadcastMessages.push(payload);
            }
            close() {}
        },
        EventSource: class {
            constructor(url) {
                this.url = url;
                this.onmessage = null;
                this.onerror = null;
                this._closed = false;
                Promise.resolve().then(async () => {
                    try {
                        const res = await callPythonFetch(url, { method: 'GET' }, fetchLog);
                        if (this._closed) return;
                        if (!res.ok) {
                            if (this.onerror) await this.onerror(new Error(`HTTP ${res.status}`));
                            return;
                        }
                        const rawText = await res.text();
                        const frames = String(rawText || '').split(/\r?\n\r?\n/);
                        for (const frame of frames) {
                            if (this._closed) break;
                            const dataLines = frame
                                .split(/\r?\n/)
                                .filter(line => line.startsWith('data:'))
                                .map(line => line.slice(5).trimStart());
                            if (dataLines.length > 0 && this.onmessage) {
                                await this.onmessage({ data: dataLines.join('\n') });
                            }
                        }
                    } catch (err) {
                        if (!this._closed && this.onerror) {
                            await this.onerror(err);
                        }
                    }
                });
            }
            close() {
                this._closed = true;
            }
        },
        setTimeout(fn, delay = 0) {
            const id = nextTimerId++;
            timers.set(id, { id, due: nowMs + Math.max(0, Number(delay) || 0), fn });
            return id;
        },
        clearTimeout(id) {
            timers.delete(id);
        },
        setInterval(fn, delay = 1000) {
            const id = nextTimerId++;
            const intervalMs = Math.max(10, Number(delay) || 1000);
            const wrapper = () => {
                if (!timers.has(id)) return;
                fn();
                if (timers.has(id)) {
                    timers.set(id, { id, due: nowMs + intervalMs, fn: wrapper, isInterval: true });
                }
            };
            timers.set(id, { id, due: nowMs + intervalMs, fn: wrapper, isInterval: true });
            return id;
        },
        clearInterval(id) {
            timers.delete(id);
        },
        fetch: (url, opts) => callPythonFetch(url, opts, fetchLog),
        _fetchLog: fetchLog,
        addEventListener(type, fn) {
            if (!winListeners[type]) winListeners[type] = [];
            winListeners[type].push(fn);
        },
        removeEventListener(type, fn) {
            if (!winListeners[type]) return;
            winListeners[type] = winListeners[type].filter(f => f !== fn);
        },
        dispatchEvent(type, extra = {}) {
            let defaultPrevented = false;
            const evt = Object.assign({
                type,
                preventDefault() { defaultPrevented = true; },
                stopPropagation() {}
            }, extra);
            for (const fn of (winListeners[type] || [])) {
                fn(evt);
            }
            return !defaultPrevented;
        }
    };
    windowObj.window = windowObj;
    doc._window = windowObj;

    const context = vm.createContext(windowObj);
    doc._vmContext = context;

    for (const code of scripts) {
        getCompiledScript(code).runInContext(context);
    }

    async function flushMicrotasks(rounds = 8) {
        let idleTicks = 0;
        while (idleTicks < rounds) {
            await new Promise(r => setImmediate(r));
            if (pendingRpcs.size === 0) {
                idleTicks++;
            } else {
                idleTicks = 0;
            }
        }
    }

    async function advanceTime(deltaMs, opts = {}) {
        const trackDuration = opts.trackDuration;
        if (trackDuration !== undefined && audioEl) {
            audioEl.duration = trackDuration;
        }
        const stepMs = 250;
        let remaining = deltaMs;
        while (remaining > 0) {
            const dt = Math.min(stepMs, remaining);
            remaining -= dt;
            nowMs += dt;
            if (audioEl && !audioEl.paused && !audioEl.ended) {
                audioEl.currentTime += (dt / 1000) * (audioEl.playbackRate || 1.0);
                audioEl.dispatchEvent('timeupdate');
            }
            // Run any due timers in chronological order
            while (true) {
                let earliest = null;
                for (const t of timers.values()) {
                    if (t.due <= nowMs && (!earliest || t.due < earliest.due || (t.due === earliest.due && t.id < earliest.id))) {
                        earliest = t;
                    }
                }
                if (!earliest) break;
                if (!earliest.isInterval) {
                    timers.delete(earliest.id);
                }
                earliest.fn();
                await flushMicrotasks(4);
            }
        }
        await flushMicrotasks(8);
    }

    function inspectState() {
        const cards = doc.querySelectorAll('.release-card').map(card => {
            const listenBtn = card.querySelector('button[title*="聽"]');
            const legacyWholeStarBtn = card.querySelector('button[title="切換收藏 (S)"]');
            const coverBadge = card.querySelector('.card-star-badge');
            const trackRows = card.querySelectorAll('.track-item').map((row, rIdx) => {
                const inlineMeta = row.querySelector('.track-inline-meta');
                const trStarBtn = row.querySelector('.card-track-star-btn');
                const trPlBtn = row.querySelector('.card-track-playlist-btn');
                return {
                    origIdx: row.dataset.origTrackIdx !== undefined ? Number(row.dataset.origTrackIdx) : rIdx,
                    text: row.innerText.trim(),
                    inlineMetaText: inlineMeta ? inlineMeta.innerText.trim() : '',
                    isDimmed: row.classList.contains('opacity-60'),
                    isCurrent: row.classList.contains('font-bold') && row.classList.contains('text-bc-400'),
                    isLocked: row.classList.contains('cursor-not-allowed'),
                    hasStarBtn: Boolean(trStarBtn),
                    isStarred: Boolean(trStarBtn && (trStarBtn.dataset.starred === 'true' || trStarBtn.innerText.includes('✓') || trStarBtn.innerText.includes('⭐'))),
                    hasPlaylistBtn: Boolean(trPlBtn),
                    classes: row.className
                };
            });
            const completenessBadge = card.querySelector('[data-completeness-state]');
            const sourceBadge = card.querySelector('.release-source-badge');
            const releaseDateEl = card.querySelector('.release-date-label');
            return {
                id: Number(card.dataset.id),
                releaseDateText: releaseDateEl ? releaseDateEl.innerText.trim() : '',
                releaseSource: sourceBadge ? (sourceBadge.dataset.releaseSource || sourceBadge.innerText.trim()) : '',
                sourceBadgeText: sourceBadge ? sourceBadge.innerText.trim() : '',
                sourceBadgeClasses: sourceBadge ? sourceBadge.className : '',
                isActiveHighlight: card.classList.contains('active-release-card'),
                isSelectedHighlight: card.classList.contains('selected-card'),
                isDimmed: card.classList.contains('opacity-55'),
                isChecked: Boolean(listenBtn && listenBtn.querySelector('path')),
                isStarred: Boolean(coverBadge && !coverBadge.classList.contains('hidden')),
                starBadgeVisible: Boolean(coverBadge && !coverBadge.classList.contains('hidden')),
                starBadgeText: coverBadge ? coverBadge.innerText.trim() : '',
                hasWholeReleaseStarControl: Boolean(legacyWholeStarBtn),
                completenessState: completenessBadge ? (completenessBadge.dataset.completenessState || null) : null,
                completenessText: completenessBadge ? completenessBadge.innerText.trim() : '',
                completenessTitle: completenessBadge ? (completenessBadge.title || '') : '',
                classes: card.className,
                tracks: trackRows
            };
        });

        const dockListenBtn = doc.getElementById('dock-btn-listen');
        const dockStarBtn = doc.getElementById('dock-btn-star');
        const dockTitle = doc.getElementById('dock-title-link');
        const dockArtist = doc.getElementById('dock-artist-link');
        const dockVinyl = doc.getElementById('dock-vinyl-link');
        const dock = doc.getElementById('player-dock');
        const tracklistSection = doc.getElementById('deck-tracklist-section');
        const miniPill = doc.getElementById('deck-mini-pill');
        const miniTime = doc.getElementById('deck-mini-time');
        const miniMeta = doc.getElementById('deck-mini-meta');
        const miniProgressContainer = doc.getElementById('deck-mini-progress-container');
        const miniProgressFill = doc.getElementById('deck-mini-progress-fill');
        const miniHoverTooltip = doc.getElementById('deck-mini-hover-tooltip');
        const fullCard = doc.getElementById('deck-full-card');
        const bpmPanel = doc.getElementById('bpm-panel');
        const bpmTempoTab = doc.getElementById('bpm-tab-tempo');
        const bpmCalibrateTab = doc.getElementById('bpm-tab-calibrate');
        const bpmToggleBtn = doc.getElementById('btn-bpm-toggle');
        const bpmToggleChevron = doc.getElementById('bpm-toggle-chevron');
        const customBpmInput = doc.getElementById('custom-bpm-input');
        const tapTempoLabel = doc.getElementById('tap-tempo-label');
        const keyEditor = doc.getElementById('deck-key-editor');
        const keyLockInput = doc.getElementById('tempo-key-lock');
        const settingsMenu = doc.getElementById('deck-settings-menu');
        const dockBpmText = doc.getElementById('dock-bpm-text');
        const analyzeBtnEl = doc.getElementById('btn-analyze-bpm');
        const analyzeTextEl = doc.getElementById('analyze-text');
        const baseBpmValEl = doc.getElementById('base-bpm-val');
        const deckKey1Text = doc.getElementById('deck-key1-text');
        const deckKey2Text = doc.getElementById('deck-key2-text');
        const deckKey2Btn = doc.getElementById('deck-btn-key2');
        const keyAltSuggestion = doc.getElementById('deck-key-alt-suggestion');
        const deckBpmDot = doc.getElementById('deck-bpm-dot');
        const deckKey1Dot = doc.getElementById('deck-key1-dot');
        const deckKey2Dot = doc.getElementById('deck-key2-dot');
        const deckStage = doc.getElementById('deck-analysis-stage');
        const wfCanvas = doc.getElementById('deck-waveform-canvas');
        const progressBarContainer = doc.getElementById('progress-bar-container');
        const extractLastCanvasOps = (canvas) => {
            if (!canvas || !Array.isArray(canvas._canvasOps) || canvas._canvasOps.length === 0) return [];
            let startIdx = 0;
            for (let i = canvas._canvasOps.length - 1; i >= 0; i--) {
                if (canvas._canvasOps[i][0] === 'clearRect') {
                    startIdx = i + 1;
                    break;
                }
            }
            return canvas._canvasOps.slice(startIdx);
        };
        const extractLastCanvasRects = (canvas) => {
            const rects = [];
            for (const op of extractLastCanvasOps(canvas)) {
                if (op[0] === 'fillRect') {
                    rects.push({ x: op[1], y: op[2], w: op[3], h: op[4], fill: op[5] });
                }
            }
            return rects;
        };
        const deckWfOps = extractLastCanvasOps(wfCanvas);
        const deckWfRects = extractLastCanvasRects(wfCanvas);
        const deckWfPathFills = deckWfOps.filter(op => op[0] === 'fill').map(op => op[1]);
        const fallbackProgress = doc.getElementById('deck-fallback-progress');
        const globalRateLimitBanner = doc.getElementById('global-ratelimit-banner');
        const deckRateLimitBanner = doc.getElementById('deck-ratelimit-banner');
        const rateLimitText = doc.getElementById('global-ratelimit-text');
        const deckSummaryComp = doc.getElementById('deck-release-completeness');
        const starredExportBar = doc.getElementById('starred-export-bar');
        const workspaceContainer = doc.getElementById('workspace-container');
        const timelineSidebar = doc.getElementById('timeline-sidebar');
        const firstCardGrid = doc.querySelector('.release-card-grid');
        const btnViewList = doc.getElementById('btn-view-list');
        const listReleases = doc.querySelectorAll('.release-list-row').map(rowEl => {
            const header = rowEl.querySelector('.release-list-header');
            const expandBtn = rowEl.querySelector('.list-expand-btn');
            const coverPlayIcon = rowEl.querySelector('.list-cover-play-icon');
            const degradedBadge = rowEl.querySelector('.list-degraded-badge');
            const compBadge = rowEl.querySelector('.release-completeness-badge');
            const listStarBadge = rowEl.querySelector('.card-star-badge');
            const listSourceBadge = rowEl.querySelector('.release-source-badge');
            const listDateEl = header ? header.querySelector('.release-date-label') : null;
            const legacyWholeStarBtn = header ? header.querySelector('button[title="切換收藏 (S)"]') : null;
            const trackRows = rowEl.querySelectorAll('.list-track-row').map(row => {
                const bpmEl = row.querySelector('.list-track-bpm');
                const k1El = row.querySelector('.list-track-k1');
                const k2El = row.querySelector('.list-track-k2');
                const wfSlot = row.querySelector('.list-track-waveform-slot');
                const phEl = row.querySelector('.list-waveform-placeholder');
                const wfCanvas = row.querySelector('.list-mini-waveform-canvas');
                const trStarBtn = row.querySelector('.list-track-star-btn');
                const trPlBtn = row.querySelector('.list-track-playlist-btn');
                return {
                    origIdx: Number(row.dataset.origTrackIdx),
                    trackNum: Number(row.dataset.trackNum || 0),
                    text: row.innerText.trim(),
                    bpmText: bpmEl ? bpmEl.innerText.trim() : '',
                    bpmClasses: bpmEl ? bpmEl.className : '',
                    k1Text: k1El ? k1El.innerText.trim() : '',
                    k1Classes: k1El ? k1El.className : '',
                    k1Tooltip: k1El ? (k1El.title || '') : '',
                    k2Text: k2El ? k2El.innerText.trim() : '',
                    hasK2Pill: Boolean(k2El),
                    hasWaveform: Boolean(wfSlot && wfSlot.dataset.hasWaveform === 'true'),
                    placeholderText: phEl ? phEl.innerText.trim() : '',
                    miniWaveformDrawOps: wfCanvas ? wfCanvas._canvasOps.length : 0,
                    miniWaveformFillStyles: Array.from(new Set([
                        ...extractLastCanvasRects(wfCanvas).map(r => r.fill),
                        ...extractLastCanvasOps(wfCanvas).filter(op => op[0] === 'fill').map(op => op[1])
                    ])),
                    hasStarBtn: Boolean(trStarBtn),
                    isStarred: Boolean(trStarBtn && (trStarBtn.dataset.starred === 'true' || trStarBtn.innerText.includes('✓') || trStarBtn.innerText.includes('⭐'))),
                    hasPlaylistBtn: Boolean(trPlBtn),
                    rowClasses: row.className,
                    isCurrent: row.dataset.isCurrent === 'true',
                    isDimmed: row.classList.contains('opacity-60')
                };
            });
            const trackCountEl = header ? header.querySelector('.release-list-track-count') : null;
            const dividerEl = header ? header.querySelector('.release-list-divider') : null;
            const bcLinkEl = header ? header.querySelector('.release-list-bc-link') : null;
            const narrowMetaEl = header ? header.querySelector('.release-list-meta-narrow') : null;
            return {
                id: Number(rowEl.dataset.id),
                releaseDateText: listDateEl ? listDateEl.innerText.trim() : '',
                expandBtnClasses: expandBtn ? expandBtn.className : '',
                releaseSource: listSourceBadge ? (listSourceBadge.dataset.releaseSource || listSourceBadge.innerText.trim()) : '',
                sourceBadgeText: listSourceBadge ? listSourceBadge.innerText.trim() : '',
                sourceBadgeClasses: listSourceBadge ? listSourceBadge.className : '',
                trackCountText: trackCountEl ? trackCountEl.innerText.trim() : '',
                hasVerticalDivider: Boolean(dividerEl),
                bandcampHref: bcLinkEl ? String(bcLinkEl.href || '') : '',
                bandcampHasLogoSvg: Boolean(bcLinkEl && bcLinkEl.querySelector('svg')),
                narrowMetaText: narrowMetaEl ? narrowMetaEl.innerText.trim() : '',
                isActiveHighlight: rowEl.classList.contains('active-release-card'),
                isSelectedHighlight: rowEl.classList.contains('selected-card'),
                isExpandable: Boolean(header && header.dataset.expandable === 'true'),
                isExpanded: Boolean(header && header.dataset.expanded === 'true'),
                hasExpandButton: Boolean(expandBtn),
                coverPlayIcon: coverPlayIcon ? coverPlayIcon.innerText.trim() : '',
                hasDegradedBadge: Boolean(degradedBadge),
                starBadgeVisible: Boolean(listStarBadge && !listStarBadge.classList.contains('hidden')),
                starBadgeText: listStarBadge ? listStarBadge.innerText.trim() : '',
                hasWholeReleaseStarControl: Boolean(legacyWholeStarBtn),
                completenessState: compBadge ? (compBadge.dataset.completenessState || null) : null,
                completenessText: compBadge ? compBadge.innerText.trim() : '',
                completenessTitle: compBadge ? (compBadge.title || '') : '',
                headerText: header ? header.innerText.trim() : '',
                tracks: trackRows
            };
        });
        const weekExpandButtons = {};
        doc.querySelectorAll('[data-week-toggle-expand]').forEach(btn => {
            weekExpandButtons[btn.dataset.weekToggleExpand] = btn.innerText.trim();
        });
        const timelineWeeksEl = doc.getElementById('timeline-weeks');
        const sidebarWeekItems = timelineWeeksEl ? timelineWeeksEl.querySelectorAll('a').map(a => {
            const codeEl = a.querySelector('.timeline-week-code');
            const datesEl = a.querySelector('.timeline-week-dates');
            const countEl = a.querySelector('.timeline-week-count');
            return {
                week: a.dataset.weekLink || (a.href ? a.href.replace(/^#week-/, '') : ''),
                href: a.href || '',
                title: a.title || '',
                codeText: codeEl ? codeEl.innerText.trim() : '',
                datesText: datesEl ? datesEl.innerText.trim() : '',
                countText: countEl ? countEl.innerText.trim() : '',
                hasTruncate: Boolean(a.querySelector('.truncate')),
                isTwoLine: Boolean(codeEl && datesEl),
                datesClasses: datesEl ? datesEl.className : '',
                countClasses: countEl ? countEl.className : '',
                ariaCurrent: a.getAttribute('aria-current') || '',
                isActiveWeek: a.dataset.activeWeek === 'true',
                classes: a.className
            };
        }) : [];
        const weekHeaders = doc.querySelectorAll('section').filter(s => s.id && s.id.startsWith('week-')).map(sec => {
            const hdr = sec.children[0] || null;
            const dateSpan = hdr ? hdr.querySelector('.week-header-dates') : null;
            return {
                week: sec.id.replace(/^week-/, ''),
                sectionClasses: sec.className,
                headerClasses: hdr ? hdr.className : '',
                dateSpanText: dateSpan ? dateSpan.innerText.trim() : '',
                dateSpanClasses: dateSpan ? dateSpan.className : ''
            };
        });
        const drawerTrackList = doc.getElementById('drawer-track-list');
        const multiTrackDrawer = doc.getElementById('multi-track-drawer');
        const deckTrackHeaderEl = multiTrackDrawer && multiTrackDrawer.children[0] ? multiTrackDrawer.children[0] : null;
        const deckTrackHeaderText = deckTrackHeaderEl ? deckTrackHeaderEl.innerText.trim() : '';
        const deckTrackHeaderClasses = deckTrackHeaderEl ? deckTrackHeaderEl.className : '';
        const deckSortNumBtn = doc.getElementById('deck-sort-num');
        const deckSortKeyBtn = doc.getElementById('deck-sort-key1');
        const deckSortBpmBtn = doc.getElementById('deck-sort-bpm');
        const deckSortDisabled = {
            num: Boolean(deckSortNumBtn && deckSortNumBtn.disabled),
            key1: Boolean(deckSortKeyBtn && deckSortKeyBtn.disabled),
            bpm: Boolean(deckSortBpmBtn && deckSortBpmBtn.disabled)
        };
        const deckTrackRows = drawerTrackList ? drawerTrackList.querySelectorAll('[data-track-completeness][data-orig-track-idx]').map(row => {
            const keyCell = row.querySelector('.deck-track-key');
            const starBtn = row.querySelector('.deck-track-star-btn');
            const plBtn = row.querySelector('.deck-track-playlist-btn');
            const bcLink = row.querySelector('.deck-track-bc-link');
            const retryBtn = row.querySelector('[data-retry-track-idx]');
            const durCell = row.querySelector('.deck-track-duration');
            const greenDot = row.querySelector('.bg-emerald-400');
            const playIcon = row.querySelector('.deck-track-playing-icon');
            return {
                origIdx: Number(row.dataset.origTrackIdx),
                completeness: row.dataset.trackCompleteness || null,
                isQueued: row.dataset.trackQueued === 'true',
                rowClasses: row.className,
                keyText: keyCell ? keyCell.innerText.trim() : '',
                keyTooltip: keyCell ? (keyCell.title || '') : '',
                hasKeyLockBadge: Boolean(row.querySelector('[data-lock-kind="key"]')),
                hasBpmLockBadge: Boolean(row.querySelector('[data-lock-kind="bpm"]')),
                hasGreenDot: Boolean(greenDot),
                hasPlayIcon: Boolean(playIcon),
                hasRetryBtn: Boolean(retryBtn),
                retryBtnText: retryBtn ? retryBtn.innerText.trim() : '',
                durationText: durCell ? durCell.innerText.trim() : '',
                hasStarBtn: Boolean(starBtn),
                isStarred: Boolean(starBtn && (starBtn.dataset.starred === 'true' || starBtn.innerText.includes('✓') || starBtn.innerText.includes('⭐'))),
                hasPlaylistBtn: Boolean(plBtn),
                bcLinkHref: bcLink ? String(bcLink.href || '') : '',
                bcLinkDirectTrack: Boolean(bcLink && bcLink.dataset.directTrackUrl === 'true'),
                text: row.innerText.trim()
            };
        }) : [];
        const pitchSlider = doc.getElementById('bpm-pitch-slider');
        const dockRect = dock ? dock.getBoundingClientRect() : null;

        function isNodeVisiblyShown(node) {
            let cur = node;
            while (cur && cur.tagName) {
                if (cur.classList && cur.classList.contains('hidden')) return false;
                cur = cur.parentNode;
            }
            return Boolean(node);
        }

        function isNodeConnected(target) {
            const walk = (node) => {
                if (node === target) return true;
                for (const c of node.children || []) {
                    if (walk(c)) return true;
                }
                return false;
            };
            return walk(doc.body);
        }

        const scrollLog = doc._scrollEntries.map(entry => ({
            id: entry.id,
            isSidebarWeek: Boolean(entry.isSidebarWeek),
            opts: entry.opts,
            isConnected: isNodeConnected(entry.element)
        }));
        const activeSidebarWeeks = sidebarWeekItems.filter(w => w.isActiveWeek).map(w => w.week);
        const topHeaderEl = doc.querySelector('header');
        const topBannersStackEl = doc.getElementById('top-banners-stack');

        const localStorageSnapshot = {};
        for (const [k, v] of storageMap.entries()) {
            localStorageSnapshot[k] = v;
        }
        const hudTextEl = doc.getElementById('hud-text');
        const btnViewCard = doc.getElementById('btn-view-card');
        const sourceFilterSelect = doc.getElementById('source-filter-select');
        const settingsModal = doc.getElementById('settings-modal');
        const bcAuthBadge = doc.getElementById('bc-auth-status-badge');
        const bcAuthFeedback = doc.getElementById('bc-auth-feedback');
        const backfillDatesFeedback = doc.getElementById('backfill-dates-feedback');
        const backfillDatesBtn = doc.getElementById('btn-backfill-release-dates');
        const backfillDatesProgressWrap = doc.getElementById('backfill-dates-progress-wrap');
        const backfillDatesProgressBar = doc.getElementById('backfill-dates-progress-bar');
        const bcCookieInput = doc.getElementById('bc-cookie-input');
        const bcConnectForm = doc.getElementById('bc-connect-form');
        const bcDisconnectRow = doc.getElementById('bc-disconnect-row');
        const syncToastBanner = doc.getElementById('sync-toast-banner');
        const syncToastMsg = doc.getElementById('sync-toast-message');
        const syncToastActionBtn = doc.getElementById('sync-toast-action-btn');
        const syncBtn = doc.getElementById('sync-btn');
        const syncBtnText = doc.getElementById('sync-text');
        const syncPopover = doc.getElementById('sync-popover');
        const syncMailChk = doc.getElementById('sync-source-mail');
        const syncFeedChk = doc.getElementById('sync-source-feed');
        const syncMailStatus = doc.getElementById('sync-mail-status');
        const syncFeedStatus = doc.getElementById('sync-feed-status');
        const syncLimitSelect = doc.getElementById('sync-limit-select');
        const syncSubmitBtn = doc.getElementById('sync-submit-btn');
        const syncUnconnectedNotice = doc.getElementById('sync-unconnected-notice');
        const bcFeedStartInput = doc.getElementById('bc-feed-start-date');
        const bcFeedEndInput = doc.getElementById('bc-feed-end-date');
        const bcFeedRangeFeedback = doc.getElementById('bc-feed-range-feedback');
        const feedCalendarPanel = doc.getElementById('bc-feed-calendar-panel');
        const progressOverviewStatsEl = doc.getElementById('stats-pct');
        const feedFilterOption = sourceFilterSelect ? sourceFilterSelect.querySelector('option[value="feed"]') : null;
        const dockPlaylistBtn = doc.getElementById('dock-btn-playlist');
        const playlistPopup = doc.getElementById('playlist-add-popup');
        const playlistPopupTitleEl = doc.getElementById('playlist-add-title');
        const playlistPopupTrackLabel = doc.getElementById('playlist-add-track-label');
        const playlistPopupFeedback = doc.getElementById('playlist-add-feedback');
        const playlistPopupList = doc.getElementById('playlist-add-list');
        const playlistPopupCreateInput = doc.getElementById('playlist-add-create-input');
        const playlistPopupDoneBtn = doc.getElementById('playlist-add-done-btn');
        const playlistPopupUnstarBtn = doc.getElementById('playlist-add-unstar-btn');
        const playlistPopupInlineCreateWrap = doc.getElementById('playlist-add-inline-create-wrap');
        const playlistPopupSearchCreateBtn = doc.getElementById('playlist-add-search-create-btn');
        const playlistPopupItems = playlistPopupList ? playlistPopupList.querySelectorAll('[data-playlist-id]').map(btn => ({
            id: Number(btn.dataset.playlistId),
            isSystem: btn.dataset.isSystem === 'true',
            checkState: btn.dataset.checkState || (btn.dataset.alreadyAdded === 'true' ? 'checked' : 'unchecked'),
            alreadyAdded: btn.dataset.alreadyAdded === 'true' || btn.dataset.checkState === 'checked',
            text: btn.innerText.trim()
        })) : [];
        const viewModeSwitcher = doc.getElementById('view-mode-switcher');
        const sidebarPlaylistsPanel = doc.getElementById('sidebar-playlists-panel');
        const mobilePlaylistsBar = doc.getElementById('mobile-playlists-bar');
        const timelineWeeksScroll = doc.getElementById('timeline-weeks-scroll');
        const sidebarPlaylistsList = doc.getElementById('sidebar-playlists-list');
        const sidebarPlaylistItems = sidebarPlaylistsList ? sidebarPlaylistsList.querySelectorAll('[data-nav-playlist-id]').map(el => {
            const container = el.closest('.sidebar-playlist-row') || el.parentNode;
            return {
                id: Number(el.dataset.navPlaylistId),
                isSystem: Boolean(container && container.dataset.isSystem === 'true'),
                isActive: el.dataset.activePlaylist === 'true',
                hasRenameBtn: Boolean(container && container.querySelector('[data-rename-playlist-id]')),
                hasDeleteBtn: Boolean(container && container.querySelector('[data-delete-playlist-id]')),
                title: el.title || (container ? (container.title || '') : ''),
                ariaLabel: el.getAttribute('aria-label') || (container ? (container.getAttribute('aria-label') || '') : ''),
                hasInboxEmoji: Boolean(container && container.innerText.includes('📥')),
                text: el.innerText.trim()
            };
        }) : [];
        const sidebarExportBtnEl = doc.getElementById('btn-sidebar-export-playlists');
        const mobileExportBtnEl = doc.getElementById('btn-mobile-export-playlists');
        const exportModalHeadingEl = doc.querySelector('#playlist-export-modal h3');
        const sidebarExportBtn = sidebarExportBtnEl ? {
            hasSvg: Boolean(sidebarExportBtnEl.querySelector('svg')),
            hasInboxEmoji: sidebarExportBtnEl.innerText.includes('📥'),
            text: sidebarExportBtnEl.innerText.trim(),
            title: sidebarExportBtnEl.title || '',
            ariaLabel: sidebarExportBtnEl.getAttribute('aria-label') || ''
        } : null;
        const mobileExportBtn = mobileExportBtnEl ? {
            hasSvg: Boolean(mobileExportBtnEl.querySelector('svg')),
            hasInboxEmoji: mobileExportBtnEl.innerText.includes('📥'),
            text: mobileExportBtnEl.innerText.trim(),
            title: mobileExportBtnEl.title || '',
            ariaLabel: mobileExportBtnEl.getAttribute('aria-label') || ''
        } : null;
        const exportModalHeading = exportModalHeadingEl ? {
            hasSvg: Boolean(exportModalHeadingEl.querySelector('svg')),
            hasInboxEmoji: exportModalHeadingEl.innerText.includes('📥'),
            text: exportModalHeadingEl.innerText.trim()
        } : null;
        const listColumnHeaders = doc.querySelectorAll('.release-list-col-header').map(el => ({
            classes: el.className,
            text: el.innerText.trim()
        }));
        const mobilePlaylistsChips = doc.getElementById('mobile-playlists-chips');
        const mobilePlaylistItems = mobilePlaylistsChips ? mobilePlaylistsChips.querySelectorAll('[data-mobile-playlist-id]').map(el => ({
            id: Number(el.dataset.mobilePlaylistId),
            hasRenameBtn: Boolean(el.querySelector('[data-mobile-rename-playlist-id]')),
            hasDeleteBtn: Boolean(el.querySelector('[data-mobile-delete-playlist-id]')),
            text: el.innerText.trim()
        })) : [];
        const playlistNameModal = doc.getElementById('playlist-name-modal');
        const playlistNameFeedback = doc.getElementById('playlist-name-feedback');
        const playlistViewHeader = doc.getElementById('playlist-view-header');
        const playlistViewTitle = doc.getElementById('playlist-view-title');
        const playlistHeaderRenameBtn = doc.getElementById('btn-playlist-header-rename');
        const playlistHeaderDeleteBtn = doc.getElementById('btn-playlist-header-delete');
        const playlistExportModal = doc.getElementById('playlist-export-modal');
        const playlistExportConfirmBtn = doc.getElementById('btn-export-confirm');
        const playlistExportList = doc.getElementById('playlist-export-list');
        const exportModalItems = playlistExportList ? playlistExportList.querySelectorAll('[data-export-playlist-id]').map(lbl => {
            const chk = lbl.querySelector('[data-export-checkbox-id]');
            return {
                id: Number(lbl.dataset.exportPlaylistId),
                checked: Boolean(chk && chk.checked),
                text: lbl.innerText.trim()
            };
        }) : [];
        const mainContentEl = doc.getElementById('main-content');
        const favoritesHasListenedToggle = Boolean(mainContentEl && mainContentEl.querySelector('button[title*="聽"]'));
        const playlistTrackRows = doc.querySelectorAll('.playlist-track-row').map(row => {
            const upBtn = row.querySelector('.playlist-move-up-btn');
            const downBtn = row.querySelector('.playlist-move-down-btn');
            const dragHandle = row.querySelector('.playlist-drag-handle');
            const addedDateEl = row.querySelector('.playlist-added-date');
            const removeBtn = row.querySelector('.playlist-remove-item-btn');
            const srcBadge = row.querySelector('.release-source-badge');
            const wfCanvas = row.querySelector('.list-mini-waveform-canvas');
            const k1El = row.querySelector('.list-track-k1');
            const playIconEl = row.querySelector('.playlist-row-play-icon');
            return {
                itemId: Number(row.dataset.itemId),
                position: Number(row.dataset.position),
                releaseId: Number(row.dataset.releaseId),
                trackIndex: Number(row.dataset.origTrackIdx),
                playable: row.dataset.playable === 'true',
                isCurrent: row.dataset.isCurrent === 'true',
                playIcon: playIconEl ? playIconEl.innerText.trim() : '',
                k1Text: k1El ? k1El.innerText.trim() : '',
                addedDateText: addedDateEl ? addedDateEl.innerText.trim() : '',
                hasDragHandle: Boolean(dragHandle),
                hasMoveUpBtn: Boolean(upBtn),
                hasMoveDownBtn: Boolean(downBtn),
                miniWaveformDrawOps: wfCanvas ? wfCanvas._canvasOps.length : 0,
                text: row.innerText.trim(),
                source: srcBadge ? (srcBadge.dataset.releaseSource || srcBadge.innerText.trim()) : '',
                moveUpDisabled: Boolean(upBtn && upBtn.disabled),
                moveDownDisabled: Boolean(downBtn && downBtn.disabled),
                hasRemoveBtn: Boolean(removeBtn),
                hasAssignClipboardBtn: Boolean(row.querySelector('.playlist-assign-btn')),
                hasStarPopoverBtn: Boolean(row.querySelector('.playlist-track-star-btn'))
            };
        });
        const sidebarAllStarredCountEl = doc.getElementById('sidebar-all-starred-count');
        const playlistEmptyState = doc.getElementById('playlist-empty-state');

        const drawerReleaseTitleEl = doc.getElementById('drawer-release-title');
        const dockCoverLinkEl = doc.getElementById('dock-cover-link');
        const reanalyzeKeyBtnEl = doc.getElementById('btn-reanalyze-key');
        const keyReanalyzeFeedbackEl = doc.getElementById('deck-key-reanalyze-feedback');
        const deckPlaylistBadgeEl = doc.getElementById('deck-playlist-badge');
        const settingsExportBtnEl = doc.getElementById('btn-settings-export-csv');
        const starredExportTargetEl = doc.getElementById('starred-export-target');
        const starredExportBtnEl = doc.getElementById('btn-starred-export-csv');
        const starredExportTargetOptions = starredExportTargetEl ? starredExportTargetEl.querySelectorAll('option').map(o => ({
            value: String(o.value || ''),
            text: o.innerText.trim()
        })) : [];
        const deckQueueRows = drawerTrackList ? drawerTrackList.querySelectorAll('[data-queue-item-id]').map(row => {
            const starBtn = row.querySelector('.deck-track-star-btn');
            const retryBtn = row.querySelector('[data-retry-track-idx]');
            const durCell = row.querySelector('.deck-track-duration');
            return {
                itemId: Number(row.dataset.queueItemId),
                releaseId: Number(row.dataset.releaseId),
                trackIndex: Number(row.dataset.origTrackIdx),
                isCurrent: row.dataset.queueCurrent === 'true',
                rowClasses: row.className,
                hasKeyLockBadge: Boolean(row.querySelector('[data-lock-kind="key"]')),
                hasBpmLockBadge: Boolean(row.querySelector('[data-lock-kind="bpm"]')),
                hasRetryBtn: Boolean(retryBtn),
                retryBtnText: retryBtn ? retryBtn.innerText.trim() : '',
                durationText: durCell ? durCell.innerText.trim() : '',
                playlistCount: starBtn ? Number(starBtn.dataset.customPlaylistCount || 0) : 0,
                text: row.innerText.trim()
            };
        }) : [];

        return {
            deckPlaylistBadgeVisible: Boolean(deckPlaylistBadgeEl && !deckPlaylistBadgeEl.classList.contains('hidden')),
            deckPlaylistBadgeText: deckPlaylistBadgeEl ? deckPlaylistBadgeEl.innerText.trim() : '',
            hasSettingsExportBtn: Boolean(settingsExportBtnEl),
            starredExportTargetValue: starredExportTargetEl ? String(starredExportTargetEl.value || '') : '',
            starredExportTargetOptions,
            starredExportBtnDisabled: Boolean(starredExportBtnEl && starredExportBtnEl.disabled),
            drawerTitleText: drawerReleaseTitleEl ? drawerReleaseTitleEl.innerText.trim() : '',
            hasDrawerReleaseTitle: Boolean(drawerReleaseTitleEl),
            dockCoverHref: dockCoverLinkEl ? String(dockCoverLinkEl.href || '') : '',
            deckFocused: Boolean(dock && dock.classList.contains('deck-focused') && dock.dataset.deckFocused === 'true'),
            reanalyzeKeyBtnDisabled: Boolean(reanalyzeKeyBtnEl && reanalyzeKeyBtnEl.disabled),
            keyReanalyzeFeedback: (keyReanalyzeFeedbackEl && !keyReanalyzeFeedbackEl.classList.contains('hidden')) ? keyReanalyzeFeedbackEl.innerText.trim() : '',
            deckQueueRows,
            viewModeSwitcherVisible: Boolean(viewModeSwitcher && !viewModeSwitcher.classList.contains('hidden')),
            sidebarPlaylistsPanelVisible: Boolean(sidebarPlaylistsPanel && !sidebarPlaylistsPanel.classList.contains('hidden')),
            mobilePlaylistsBarVisible: Boolean(mobilePlaylistsBar && !mobilePlaylistsBar.classList.contains('hidden')),
            timelineWeeksVisible: Boolean(timelineWeeksScroll && !timelineWeeksScroll.classList.contains('hidden')),
            sidebarPlaylistItems,
            mobilePlaylistItems,
            playlistNameModalOpen: Boolean(playlistNameModal && !playlistNameModal.classList.contains('hidden')),
            playlistNameFeedback: (playlistNameFeedback && !playlistNameFeedback.classList.contains('hidden')) ? playlistNameFeedback.innerText.trim() : '',
            playlistViewActive: Boolean(playlistViewHeader),
            playlistViewTitle: playlistViewTitle ? playlistViewTitle.innerText.trim() : '',
            playlistHeaderHasRenameBtn: Boolean(playlistHeaderRenameBtn),
            playlistHeaderHasDeleteBtn: Boolean(playlistHeaderDeleteBtn),
            hasStarredExportBar: Boolean(starredExportBar),
            favoritesHasListenedToggle,
            exportModalOpen: Boolean(playlistExportModal && !playlistExportModal.classList.contains('hidden')),
            exportModalItems,
            exportConfirmDisabled: Boolean(playlistExportConfirmBtn && playlistExportConfirmBtn.disabled),
            sidebarExportBtn,
            mobileExportBtn,
            exportModalHeading,
            exportModalConfirmHasSvg: Boolean(playlistExportConfirmBtn && playlistExportConfirmBtn.querySelector('svg')),
            listColumnHeaders,
            sidebarAllStarredCount: sidebarAllStarredCountEl ? Number(sidebarAllStarredCountEl.innerText.trim() || 0) : 0,
            playlistTrackRows,
            playlistEmptyStateText: playlistEmptyState ? playlistEmptyState.innerText.trim() : '',
            dockHasPlaylistBtn: Boolean(dockPlaylistBtn),
            dockPlaylistCount: dockStarBtn ? Number(dockStarBtn.dataset.customPlaylistCount || 0) : 0,
            playlistPopupOpen: Boolean(playlistPopup && !playlistPopup.classList.contains('hidden')),
            playlistPopupMode: playlistPopup ? (playlistPopup.dataset.popoverMode || 'track') : 'track',
            playlistPopupTitle: playlistPopupTitleEl ? playlistPopupTitleEl.innerText.trim() : '',
            playlistPopupTrackLabel: playlistPopupTrackLabel ? playlistPopupTrackLabel.innerText.trim() : '',
            playlistPopupFeedback: (playlistPopupFeedback && !playlistPopupFeedback.classList.contains('hidden')) ? playlistPopupFeedback.innerText.trim() : '',
            playlistPopupEmptyText: playlistPopupList ? playlistPopupList.innerText.trim() : '',
            playlistPopupItems,
            playlistPopupCreateInputValue: playlistPopupCreateInput ? String(playlistPopupCreateInput.value || '') : '',
            playlistPopupDoneDisabled: Boolean(playlistPopupDoneBtn && playlistPopupDoneBtn.disabled),
            playlistPopupUnstarVisible: Boolean(playlistPopupUnstarBtn && !playlistPopupUnstarBtn.classList.contains('hidden')),
            playlistPopupInlineCreateOpen: Boolean(playlistPopupInlineCreateWrap && !playlistPopupInlineCreateWrap.classList.contains('hidden')),
            playlistPopupSearchCreateVisible: Boolean(playlistPopupSearchCreateBtn && !playlistPopupSearchCreateBtn.classList.contains('hidden')),
            playlistPopupSearchCreateText: playlistPopupSearchCreateBtn ? playlistPopupSearchCreateBtn.innerText.trim() : '',
            playlistPopupHasBackdrop: Boolean(playlistPopup && playlistPopup.classList.contains('inset-0')),
            dockStarState: dockStarBtn ? (dockStarBtn.dataset.starState || (dockStarBtn.dataset.starred === 'true' ? 'all' : 'none')) : 'none',
            dockStarDisabled: Boolean(dockStarBtn && dockStarBtn.disabled),
            dockStarText: dockStarBtn ? dockStarBtn.innerText.trim() : '',
            confirms: windowObj._confirms.slice(),
            broadcastMessages: windowObj._broadcastMessages.slice(),
            hudText: hudTextEl ? hudTextEl.innerText.trim() : '',
            sourceFilterValue: sourceFilterSelect ? String(sourceFilterSelect.value || 'all') : '',
            sourceFilterFeedOptionText: feedFilterOption ? feedFilterOption.innerText.trim() : '',
            settingsModalOpen: Boolean(settingsModal && !settingsModal.classList.contains('hidden')),
            bcAuthBadgeText: bcAuthBadge ? bcAuthBadge.innerText.trim() : '',
            bcAuthFeedbackText: bcAuthFeedback ? bcAuthFeedback.innerText.trim() : '',
            backfillDatesFeedbackText: (backfillDatesFeedback && !backfillDatesFeedback.classList.contains('hidden')) ? backfillDatesFeedback.innerText.trim() : '',
            backfillDatesProgressVisible: Boolean(backfillDatesProgressWrap && !backfillDatesProgressWrap.classList.contains('hidden')),
            backfillDatesProgressWidth: backfillDatesProgressBar ? String(backfillDatesProgressBar.style.width || '') : '',
            backfillDatesBtnDisabled: Boolean(backfillDatesBtn && backfillDatesBtn.disabled),
            bcCookieInputValue: bcCookieInput ? String(bcCookieInput.value || '') : '',
            bcCookieInputType: bcCookieInput ? String(bcCookieInput.attributes.type || '') : '',
            bcConnectFormVisible: Boolean(bcConnectForm && !bcConnectForm.classList.contains('hidden')),
            bcDisconnectVisible: Boolean(bcDisconnectRow && !bcDisconnectRow.classList.contains('hidden')),
            syncPopoverOpen: Boolean(syncPopover && !syncPopover.classList.contains('hidden')),
            syncBtnDisabled: Boolean(syncBtn && syncBtn.disabled),
            syncMailChecked: Boolean(syncMailChk && syncMailChk.checked),
            syncMailDisabled: Boolean(syncMailChk && syncMailChk.disabled),
            syncMailStatusText: syncMailStatus ? syncMailStatus.innerText.trim() : '',
            syncFeedChecked: Boolean(syncFeedChk && syncFeedChk.checked),
            syncFeedDisabled: Boolean(syncFeedChk && syncFeedChk.disabled),
            syncFeedStatusText: syncFeedStatus ? syncFeedStatus.innerText.trim() : '',
            syncLimitValue: syncLimitSelect ? String(syncLimitSelect.value || '') : '',
            syncLimitDisabled: Boolean(syncLimitSelect && syncLimitSelect.disabled),
            syncSubmitDisabled: Boolean(syncSubmitBtn && syncSubmitBtn.disabled),
            syncUnconnectedNoticeVisible: Boolean(syncUnconnectedNotice && !syncUnconnectedNotice.classList.contains('hidden')),
            bcFeedStartDate: bcFeedStartInput ? String(bcFeedStartInput.value || '') : '',
            bcFeedEndDate: bcFeedEndInput ? String(bcFeedEndInput.value || '') : '',
            bcFeedStartDisabled: Boolean(bcFeedStartInput && bcFeedStartInput.disabled),
            bcFeedEndDisabled: Boolean(bcFeedEndInput && bcFeedEndInput.disabled),
            bcFeedRangeFeedbackText: bcFeedRangeFeedback ? bcFeedRangeFeedback.innerText.trim() : '',
            feedCalendarOpen: Boolean(feedCalendarPanel && !feedCalendarPanel.classList.contains('hidden')),
            hasProgressOverviewCard: Boolean(progressOverviewStatsEl),
            syncToastVisible: isNodeVisiblyShown(syncToastBanner),
            syncToastText: syncToastMsg ? syncToastMsg.innerText.trim() : '',
            syncToastActionText: syncToastActionBtn ? syncToastActionBtn.innerText.trim() : '',
            syncBtnText: syncBtnText ? syncBtnText.innerText.trim() : '',
            alerts: windowObj._alerts.slice(),
            viewCardBtnText: btnViewCard ? btnViewCard.innerText.trim() : '',
            viewCardBtnTitle: btnViewCard ? (btnViewCard.title || '') : '',
            audioSrc: audioEl ? audioEl.src : '',
            audioPaused: audioEl ? audioEl.paused : true,
            audioCurrentTime: audioEl ? audioEl.currentTime : 0,
            audioPlaybackRate: audioEl ? audioEl.playbackRate : 1.0,
            audioPreservesPitch: audioEl ? audioEl.preservesPitch : true,
            dockOpen: Boolean(dock && dock.classList.contains('translate-y-0') && !dock.classList.contains('hidden')),
            dockClasses: dock ? dock.className : '',
            deckMode: dock ? (dock.dataset.deckMode || 'full') : 'full',
            deckTheme: dock ? (dock.dataset.deckTheme || 'dark') : 'dark',
            deckPosition: dockRect ? { left: dockRect.left, top: dockRect.top, width: dockRect.width, height: dockRect.height } : null,
            deckTracklistVisible: Boolean(tracklistSection && !tracklistSection.classList.contains('hidden') && (!fullCard || !fullCard.classList.contains('hidden'))),
            deckMiniPillVisible: Boolean(miniPill && !miniPill.classList.contains('hidden')),
            miniTimeText: miniTime ? miniTime.innerText.trim() : '',
            miniMetaText: miniMeta ? miniMeta.innerText.trim() : '',
            miniProgressFillWidth: miniProgressFill ? (miniProgressFill.style.width || '') : '',
            miniProgressNoDrag: Boolean(miniProgressContainer && miniProgressContainer.dataset.noDrag !== undefined),
            miniHoverTooltipVisible: Boolean(miniHoverTooltip && !miniHoverTooltip.classList.contains('hidden')),
            miniHoverTooltipText: miniHoverTooltip ? miniHoverTooltip.innerText.trim() : '',
            miniHoverTooltipPlacement: miniHoverTooltip ? (miniHoverTooltip.dataset.tooltipPlacement || 'top') : 'top',
            deckSettingsOpen: Boolean(settingsMenu && !settingsMenu.classList.contains('hidden')),
            bpmPanelOpen: Boolean(bpmPanel && !bpmPanel.classList.contains('hidden')),
            bpmPanelActiveTab: bpmPanel ? (bpmPanel.dataset.activeTab || '') : '',
            bpmTempoTabVisible: Boolean(bpmPanel && !bpmPanel.classList.contains('hidden') && bpmTempoTab && !bpmTempoTab.classList.contains('hidden')),
            bpmCalibrateTabVisible: Boolean(bpmPanel && !bpmPanel.classList.contains('hidden') && bpmCalibrateTab && !bpmCalibrateTab.classList.contains('hidden')),
            hasStandaloneTempoBtn: Boolean(doc.getElementById('deck-btn-tempo')),
            hasLegacyTempoDrawer: Boolean(doc.getElementById('tempo-adjust-drawer')),
            hasLegacySaveStagedBtn: Boolean(doc.getElementById('btn-save-staged-bpm')),
            bpmToggleChevron: bpmToggleChevron ? bpmToggleChevron.innerText.trim() : '',
            bpmToggleTooltip: bpmToggleBtn ? (bpmToggleBtn.title || '') : '',
            dockBpmPitched: Boolean(dockBpmText && dockBpmText.dataset.pitched === 'true'),
            customBpmInputValue: customBpmInput ? String(customBpmInput.value || '') : '',
            tapTempoLabel: tapTempoLabel ? tapTempoLabel.innerText.trim() : '',
            keyEditorOpen: Boolean(keyEditor && !keyEditor.classList.contains('hidden')),
            keyLock: Boolean(keyLockInput ? keyLockInput.checked : (audioEl ? audioEl.preservesPitch : true)),
            tempoRange: dock ? (dock.dataset.tempoRange || 'standard') : 'standard',
            pitchSliderMin: pitchSlider ? parseFloat(pitchSlider.attributes.min || pitchSlider.min || '0.8') : 0.8,
            pitchSliderMax: pitchSlider ? parseFloat(pitchSlider.attributes.max || pitchSlider.max || '1.2') : 1.2,
            dockBpmText: dockBpmText ? dockBpmText.innerText : '',
            analyzeBtnText: analyzeTextEl ? analyzeTextEl.innerText.trim() : '',
            analyzeBtnTooltip: analyzeBtnEl ? (analyzeBtnEl.title || '') : '',
            baseBpmText: baseBpmValEl ? baseBpmValEl.innerText.trim() : '',
            deckKey1Text: deckKey1Text ? deckKey1Text.innerText : '',
            deckKey1Tooltip: deckKey1Text && deckKey1Text.parentNode ? (deckKey1Text.parentNode.title || '') : '',
            deckKey2Text: deckKey2Text ? deckKey2Text.innerText : '',
            deckKey2BtnText: deckKey2Btn ? deckKey2Btn.innerText.trim() : '',
            deckKey2Visible: Boolean(deckKey2Btn && !deckKey2Btn.classList.contains('hidden')),
            deckKey2HasDot: Boolean(deckKey2Dot),
            deckKey2Tooltip: deckKey2Btn ? (deckKey2Btn.title || '') : '',
            keyEditorAltVisible: Boolean(keyAltSuggestion && !keyAltSuggestion.classList.contains('hidden')),
            keyEditorAltText: keyAltSuggestion ? keyAltSuggestion.innerText.trim() : '',
            deckTrackHeaderText,
            deckBpmDotClass: deckBpmDot ? deckBpmDot.className : '',
            deckKey1DotClass: deckKey1Dot ? deckKey1Dot.className : '',
            deckKey2DotClass: deckKey2Dot ? deckKey2Dot.className : '',
            deckStageVisible: Boolean(deckStage && !deckStage.classList.contains('hidden')),
            deckStageText: deckStage ? deckStage.innerText : '',
            waveformCanvasVisible: Boolean(wfCanvas && !wfCanvas.classList.contains('hidden')),
            waveformDrawOps: wfCanvas ? wfCanvas._canvasOps.length : 0,
            waveformFillStyles: Array.from(new Set([...deckWfRects.map(r => r.fill), ...deckWfPathFills])),
            waveformPathFills: deckWfPathFills,
            waveformRects: deckWfRects,
            deckWaveformTooltip: progressBarContainer ? (progressBarContainer.title || '') : '',
            fallbackProgressVisible: Boolean(fallbackProgress && !fallbackProgress.classList.contains('hidden')),
            rateLimitBannerVisible: isNodeVisiblyShown(globalRateLimitBanner),
            hasDeckInternalRateLimitBanner: Boolean(deckRateLimitBanner),
            rateLimitBannerText: rateLimitText ? rateLimitText.innerText : '',
            deckSummaryCompletenessState: deckSummaryComp ? (deckSummaryComp.dataset.completenessState || null) : null,
            deckSummaryCompletenessTitle: deckSummaryComp ? (deckSummaryComp.title || '') : '',
            deckSummaryCompletenessClickable: Boolean(deckSummaryComp && !deckSummaryComp.disabled && deckSummaryComp.dataset.retryable === 'true'),
            deckSummaryCompletenessText: deckSummaryComp ? deckSummaryComp.innerText.trim() : '',
            deckTrackHeaderClasses,
            deckSortDisabled,
            deckTrackRows,
            fetchLog: fetchLog.slice(),
            dockTitle: dockTitle ? dockTitle.innerText : '',
            dockTitleTooltip: dockTitle ? (dockTitle.title || '') : '',
            dockArtistTooltip: dockArtist ? (dockArtist.title || '') : '',
            dockVinylTooltip: dockVinyl ? (dockVinyl.title || '') : '',
            dockChecked: Boolean(dockListenBtn && dockListenBtn.querySelector('path')),
            dockStarred: Boolean(dockStarBtn && (dockStarBtn.dataset.starred === 'true' || dockStarBtn.innerText.includes('✓') || dockStarBtn.innerText.includes('⭐'))),
            cards,
            scrollLog,
            openedUrls: windowObj._openedUrls.slice(),
            locationHref: windowObj.location.href,
            starredExportBarVisible: Boolean(starredExportBar && !starredExportBar.classList.contains('hidden')),
            workspaceClasses: workspaceContainer ? workspaceContainer.className : '',
            sidebarClasses: timelineSidebar ? timelineSidebar.className : '',
            firstGridClasses: firstCardGrid ? firstCardGrid.className : '',
            browseViewMode: Boolean(btnViewList && btnViewList.classList.contains('bg-bc-500')) ? 'list' : 'card',
            listReleases,
            weekExpandButtons,
            sidebarWeekItems,
            activeSidebarWeek: activeSidebarWeeks.length > 0 ? activeSidebarWeeks[0] : null,
            activeSidebarWeeks,
            weekHeaders,
            topHeaderClasses: topHeaderEl ? topHeaderEl.className : '',
            topBannersStackClasses: topBannersStackEl ? topBannersStackEl.className : '',
            lastKeyDefaultPrevented: Boolean(windowObj._lastKeyDefaultPrevented),
            auditionHistory: JSON.parse(localStorage.getItem('bc_hub_played_tracks') || '[]'),
            localStorageSnapshot
        };
    }

    function dispose() {
        timers.clear();
        for (const obs of windowObj._intersectionObservers) {
            obs.disconnect();
        }
    }

    return { doc, windowObj, audioEl: () => audioEl, flushMicrotasks, advanceTime, inspectState, dispose };
}

const rl = readline.createInterface({ input: process.stdin, terminal: false });

rl.on('line', async (line) => {
    if (!line.trim()) return;
    const msg = JSON.parse(line);

    if (msg.type === 'http_response') {
        const entry = pendingRpcs.get(msg.rpcId);
        if (entry) {
            pendingRpcs.delete(msg.rpcId);
            if (entry.fetchLog) {
                entry.fetchLog.push({ url: entry.url, method: entry.method, status: msg.status });
            }
            const hdrs = msg.headers || {};
            const lowerHeaders = {};
            for (const [k, v] of Object.entries(hdrs)) {
                lowerHeaders[String(k).toLowerCase()] = String(v);
            }
            entry.resolve({
                ok: msg.status >= 200 && msg.status < 300,
                status: msg.status,
                headers: { get: (name) => lowerHeaders[String(name).toLowerCase()] || null },
                json: async () => JSON.parse(msg.body),
                text: async () => msg.body,
                arrayBuffer: async () => {
                    const buf = Buffer.from(msg.body || '', 'latin1');
                    return buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
                }
            });
        }
        return;
    }

    try {
        const sid = msg.sessionId || 'default';
        if (msg.type === 'init') {
            const prev = sessions.get(sid);
            if (prev) prev.dispose();
            const created = createSession(msg.html, msg.initialAuditionHistory, msg.initialStorage, msg.mockWorkerConfig);
            sessions.set(sid, created);
            created.windowObj.dispatchEvent('DOMContentLoaded');
            await created.flushMicrotasks(12);
            sendOutput({ type: 'cmd_done', cmdId: msg.cmdId, state: created.inspectState() });
        } else if (msg.type === 'close') {
            const existing = sessions.get(sid);
            if (existing) {
                existing.dispose();
                sessions.delete(sid);
            }
            sendOutput({ type: 'cmd_done', cmdId: msg.cmdId, state: null });
        } else if (msg.type === 'action') {
            const activeSession = sessions.get(sid);
            if (!activeSession) throw new Error(`Session '${sid}' not initialized`);
            const { doc, windowObj, audioEl, flushMicrotasks, advanceTime, inspectState } = activeSession;
            const act = msg.action;
            const a = audioEl();

            const CLICK_BY_ID_ACTIONS = {
                click_dock_star: 'dock-btn-star',
                click_dock_listen: 'dock-btn-listen',
                click_play_pause: 'btn-main-play',
                click_deck_compact: 'deck-btn-compact',
                click_deck_minimize: 'deck-btn-minimize',
                click_deck_restore: 'deck-btn-restore',
                click_deck_close: 'deck-btn-close',
                click_mini_play_pause: 'deck-mini-play',
                click_deck_settings: 'deck-btn-settings',
                toggle_deck_theme: 'deck-btn-theme-toggle',
                click_ratelimit_retry: 'global-ratelimit-retry',
                click_ratelimit_disable: 'global-ratelimit-disable',
                click_reanalyze_track: 'deck-btn-reanalyze-track',
                click_reanalyze_release: 'deck-btn-reanalyze-release',
                toggle_key_notation: 'deck-btn-key-notation',
                click_bpm_toggle: 'btn-bpm-toggle',
                click_key_editor_toggle: 'deck-btn-key1',
                click_promote_key2: 'deck-btn-key2',
                click_adopt_alt_key: 'btn-adopt-alt-key',
                click_unlock_key: 'btn-unlock-key',
                click_reanalyze_key: 'btn-reanalyze-key',
                click_manual_analyze_btn: 'btn-analyze-bpm',
                click_apply_custom_bpm: 'btn-apply-custom-bpm',
                click_tap_tempo: 'btn-tap-tempo',
                click_pitch_reset: 'btn-pitch-reset',
                click_dock_title: 'dock-title-link',
                click_dock_artist: 'dock-artist-link',
                click_dock_vinyl: 'dock-vinyl-link',
                click_load_more: 'load-more-btn',
                click_sidebar_export_playlists: 'btn-sidebar-export-playlists',
                click_export_select_all: 'btn-export-select-all',
                click_export_deselect_all: 'btn-export-deselect-all',
                click_export_confirm: 'btn-export-confirm',
                click_view_card: 'btn-view-card',
                click_view_list: 'btn-view-list',
                click_sync: 'sync-btn',
                click_sync_submit: 'sync-submit-btn',
                click_sync_open_settings: 'sync-open-settings-btn',
                click_sync_toast_action: 'sync-toast-action-btn',
                click_backfill_release_dates: 'btn-backfill-release-dates',
                click_feed_calendar_toggle: 'bc-feed-range-trigger'
            };

            const TOGGLE_CHECKBOX_BY_ID_ACTIONS = {
                toggle_sync_mail: 'sync-source-mail',
                toggle_sync_feed: 'sync-source-feed'
            };

            if (CLICK_BY_ID_ACTIONS[act]) {
                const targetId = CLICK_BY_ID_ACTIONS[act];
                const el = doc.getElementById(targetId);
                if (!el) throw new Error(`${targetId} not found`);
                el.click();
            } else if (TOGGLE_CHECKBOX_BY_ID_ACTIONS[act]) {
                const targetId = TOGGLE_CHECKBOX_BY_ID_ACTIONS[act];
                const chk = doc.getElementById(targetId);
                if (!chk) throw new Error(`${targetId} not found`);
                if (!chk.disabled) {
                    chk.checked = !chk.checked;
                    chk.dispatchEvent('change');
                }
            } else if (act === 'clear_scroll_log') {
                doc._scrollEntries.length = 0;
            } else if (act === 'set_document_hidden') {
                doc.hidden = Boolean(msg.hidden);
                doc.dispatchEvent('visibilitychange');
            } else if (act === 'click_seek_forward') {
                doc.body.querySelector('button[title*="快轉 10 秒"]').click();
            } else if (act === 'click_seek_backward') {
                doc.body.querySelector('button[title*="倒帶 10 秒"]').click();
            } else if (act === 'click_card') {
                const card = doc.querySelector(`.release-card[data-id="${msg.releaseId}"]`);
                if (!card) throw new Error(`Card ${msg.releaseId} not found`);
                card.click();
            } else if (act === 'click_track') {
                const card = doc.querySelector(`.release-card[data-id="${msg.releaseId}"]`);
                if (!card) throw new Error(`Card ${msg.releaseId} not found`);
                const rows = card.querySelectorAll('.track-item');
                const row = rows[msg.trackIndex];
                if (!row) throw new Error(`Track index ${msg.trackIndex} not found on release ${msg.releaseId} (use param 'trackIndex')`);
                row.click();
            } else if (act === 'click_card_star') {
                const card = doc.querySelector(`.release-card[data-id="${msg.releaseId}"]`);
                const btn = card && (card.querySelector('button[title="切換收藏 (S)"]') || card.querySelector('.card-track-star-btn'));
                if (!btn) throw new Error(`Star button not found on card ${msg.releaseId}`);
                btn.click();
            } else if (act === 'click_card_track_star') {
                const btn = doc.querySelector(`.card-track-star-btn[data-release-id="${msg.releaseId}"][data-orig-track-idx="${msg.trackIndex}"]`);
                if (!btn) throw new Error(`Card track star button not found for release ${msg.releaseId} track ${msg.trackIndex}`);
                btn.click();
            } else if (act === 'click_list_track_star') {
                const btn = doc.querySelector(`.list-track-star-btn[data-release-id="${msg.releaseId}"][data-orig-track-idx="${msg.trackIndex}"]`);
                if (!btn) throw new Error(`List track star button not found for release ${msg.releaseId} track ${msg.trackIndex}`);
                btn.click();
            } else if (act === 'click_deck_track_star') {
                const btn = doc.querySelector(`.deck-track-star-btn[data-orig-track-idx="${msg.trackIndex}"]`);
                if (!btn) throw new Error(`Deck track star button not found for track ${msg.trackIndex}`);
                btn.click();
            } else if (act === 'contextmenu_card_track_star') {
                const btn = doc.querySelector(`.card-track-star-btn[data-release-id="${msg.releaseId}"][data-orig-track-idx="${msg.trackIndex}"]`);
                if (!btn) throw new Error(`Card track star button not found for release ${msg.releaseId} track ${msg.trackIndex}`);
                btn.dispatchEvent('contextmenu');
            } else if (act === 'contextmenu_list_track_star') {
                const btn = doc.querySelector(`.list-track-star-btn[data-release-id="${msg.releaseId}"][data-orig-track-idx="${msg.trackIndex}"]`);
                if (!btn) throw new Error(`List track star button not found for release ${msg.releaseId} track ${msg.trackIndex}`);
                btn.dispatchEvent('contextmenu');
            } else if (act === 'contextmenu_deck_track_star') {
                const btn = doc.querySelector(`.deck-track-star-btn[data-orig-track-idx="${msg.trackIndex}"]`);
                if (!btn) throw new Error(`Deck track star button not found for track ${msg.trackIndex}`);
                btn.dispatchEvent('contextmenu');
            } else if (act === 'contextmenu_dock_star') {
                const btn = doc.getElementById('dock-btn-star');
                if (!btn) throw new Error('dock-btn-star not found');
                btn.dispatchEvent('contextmenu');
            } else if (act === 'click_playlist_popup_item') {
                const btn = doc.querySelector(`#playlist-add-list [data-playlist-id="${msg.playlistId}"]`);
                if (!btn) throw new Error(`Playlist popup item ${msg.playlistId} not found`);
                btn.click();
            } else if (act === 'set_playlist_popup_create_input') {
                const input = doc.getElementById('playlist-add-create-input');
                if (!input) throw new Error('playlist-add-create-input not found');
                input.value = String(msg.value ?? '');
                input.dispatchEvent('input');
                if (msg.submitEnter) {
                    input.focus();
                    input.dispatchEvent('keydown', { key: 'Enter', code: 'Enter' });
                }
            } else if (act === 'click_playlist_popup_create') {
                const btn = doc.getElementById('playlist-add-create-btn');
                if (!btn) throw new Error('playlist-add-create-btn not found');
                btn.click();
            } else if (act === 'click_playlist_popup_close') {
                const btn = doc.getElementById('playlist-add-close-btn');
                if (!btn) throw new Error('playlist-add-close-btn not found');
                btn.click();
            } else if (act === 'click_outside_playlist_popup') {
                doc.body.dispatchEvent('pointerdown', { button: 0 });
                doc.body.click();
            } else if (act === 'click_playlist_popup_done') {
                const btn = doc.getElementById('playlist-add-done-btn');
                if (!btn) throw new Error('playlist-add-done-btn not found');
                btn.click();
            } else if (act === 'click_playlist_popup_cancel') {
                const btn = doc.getElementById('playlist-add-cancel-btn');
                if (!btn) throw new Error('playlist-add-cancel-btn not found');
                btn.click();
            } else if (act === 'click_playlist_popup_unstar') {
                const btn = doc.getElementById('playlist-add-unstar-btn');
                if (!btn) throw new Error('playlist-add-unstar-btn not found');
                btn.click();
            } else if (act === 'set_playlist_popup_search') {
                const input = doc.getElementById('playlist-add-search-input');
                if (!input) throw new Error('playlist-add-search-input not found');
                input.value = String(msg.value ?? '');
                input.dispatchEvent('input');
            } else if (act === 'click_playlist_popup_search_create') {
                const btn = doc.getElementById('playlist-add-search-create-btn');
                if (!btn) throw new Error('playlist-add-search-create-btn not found');
                btn.click();
            } else if (act === 'click_playlist_popup_inline_create_toggle') {
                const btn = doc.getElementById('playlist-add-inline-create-toggle');
                if (!btn) throw new Error('playlist-add-inline-create-toggle not found');
                btn.click();
            } else if (act === 'click_deck_completeness_retry') {
                const btn = doc.getElementById('deck-release-completeness');
                if (!btn) throw new Error('deck-release-completeness not found');
                if (!btn.disabled) btn.click();
            } else if (act === 'click_deck_track_retry') {
                const drawer = doc.getElementById('drawer-track-list');
                const selector = msg.releaseId !== undefined && msg.releaseId !== null
                    ? `[data-retry-release-id="${msg.releaseId}"][data-retry-track-idx="${msg.trackIndex}"]`
                    : `[data-retry-track-idx="${msg.trackIndex}"]`;
                const btn = drawer ? drawer.querySelector(selector) : null;
                if (!btn) throw new Error(`Deck track retry button not found for selector ${selector}`);
                btn.click();
            } else if (act === 'click_playlist_row_star') {
                const btn = doc.querySelector(`.playlist-track-star-btn[data-release-id="${msg.releaseId}"][data-orig-track-idx="${msg.trackIndex}"]`);
                if (!btn) throw new Error(`Favorites row star button not found for release ${msg.releaseId} track ${msg.trackIndex}`);
                btn.click();
            } else if (act === 'click_playlist_nav_all') {
                const btn = doc.getElementById('btn-pl-nav-all');
                if (!btn) throw new Error('btn-pl-nav-all not found');
                btn.click();
            } else if (act === 'click_playlist_nav_item') {
                const listEl = doc.getElementById('sidebar-playlists-list');
                const btn = listEl ? listEl.querySelector(`[data-nav-playlist-id="${msg.playlistId}"]`) : null;
                if (!btn) throw new Error(`Sidebar playlist nav item ${msg.playlistId} not found`);
                btn.click();
            } else if (act === 'click_sidebar_create_playlist') {
                const btn = doc.getElementById('btn-sidebar-create-playlist');
                if (!btn) throw new Error('btn-sidebar-create-playlist not found');
                btn.click();
            } else if (act === 'click_playlist_rename') {
                const btn = doc.getElementById('btn-playlist-header-rename') || doc.querySelector(`[data-rename-playlist-id="${msg.playlistId}"]`);
                if (!btn) throw new Error(`Rename playlist button ${msg.playlistId} not found`);
                btn.click();
            } else if (act === 'click_playlist_delete') {
                const btn = doc.getElementById('btn-playlist-header-delete') || doc.querySelector(`[data-delete-playlist-id="${msg.playlistId}"]`);
                if (!btn) throw new Error(`Delete playlist button ${msg.playlistId} not found`);
                btn.click();
            } else if (act === 'toggle_export_playlist_checkbox') {
                const chk = doc.querySelector(`[data-export-checkbox-id="${msg.playlistId}"]`);
                if (!chk) throw new Error(`Export checkbox ${msg.playlistId} not found`);
                chk.checked = !chk.checked;
                chk.dispatchEvent('change');
            } else if (act === 'drag_playlist_row') {
                const src = doc.querySelector(`.playlist-track-row[data-item-id="${msg.sourceItemId}"]`);
                const dst = doc.querySelector(`.playlist-track-row[data-item-id="${msg.targetItemId}"]`);
                if (!src || !dst) throw new Error(`Playlist rows ${msg.sourceItemId} -> ${msg.targetItemId} not found`);
                src.dispatchEvent('dragstart', { dataTransfer: { effectAllowed: 'move', setData() {} } });
                dst.dispatchEvent('dragover', {});
                dst.dispatchEvent('drop', {});
            } else if (act === 'drag_playlist_row_to_sidebar') {
                const src = doc.querySelector(`.playlist-track-row[data-item-id="${msg.itemId}"]`);
                const dst = doc.querySelector(`.sidebar-playlist-row[data-sidebar-playlist-id="${msg.targetPlaylistId}"]`);
                if (!src || !dst) throw new Error(`Drag row ${msg.itemId} to sidebar ${msg.targetPlaylistId} not found`);
                src.dispatchEvent('dragstart', { dataTransfer: { effectAllowed: 'move', setData() {} } });
                dst.dispatchEvent('dragover', {});
                dst.dispatchEvent('drop', {});
            } else if (act === 'drag_sidebar_playlist') {
                const src = doc.querySelector(`.sidebar-playlist-row[data-sidebar-playlist-id="${msg.sourcePlaylistId}"]`);
                const dst = doc.querySelector(`.sidebar-playlist-row[data-sidebar-playlist-id="${msg.targetPlaylistId}"]`);
                if (!src || !dst) throw new Error(`Sidebar playlists ${msg.sourcePlaylistId} -> ${msg.targetPlaylistId} not found`);
                src.dispatchEvent('dragstart', { dataTransfer: { effectAllowed: 'move', setData() {} } });
                dst.dispatchEvent('dragover', {});
                dst.dispatchEvent('drop', {});
            } else if (act === 'set_playlist_name_input') {
                const input = doc.getElementById('playlist-name-input');
                if (!input) throw new Error('playlist-name-input not found');
                input.value = String(msg.value ?? '');
                input.dispatchEvent('input');
                if (msg.submitEnter) {
                    input.focus();
                    input.dispatchEvent('keydown', { key: 'Enter', code: 'Enter' });
                }
            } else if (act === 'click_playlist_name_submit') {
                const btn = doc.getElementById('playlist-name-submit-btn');
                if (!btn) throw new Error('playlist-name-submit-btn not found');
                btn.click();
            } else if (act === 'click_playlist_name_cancel') {
                const btn = doc.getElementById('playlist-name-cancel-btn');
                if (!btn) throw new Error('playlist-name-cancel-btn not found');
                btn.click();
            } else if (act === 'click_playlist_remove_item') {
                const btn = doc.querySelector(`.playlist-remove-item-btn[data-item-id="${msg.itemId}"]`);
                if (!btn) throw new Error(`Playlist remove button for item ${msg.itemId} not found`);
                btn.click();
            } else if (act === 'click_playlist_play_all') {
                const btn = doc.getElementById('btn-playlist-play-all');
                if (!btn) throw new Error('btn-playlist-play-all not found');
                btn.click();
            } else if (act === 'click_playlist_row_play') {
                const row = doc.querySelector(`.playlist-track-row[data-item-id="${msg.itemId}"]`);
                const btn = row ? row.querySelector('.playlist-row-play-btn') : null;
                if (!btn) throw new Error(`Playlist row play button for item ${msg.itemId} not found`);
                btn.click();
            } else if (act === 'click_playlist_row') {
                const row = doc.querySelector(`.playlist-track-row[data-item-id="${msg.itemId}"]`);
                if (!row) throw new Error(`Playlist row for item ${msg.itemId} not found`);
                row.click();
            } else if (act === 'click_deck_queue_item') {
                const drawer = doc.getElementById('drawer-track-list');
                const row = drawer ? drawer.querySelector(`[data-queue-item-id="${msg.itemId}"]`) : null;
                if (!row) throw new Error(`Deck queue item ${msg.itemId} not found`);
                row.click();
            } else if (act === 'set_next_confirm') {
                windowObj._confirmQueue.push(Boolean(msg.result));
            } else if (act === 'trigger_broadcast') {
                for (const ch of windowObj._broadcastChannels) {
                    if (ch && typeof ch.onmessage === 'function') {
                        ch.onmessage({ data: msg.payload || { action: 'UPDATE_STATE' } });
                    }
                }
            } else if (act === 'click_card_listen') {
                const card = doc.querySelector(`.release-card[data-id="${msg.releaseId}"]`);
                card.querySelector('button[title*="聽"]').click();
            } else if (act === 'click_next') {
                doc.body.querySelector('button[title*="下一首"]').click();
            } else if (act === 'click_prev') {
                doc.body.querySelector('button[title*="上一首"]').click();
            } else if (act === 'click_filter') {
                doc.getElementById(`btn-flt-${msg.filter}`).click();
            } else if (act === 'set_source_filter') {
                const sel = doc.getElementById('source-filter-select');
                if (!sel) throw new Error('source-filter-select not found');
                sel.value = String(msg.source || 'all');
                sel.dispatchEvent('change');
            } else if (act === 'click_cue') {
                doc.body.querySelector(`button[title*="${msg.cueLabel}"]`).click();
            } else if (act === 'seek_to_pct') {
                if (a) {
                    a.duration = msg.duration ?? a.duration;
                    const container = doc.getElementById('progress-bar-container');
                    container.dispatchEvent('click', { clientX: 300 * msg.pct });
                }
            } else if (act === 'click_mini_progress') {
                const container = doc.getElementById('deck-mini-progress-container');
                if (!container) throw new Error('deck-mini-progress-container not found');
                if (a && msg.duration !== undefined) a.duration = msg.duration === null ? NaN : msg.duration;
                const rect = container.getBoundingClientRect();
                container.dispatchEvent('click', { clientX: rect.left + rect.width * msg.pct, clientY: rect.top + 8, button: 0 });
            } else if (act === 'drag_mini_progress') {
                const container = doc.getElementById('deck-mini-progress-container');
                if (!container) throw new Error('deck-mini-progress-container not found');
                if (a && msg.duration !== undefined) a.duration = msg.duration === null ? NaN : msg.duration;
                const rect = container.getBoundingClientRect();
                const startX = rect.left + rect.width * msg.startPct;
                const endX = rect.left + rect.width * msg.endPct;
                const midY = rect.top + 8;
                container.dispatchEvent('mousedown', { clientX: startX, clientY: midY, button: 0 });
                windowObj.dispatchEvent('mousemove', { clientX: endX, clientY: midY });
                windowObj.dispatchEvent('mouseup', { clientX: endX, clientY: midY });
            } else if (act === 'hover_mini_progress') {
                const container = doc.getElementById('deck-mini-progress-container');
                if (!container) throw new Error('deck-mini-progress-container not found');
                if (msg.leave) {
                    container.dispatchEvent('mouseleave');
                } else {
                    const rect = container.getBoundingClientRect();
                    container.dispatchEvent('mousemove', { clientX: rect.left + rect.width * msg.pct, clientY: rect.top + 8 });
                }
            } else if (act === 'set_duration') {
                if (a) a.duration = msg.duration === null ? NaN : msg.duration;
            } else if (act === 'dispatch_loadedmetadata') {
                if (a) {
                    if (msg.duration !== undefined) a.duration = msg.duration;
                    a.dispatchEvent('loadedmetadata');
                }
            } else if (act === 'focus_element') {
                const el = doc.getElementById(msg.id);
                if (!el) throw new Error(`${msg.id} not found`);
                el.focus();
            } else if (act === 'advance_time') {
                await advanceTime(msg.ms, { trackDuration: msg.duration });
            } else if (act === 'audio_ended') {
                if (a) {
                    a.ended = true;
                    a.paused = true;
                    a.dispatchEvent('ended');
                }
            } else if (act === 'press_key') {
                const notPrevented = windowObj.dispatchEvent('keydown', { key: msg.key, code: msg.code || msg.key });
                windowObj._lastKeyDefaultPrevented = !notPrevented;
            } else if (act === 'beforeunload') {
                windowObj.dispatchEvent('beforeunload');
            } else if (act === 'toggle_key_lock') {
                const input = doc.getElementById('tempo-key-lock');
                if (!input) throw new Error('tempo-key-lock not found');
                input.checked = !input.checked;
                input.dispatchEvent('change');
            } else if (act === 'set_tempo_range') {
                const btn = doc.getElementById(`tempo-range-${msg.mode}`);
                if (!btn) throw new Error(`tempo-range-${msg.mode} not found`);
                btn.click();
            } else if (act === 'click_tempo_tab') {
                const btn = doc.getElementById(msg.tab === 'calibrate' ? 'btn-tab-calibrate' : 'btn-tab-tempo');
                if (!btn) throw new Error(`tempo/bpm tab ${msg.tab} not found`);
                btn.click();
            } else if (act === 'click_pitch_nudge') {
                const btn = doc.getElementById(msg.delta > 0 ? 'btn-pitch-plus1' : 'btn-pitch-minus1');
                if (!btn) throw new Error(`pitch nudge button ${msg.delta} not found`);
                btn.click();
            } else if (act === 'open_settings') {
                doc.body.querySelector('button[title*="設定與資料管理"]').click();
            } else if (act === 'set_bc_cookie_input') {
                const input = doc.getElementById('bc-cookie-input');
                if (!input) throw new Error('bc-cookie-input not found');
                input.value = String(msg.value ?? '');
                input.dispatchEvent('input');
            } else if (act === 'click_bc_connect') {
                const btn = doc.getElementById('bc-connect-btn');
                if (!btn) throw new Error('bc-connect-btn not found');
                btn.click();
            } else if (act === 'click_bc_disconnect') {
                const btn = doc.getElementById('bc-disconnect-btn');
                if (!btn) throw new Error('bc-disconnect-btn not found');
                btn.click();
            } else if (act === 'set_bc_feed_dates') {
                const startEl = doc.getElementById('bc-feed-start-date');
                const endEl = doc.getElementById('bc-feed-end-date');
                if (!startEl || !endEl) throw new Error('bc-feed-start-date or bc-feed-end-date not found');
                if (msg.startDate !== undefined) {
                    startEl.value = String(msg.startDate);
                    startEl.dispatchEvent('input');
                    startEl.dispatchEvent('change');
                }
                if (msg.endDate !== undefined) {
                    endEl.value = String(msg.endDate);
                    endEl.dispatchEvent('input');
                    endEl.dispatchEvent('change');
                }
            } else if (act === 'click_feed_preset') {
                const btn = doc.getElementById(`sync-feed-preset-${msg.days}`);
                if (!btn) throw new Error(`sync-feed-preset-${msg.days} not found`);
                btn.click();
            } else if (act === 'click_settings_key_notation') {
                const btn = doc.getElementById(`settings-key-notation-${msg.mode === 'musical' ? 'musical' : 'camelot'}`);
                if (!btn) throw new Error(`settings-key-notation-${msg.mode} not found`);
                btn.click();
            } else if (act === 'click_feed_calendar_day') {
                const btn = doc.querySelector(`#bc-cal-days-grid [data-cal-date="${msg.date}"]`);
                if (!btn) throw new Error(`Calendar day ${msg.date} not found`);
                if (!btn.disabled) btn.click();
            } else if (act === 'set_sync_limit') {
                const sel = doc.getElementById('sync-limit-select');
                if (!sel) throw new Error('sync-limit-select not found');
                sel.value = String(msg.limit);
                sel.dispatchEvent('change');
            } else if (act === 'click_outside_sync_popover') {
                doc.body.dispatchEvent('click');
            } else if (act === 'set_custom_bpm_input') {
                const input = doc.getElementById('custom-bpm-input');
                if (!input) throw new Error('custom-bpm-input not found');
                if (msg.value !== undefined) input.value = String(msg.value);
                if (msg.submitEnter) {
                    input.focus();
                    input.dispatchEvent('keydown', { key: 'Enter', code: 'Enter' });
                } else if (msg.pressKey) {
                    input.focus();
                    input.dispatchEvent('keydown', { key: msg.pressKey, code: msg.pressKey });
                }
            } else if (act === 'set_pitch') {
                const slider = doc.getElementById('bpm-pitch-slider');
                if (!slider) throw new Error('bpm-pitch-slider not found');
                slider.value = String(msg.value);
                slider.dispatchEvent('input');
            } else if (act === 'drag_deck') {
                const targetId = msg.targetId || 'deck-drag-handle';
                const handle = msg.selector ? doc.querySelector(msg.selector) : doc.getElementById(targetId);
                if (!handle) throw new Error(`${msg.selector || targetId} not found`);
                handle.dispatchEvent('mousedown', { clientX: msg.startX, clientY: msg.startY, button: 0 });
                windowObj.dispatchEvent('mousemove', { clientX: msg.endX, clientY: msg.endY });
                windowObj.dispatchEvent('mouseup', { clientX: msg.endX, clientY: msg.endY });
            } else if (act === 'set_mock_full_deck_height') {
                doc._mockFullDeckHeight = Number(msg.height) || 460;
            } else if (act === 'resize_window') {
                windowObj.innerWidth = msg.width;
                windowObj.innerHeight = msg.height;
                windowObj.dispatchEvent('resize');
            } else if (act === 'click_deck_track') {
                const drawer = doc.getElementById('drawer-track-list');
                const row = drawer ? drawer.querySelector(`[data-track-completeness][data-orig-track-idx="${msg.trackIndex}"]`) : null;
                if (!row) throw new Error(`Deck track row ${msg.trackIndex} not found`);
                row.click();
            } else if (act === 'click_deck_track_bc_link') {
                const drawer = doc.getElementById('drawer-track-list');
                const row = drawer ? drawer.querySelector(`[data-orig-track-idx="${msg.trackIndex}"]`) : null;
                const link = row ? row.querySelector('.deck-track-bc-link') : null;
                if (!link) throw new Error(`Deck track Bandcamp link ${msg.trackIndex} not found`);
                link.click();
            } else if (act === 'click_inside_deck') {
                const el = doc.getElementById(msg.targetId || 'deck-full-card') || doc.getElementById('player-dock');
                if (!el) throw new Error('Deck element not found');
                el.dispatchEvent('mousedown', { button: 0 });
                el.click();
            } else if (act === 'click_outside_deck') {
                doc.body.dispatchEvent('mousedown', { button: 0 });
                doc.body.click();
            } else if (act === 'click_bpm_octave') {
                const btn = doc.getElementById(msg.op === 'half' ? 'btn-bpm-half' : 'btn-bpm-double');
                if (!btn) throw new Error(`BPM octave button ${msg.op} not found`);
                btn.click();
            } else if (act === 'click_bpm_nudge') {
                const btn = doc.getElementById(msg.delta > 0 ? 'btn-bpm-plus1' : 'btn-bpm-minus1');
                if (!btn) throw new Error(`BPM nudge button ${msg.delta} not found`);
                btn.click();
            } else if (act === 'click_list_header') {
                const el = doc.querySelector(`.release-list-header[data-release-header="${msg.releaseId}"]`);
                if (!el) throw new Error(`List header ${msg.releaseId} not found`);
                el.click();
            } else if (act === 'click_list_cover_play') {
                const row = doc.querySelector(`.release-list-row[data-id="${msg.releaseId}"]`);
                const el = row && row.querySelector('.list-cover-play');
                if (!el) throw new Error(`List cover play ${msg.releaseId} not found`);
                el.click();
            } else if (act === 'click_list_expand') {
                const el = doc.querySelector(`[data-expand-toggle="${msg.releaseId}"]`);
                if (!el) throw new Error(`List expand toggle ${msg.releaseId} not found`);
                el.click();
            } else if (act === 'click_week_expand_all') {
                const el = doc.querySelector(`[data-week-toggle-expand="${msg.week}"]`);
                if (!el) throw new Error(`Week expand all button for ${msg.week} not found`);
                el.click();
            } else if (act === 'click_list_track') {
                const el = doc.querySelector(`.list-track-row[data-release-id="${msg.releaseId}"][data-orig-track-idx="${msg.trackIndex}"]`);
                if (!el) throw new Error(`List track ${msg.releaseId}:${msg.trackIndex} not found`);
                el.click();
            } else if (act === 'click_list_waveform') {
                const el = doc.querySelector(`.list-track-waveform-slot[data-release-id="${msg.releaseId}"][data-orig-track-idx="${msg.trackIndex}"]`);
                if (!el) throw new Error(`List waveform slot ${msg.releaseId}:${msg.trackIndex} not found`);
                const rect = el.getBoundingClientRect();
                el.dispatchEvent('click', { clientX: rect.left + rect.width * msg.pct });
            } else if (act === 'trigger_waveform_intersect') {
                const canvas = doc.querySelector(`.list-mini-waveform-canvas[data-release-id="${msg.releaseId}"][data-orig-track-idx="${msg.trackIndex}"]`);
                if (!canvas) throw new Error(`List mini waveform canvas ${msg.releaseId}:${msg.trackIndex} not found`);
                const isIntersecting = msg.isIntersecting !== false;
                for (const obs of windowObj._intersectionObservers) {
                    if (!obs._disconnected && obs._observed.includes(canvas)) {
                        obs._cb([{ target: canvas, isIntersecting }]);
                    }
                }
            } else if (act === 'click_sort_column') {
                const btn = doc.getElementById(`deck-sort-${msg.col}`);
                if (!btn) throw new Error(`deck-sort-${msg.col} not found`);
                btn.click();
            } else if (act === 'set_mock_week_layout') {
                doc._mockWeekLayout = msg.weeks || null;
                if (msg.scrollHeight !== undefined && doc.documentElement) {
                    doc.documentElement.scrollHeight = Number(msg.scrollHeight);
                }
                if (msg.sidebarHeight !== undefined) {
                    doc._mockSidebarHeight = Number(msg.sidebarHeight);
                }
                windowObj.dispatchEvent('resize');
                await advanceTime(24);
            } else if (act === 'scroll_window') {
                windowObj.scrollY = Number(msg.scrollY || 0);
                if (doc.documentElement) doc.documentElement.scrollTop = windowObj.scrollY;
                windowObj.dispatchEvent('scroll');
                await advanceTime(24);
            } else if (act === 'wheel_window') {
                windowObj.dispatchEvent('wheel');
            } else if (act === 'click_sidebar_week') {
                const link = doc.querySelector(`a[data-week-link="${msg.week}"]`);
                if (!link) throw new Error(`Sidebar week link ${msg.week} not found`);
                link.click();
            } else if (act === 'set_search') {
                const input = doc.getElementById('search-input');
                if (!input) throw new Error('search-input not found');
                input.value = String(msg.query ?? '');
                input.dispatchEvent('input');
                await advanceTime(350);
            } else {
                throw new Error(`Unknown harness action: ${act}`);
            }

            await flushMicrotasks(12);
            sendOutput({ type: 'cmd_done', cmdId: msg.cmdId, state: inspectState() });
        }
    } catch (err) {
        sendOutput({ type: 'cmd_error', cmdId: msg.cmdId, error: String(err && err.stack || err) });
    }
});
