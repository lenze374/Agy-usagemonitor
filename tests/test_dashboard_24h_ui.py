"""Tests for 24h window anchoring, offline bands, and time-based X ticks in dashboard_ui.py."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import dashboard_ui  # noqa: E402


NODE_BIN = "/opt/homebrew/bin/node" if os.path.isfile("/opt/homebrew/bin/node") else shutil.which("node")


def _extract_inline_script():
    html = dashboard_ui.DASHBOARD_HTML
    matches = re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.S | re.I)
    assert matches, "Expected at least one inline <script> in DASHBOARD_HTML"
    return matches[-1]


class Dashboard24hStaticTests(unittest.TestCase):
    def test_render_line_chart_signature_and_call_sites(self):
        script = _extract_inline_script()
        self.assertIn("function renderLineChart(series, windowRange, windowKey)", script)
        calls = re.findall(r"renderLineChart\(([^)]*)\)", script)
        # 1 definition + 3 call sites (renderMonitor, #poolGroup, #chkRawNoise)
        self.assertGreaterEqual(len(calls), 4, f"Unexpected renderLineChart occurrences: {calls}")
        for arg_list in calls:
            parts = [p.strip() for p in arg_list.split(",") if p.strip()]
            self.assertEqual(len(parts), 3, f"Expected 3 args in renderLineChart({arg_list})")

    def test_inline_script_node_syntax_check(self):
        if not NODE_BIN:
            self.skipTest("node binary not available")
        script = _extract_inline_script()
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(script)
            tmp_path = tf.name
        try:
            proc = subprocess.run(
                [NODE_BIN, "--check", tmp_path],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"node --check failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


class Dashboard24hVmSmokeTests(unittest.TestCase):
    def _run_vm_suite(self, scenarios):
        if not NODE_BIN:
            self.skipTest("node binary not available")
        script = _extract_inline_script()
        harness = r"""
const vm = require('vm');

function makeClassList() {
  const s = new Set();
  return {
    add: (...cs) => cs.forEach(c => s.add(c)),
    remove: (...cs) => cs.forEach(c => s.delete(c)),
    toggle: (c, force) => {
      if (force === undefined) {
        if (s.has(c)) { s.delete(c); return false; }
        s.add(c); return true;
      }
      if (force) s.add(c); else s.delete(c);
      return Boolean(force);
    },
    contains: c => s.has(c),
  };
}

function makeEl(id = '', tag = 'div') {
  const attrs = {};
  const listeners = {};
  const children = [];
  const el = {
    id,
    tagName: tag.toUpperCase(),
    textContent: '',
    innerHTML: '',
    value: '',
    checked: false,
    hidden: false,
    clientWidth: 440,
    offsetWidth: 160,
    dataset: {},
    style: {},
    className: '',
    classList: makeClassList(),
    children,
    addEventListener(evt, fn) {
      listeners[evt] = listeners[evt] || [];
      listeners[evt].push(fn);
    },
    dispatchEvent(evt, payload = {}) {
      const list = listeners[evt] || [];
      for (const fn of list) fn(payload);
    },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k]; },
    appendChild(child) { child._parent = this; children.push(child); return child; },
    insertBefore(child, ref) {
      child._parent = this;
      const idx = children.indexOf(ref);
      if (idx >= 0) children.splice(idx, 0, child); else children.push(child);
      return child;
    },
    remove() {
      if (this._parent) {
        const i = this._parent.children.indexOf(this);
        if (i >= 0) this._parent.children.splice(i, 1);
      }
    },
    querySelectorAll(sel) {
      if (sel === 'svg, .empty') {
        return children.filter(c => c.tagName === 'SVG' || c.className === 'empty' || c.classList.contains('empty'));
      }
      return [];
    },
    querySelector() { return null; },
    getElementById(subId) {
      const sub = makeEl(subId, 'g');
      sub._attrs = {};
      sub.setAttribute = (k, v) => { sub._attrs[k] = String(v); };
      sub.getAttribute = k => sub._attrs[k];
      this._subEls = this._subEls || {};
      this._subEls[subId] = this._subEls[subId] || sub;
      return this._subEls[subId];
    },
    getBoundingClientRect() {
      return { left: 0, top: 0, width: el._rectWidth !== undefined ? el._rectWidth : (el.clientWidth || 440), height: 215 };
    },
    getContext() {
      return { fillStyle: '', fillRect() {}, getImageData: () => ({ data: [0, 0, 0, 255] }) };
    },
    closest() { return null; },
  };
  return el;
}

const elMap = new Map();
function getEl(id) {
  if (!elMap.has(id)) {
    const el = makeEl(id);
    if (id === 'lineChartHost') {
      const tip = makeEl('lineTooltip');
      tip._parent = el;
      el.children.push(tip);
      elMap.set('lineTooltip', tip);
    }
    elMap.set(id, el);
  }
  return elMap.get(id);
}

const poolButtons = ['gemini', 'cg', 'both'].map(p => {
  const b = makeEl('btnPool_' + p, 'button');
  b.dataset.pool = p;
  return b;
});
const chkRawNoise = getEl('chkRawNoise');

