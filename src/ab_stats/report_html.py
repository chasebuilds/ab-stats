"""Self-contained frosted-glass HTML report. No external URLs, fonts or scripts.

The page embeds the analysis result as JSON and renders it with a small
script. Views: Memo, Metrics, Guardrails, Checks, Bayesian, Planning.
Light and dark themes follow the system setting; ?theme=dark or ?theme=light
in the URL forces one (used for the screenshots).
"""

from __future__ import annotations

import json

from .export import _clean
from .memo import VERDICT_LABEL


def _payload(result: dict) -> str:
    raw = json.dumps(_clean(result), allow_nan=False)
    # Keep the JSON inert inside <script>: no closing tags, no HTML comment openers.
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render(result: dict) -> str:
    title = "A/B Test Report"
    return _PAGE.replace("__TITLE__", title).replace("__DATA__", _payload(result)).replace(
        "__LABELS__", json.dumps(VERDICT_LABEL))


_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>__TITLE__</title>
<style>
:root {
  --wall: #cdb9a3; --wall-2: #e9ddcf; --wood: #6b4a33; --wood-2: #8a6447; --floor: #b89a80; --glow: #fff6e6; --leaf: #6f7f52; --sofa-1: #4a3a30; --sofa-2: #2c221c;
  --ink: #2a2019; --ink-2: rgba(42, 32, 25, .66); --ink-3: rgba(42, 32, 25, .42);
  --glass: rgba(255, 250, 244, .20); --glass-edge: rgba(255, 255, 255, .55); --card: rgba(255, 252, 248, .52); --card-hi: rgba(255, 255, 255, .78); --solidcard: rgba(255, 252, 248, .86);
  --shadow: rgba(70, 40, 20, .22);
  --me: #e2583a; --good: #1a8a66; --good-bg: rgba(31, 154, 114, .14); --bad: #c13f27; --bad-bg: rgba(226, 88, 58, .14); --warn: #9a5e0c; --warn-bg: rgba(200, 130, 20, .15);
  --solid: #2a2019; --solid-fg: #fbf5ee; --orb-hi: #fff; --orb-lo: #3f6532; --a: #3f6f9a; --b: #e2583a;
  --f-ui: "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif; --f-num: "Cascadia Mono", ui-monospace, "SFMono-Regular", Consolas, monospace;
  --r-lg: 28px; --r-md: 18px; --r-pill: 999px;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --wall: #2a1f19; --wall-2: #3b2c22; --wood: #1d140e; --wood-2: #33241a; --floor: #241a14; --glow: #ffb867; --leaf: #2f3a24;
  --ink: #f6ece2; --ink-2: rgba(246, 236, 226, .70); --ink-3: rgba(246, 236, 226, .44);
  --glass: rgba(34, 24, 18, .32); --glass-edge: rgba(255, 255, 255, .14); --card: rgba(48, 36, 28, .55); --card-hi: rgba(70, 54, 42, .75); --solidcard: rgba(40, 30, 23, .9);
  --shadow: rgba(0, 0, 0, .45); --me: #ff7a55; --good: #4fd1a1; --good-bg: rgba(79, 209, 161, .14); --bad: #ff8a6a; --bad-bg: rgba(255, 122, 85, .16); --warn: #f0b45a; --warn-bg: rgba(240, 180, 90, .15);
  --solid: #f6ece2; --solid-fg: #2a2019; --a: #8fb8e0; --b: #ff7a55; color-scheme: dark } }
:root[data-theme="dark"] {
  --wall: #2a1f19; --wall-2: #3b2c22; --wood: #1d140e; --wood-2: #33241a; --floor: #241a14; --glow: #ffb867; --leaf: #2f3a24;
  --ink: #f6ece2; --ink-2: rgba(246, 236, 226, .70); --ink-3: rgba(246, 236, 226, .44);
  --glass: rgba(34, 24, 18, .32); --glass-edge: rgba(255, 255, 255, .14); --card: rgba(48, 36, 28, .55); --card-hi: rgba(70, 54, 42, .75); --solidcard: rgba(40, 30, 23, .9);
  --shadow: rgba(0, 0, 0, .45); --me: #ff7a55; --good: #4fd1a1; --good-bg: rgba(79, 209, 161, .14); --bad: #ff8a6a; --bad-bg: rgba(255, 122, 85, .16); --warn: #f0b45a; --warn-bg: rgba(240, 180, 90, .15);
  --solid: #f6ece2; --solid-fg: #2a2019; --a: #8fb8e0; --b: #ff7a55; color-scheme: dark }

* { box-sizing: border-box }
html, body { min-height: 100%; margin: 0 }
body { background: var(--wall); color: var(--ink); font-family: var(--f-ui); font-size: 14px; line-height: 1.5; -webkit-font-smoothing: antialiased }
.num { font-family: var(--f-num); font-variant-numeric: tabular-nums; letter-spacing: -.02em }

.room { position: fixed; inset: 0; z-index: 0; overflow: hidden;
  background: radial-gradient(60% 50% at 78% 18%, var(--glow), transparent 70%), linear-gradient(180deg, var(--wall-2) 0%, var(--wall) 62%, var(--floor) 62.2%, var(--floor) 100%) }
.room i { position: absolute; display: block }
.room .panel { left: 0; top: 0; width: 13%; height: 70%; background: repeating-linear-gradient(90deg, var(--wood) 0 18px, var(--wood-2) 18px 22px) }
.room .shelf { right: 6%; top: 8%; width: 30%; height: 46%; border-radius: 6px; background: linear-gradient(180deg, var(--wood-2), var(--wood)); box-shadow: inset 0 -14px 0 rgba(0,0,0,.18) }
/* Subject object: a framed A | B split poster on the shelf wall */
.room .poster { right: 9%; top: 11%; width: 24%; height: 34%; border-radius: 4px; border: 6px solid var(--wood);
  background: linear-gradient(90deg, var(--a) 0 49.5%, var(--glow) 49.5% 50.5%, var(--b) 50.5% 100%); opacity: .85 }
.room .sofa { left: -4%; bottom: 8%; width: 34%; height: 22%; border-radius: 40px 40px 12px 12px; background: linear-gradient(180deg, var(--sofa-1), var(--sofa-2)) }
.room .lamp { left: 26%; top: 18%; width: 160px; height: 160px; border-radius: 50%; background: radial-gradient(circle, var(--glow) 0%, transparent 65%) }
.room .plant { right: 2%; bottom: 14%; width: 120px; height: 240px; border-radius: 60px 60px 20px 20px; background: radial-gradient(ellipse at 50% 30%, var(--leaf), transparent 70%) }
.room .table { left: 40%; bottom: 4%; width: 26%; height: 9%; border-radius: 50%; background: radial-gradient(ellipse, var(--wood-2), var(--wood) 70%, transparent 72%) }

.glass { background: var(--glass); -webkit-backdrop-filter: blur(26px) saturate(150%); backdrop-filter: blur(26px) saturate(150%);
  border: 1px solid var(--glass-edge); box-shadow: inset 0 1px 0 var(--glass-edge), 0 24px 60px -20px var(--shadow) }
.card { background: var(--card); border: 1px solid var(--glass-edge); border-radius: var(--r-md); box-shadow: inset 0 1px 0 var(--glass-edge);
  transition: transform .25s cubic-bezier(.2,.8,.2,1), background .25s }
.card.lift:hover { transform: translateY(-4px); background: var(--card-hi) }
.card.solid-read { background: var(--solidcard) }

.app { position: relative; z-index: 1; max-width: 1180px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px;
  padding-block: 18px 110px; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)) }
