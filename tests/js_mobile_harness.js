/* Minimal reusable Node.js VM harness for Mobile Companion (`app/static/mobile.js`).
 * Keeps DOM/fetch stubs in one place so Mobile Companion features can be tested
 * behaviorally via `tests/test_mobile_companion_behavior.py` instead of substring checks.
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const core = require('../app/static/mobile_core.js');

const MOBILE_JS_PATH = path.resolve(__dirname, '../app/static/mobile.js');
const DEFAULT_HIDDEN_IDS = [
  'm-now-playing',
  'm-sheet-scrim',
  'm-week-sheet-scrim',
  'm-week-sheet-footer',
  'm-toast',
  'm-error-bar',
  'm-mini-player',
  'm-playlists-view',
];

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
      if (sel === '.m-week-row.is-selected') {
        return { scrollIntoView(opts) { this._scrolled = opts; } };
      }
      return null;
    },
    closest() { return null; },
    removeAttribute() {},
    paused: false,
    play() { this.paused = false; return Promise.resolve(); },
    pause() { this.paused = true; this._pauseCalls = (this._pauseCalls || 0) + 1; },
  };
}

function createMobileSession(options = {}) {
  const hiddenSet = new Set(options.hiddenIds || DEFAULT_HIDDEN_IDS);
  const els = new Map();
  const getEl = (id) => {
    if (!els.has(id)) els.set(id, makeEl(id, hiddenSet.has(id)));
    return els.get(id);
  };
  const fetchCalls = [];
  const fetchImpl = options.fetchImpl || (async () => ({ ok: true, json: async () => ({}) }));
  const src = fs.readFileSync(MOBILE_JS_PATH, 'utf8');

  const sandbox = {
    window: { MobileCore: core, addEventListener() {} },
    navigator: options.navigator || {},
    document: {
      visibilityState: 'visible',
      getElementById: getEl,
      addEventListener() {},
    },
    fetch: async (url, init) => {
      fetchCalls.push(url);
      return fetchImpl(url, init);
    },
    setTimeout,
    clearTimeout,
    console,
  };

  vm.runInNewContext(src, sandbox, { filename: 'mobile.js' });

  return {
    core,
    getEl,
    fetchCalls,
    flush: (ms = 20) => new Promise((r) => setTimeout(r, ms)),
  };
}

module.exports = {
  DEFAULT_HIDDEN_IDS,
  createMobileSession,
};