const docEl = makeEl('html', 'html');
docEl.lang = 'zh-CN';
const doc = {
  hidden: false,
  documentElement: docEl,
  body: makeEl('body', 'body'),
  addEventListener() {},
  getElementById: id => getEl(id),
  createElement: tag => {
    const el = makeEl('', tag);
    return el;
  },
  createElementNS: (_ns, tag) => makeEl('', tag),
  querySelectorAll: sel => {
    if (sel === '#poolGroup button') return poolButtons;
    return [];
  },
  querySelector: () => null,
};

const ls = new Map();
const sandbox = {
  console,
  document: doc,
  window: {
    location: { origin: 'http://127.0.0.1:0', search: '' },
    addEventListener() {},
    getComputedStyle: () => ({ getPropertyValue: () => '' }),
    matchMedia: () => ({ matches: false, addEventListener() {} }),
  },
  getComputedStyle: () => ({ getPropertyValue: () => '' }),
  navigator: { language: 'zh-CN' },
  localStorage: {
    getItem: k => (ls.has(k) ? ls.get(k) : null),
    setItem: (k, v) => ls.set(k, String(v)),
  },
  fetch: async () => ({ ok: true, json: async () => ({}) }),
  setInterval: () => 0,
  clearInterval: () => {},
  setTimeout: () => 0,
  clearTimeout: () => {},
  ResizeObserver: undefined,
  MutationObserver: undefined,
  URL,
  URLSearchParams,
  JSON,
  Intl,
  Date,
  Math,
  Number,
  String,
  Boolean,
  Array,
  Object,
  Map,
  Set,
  Infinity,
  NaN,
  isFinite,
  isNaN,
  parseFloat,
  parseInt,
};
sandbox.globalThis = sandbox;

const origSrc = __SCRIPT__;
vm.createContext(sandbox);
vm.runInContext(origSrc, sandbox, { filename: 'dashboard_ui_inline.js' });

function fmtLocal(tsSec, multiDay) {
  const d = new Date(tsSec * 1000);
  const p = n => String(n).padStart(2, '0');
  return multiDay
    ? `${p(d.getMonth() + 1)}-${p(d.getDate())}`
    : `${p(d.getHours())}:${p(d.getMinutes())}`;
}

function parseSvg(svg) {
  const html = svg.innerHTML || '';
  const bands = [];
  const bandRe = /<rect\s+data-offline-band="([^"]+)"\s+x="([^"]+)"\s+y="([^"]+)"\s+width="([^"]+)"\s+height="([^"]+)"\s+fill="([^"]+)"/g;
  let m;
  while ((m = bandRe.exec(html)) !== null) {
    bands.push({ kind: m[1], x: Number(m[2]), y: Number(m[3]), width: Number(m[4]), height: Number(m[5]), fill: m[6] });
  }
  const ticks = [];
  const tickRe = /<text\s+class="x-tick"\s+x="([^"]+)"[^>]*>([^<]+)<\/text>/g;
  while ((m = tickRe.exec(html)) !== null) {
    ticks.push({ x: Number(m[1]), text: m[2] });
  }
  const sleepLabels = [];
  const sleepRe = /<text[^>]*fill="var\(--um-off\)"[^>]*>([^<]+)<\/text>/g;
  while ((m = sleepRe.exec(html)) !== null) {
    sleepLabels.push(m[1]);
  }
  const singlePts = [];
  const ptRe = /<circle\s+class="(single-pt-[^"]+)"\s+cx="([^"]+)"\s+cy="([^"]+)"/g;
  while ((m = ptRe.exec(html)) !== null) {
    singlePts.push({ cls: m[1], cx: Number(m[2]), cy: Number(m[3]) });
  }
  return { html, bands, ticks, sleepLabels, singlePts };
}