.bar { display: flex; align-items: center; gap: 12px; padding: 7px 8px; border-radius: var(--r-pill) }
.who { display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: 13px; white-space: nowrap }
.who b { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; background: var(--solid); color: var(--solid-fg); font-size: 11px; letter-spacing: .04em }
.mid { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; max-width: 440px; margin: 0 auto; padding: 7px 14px; border-radius: var(--r-pill); background: var(--card); font-size: 13px; color: var(--ink-2); overflow: hidden; white-space: nowrap; text-overflow: ellipsis }
.mid .orb { flex: none; width: 14px; height: 14px; border-radius: 50%; background: radial-gradient(circle at 35% 35%, var(--orb-hi), var(--me) 55%, var(--orb-lo)) }
.chip { font: inherit; font-size: 12px; padding: 6px 12px; border-radius: var(--r-pill); background: var(--card); white-space: nowrap; color: var(--ink-2); border: 0 }
button.chip { cursor: pointer }
.stage { border-radius: var(--r-lg); padding: clamp(18px, 3vw, 30px); min-height: 60vh }
.head { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; margin-bottom: 6px }
h1 { margin: 0; font-size: clamp(24px, 3.4vw, 32px); font-weight: 600; letter-spacing: -.025em; text-wrap: balance }
.sub { margin: 4px 0 0; color: var(--ink-2); max-width: 70ch }
.tag { font-family: var(--f-num); font-size: 11px; padding: 7px 12px; border-radius: var(--r-pill); background: var(--solid); color: var(--solid-fg); white-space: nowrap }
.view { animation: unfrost .45s cubic-bezier(.2,.8,.2,1) both; display: flex; flex-direction: column; gap: 14px }
@keyframes unfrost { from { filter: blur(14px); opacity: .25; transform: scale(.985) } to { filter: none; opacity: 1; transform: none } }

.verdict { display: grid; grid-template-columns: auto 1fr; gap: 18px; align-items: center; padding: 18px 22px }
.verdict .badge { font-family: var(--f-num); font-size: 15px; font-weight: 600; letter-spacing: .06em; padding: 12px 18px; border-radius: 14px; color: #fff; background: var(--c); white-space: nowrap }
.verdict h2 { margin: 0 0 4px; font-size: 19px; font-weight: 600 }
.verdict ul { margin: 0; padding-left: 18px }
.tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px }
.tile { padding: 16px 18px; display: flex; flex-direction: column; gap: 6px; min-width: 0 }
.tile .lbl { font-size: 12px; color: var(--ink-2); display: flex; align-items: center; gap: 6px }
.tile .big { font-size: 28px; font-weight: 500 }
.tile .big small { font-size: 15px; opacity: .55 }
.tile.solid { background: var(--solid); color: var(--solid-fg); border-color: transparent }
.tile.solid .lbl, .tile.solid .note { color: inherit; opacity: .78 }
.note { font-size: 12px; color: var(--ink-2) }
.pill { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: var(--r-pill); width: fit-content; white-space: nowrap }
.pill.good { background: var(--good-bg); color: var(--good) } .pill.bad { background: var(--bad-bg); color: var(--bad) }
.pill.warn { background: var(--warn-bg); color: var(--warn) } .pill.flat { background: var(--card); color: var(--ink-2) }
.grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 14px }
.panel-card { padding: 18px 20px; min-width: 0 }
.panel-card h2 { margin: 0 0 8px; font-size: 15px; font-weight: 600; display: flex; align-items: center; gap: 6px; flex-wrap: wrap }
.panel-card p { margin: 0 0 10px; max-width: 72ch } .panel-card p:last-child { margin-bottom: 0 }
.row-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 8px; margin-bottom: 12px }
.row-head h2 { margin: 0 }
.legend { display: flex; gap: 14px; font-size: 12px; color: var(--ink-2); flex-wrap: wrap }
.legend span { display: inline-flex; align-items: center; gap: 6px }
.legend .sw { width: 14px; height: 8px; border-radius: 3px; background: var(--c) }
.legend .tk { width: 2px; height: 12px; border-radius: 1px; background: var(--ink) }
.legend .mg { width: 2px; height: 12px; border-left: 2px dashed var(--bad) }

/* Interval chart: dot = estimate, bar = 95% CI, dark line = zero, dashed = guardrail margin */
.fc { display: grid; grid-template-columns: minmax(130px, 230px) minmax(0, 1fr) minmax(120px, auto); column-gap: 14px; row-gap: 4px; align-items: center }
.fc .row { display: contents }
.fc .name { font-size: 13px; padding: 4px 0; min-width: 0; overflow-wrap: anywhere }
.fc .name small { display: block; font-size: 11px; color: var(--ink-3) }
.fc .row:hover .name, .fc .row:focus-visible .name { color: var(--me) }
.fc .row:focus-visible { outline: none }
.ftrack { position: relative; height: 28px; border-radius: 6px }
.fc .row:hover .ftrack, .fc .row:focus-visible .ftrack { background: var(--card) }
.ftrack::before { content: ""; position: absolute; inset: 12px 0 auto; height: 4px; background: var(--ink-3); opacity: .22; border-radius: 4px }
.ftrack .ci { position: absolute; top: 10px; height: 8px; border-radius: 4px; background: var(--c); opacity: .55 }
.ftrack .pt { position: absolute; top: 7px; width: 14px; height: 14px; margin-left: -7px; border-radius: 50%; background: var(--c); box-shadow: 0 0 0 2px var(--card-hi) }
.ftrack .zero { position: absolute; top: 1px; width: 2px; height: 26px; margin-left: -1px; background: var(--ink); border-radius: 1px }
.ftrack .margin { position: absolute; top: 1px; height: 26px; margin-left: -1px; border-left: 2px dashed var(--bad) }
.ftrack .bar { position: absolute; left: 0; top: 8px; height: 12px; border-radius: 0 4px 4px 0; background: var(--c) }
.fc .val { font-size: 12px; white-space: nowrap; text-align: right }
.axis { position: relative; height: 16px; font-size: 10.5px; color: var(--ink-3); margin-top: 4px }
.axis span { position: absolute; transform: translateX(-50%) }

table { width: 100%; border-collapse: collapse; font-size: 13px }
th { text-align: left; font-weight: 500; color: var(--ink-2); font-size: 12px; padding: 0 10px 10px; white-space: nowrap }
td { padding: 9px 10px; border-top: 1px solid var(--glass-edge); vertical-align: top }
tbody tr:hover td { background: var(--card) }
td.n, th.n { text-align: right; white-space: nowrap }
.scroll { overflow-x: auto } .scroll table { min-width: 380px } .scroll table.wide { min-width: 760px }
ul.plain { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; max-width: 80ch }
.hint { font-size: 11.5px; color: var(--ink-3); margin-top: 10px }
pre { margin: 0; font: 12px/1.55 var(--f-num); overflow-x: auto; white-space: pre-wrap }

[data-tip] { cursor: help }
.i { flex: none; display: inline-grid; place-items: center; width: 15px; height: 15px; border-radius: 50%; font-size: 10px; font-weight: 700; line-height: 1; border: 1px solid currentColor; opacity: .7 }
.i:hover, .i:focus-visible { opacity: 1 }
.tip { position: fixed; z-index: 30; left: 0; top: 0; max-width: min(320px, calc(100vw - 24px)); padding: 11px 13px; border-radius: 14px;
  background: var(--solid); color: var(--solid-fg); font-size: 12.5px; line-height: 1.5; box-shadow: 0 14px 34px -10px var(--shadow);
  pointer-events: none; opacity: 0; transform: translateY(4px); transition: opacity .15s, transform .15s }
.tip.on { opacity: 1; transform: none }
.tip .t { display: block; font-weight: 600; margin-bottom: 3px }
.tip .r { display: flex; justify-content: space-between; gap: 14px }
.tip .v { font-family: var(--f-num); font-variant-numeric: tabular-nums }
.tip hr { border: 0; border-top: 1px solid currentColor; opacity: .2; margin: 7px 0 }

.dock { position: fixed; z-index: 5; left: 50%; transform: translateX(-50%); bottom: calc(16px + env(safe-area-inset-bottom, 0px));
  display: flex; gap: 4px; padding: 6px; border-radius: var(--r-pill); max-width: calc(100vw - 24px); overflow-x: auto }
.dock button { font: inherit; font-size: 13px; font-weight: 500; color: var(--ink-2); background: transparent; border: 0; padding: 9px 15px; border-radius: var(--r-pill); cursor: pointer; transition: background .2s, color .2s; white-space: nowrap }
.dock button:hover { color: var(--ink) }
.dock button[aria-current="page"] { background: var(--card-hi); color: var(--ink); box-shadow: 0 4px 14px -6px var(--shadow) }
button:focus-visible, [tabindex]:focus-visible { outline: 2px solid var(--me); outline-offset: 2px }

@media (prefers-reduced-motion: reduce) { .view { animation: none } .card, .tip, .dock button { transition: none } }
@media (max-width: 860px) { .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)) } .bar .chip.src { display: none } }
@media (max-width: 560px) {
  .who span { display: none }
  .verdict { grid-template-columns: 1fr }
  .fc { grid-template-columns: minmax(0, 1fr) auto }
  .fc .name { grid-column: 1 / -1; margin-top: 6px }
  .fc .axis-l, .fc .axis-r { display: none }
  .tile .big { font-size: 22px }
  .dock button { padding: 9px 10px; font-size: 12.5px }
}
</style>
</head>
<body>
<div class="room" aria-hidden="true"><i class="panel"></i><i class="shelf"></i><i class="poster"></i><i class="lamp"></i><i class="sofa"></i><i class="plant"></i><i class="table"></i></div>

<div class="app">
  <header class="bar glass">
    <div class="who" data-tip="who" tabindex="0"><b>AB</b><span>ab-stats</span></div>
    <div class="mid" id="mid"><span class="orb" aria-hidden="true"></span><span id="mid-t"></span></div>
    <span class="chip src num" id="chip" data-tip="data" tabindex="0"></span>
    <button type="button" class="chip" id="theme" aria-label="Switch light or dark theme">Theme</button>
  </header>
  <main class="stage glass" id="stage"></main>
</div>

<nav class="dock glass" aria-label="Views">
  <button type="button" data-view="memo">Memo</button>
  <button type="button" data-view="metrics">Metrics</button>
  <button type="button" data-view="guardrails">Guardrails</button>
  <button type="button" data-view="checks">Checks</button>
  <button type="button" data-view="bayes">Bayesian</button>
  <button type="button" data-view="plan">Planning</button>
</nav>
<div class="tip" id="tip" role="tooltip"></div>