function runScenario(sc) {
  sandbox.__sc = sc;
  vm.runInContext(`
    langPref = __sc.lang || 'zh-CN';
    linePoolMode = __sc.poolMode || 'gemini';
    showRawNoise = Boolean(__sc.showRawNoise);
    currentWindow = __sc.windowKey;
  `, sandbox);
  const host = getEl('lineChartHost');
  const tip = getEl('lineTooltip');
  host.clientWidth = sc.width || 440;
  // Reset host children except tooltip
  host.children.length = 0;
  host.children.push(tip);
  tip.classList.remove('show');
  tip.innerHTML = '';
  tip.style = {};

  if (sc.useRenderMonitor) {
    const payload = {
      monitor: {
        window: sc.windowKey,
        windowRange: sc.windowRange,
        series: sc.series,
        buckets: [],
        recentChanges: [],
        rollbackCountWin: 0,
      },
      liveOverlay: {},
    };
    sandbox.__payload = payload;
    vm.runInContext('latestData = __payload; renderMonitor(__payload);', sandbox);
    if (sc.afterClickPool) {
      const btn = poolButtons.find(b => b.dataset.pool === sc.afterClickPool);
      btn.dispatchEvent('click');
    }
    if (sc.afterToggleRaw !== undefined) {
      chkRawNoise.checked = sc.afterToggleRaw;
      chkRawNoise.dispatchEvent('change', { target: chkRawNoise });
    }
  } else {
    sandbox.renderLineChart(sc.series, sc.windowRange, sc.windowKey);
  }

  const svgs = host.children.filter(c => c.tagName === 'SVG');
  const empties = host.children.filter(c => c.className === 'empty');
  const out = {
    svgCount: svgs.length,
    emptyCount: empties.length,
    emptyText: empties.length ? empties[0].textContent : '',
    expectedFirstTick: fmtLocal(sc.expectedTMin, Boolean(sc.expectedMultiDay)),
    expectedLastTick: fmtLocal(sc.expectedTMax, Boolean(sc.expectedMultiDay)),
  };
  if (svgs.length) {
    const svg = svgs[0];
    out.viewBox = svg.getAttribute('viewBox');
    out.parsed = parseSvg(svg);
    if (sc.hoverClientX !== undefined) {
      svg._rectWidth = sc.rectWidth !== undefined ? sc.rectWidth : (sc.width || 440);
      svg.dispatchEvent('mousemove', { clientX: sc.hoverClientX });
      out.hover = {
        tipShow: tip.classList.contains('show'),
        tipLeft: tip.style.left,
        tipTop: tip.style.top,
        tipHtml: tip.innerHTML,
        crossX1: svg._subEls && svg._subEls.lineCross ? svg._subEls.lineCross.getAttribute('x1') : null,
        crossVis: svg._subEls && svg._subEls.lineCross ? svg._subEls.lineCross.getAttribute('visibility') : null,
      };
    }
  }
  return out;
}