<script type="application/json" id="data">__DATA__</script>
<script>
"use strict";
const R = JSON.parse(document.getElementById("data").textContent);
const LABELS = __LABELS__;
const stage = document.getElementById("stage"), tip = document.getElementById("tip");
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const isNum = x => typeof x === "number" && isFinite(x);
const pct = (x, d = 2, signed = true) => isNum(x) ? (signed && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "n/a";
const num = (x, d = 4) => !isNum(x) ? "n/a" : Math.abs(x) >= 1000 ? x.toLocaleString("en-US", {maximumFractionDigits: 1}) : Math.abs(x) >= 1 ? x.toFixed(Math.min(d, 3)) : x.toFixed(d);
const pv = x => !isNum(x) ? "n/a" : x < 1e-4 ? "<0.0001" : x.toFixed(4);
const day = ts => isNum(ts) ? new Date(ts * 1000).toISOString().slice(0, 10) : "n/a";

const TIPS = {
  who: `<span class="t">ab-stats</span>Offline A/B test analysis: planning, SRM, frequentist and Bayesian reads, CUPED, Holm, guardrails and a decision memo.`,
  data: `<span class="t">Where the numbers come from</span>The experiment file named in the config, rolled up to one row per unit.`,
  verdict: `<span class="t">How the verdict is reached</span>SRM failure blocks everything. Otherwise: ship when the primary metric wins after Holm correction and every guardrail passes; don't ship when a guardrail fails, the treatment loses, or the CI rules out the planned lift; otherwise inconclusive.`,
  ci: `<span class="t">Relative lift with 95% CI</span>Treatment divided by control, minus 1. The bar is the confidence interval from the delta method. A bar that crosses the dark zero line means the data is consistent with no effect.`,
  holm: `<span class="t">Holm correction</span>Testing several variants or metrics raises the chance of a fluke win. Holm multiplies the smallest p by m, the next by m-1 and so on, and keeps the order. The primary metric and the secondary metrics are corrected as separate families.`,
  cuped: `<span class="t">CUPED</span>Subtracts the part of each unit's outcome that its pre-period behaviour predicts: y - theta (x - mean x). The estimate stays unbiased because the pre-period cannot be changed by the treatment; the noise goes down.`,
  srm: `<span class="t">Sample ratio mismatch</span>Chi-square goodness-of-fit test of the unit counts against the planned split. A tiny p-value means assignment or logging is broken, so the comparison is not trustworthy. The default threshold is 0.001.`,
  ni: `<span class="t">Non-inferiority</span>A guardrail passes when even the worst end of its 95% CI is better than the allowed degradation. It fails when even the best end is worse. Anything between is inconclusive.`,
  drift: `<span class="t">Effect drift</span>Units are split at the median exposure time. A novelty effect shows up as a bigger lift for early-exposed units that fades for later ones.`,
  bayes: `<span class="t">Bayesian read</span>Conversion: Beta(1,1) prior, Monte Carlo draws with a fixed seed. Means and ratios: normal approximation. Expected loss is how much you lose on average if you ship and are wrong, in the metric's own units.`,
  peek: `<span class="t">Peeking</span>Checking a running test every few days and stopping at the first p < 0.05 inflates false positives. The simulation runs A/A tests at this experiment's size. O'Brien-Fleming-type spending keeps the overall rate near alpha.`,
  mde: `<span class="t">Minimum detectable effect</span>The smallest true change this sample size finds with the planned power. Not the observed effect.`
};
let tipN = 0;
const dyn = html => { const k = "d" + (tipN++); TIPS[k] = html; return k };
const info = key => `<span class="i" data-tip="${key}" tabindex="0" aria-label="What does this mean?">?</span>`;
const metricOf = name => R.metrics.find(m => m.metric === name) || {};
const prim = R.metrics.filter(m => m.role === "primary"), sec = R.metrics.filter(m => m.role === "secondary"), grd = R.metrics.filter(m => m.role === "guardrail");
const goodSign = m => m.higher_is_better ? 1 : -1;
function tone(m) {
  const lo = m.rel_low * goodSign(m), hi = m.rel_high * goodSign(m);
  const a = Math.min(lo, hi), b = Math.max(lo, hi);
  return a > 0 ? "good" : b < 0 ? "bad" : "flat";
}
const toneVar = t => t === "good" ? "var(--good)" : t === "bad" ? "var(--bad)" : "var(--ink-3)";

function rowTip(m) {
  return `<span class="t">${esc(m.metric)}: ${esc(m.variant)} vs ${esc(m.control)}</span>${esc(m.test)}.<hr>
    <div class="r"><span>Control</span><span class="v">${num(m.control_value)}</span></div>
    <div class="r"><span>Treatment</span><span class="v">${num(m.treatment_value)}</span></div>
    <div class="r"><span>Absolute diff</span><span class="v">${num(m.diff)} [${num(m.ci_low)}, ${num(m.ci_high)}]</span></div>
    <div class="r"><span>Relative</span><span class="v">${pct(m.rel)} [${pct(m.rel_low)}, ${pct(m.rel_high)}]</span></div>
    <div class="r"><span>p / Holm p</span><span class="v">${pv(m.p_value)} / ${m.holm_p == null ? "-" : pv(m.holm_p)}</span></div>
    ${m.cuped ? `<div class="r"><span>CUPED variance cut</span><span class="v">${pct(m.variance_reduction, 1, false)}</span></div>` : ""}
    <div class="r"><span>P(better)</span><span class="v">${num(m.prob_better, 3)}</span></div><hr>
    ${m.higher_is_better ? "Higher is better." : "Lower is better."} n = ${m.n_control.toLocaleString()} / ${m.n_treatment.toLocaleString()}.`;
}

/* Interval chart on a symmetric relative scale */
function ciChart(rows, opts = {}) {
  if (!rows.length) return `<p class="note">No rows.</p>`;
  let span = 0.01;
  rows.forEach(m => [m.rel_low, m.rel_high, opts.margin ? (m._margin || 0) : 0].forEach(x => { if (isNum(x)) span = Math.max(span, Math.abs(x)) }));
  span *= 1.15;
  const pos = x => Math.max(0, Math.min(100, 50 + 50 * x / span));
  const ticks = [-span, -span / 2, 0, span / 2, span].map(t => `<span class="num" style="left:${pos(t)}%">${pct(t, Math.abs(span) < 0.05 ? 1 : 0)}</span>`).join("");
  return `<div class="fc">${rows.map(m => {
    const t = m._tone || tone(m), c = toneVar(t);
    const lo = pos(Math.min(m.rel_low, m.rel_high)), hi = pos(Math.max(m.rel_low, m.rel_high));
    const mg = isNum(m._margin) ? `<i class="margin" style="left:${pos(m._margin)}%"></i>` : "";
    return `<div class="row" data-tip="${dyn(m._tip || rowTip(m))}" tabindex="0" aria-label="${esc(m.metric)} ${esc(m.variant)}: ${pct(m.rel)}">
      <div class="name">${esc(m.metric)}<small>${esc(m.variant)}${m.cuped ? ", CUPED" : ""}${m.kind ? ", " + esc(m.kind) : ""}</small></div>
      <div class="ftrack"><i class="zero" style="left:${pos(0)}%"></i>${mg}<i class="ci" style="left:${lo}%;width:${Math.max(hi - lo, .6)}%;--c:${c}"></i><i class="pt" style="left:${pos(m.rel)}%;--c:${c}"></i></div>
      <div class="val num">${pct(m.rel)} <span style="color:var(--ink-3)">[${pct(m.rel_low, 1)}, ${pct(m.rel_high, 1)}]</span></div></div>`
  }).join("")}<div class="axis-l"></div><div class="axis">${ticks}</div><div class="axis-r"></div></div>`;
}

function verdictCard() {
  const v = R.verdict, c = {ship: "var(--good)", dont_ship: "var(--bad)", inconclusive: "var(--warn)", blocked: "var(--bad)"}[v.verdict];
  return `<section class="card verdict solid-read"><span class="badge" style="--c:${c}">${esc(LABELS[v.verdict])}</span>
    <div><h2>${esc(v.headline)} ${info("verdict")}</h2><ul class="plain">${v.reasons.map(r => `<li>${esc(r)}</li>`).join("")}</ul></div></section>`;
}

function memo() {
  const p = prim[0] || {}, s = R.srm, g = R.guardrails;
  const gp = g.filter(x => x.status === "pass").length;
  const vr = p.variance_reduction;
  return `<div class="head"><div><h1>${esc(R.experiment.name)}</h1>
    <p class="sub">Decision memo for the primary metric <b>${esc(R.experiment.primary)}</b>, ${R.data.units.toLocaleString()} units, exposures ${day(R.data.exposure_start)} to ${day(R.data.exposure_end)}.</p></div>
    <span class="tag">alpha ${R.experiment.alpha} | seed ${R.experiment.seed}</span></div>
  ${verdictCard()}
  <div class="tiles">
    <div class="card lift tile solid"><span class="lbl">Primary lift ${info("ci")}</span><span class="big num">${pct(p.rel)}</span><span class="note num">CI ${pct(p.rel_low, 1)} to ${pct(p.rel_high, 1)}</span></div>
    <div class="card lift tile"><span class="lbl">${prim.length > 1 ? "Best Holm p" : "p-value"} ${info("holm")}</span><span class="big num">${pv(Math.min(...prim.map(m => m.holm_p)))}</span><span class="pill ${prim.some(m => m.significant) ? "good" : "flat"}">${prim.some(m => m.significant) ? "significant" : "not significant"}</span></div>
    <div class="card lift tile"><span class="lbl">Sample ratio ${info("srm")}</span><span class="big num">${pv(s.p_value)}</span><span class="pill ${s.failed ? "bad" : "good"}">${s.failed ? "SRM failed" : "split looks right"}</span></div>
    <div class="card lift tile"><span class="lbl">Guardrails ${info("ni")}</span><span class="big num">${gp}<small>/${g.length}</small></span><span class="pill ${g.some(x => x.status === "fail") ? "bad" : gp === g.length ? "good" : "warn"}">${g.some(x => x.status === "fail") ? "a guardrail failed" : gp === g.length ? "all pass" : "some unproven"}</span></div>
  </div>
  <section class="card panel-card"><div class="row-head"><h2>Relative lift, 95% CI ${info("ci")}</h2>
    <div class="legend"><span><i class="sw" style="--c:var(--good)"></i>Better</span><span><i class="sw" style="--c:var(--bad)"></i>Worse</span><span><i class="sw" style="--c:var(--ink-3)"></i>Unclear</span><span><i class="tk"></i>No change</span></div></div>
    ${ciChart(prim.concat(sec))}<p class="hint">Hover, focus or tap a row for the numbers. ${isNum(vr) ? `CUPED cut the variance of the primary estimate by ${pct(vr, 1, false)}.` : ""}</p></section>
  ${R.verdict.caveats.length ? `<section class="card panel-card solid-read"><h2>Caveats</h2><ul class="plain">${R.verdict.caveats.map(c => `<li>${esc(c)}</li>`).join("")}</ul></section>` : ""}`;
}

function metricTable(rows) {
  return `<div class="scroll"><table class="wide"><thead><tr><th>Metric</th><th>Variant</th><th class="n">Control</th><th class="n">Treatment</th><th class="n">Diff [95% CI]</th><th class="n">Relative [95% CI]</th><th class="n">p</th><th class="n">Holm p</th><th>Test</th></tr></thead>
    <tbody>${rows.map(m => `<tr><td>${esc(m.metric)}</td><td>${esc(m.variant)}</td><td class="n num">${num(m.control_value)}</td><td class="n num">${num(m.treatment_value)}</td>
      <td class="n num">${num(m.diff)} [${num(m.ci_low)}, ${num(m.ci_high)}]</td><td class="n num">${pct(m.rel)} [${pct(m.rel_low)}, ${pct(m.rel_high)}]</td>
      <td class="n num">${pv(m.p_value)}</td><td class="n num">${m.holm_p == null ? "-" : pv(m.holm_p)}</td><td>${esc(m.test)}</td></tr>`).join("")}</tbody></table></div>`;
}
function metrics() {
  const cu = R.metrics.filter(m => m.cuped);
  return `<div class="head"><div><h1>Metrics</h1><p class="sub">Every metric against control. Primary decides; secondary is exploratory; guardrails are on their own view.</p></div></div>
  <section class="card panel-card solid-read"><h2>Primary ${info("holm")}</h2>${metricTable(prim)}</section>
  <section class="card panel-card solid-read"><h2>Secondary (exploratory)</h2>${sec.length ? metricTable(sec) : `<p class="note">None configured.</p>`}</section>
  <section class="card panel-card solid-read"><h2>CUPED: raw vs adjusted ${info("cuped")}</h2>${cu.length ? `<div class="scroll"><table class="wide"><thead><tr><th>Metric</th><th>Variant</th><th class="n">Raw diff [95% CI]</th><th class="n">CUPED diff [95% CI]</th><th class="n">Raw p</th><th class="n">CUPED p</th><th class="n">Corr(y, x)</th><th class="n">Variance cut</th></tr></thead>
    <tbody>${cu.map(m => `<tr><td>${esc(m.metric)}</td><td>${esc(m.variant)}</td><td class="n num">${num(m.raw_diff)} [${num(m.raw_ci_low)}, ${num(m.raw_ci_high)}]</td>
    <td class="n num">${num(m.diff)} [${num(m.ci_low)}, ${num(m.ci_high)}]</td><td class="n num">${pv(m.raw_p_value)}</td><td class="n num">${pv(m.p_value)}</td><td class="n num">${num(m.cuped_corr, 3)}</td><td class="n num">${pct(m.variance_reduction, 1, false)}</td></tr>`).join("")}</tbody></table></div>`
    : `<p class="note">No metric has a pre-period covariate.</p>`}</section>`;
}

function guardrails() {
  const rows = R.guardrails.map(g => {
    const m = R.metrics.find(x => x.metric === g.metric && x.variant === g.variant) || {};
    const t = g.status === "pass" ? "good" : g.status === "fail" ? "bad" : "warn";
    return Object.assign({}, m, {metric: g.metric, variant: g.variant, rel: g.worsening, rel_low: g.worsening_low, rel_high: g.worsening_high,
      _margin: g.margin, _tone: t === "warn" ? "flat" : t, kind: "worsening",
      _tip: `<span class="t">${esc(g.metric)}: ${esc(g.variant)}</span>Change in the bad direction (positive = worse).<hr>
        <div class="r"><span>Worsening</span><span class="v">${pct(g.worsening)}</span></div>
        <div class="r"><span>95% CI</span><span class="v">${pct(g.worsening_low)} to ${pct(g.worsening_high)}</span></div>
        <div class="r"><span>Allowed</span><span class="v">${pct(g.margin, 1, false)}</span></div><hr>Status: ${esc(g.status)}.`});
  });
  return `<div class="head"><div><h1>Guardrails</h1><p class="sub">Non-inferiority: the change in the bad direction must stay under the allowed degradation (dashed line), across the whole CI.</p></div></div>
  <section class="card panel-card"><div class="row-head"><h2>Worsening vs allowed ${info("ni")}</h2>
    <div class="legend"><span><i class="sw" style="--c:var(--good)"></i>Pass</span><span><i class="sw" style="--c:var(--bad)"></i>Fail</span><span><i class="sw" style="--c:var(--ink-3)"></i>Inconclusive</span><span><i class="mg"></i>Allowed</span></div></div>
    ${rows.length ? ciChart(rows, {margin: true}) : `<p class="note">No guardrails configured.</p>`}</section>
  ${R.guardrails.length ? `<section class="card panel-card solid-read"><h2>Table</h2><div class="scroll"><table class="wide"><thead><tr><th>Guardrail</th><th>Variant</th><th class="n">Control</th><th class="n">Treatment</th><th class="n">Worsening [95% CI]</th><th class="n">Allowed</th><th>Status</th></tr></thead>
    <tbody>${R.guardrails.map(g => `<tr><td>${esc(g.metric)}</td><td>${esc(g.variant)}</td><td class="n num">${num(g.control_value)}</td><td class="n num">${num(g.treatment_value)}</td>
    <td class="n num">${pct(g.worsening)} [${pct(g.worsening_low)}, ${pct(g.worsening_high)}]</td><td class="n num">${pct(g.margin, 1, false)}</td>
    <td><span class="pill ${g.status === "pass" ? "good" : g.status === "fail" ? "bad" : "warn"}">${esc(g.status)}</span></td></tr>`).join("")}</tbody></table></div></section>` : ""}`;
}

function checks() {
  const s = R.srm, d = R.data;
  const maxU = Math.max(...s.arms.map(a => Math.max(a.share, a.expected_share)));
  const srmChart = `<div class="fc">${s.arms.map(a => `<div class="row" data-tip="${dyn(`<span class="t">${esc(a.variant)}</span><div class="r"><span>Units</span><span class="v">${a.units.toLocaleString()}</span></div><div class="r"><span>Expected</span><span class="v">${Math.round(a.expected).toLocaleString()}</span></div><div class="r"><span>Share</span><span class="v">${pct(a.share, 2, false)} vs ${pct(a.expected_share, 2, false)}</span></div>`)}" tabindex="0">
      <div class="name">${esc(a.variant)}<small>${a.units.toLocaleString()} units</small></div>
      <div class="ftrack"><i class="bar" style="width:${100 * a.share / maxU / 1.1}%;--c:${s.failed ? "var(--bad)" : "var(--a)"}"></i><i class="zero" style="left:${100 * a.expected_share / maxU / 1.1}%"></i></div>
      <div class="val num">${pct(a.share, 2, false)} <span style="color:var(--ink-3)">vs ${pct(a.expected_share, 2, false)}</span></div></div>`).join("")}</div>`;
  const dr = R.drift.map(x => {
    const rows = x.cohorts.map(c => ({metric: "cohort " + c.cohort, variant: day(c.start) + " to " + day(c.end), rel: c.rel, rel_low: c.rel_low, rel_high: c.rel_high, higher_is_better: (metricOf(x.metric).higher_is_better !== false),
      _tip: `<span class="t">Exposure cohort ${c.cohort}</span>${day(c.start)} to ${day(c.end)}, ${c.units.toLocaleString()} units.<hr><div class="r"><span>Lift</span><span class="v">${pct(c.rel)} [${pct(c.rel_low)}, ${pct(c.rel_high)}]</span></div>`}));
    return `<section class="card panel-card"><div class="row-head"><h2>Effect drift: ${esc(x.variant)} ${info("drift")}</h2><span class="pill ${x.flagged ? "warn" : "good"}">${x.flagged ? "drift flagged" : "no drift flagged"}</span></div>
      <p class="note">Early-exposed half ${pct(x.early_rel)}, late-exposed half ${pct(x.late_rel)}, p = ${pv(x.p_value)} (flag below ${x.threshold}).</p>${ciChart(rows)}</section>`;
  }).join("");
  const dq = [`${d.rows_read.toLocaleString()} rows read, ${d.units.toLocaleString()} units analyzed.`,
    `${d.dropped_mixed_units} units seen in more than one variant (dropped).`, `${d.dropped_unknown_rows} rows with unknown variant labels (dropped).`]
    .concat(Object.entries(d.missing_cells).map(([k, v]) => `${v} blank cells in ${esc(k)}.`))
    .concat(Object.entries(d.imputed_covariate).map(([k, v]) => `${v} units had no ${esc(k)}; filled with the mean.`));
  return `<div class="head"><div><h1>Checks</h1><p class="sub">Is the experiment healthy enough to read? Split, data quality and effect drift.</p></div></div>
  <div class="grid2">
    <section class="card panel-card"><div class="row-head"><h2>Sample ratio ${info("srm")}</h2><span class="pill ${s.failed ? "bad" : "good"}">${s.failed ? "failed" : "passed"}</span></div>
      <p class="note num">chi-square ${num(s.chi2, 3)}, df ${s.df}, p ${pv(s.p_value)}, threshold ${s.threshold}</p>${srmChart}<p class="hint">Dark tick = planned share.</p></section>
    <section class="card panel-card solid-read"><h2>Data quality</h2><ul class="plain">${dq.map(x => `<li>${x}</li>`).join("")}</ul></section>
  </div>${dr || `<section class="card panel-card"><h2>Effect drift ${info("drift")}</h2><p class="note">Needs an exposure time column.</p></section>`}`;
}

function bayesView() {
  const rows = R.metrics;
  return `<div class="head"><div><h1>Bayesian read</h1><p class="sub">The same data, read as probabilities. It does not drive the verdict; a disagreement with the frequentist read shows up as a caveat.</p></div></div>
  <section class="card panel-card"><div class="row-head"><h2>P(treatment is better) ${info("bayes")}</h2><div class="legend"><span><i class="tk"></i>95%</span></div></div>
  <div class="fc">${rows.map(m => {
    const c = m.prob_better >= 0.95 ? "var(--good)" : m.prob_better <= 0.05 ? "var(--bad)" : "var(--ink-3)";
    return `<div class="row" data-tip="${dyn(`<span class="t">${esc(m.metric)}: ${esc(m.variant)}</span>${esc(m.bayes_method)}.<hr><div class="r"><span>P(better)</span><span class="v">${num(m.prob_better, 4)}</span></div><div class="r"><span>Lift 95% credible</span><span class="v">${pct(m.bayes_lift_low)} to ${pct(m.bayes_lift_high)}</span></div><div class="r"><span>Loss if ship</span><span class="v">${num(m.expected_loss_ship, 6)}</span></div><div class="r"><span>Loss if keep</span><span class="v">${num(m.expected_loss_keep, 6)}</span></div>`)}" tabindex="0">
      <div class="name">${esc(m.metric)}<small>${esc(m.variant)}, ${esc(m.role)}</small></div>
      <div class="ftrack"><i class="bar" style="width:${100 * m.prob_better}%;--c:${c}"></i><i class="zero" style="left:95%"></i></div>
      <div class="val num">${(100 * m.prob_better).toFixed(1)}%</div></div>`}).join("")}
    <div class="axis-l"></div><div class="axis">${[0, 25, 50, 75, 100].map(t => `<span class="num" style="left:${t}%">${t}%</span>`).join("")}</div><div class="axis-r"></div></div></section>
  <section class="card panel-card solid-read"><h2>Expected loss</h2><div class="scroll"><table class="wide"><thead><tr><th>Metric</th><th>Variant</th><th>Method</th><th class="n">Lift, 95% credible</th><th class="n">Loss if ship</th><th class="n">Loss if keep</th></tr></thead>
  <tbody>${rows.map(m => `<tr><td>${esc(m.metric)}</td><td>${esc(m.variant)}</td><td>${esc(m.bayes_method)}</td><td class="n num">${pct(m.bayes_lift_low)} to ${pct(m.bayes_lift_high)}</td><td class="n num">${num(m.expected_loss_ship, 6)}</td><td class="n num">${num(m.expected_loss_keep, 6)}</td></tr>`).join("")}</tbody></table></div></section>`;
}

function plan() {
  const p = R.plan, q = p.required, pk = R.peeking, sq = R.sequential;
  const req = q ? `<p>To detect a <b>${pct(q.relative_mde, 1, false)}</b> relative change from <b>${num(q.baseline)}</b> (${esc(p.baseline_source)}) with ${(q.power * 100).toFixed(0)}% power at alpha ${num(q.alpha, 4)}:
      <b class="num">${q.n_control.toLocaleString()}</b> control and <b class="num">${q.n_treatment.toLocaleString()}</b> per treatment, ${q.n_total.toLocaleString()} units in total${q.days ? `, about <b>${q.days} days</b> (${q.weeks} weeks) at ${Math.round(q.daily_units).toLocaleString()} units a day` : ""}.</p>` : `<p class="note">${esc(p.required_error || "Planning needs a binary or mean primary metric.")}</p>`;
  const obs = `<div class="scroll"><table><thead><tr><th>Variant</th><th class="n">Control units</th><th class="n">Treatment units</th><th class="n">MDE at this size ${info("mde")}</th></tr></thead>
    <tbody>${p.observed.map(o => `<tr><td>${esc(o.variant)}</td><td class="n num">${o.n_control.toLocaleString()}</td><td class="n num">${o.n_treatment.toLocaleString()}</td><td class="n num">${pct(o.mde_rel, 2, false)}</td></tr>`).join("")}</tbody></table></div>`;
  let peek = "";
  if (pk) {
    const max = Math.max(0.1, ...pk.rows.map(r => r.naive_fpr)) * 1.1;
    const line = (lbl, v, c) => `<div class="row" data-tip="${dyn(`<span class="t">${lbl}</span>False positive rate ${pct(v, 1, false)} over ${pk.rows[0].sims.toLocaleString()} A/A runs.`)}" tabindex="0"><div class="name">${lbl}</div>
      <div class="ftrack"><i class="bar" style="width:${100 * v / max}%;--c:${c}"></i><i class="zero" style="left:${100 * R.experiment.alpha / max}%"></i></div><div class="val num">${pct(v, 1, false)}</div></div>`;
    peek = `<section class="card panel-card"><div class="row-head"><h2>What peeking does at this size ${info("peek")}</h2>
      <div class="legend"><span><i class="sw" style="--c:var(--bad)"></i>Naive</span><span><i class="sw" style="--c:var(--good)"></i>O'Brien-Fleming spending</span><span><i class="sw" style="--c:var(--a)"></i>Bonferroni</span><span><i class="tk"></i>alpha</span></div></div>
      <p class="note">A/A simulation: ${pk.n_per_arm.toLocaleString()} units per arm, baseline ${num(pk.baseline)}, ${pk.rows[0].sims.toLocaleString()} runs per row.</p>
      <div class="fc">${pk.rows.map(r => line(`${r.looks} look${r.looks > 1 ? "s" : ""}, naive`, r.naive_fpr, "var(--bad)") + (r.looks > 1 ? line(`${r.looks} looks, OBF`, r.obf_fpr, "var(--good)") + line(`${r.looks} looks, Bonferroni`, r.bonferroni_fpr, "var(--a)") : "")).join("")}</div></section>
      ${pk.rows.some(r => r.naive_power != null) ? `<section class="card panel-card solid-read"><h2>Power cost of each fix (true lift ${pct(pk.relative_effect, 1, false)})</h2><div class="scroll"><table class="wide"><thead><tr><th class="n">Looks</th><th class="n">Naive FPR</th><th class="n">OBF FPR</th><th class="n">Bonferroni FPR</th><th class="n">Naive power</th><th class="n">OBF power</th><th class="n">Bonferroni power</th></tr></thead>
      <tbody>${pk.rows.map(r => `<tr><td class="n num">${r.looks}</td><td class="n num">${pct(r.naive_fpr, 1, false)}</td><td class="n num">${pct(r.obf_fpr, 1, false)}</td><td class="n num">${pct(r.bonferroni_fpr, 1, false)}</td><td class="n num">${pct(r.naive_power, 1, false)}</td><td class="n num">${pct(r.obf_power, 1, false)}</td><td class="n num">${pct(r.bonferroni_power, 1, false)}</td></tr>`).join("")}</tbody></table></div></section>` : ""}`;
  }
  const seq = sq ? `<section class="card panel-card solid-read"><h2>Sequential boundaries in use</h2><p>Look ${sq.look} of ${sq.looks}, ${sq.method === "obf" ? "Lan-DeMets O'Brien-Fleming-type spending (boundaries by seeded Monte Carlo)" : "Bonferroni across looks"}: |z| ${sq.boundaries.map(b => b.toFixed(3)).join(", ")}.</p></section>` : "";
  return `<div class="head"><div><h1>Planning</h1><p class="sub">What the test needed, what it got, and why it should not be stopped at the first good-looking day.</p></div></div>
  <div class="grid2"><section class="card panel-card solid-read"><h2>Sample size plan</h2>${req}</section>
  <section class="card panel-card solid-read"><h2>What this sample can detect ${info("mde")}</h2>${obs}</section></div>${seq}${peek}`;
}

/* Tooltips: hover with a mouse, focus with a keyboard, tap on touch */
let tipFor = null;
function showTip(el) {
  const html = TIPS[el.dataset.tip];
  if (!html) return hideTip();
  tipFor = el; tip.innerHTML = html; tip.classList.add("on");
  const r = (el.classList.contains("row") ? el.querySelector(".ftrack") : el).getBoundingClientRect();
  const t = tip.getBoundingClientRect(), pad = 12;
  const left = Math.max(pad, Math.min(r.left + r.width / 2 - t.width / 2, innerWidth - t.width - pad));
  let top = r.top - t.height - 10;
  if (top < pad) top = Math.min(r.bottom + 10, innerHeight - t.height - pad);
  tip.style.left = left + "px"; tip.style.top = Math.max(pad, top) + "px";
}
function hideTip() { tipFor = null; tip.classList.remove("on") }
document.addEventListener("pointerover", e => { if (e.pointerType !== "mouse") return; const el = e.target.closest("[data-tip]"); if (el && el !== tipFor) showTip(el); else if (!el && tipFor) hideTip() });
document.addEventListener("click", e => { const el = e.target.closest("[data-tip]"); if (el) { el === tipFor && e.pointerType !== "mouse" ? hideTip() : showTip(el) } else hideTip() });
document.addEventListener("focusin", e => { const el = e.target.closest("[data-tip]"); if (el && e.target === el) showTip(el) });
document.addEventListener("focusout", hideTip);
document.addEventListener("keydown", e => { if (e.key === "Escape") hideTip() });
addEventListener("scroll", hideTip, {passive: true});
addEventListener("resize", hideTip);

/* Theme: system by default, ?theme=dark|light forces one, the button toggles */
const qs = new URLSearchParams(location.search).get("theme");
if (qs === "dark" || qs === "light") document.documentElement.dataset.theme = qs;
document.getElementById("theme").addEventListener("click", () => {
  const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  document.documentElement.dataset.theme = cur === "dark" ? "light" : "dark";
});
document.getElementById("mid-t").textContent = R.verdict.headline;
document.getElementById("chip").textContent = `${R.data.units.toLocaleString()} units | ${Object.keys(R.experiment.variants).length} arms`;

const VIEWS = {memo, metrics, guardrails, checks, bayes: bayesView, plan};
let current = "memo";
function show(name, keepHash) {
  hideTip();
  current = VIEWS[name] ? name : "memo";
  tipN = 0;
  stage.innerHTML = `<div class="view">${VIEWS[current]()}</div>`;
  document.querySelectorAll(".dock button").forEach(b => b.dataset.view === current ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  if (!keepHash) { try { history.replaceState(null, "", location.search + "#" + current) } catch (_) {} scrollTo({top: 0}) }
}
document.querySelectorAll(".dock button").forEach(b => b.addEventListener("click", () => show(b.dataset.view)));
addEventListener("hashchange", () => show(location.hash.slice(1), true));
show(location.hash.slice(1), true);
</script>
</body>
</html>
"""