const scenarios = __SCENARIOS__;
const results = {};
for (const sc of scenarios) {
  results[sc.name] = runScenario(sc);
}
console.log(JSON.stringify(results));
"""
        runner = (
            harness
            .replace("__SCRIPT__", json.dumps(script))
            .replace("__SCENARIOS__", json.dumps(scenarios))
        )
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(runner)
            tmp_path = tf.name
        try:
            proc = subprocess.run(
                [NODE_BIN, tmp_path],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Node VM harness failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            return json.loads(proc.stdout.strip())
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    def test_24h_leading_trailing_7d_all_single_empty_and_i18n(self):
        # Fixed base timestamp (2026-12-21T20:00:00+08:00 -> 1797854400)
        t_end = 1797854400
        t_24h_start = t_end - 86400
        t_7d_start = t_end - 7 * 86400

        def pt(ts, iso, gw=10.0, cw=5.0, idle=False, offline_gap=False, gap_before=60.0):
            return {
                "ts": ts,
                "iso": iso,
                "gw": gw,
                "cw": cw,
                "rawGw": gw,
                "rawCw": cw,
                "dgw": 0.0,
                "dcw": 0.0,
                "idle": idle,
                "offlineGap": offline_gap,
                "gapBeforeSec": gap_before,
                "resetGw": False,
                "resetCw": False,
            }

        lead_series = [
            pt(t_24h_start + 14 * 3600, "2026-12-21 10:00:00", gw=10.29, offline_gap=True, gap_before=58909.3),
            pt(t_24h_start + 19 * 3600, "2026-12-21 15:00:00", gw=11.0, offline_gap=False, gap_before=18000.0),
            pt(t_end, "2026-12-21 20:00:00", gw=12.0, offline_gap=False, gap_before=18000.0),
        ]

        trail_series = [
            pt(t_24h_start, "2026-12-20 20:00:00", gw=3.0),
            pt(t_24h_start + 6 * 3600, "2026-12-21 02:00:00", gw=4.0),
            pt(t_24h_start + 12 * 3600, "2026-12-21 08:00:00", gw=5.0),
        ]

        seven_d_series = [
            pt(t_7d_start + 2 * 86400, "2026-12-16 20:00:00", gw=2.0, offline_gap=True, gap_before=2 * 86400),
            pt(t_7d_start + 5 * 86400, "2026-12-19 20:00:00", gw=8.0),
            pt(t_end, "2026-12-21 20:00:00", gw=12.0),
        ]

        single_pt_series = [
            pt(t_24h_start + 12 * 3600, "2026-12-21 08:00:00", gw=9.5, cw=4.0, offline_gap=True, gap_before=50000.0),
        ]

        scenarios = [
            {
                "name": "24h_leading_zh",
                "lang": "zh-CN",
                "windowKey": "24h",
                "windowRange": {"startTs": t_24h_start, "endTs": t_end},
                "series": lead_series,
                "width": 440,
                "expectedTMin": t_24h_start,
                "expectedTMax": t_end,
                "expectedMultiDay": False,
                "hoverClientX": 50,  # Inside leading 14h offline band
            },
            {
                "name": "24h_leading_en_narrow",
                "lang": "en",
                "windowKey": "24h",
                "windowRange": {"startTs": t_24h_start, "endTs": t_end},
                "series": lead_series,
                "width": 320,
                "expectedTMin": t_24h_start,
                "expectedTMax": t_end,
                "expectedMultiDay": False,
                "hoverClientX": 48,
            },
            {
                "name": "24h_trailing_en",
                "lang": "en",
                "windowKey": "24h",
                "windowRange": {"startTs": t_24h_start, "endTs": t_end},
                "series": trail_series,
                "width": 440,
                "expectedTMin": t_24h_start,
                "expectedTMax": t_end,
                "expectedMultiDay": False,
                "hoverClientX": 410,  # Inside trailing 12h offline band
            },
            {
                "name": "7d_window",
                "lang": "en",
                "windowKey": "7d",
                "windowRange": {"startTs": t_7d_start, "endTs": t_end},
                "series": seven_d_series,
                "width": 440,
                "expectedTMin": t_7d_start,
                "expectedTMax": t_end,
                "expectedMultiDay": True,
            },
            {
                "name": "all_window",
                "lang": "en",
                "windowKey": "all",
                "windowRange": {"startTs": t_7d_start, "endTs": t_end},
                "series": lead_series,
                "width": 440,
                "expectedTMin": lead_series[0]["ts"],
                "expectedTMax": lead_series[-1]["ts"],
                "expectedMultiDay": False,
            },
            {
                "name": "single_point_24h",
                "lang": "zh-CN",
                "windowKey": "24h",
                "windowRange": {"startTs": t_24h_start, "endTs": t_end},
                "series": single_pt_series,
                "width": 440,
                "expectedTMin": t_24h_start,
                "expectedTMax": t_end,
                "expectedMultiDay": False,
                "hoverClientX": 100,
            },
            {
                "name": "empty_series",
                "lang": "en",
                "windowKey": "24h",
                "windowRange": {"startTs": t_24h_start, "endTs": t_end},
                "series": [],
                "width": 440,
                "expectedTMin": t_24h_start,
                "expectedTMax": t_end,
                "expectedMultiDay": False,
            },
            {
                "name": "zero_rect_width_hover",
                "lang": "en",
                "windowKey": "24h",
                "windowRange": {"startTs": t_24h_start, "endTs": t_end},
                "series": lead_series,
                "width": 440,
                "rectWidth": 0,
                "expectedTMin": t_24h_start,
                "expectedTMax": t_end,
                "expectedMultiDay": False,
                "hoverClientX": 50,
            },
            {
                "name": "render_monitor_and_controls",
                "lang": "en",
                "windowKey": "24h",
                "windowRange": {"startTs": t_24h_start, "endTs": t_end},
                "series": lead_series,
                "width": 440,
                "expectedTMin": t_24h_start,
                "expectedTMax": t_end,
                "expectedMultiDay": False,
                "useRenderMonitor": True,
                "afterClickPool": "both",
                "afterToggleRaw": True,
            },
        ]

        res = self._run_vm_suite(scenarios)

        # 1) 24h leading offline gap (zh-CN, 440px -> 5 ticks)
        r = res["24h_leading_zh"]
        self.assertEqual(r["svgCount"], 1)
        self.assertEqual(r["emptyCount"], 0)
        bands = r["parsed"]["bands"]
        self.assertEqual(len(bands), 1)
        self.assertEqual(bands[0]["kind"], "leading")
        self.assertEqual(bands[0]["fill"], "url(#sleepHatch)")
        # plotW = 440 - 38 - 10 = 392; 14/24 * 392 ~= 228.7
        self.assertAlmostEqual(bands[0]["x"], 38.0, delta=0.5)
        self.assertAlmostEqual(bands[0]["width"], 392.0 * (14.0 / 24.0), delta=1.0)
        self.assertIn("离线时", r["parsed"]["sleepLabels"])
        ticks = r["parsed"]["ticks"]
        self.assertEqual(len(ticks), 5)
        self.assertEqual(ticks[0]["text"], r["expectedFirstTick"])
        self.assertEqual(ticks[-1]["text"], r["expectedLastTick"])
        self.assertTrue(r["hover"]["tipShow"])
        self.assertNotIn("NaN", r["hover"]["tipLeft"])
        self.assertNotIn("NaN", r["hover"]["crossX1"])
        self.assertIn("离线恢复", r["hover"]["tipHtml"])

        # 2) 24h leading offline gap (en, narrow 320px -> 3 ticks)
        r = res["24h_leading_en_narrow"]
        self.assertEqual(r["svgCount"], 1)
        self.assertEqual(len(r["parsed"]["ticks"]), 3)
        self.assertEqual(r["parsed"]["ticks"][0]["text"], r["expectedFirstTick"])
        self.assertEqual(r["parsed"]["ticks"][-1]["text"], r["expectedLastTick"])
        self.assertIn("Offline", r["parsed"]["sleepLabels"])
        self.assertIn("Back online", r["hover"]["tipHtml"])
        self.assertNotIn("NaN", r["hover"]["tipLeft"])

        # 3) 24h trailing offline gap
        r = res["24h_trailing_en"]
        self.assertEqual(r["svgCount"], 1)
        bands = r["parsed"]["bands"]
        self.assertEqual(len(bands), 1)
        self.assertEqual(bands[0]["kind"], "trailing")
        self.assertAlmostEqual(bands[0]["width"], 392.0 * 0.5, delta=1.0)
        self.assertIn("Offline", r["parsed"]["sleepLabels"])
        self.assertTrue(r["hover"]["tipShow"])
        self.assertNotIn("NaN", r["hover"]["tipLeft"])
        self.assertNotIn("NaN", r["hover"]["crossX1"])

        # 4) 7d multi-day window (MM-DD labels + leading band)
        r = res["7d_window"]
        self.assertEqual(r["svgCount"], 1)
        ticks = r["parsed"]["ticks"]
        self.assertEqual(len(ticks), 5)
        self.assertEqual(ticks[0]["text"], r["expectedFirstTick"])
        self.assertEqual(ticks[-1]["text"], r["expectedLastTick"])
        self.assertRegex(ticks[0]["text"], r"^\d{2}-\d{2}$")
        self.assertEqual(r["parsed"]["bands"][0]["kind"], "leading")
        self.assertAlmostEqual(r["parsed"]["bands"][0]["width"], 392.0 * (2.0 / 7.0), delta=1.0)

        # 5) 'all' window ignores wider windowRange and anchors to data bounds
        r = res["all_window"]
        self.assertEqual(r["svgCount"], 1)
        self.assertEqual(len(r["parsed"]["bands"]), 0)
        self.assertEqual(r["parsed"]["ticks"][0]["text"], r["expectedFirstTick"])
        self.assertEqual(r["parsed"]["ticks"][-1]["text"], r["expectedLastTick"])

        # 6) 1-point series renders dot + leading & trailing bands + full 24h ticks
        r = res["single_point_24h"]
        self.assertEqual(r["svgCount"], 1)
        self.assertEqual(r["emptyCount"], 0)
        self.assertEqual([b["kind"] for b in r["parsed"]["bands"]], ["leading", "trailing"])
        self.assertTrue(any(p["cls"] == "single-pt-gw" for p in r["parsed"]["singlePts"]))
        self.assertEqual(r["parsed"]["ticks"][0]["text"], r["expectedFirstTick"])
        self.assertEqual(r["parsed"]["ticks"][-1]["text"], r["expectedLastTick"])
        self.assertTrue(r["hover"]["tipShow"])
        self.assertNotIn("NaN", r["hover"]["tipLeft"])

        # 7) 0-point series shows empty message
        r = res["empty_series"]
        self.assertEqual(r["svgCount"], 0)
        self.assertEqual(r["emptyCount"], 1)
        self.assertIn("Not enough monitor samples", r["emptyText"])

        # 8) zero rect width hover does not produce NaN or open broken tooltip
        r = res["zero_rect_width_hover"]
        self.assertFalse(r["hover"]["tipShow"])

        # 9) renderMonitor + #poolGroup + #chkRawNoise keep full 24h window & leading band
        r = res["render_monitor_and_controls"]
        self.assertEqual(r["svgCount"], 1)
        self.assertEqual(r["parsed"]["bands"][0]["kind"], "leading")
        self.assertEqual(r["parsed"]["ticks"][0]["text"], r["expectedFirstTick"])
        self.assertEqual(r["parsed"]["ticks"][-1]["text"], r["expectedLastTick"])

    def test_pool_card_pending_prereservation_hint_i18n(self):
        if not NODE_BIN:
            self.skipTest("node binary not available")
        script = _extract_inline_script()
        cases = [
            {"name": "zh_pending", "lang": "zh-CN", "pending": 1.4362},
            {"name": "en_pending", "lang": "en", "pending": 1.4362},
            {"name": "zh_boundary", "lang": "zh-CN", "pending": 0.05},
            {"name": "en_boundary", "lang": "en", "pending": 0.05},
            {"name": "zh_zero", "lang": "zh-CN", "pending": 0.0},
            {"name": "en_below", "lang": "en", "pending": 0.04},
        ]
        harness = r"""
const vm = require('vm');
const elMap = new Map();
function makeEl(id = '', tag = 'div') {
  const s = new Set();
  return {
    id, tagName: tag.toUpperCase(), textContent: '', innerHTML: '', value: '',
    checked: false, hidden: false, clientWidth: 440, offsetWidth: 160,
    dataset: {}, style: {}, className: '', children: [],
    classList: {
      add: (...cs) => cs.forEach(c => s.add(c)),
      remove: (...cs) => cs.forEach(c => s.delete(c)),
      toggle: (c, f) => { if (f === undefined) { if (s.has(c)) { s.delete(c); return false; } s.add(c); return true; } if (f) s.add(c); else s.delete(c); return Boolean(f); },
      contains: c => s.has(c),
    },
    addEventListener() {}, setAttribute() {}, getAttribute() { return ''; },
    appendChild(c) { this.children.push(c); return c; },
    querySelectorAll() { return []; }, querySelector() { return null; },
    getBoundingClientRect() { return { left: 0, top: 0, width: 440, height: 215 }; },
    getContext() { return { fillStyle: '', fillRect() {}, getImageData: () => ({ data: [0,0,0,255] }) }; },
    closest() { return null; },
  };
}
const getEl = id => { if (!elMap.has(id)) elMap.set(id, makeEl(id)); return elMap.get(id); };
const doc = {
  hidden: false, documentElement: makeEl('html', 'html'), body: makeEl('body', 'body'),
  addEventListener() {}, getElementById: getEl,
  createElement: t => makeEl('', t), createElementNS: (_ns, t) => makeEl('', t),
  querySelectorAll: () => [], querySelector: () => null,
};
const ls = new Map();
const sandbox = {
  console, document: doc,
  window: { location: { origin: 'http://127.0.0.1:0', search: '' }, addEventListener() {}, getComputedStyle: () => ({ getPropertyValue: () => '' }), matchMedia: () => ({ matches: false, addEventListener() {} }) },
  getComputedStyle: () => ({ getPropertyValue: () => '' }),
  navigator: { language: 'zh-CN' },
  localStorage: { getItem: k => (ls.has(k) ? ls.get(k) : null), setItem: (k, v) => ls.set(k, String(v)) },
  fetch: async () => ({ ok: true, json: async () => ({}) }),
  setInterval: () => 0, clearInterval: () => {}, setTimeout: () => 0, clearTimeout: () => {},
  ResizeObserver: undefined, MutationObserver: undefined,
  URL, URLSearchParams, JSON, Intl, Date, Math, Number, String, Boolean, Array, Object, Map, Set,
  Infinity, NaN, isFinite, isNaN, parseFloat, parseInt,
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(__SCRIPT__, sandbox, { filename: 'dashboard_ui_inline.js' });

const out = {};
for (const c of __CASES__) {
  sandbox.__c = c;
  const payload = {
    hookEnabled: true,
    partial: false,
    live: {
      source: 'ls_rpc', ms: 12, billingMode: 'subscription',
      poolOrder: ['gemini_weekly'],
      pools: {
        gemini_weekly: {
          bucketId: 'gemini-weekly', label: 'Gemini Weekly', cadence: 'weekly',
          used: 4.284, remaining: 95.716, resetShort: '01-01 07:34', disabled: false,
        },
      },
    },
    reconciliation: {
      week: {
        geminiSince: '2026-12-25 07:34',
        coveragePartial: false,
        hasFallbackEst: false,
        gemini: {
          poolTotal: 2.8482, localEst: 1.2837, monActive: 1.2837, monIdleOnline: 1.5645,
          monOffline: 0.0, externalConcurrent: 0.0, externalTotal: 1.5645,
          tokenCorrectedGw: 0.0, pendingPreReservation: c.pending,
        },
        claude_gpt: { poolTotal: 0.0, localEst: 0.0, monOffline: 0.0, externalTotal: 0.0 },
      },
      today: { gemini: { poolTotal: 2.8482, externalTotal: 1.5645 } },
    },
    liveOverlay: {},
    monitor: { externalBursts24h: [], externalBursts7d: [] },
    periods: {
      today: { turns: 1, steps: 2, inTok: 1000, crTok: 0, outTok: 100, localEst: 1.2837, span: 2.8482, hasFallbackEst: false },
      week: { turns: 1, steps: 2, inTok: 1000, crTok: 0, outTok: 100, localEst: 1.2837, span: 2.8482, hasFallbackEst: false },
    },
    diagnostics: { geminiRatio: { ratio: 4.0 } },
  };
  sandbox.__payload = payload;
  vm.runInContext('langPref = __c.lang; renderOverview(__payload);', sandbox);
  out[c.name] = getEl('poolsGrid').innerHTML;
}
console.log(JSON.stringify(out));
"""
        runner = (
            harness
            .replace("__SCRIPT__", json.dumps(script))
            .replace("__CASES__", json.dumps(cases))
        )
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(runner)
            tmp_path = tf.name
        try:
            proc = subprocess.run([NODE_BIN, tmp_path], capture_output=True, text=True, check=False)
            self.assertEqual(
                proc.returncode,
                0,
                f"Node VM pool card test failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            res = json.loads(proc.stdout.strip())
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

        self.assertIn("我 -1.3% · 别人 -1.6% · 预扣 ~1.4%", res["zh_pending"])
        self.assertIn("Mine -1.3% · Ext -1.6% · Hold ~1.4%", res["en_pending"])
        self.assertIn(" · 预扣 ~0.1%", res["zh_boundary"])
        self.assertIn(" · Hold ~0.1%", res["en_boundary"])
        self.assertNotIn("预扣", res["zh_zero"])
        self.assertNotIn("Hold", res["en_below"])

    def test_render_changes_table_filters_and_i18n(self):
        if not NODE_BIN:
            self.skipTest("node binary not available")
        script = _extract_inline_script()
        sample_changes = [
            {
                "iso": "2026-12-25 10:52:00",
                "startIso": "2026-12-25 10:10:00",
                "endIso": "2026-12-25 10:52:00",
                "durationMin": 42,
                "tickCount": 30,
                "gw": 2.7,
                "dgw": 1.33,
                "cw": 80.0,
                "dcw": 0.0,
                "kind": "active",
                "resetPools": [],
                "inPlacePools": [],
                "prevGw": None,
                "prevCw": None,
                "hasConcurrent": False,
                "concurrentGwDelta": 0.0,
                "localActive": 1,
                "idleSec": 5,
            },
            {
                "iso": "2026-12-25 07:34:24",
                "startIso": "2026-12-25 07:34:24",
                "endIso": "2026-12-25 07:34:24",
                "durationMin": 0,
                "tickCount": 1,
                "gw": 0.0,
                "dgw": 0.0,
                "cw": 80.0,
                "dcw": 0.0,
                "kind": "reset",
                "resetPools": ["gw"],
                "inPlacePools": ["gw"],
                "prevGw": 82.8,
                "prevCw": 80.0,
                "hasConcurrent": False,
                "concurrentGwDelta": 0.0,
            },
            {
                "iso": "2026-12-25 01:05:48",
                "startIso": "2026-12-25 01:05:48",
                "endIso": "2026-12-25 01:05:48",
                "durationMin": 0,
                "tickCount": 1,
                "gw": 82.8,
                "dgw": 0.0,
                "cw": 80.0,
                "dcw": 0.0,
                "kind": "reset",
                "resetPools": ["g5"],
                "inPlacePools": [],
                "prevGw": 82.8,
                "prevCw": 80.0,
                "hasConcurrent": False,
                "concurrentGwDelta": 0.0,
            },
            {
                "iso": "2026-12-24 15:03:00",
                "startIso": "2026-12-24 14:52:00",
                "endIso": "2026-12-24 15:03:00",
                "durationMin": 11,
                "tickCount": 2,
                "gw": 76.9,
                "dgw": 2.0,
                "cw": 80.0,
                "dcw": 0.0,
                "kind": "idle",
                "resetPools": [],
                "inPlacePools": [],
                "prevGw": None,
                "prevCw": None,
                "hasConcurrent": False,
                "concurrentGwDelta": 0.0,
                "idleSec": 660,
            },
            {
                "iso": "2026-12-24 13:45:00",
                "startIso": "2026-12-24 13:27:00",
                "endIso": "2026-12-24 13:45:00",
                "durationMin": 18,
                "tickCount": 12,
                "gw": 74.9,
                "dgw": 2.08,
                "cw": 80.0,
                "dcw": 5.5,
                "kind": "active",
                "resetPools": [],
                "inPlacePools": [],
                "prevGw": None,
                "prevCw": None,
                "hasConcurrent": True,
                "concurrentGwDelta": 1.45,
                "localActive": 1,
                "idleSec": 5,
            },
            {
                "iso": "2026-12-22 11:08:45",
                "startIso": "2026-12-21 10:33:47",
                "endIso": "2026-12-22 11:08:45",
                "durationMin": 1475,
                "tickCount": 1,
                "gw": 34.7,
                "dgw": 6.95,
                "cw": 0.0,
                "dcw": 0.0,
                "kind": "offline",
                "gapSec": 88498,
                "resetPools": [],
                "inPlacePools": [],
                "prevGw": None,
                "prevCw": None,
                "hasConcurrent": False,
                "concurrentGwDelta": 0.0,
            },
        ]
        harness = r"""
const vm = require('vm');
const elMap = new Map();
function makeEl(id = '', tag = 'div') {
  const s = new Set();
  return {
    id, tagName: tag.toUpperCase(), textContent: '', innerHTML: '', value: '',
    checked: false, hidden: false, clientWidth: 440, offsetWidth: 160,
    dataset: {}, style: {}, className: '', children: [],
    classList: {
      add: (...cs) => cs.forEach(c => s.add(c)),
      remove: (...cs) => cs.forEach(c => s.delete(c)),
      toggle: (c, f) => { if (f === undefined) { if (s.has(c)) { s.delete(c); return false; } s.add(c); return true; } if (f) s.add(c); else s.delete(c); return Boolean(f); },
      contains: c => s.has(c),
    },
    addEventListener() {}, setAttribute() {}, getAttribute() { return ''; },
    appendChild(c) { this.children.push(c); return c; },
    querySelectorAll() { return []; }, querySelector() { return null; },
    getBoundingClientRect() { return { left: 0, top: 0, width: 440, height: 215 }; },
    getContext() { return { fillStyle: '', fillRect() {}, getImageData: () => ({ data: [0,0,0,255] }) }; },
    closest() { return null; },
  };
}
const getEl = id => { if (!elMap.has(id)) elMap.set(id, makeEl(id)); return elMap.get(id); };
const doc = {
  hidden: false, documentElement: makeEl('html', 'html'), body: makeEl('body', 'body'),
  addEventListener() {}, getElementById: getEl,
  createElement: t => makeEl('', t), createElementNS: (_ns, t) => makeEl('', t),
  querySelectorAll: () => [], querySelector: () => null,
};
const ls = new Map();
const sandbox = {
  console, document: doc,
  window: { location: { origin: 'http://127.0.0.1:0', search: '' }, addEventListener() {}, getComputedStyle: () => ({ getPropertyValue: () => '' }), matchMedia: () => ({ matches: false, addEventListener() {} }) },
  getComputedStyle: () => ({ getPropertyValue: () => '' }),
  navigator: { language: 'zh-CN' },
  localStorage: { getItem: k => (ls.has(k) ? ls.get(k) : null), setItem: (k, v) => ls.set(k, String(v)) },
  fetch: async () => ({ ok: true, json: async () => ({}) }),
  setInterval: () => 0, clearInterval: () => {}, setTimeout: () => 0, clearTimeout: () => {},
  ResizeObserver: undefined, MutationObserver: undefined,
  URL, URLSearchParams, JSON, Intl, Date, Math, Number, String, Boolean, Array, Object, Map, Set,
  Infinity, NaN, isFinite, isNaN, parseFloat, parseInt,
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(__SCRIPT__, sandbox, { filename: 'dashboard_ui_inline.js' });

const payload = { monitor: { recentChanges: __CHANGES__ } };
sandbox.__payload = payload;
const out = {};
for (const lang of ['zh-CN', 'en']) {
  for (const flt of ['all', 'ext', 'reset']) {
    sandbox.__lang = lang;
    sandbox.__flt = flt;
    vm.runInContext('langPref = __lang; chgFilter = __flt; renderChangesTable(__payload);', sandbox);
    const html = getEl('changesBody').innerHTML;
    out[`${lang}:${flt}`] = {
      html,
      rowCount: (html.match(/<tr>/g) || []).length,
    };
  }
}
console.log(JSON.stringify(out));
"""
        runner = (
            harness
            .replace("__SCRIPT__", json.dumps(script))
            .replace("__CHANGES__", json.dumps(sample_changes))
        )
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(runner)
            tmp_path = tf.name
        try:
            proc = subprocess.run([NODE_BIN, tmp_path], capture_output=True, text=True, check=False)
            self.assertEqual(
                proc.returncode,
                0,
                f"Node VM changes table test failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            res = json.loads(proc.stdout.strip())
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

        # All filter: all 6 rows rendered
        self.assertEqual(res["zh-CN:all"]["rowCount"], 6)
        self.assertEqual(res["en:all"]["rowCount"], 6)
        self.assertIn("12-25 10:10–10:52", res["zh-CN:all"]["html"])
        self.assertIn("12-21 10:33–12-22 11:08", res["zh-CN:all"]["html"])
        self.assertIn("12-25 07:34:24", res["zh-CN:all"]["html"])
        self.assertIn("17.2% → 100.0%", res["zh-CN:all"]["html"])
        self.assertIn("Gemini 周重置 (原地)", res["zh-CN:all"]["html"])
        self.assertIn("Gemini Wk Reset (in-place)", res["en:all"]["html"])
        self.assertIn("你正在用 · 42m", res["zh-CN:all"]["html"])
        self.assertIn("Active · 42m", res["en:all"]["html"])
        self.assertIn("你正在用 · 18m · 含并发 -1.45%", res["zh-CN:all"]["html"])
        self.assertIn("Active · 18m · +1.45% ext", res["en:all"]["html"])
        self.assertIn("(-2.08%)", res["zh-CN:all"]["html"])
        self.assertNotIn("(-0.00%)", res["zh-CN:all"]["html"])

        # External filter: idle + offline + active(hasConcurrent) = 3 rows
        self.assertEqual(res["zh-CN:ext"]["rowCount"], 3)
        self.assertEqual(res["en:ext"]["rowCount"], 3)
        self.assertIn("别人用了 · 11m", res["zh-CN:ext"]["html"])
        self.assertIn("External · 11m", res["en:ext"]["html"])
        self.assertIn("离线时(24h35m)", res["zh-CN:ext"]["html"])
        self.assertIn("Offline (24h35m)", res["en:ext"]["html"])
        # On active+hasConcurrent row in External filter: shows concurrent delta (-1.45%), NOT total (-2.08%) or local C/G (-5.50%)
        self.assertIn("(-1.45%)", res["zh-CN:ext"]["html"])
        self.assertNotIn("(-2.08%)", res["zh-CN:ext"]["html"])
        self.assertNotIn("(-5.50%)", res["zh-CN:ext"]["html"])
        self.assertIn('<span class="pill ext">你正在用 · 18m · 含并发 -1.45%</span>', res["zh-CN:ext"]["html"])

        # Reset filter: 2 reset rows only
        self.assertEqual(res["zh-CN:reset"]["rowCount"], 2)
        self.assertEqual(res["en:reset"]["rowCount"], 2)
        self.assertIn("Gemini 周重置 (原地)", res["zh-CN:reset"]["html"])
        self.assertIn("Gemini 5h 重置", res["zh-CN:reset"]["html"])
        self.assertIn("Gemini Wk Reset (in-place)", res["en:reset"]["html"])
        self.assertIn("Gemini 5h Reset", res["en:reset"]["html"])
        self.assertNotIn("(-0.00%)", res["zh-CN:reset"]["html"])


if __name__ == "__main__":
    unittest.main()
