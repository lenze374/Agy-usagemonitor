#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Self-contained bilingual (zh-CN / en) HTML/CSS/JS Web UI for Antigravity Usage Monitor."""

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>UsageMonitor</title>
  <script src="/preload.js"></script>
  <style>
    :root {
      --um-bg: var(--background, #ffffff);
      --um-fg: var(--foreground, #111827);
      --um-fg-2: color-mix(in srgb, var(--foreground, #111827) 84%, var(--background, #ffffff));
      --um-muted: var(--muted-foreground, color-mix(in srgb, var(--foreground, #111827) 66%, var(--background, #ffffff)));
      --um-surface: var(--card, color-mix(in srgb, var(--foreground, #111827) 4%, var(--background, #ffffff)));
      --um-surface-2: color-mix(in srgb, var(--foreground, #111827) 6%, var(--background, #ffffff));
      --um-surface-hover: color-mix(in srgb, var(--foreground, #111827) 11%, var(--background, #ffffff));
      --um-active-bg: var(--background, #ffffff);
      --um-border: var(--border, color-mix(in srgb, var(--foreground, #111827) 14%, transparent));
      --um-border-strong: color-mix(in srgb, var(--foreground, #111827) 24%, transparent);
      --um-glass: var(--card, var(--background, #ffffff));
      --um-shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.08);
      --um-shadow-md: 0 6px 20px rgba(0, 0, 0, 0.16);

      --um-local: #1d4ed8;
      --um-ext: #c2410c;
      --um-off: #6d28d9;
      --um-g5: #047857;
      --um-cg: #ea580c;
      --um-warn: #b45309;
      --um-danger: #b91c1c;
      --um-ok: #047857;
      --um-claude-0a: #db2777;
      --um-claude-0b: #f97316;
      --um-claude-1a: #ea580c;
      --um-claude-1b: #eab308;
      --um-claude-2a: #9333ea;
      --um-claude-2b: #ec4899;
      --um-claude-3a: #e11d48;
      --um-claude-3b: #f59e0b;
      --um-claude-4a: #7c3aed;
      --um-claude-4b: #f43f5e;
      --um-idle-band: color-mix(in srgb, var(--foreground, #111827) 7%, transparent);
      --um-sleep-band: color-mix(in srgb, var(--um-off) 11%, transparent);
      --um-grid-line: color-mix(in srgb, var(--foreground, #111827) 16%, transparent);
      --um-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      --um-sans: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, sans-serif;
    }

    html[data-theme="dark"] {
      --um-bg: var(--background, #141414);
      --um-fg: var(--foreground, #ebebeb);
      --um-fg-2: color-mix(in srgb, var(--foreground, #ebebeb) 86%, var(--background, #141414));
      --um-muted: var(--muted-foreground, color-mix(in srgb, var(--foreground, #ebebeb) 68%, var(--background, #141414)));
      --um-surface: var(--card, color-mix(in srgb, var(--foreground, #ebebeb) 5%, var(--background, #141414)));
      --um-surface-2: color-mix(in srgb, var(--foreground, #ebebeb) 8%, var(--background, #141414));
      --um-surface-hover: color-mix(in srgb, var(--foreground, #ebebeb) 13%, var(--background, #141414));
      --um-active-bg: color-mix(in srgb, var(--foreground, #ebebeb) 14%, var(--background, #141414));
      --um-border: var(--border, color-mix(in srgb, var(--foreground, #ebebeb) 14%, transparent));
      --um-border-strong: color-mix(in srgb, var(--foreground, #ebebeb) 26%, transparent);
      --um-glass: var(--card, var(--background, #1c1f26));
      --um-shadow-sm: 0 1px 3px rgba(0, 0, 0, 0.28);
      --um-shadow-md: 0 10px 26px rgba(0, 0, 0, 0.48);

      --um-local: #93c5fd;
      --um-ext: #fdba74;
      --um-off: #d8b4fe;
      --um-g5: #6ee7b7;
      --um-cg: #fb923c;
      --um-warn: #fcd34d;
      --um-danger: #fca5a5;
      --um-ok: #6ee7b7;
      --um-claude-0a: #f472b6;
      --um-claude-0b: #fb923c;
      --um-claude-1a: #fb923c;
      --um-claude-1b: #fde047;
      --um-claude-2a: #c084fc;
      --um-claude-2b: #f472b6;
      --um-claude-3a: #fb7185;
      --um-claude-3b: #fbbf24;
      --um-claude-4a: #a78bfa;
      --um-claude-4b: #fb7185;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      padding: 0;
      background: var(--um-bg);
      color: var(--um-fg);
      font-family: var(--um-sans);
      font-size: 12.5px;
      line-height: 1.45;
      font-variant-numeric: tabular-nums;
      -webkit-font-smoothing: antialiased;
    }

    .app-shell {
      padding: 0 14px 22px;
      min-height: 100vh;
      color: var(--um-fg);
    }

    .header-sticky {
      position: sticky;
      top: 0;
      z-index: 20;
      background: var(--um-bg);
      padding: 10px 14px 8px;
      margin: 0 -14px 10px;
      border-bottom: 1px solid var(--um-border);
    }

    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 8px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 7px;
      min-width: 0;
    }

    .brand-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--um-ok);
      box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.18);
      flex-shrink: 0;
    }
    .brand-dot.offline {
      background: var(--um-muted);
      box-shadow: none;
    }

    .brand-title {
      font-size: 14px;
      font-weight: 700;
      letter-spacing: -0.015em;
    }

    .meta-pill {
      font-size: 10.5px;
      color: var(--um-fg-2);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      font-family: var(--um-mono);
    }

    .top-actions {
      display: flex;
      align-items: center;
      gap: 5px;
      flex-shrink: 0;
    }

    .seg-tabs {
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 3px;
      background: var(--um-surface-2);
      border: 1px solid var(--um-border);
      border-radius: 9px;
      padding: 3px;
    }

    .tab {
      background: transparent;
      border: 1px solid transparent;
      border-radius: 6px;
      color: var(--um-fg-2);
      padding: 5px 2px;
      font-size: 11px;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      transition: background 0.15s, color 0.15s, box-shadow 0.15s, border-color 0.15s;
    }
    .tab:hover { color: var(--um-fg); background: var(--um-surface-hover); }
    .tab.active {
      background: var(--um-active-bg);
      color: var(--um-fg);
      border-color: var(--um-border-strong);
      font-weight: 700;
      box-shadow: var(--um-shadow-sm);
    }

    .pane { display: none; }
    .pane.active { display: block; }

    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      background: var(--um-surface);
      color: var(--um-fg);
      border: 1px solid var(--um-border);
      border-radius: 7px;
      padding: 4px 10px;
      font-size: 11.5px;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
      transition: border-color 0.15s, background 0.15s, opacity 0.15s;
    }
    .btn:hover { border-color: var(--um-border-strong); background: var(--um-surface-hover); }
    .btn:disabled { opacity: 0.5; cursor: default; }
    .btn-primary {
      border-color: var(--um-local);
      color: var(--um-local);
      font-weight: 600;
    }
    .btn-icon {
      padding: 4px 7px;
      font-size: 11.5px;
    }

    .pill {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 1px 7px;
      border-radius: 99px;
      font-size: 10.5px;
      font-weight: 600;
      border: 1px solid var(--um-border);
      color: var(--um-fg-2);
      background: var(--um-surface-2);
      white-space: nowrap;
    }
    .pill.ok { color: var(--um-ok); border-color: rgba(4, 120, 87, 0.38); background: rgba(16, 185, 129, 0.14); }
    .pill.warn { color: var(--um-warn); border-color: rgba(180, 83, 9, 0.42); background: rgba(245, 158, 11, 0.15); }
    .pill.danger { color: var(--um-danger); border-color: rgba(185, 28, 28, 0.44); background: rgba(239, 68, 68, 0.15); }
    .pill.local { color: var(--um-local); border-color: rgba(29, 78, 216, 0.38); background: rgba(59, 130, 246, 0.14); }
    .pill.ext { color: var(--um-ext); border-color: rgba(194, 65, 12, 0.42); background: rgba(249, 115, 22, 0.15); }
    .pill.off { color: var(--um-off); border-color: rgba(109, 40, 217, 0.42); background: rgba(139, 92, 246, 0.15); }

    .sec-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin: 14px 0 8px;
      flex-wrap: wrap;
    }
    .sec-head:first-child { margin-top: 2px; }
    .sec-title {
      font-size: 12px;
      font-weight: 700;
      color: var(--um-fg);
      letter-spacing: -0.01em;
    }
    .sec-sub {
      font-size: 11px;
      color: var(--um-muted);
      font-family: var(--um-mono);
    }

    .card {
      background: var(--um-surface);
      border: 1px solid var(--um-border);
      border-radius: 11px;
      padding: 11px 12px;
      box-shadow: var(--um-shadow-sm);
    }

    .grid-2 {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
    }
    @media (max-width: 340px) {
      .grid-2 { grid-template-columns: 1fr; }
    }

    .pool-card {
      display: flex;
      flex-direction: column;
      gap: 6px;
      padding: 10px 11px;
    }
    .pool-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4px;
    }
    .pool-name {
      font-size: 12px;
      font-weight: 600;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .pool-hero {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: space-between;
      gap: 2px 6px;
    }
    .pool-pct {
      font-family: var(--um-mono);
      font-size: 16.5px;
      font-weight: 700;
      letter-spacing: -0.02em;
      white-space: nowrap;
    }
    .pool-rem {
      font-size: 11px;
      color: var(--um-muted);
      font-family: var(--um-mono);
      white-space: nowrap;
    }
    .dual-bar {
      display: flex;
      width: 100%;
      height: 7px;
      border-radius: 99px;
      background: var(--um-surface-2);
      overflow: hidden;
      border: 1px solid var(--um-border);
    }
    .dual-seg { height: 100%; transition: width 0.3s ease; }
    .pool-foot {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 10.5px;
      color: var(--um-muted);
      gap: 6px;
    }

    .rec-block { margin-bottom: 12px; }
    .rec-block:last-of-type { margin-bottom: 8px; }
    .rec-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 6px;
      flex-wrap: wrap;
    }
    .rec-title { font-weight: 600; font-size: 12.5px; }
    .rec-split {
      display: flex;
      align-items: center;
      gap: 5px;
      font-family: var(--um-mono);
      font-size: 11px;
    }
    .rec-bar {
      display: flex;
      height: 11px;
      width: 100%;
      border-radius: 99px;
      background: var(--um-surface-2);
      overflow: hidden;
      border: 1px solid var(--um-border);
      margin-bottom: 6px;
    }
    .rec-chips {
      display: flex;
      flex-wrap: wrap;
      gap: 6px 12px;
      font-size: 11px;
      color: var(--um-muted);
    }
    .chip-item {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-family: var(--um-mono);
    }
    .swatch {
      width: 8px;
      height: 8px;
      border-radius: 2px;
      flex-shrink: 0;
    }
    .rec-note {
      padding-top: 8px;
      border-top: 1px dashed var(--um-border);
      font-size: 11px;
      color: var(--um-muted);
    }

    .burst-list {
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .burst-list.scrollable {
      max-height: 380px;
      overflow-y: auto;
      padding-right: 3px;
    }
    .burst-item {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 6px 10px;
      align-items: center;
      padding: 8px 10px;
      border-radius: 9px;
      background: var(--um-surface);
      border: 1px solid var(--um-border);
    }
    .burst-main {
      display: flex;
      flex-direction: column;
      gap: 3px;
      min-width: 0;
    }
    .burst-time {
      font-family: var(--um-mono);
      font-size: 11.5px;
      font-weight: 600;
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .burst-sub {
      font-size: 10.5px;
      color: var(--um-muted);
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .burst-val {
      text-align: right;
      font-family: var(--um-mono);
      font-size: 11.5px;
      font-weight: 700;
    }

    .table-wrap {
      width: 100%;
      overflow-x: auto;
      border: 1px solid var(--um-border);
      border-radius: 10px;
      background: var(--um-surface);
      box-shadow: var(--um-shadow-sm);
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 11.5px;
    }
    th, td {
      padding: 7px 9px;
      text-align: left;
      border-bottom: 1px solid var(--um-border);
      white-space: nowrap;
    }
    tr:last-child td { border-bottom: none; }
    th {
      font-weight: 600;
      color: var(--um-fg-2);
      font-size: 10.5px;
      background: var(--um-surface-2);
    }
    tbody tr:hover td { background: var(--um-surface-hover); }
    td.num, th.num { text-align: right; font-family: var(--um-mono); }
    tr.row-warn td { background: rgba(245, 158, 11, 0.08); }

    .toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      flex-wrap: wrap;
      margin-bottom: 8px;
    }
    .toolbar-lbl {
      font-size: 11px;
      color: var(--um-fg-2);
      margin-right: 4px;
    }
    .seg-mini {
      display: inline-flex;
      gap: 2px;
      background: var(--um-surface-2);
      border: 1px solid var(--um-border);
      border-radius: 7px;
      padding: 2px;
    }
    .seg-mini button {
      background: transparent;
      border: 1px solid transparent;
      border-radius: 5px;
      color: var(--um-fg-2);
      padding: 3px 8px;
      font-size: 11px;
      font-weight: 500;
      cursor: pointer;
    }
    .seg-mini button:hover {
      color: var(--um-fg);
      background: var(--um-surface-hover);
    }
    .seg-mini button.active {
      background: var(--um-active-bg);
      color: var(--um-fg);
      border-color: var(--um-border-strong);
      font-weight: 700;
      box-shadow: var(--um-shadow-sm);
    }
    .toggle-chk {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 11px;
      color: var(--um-fg-2);
      cursor: pointer;
      user-select: none;
    }
    .range-bar {
      display: flex;
      align-items: center;
      gap: 5px;
      flex-wrap: wrap;
    }
    .custom-range-row {
      display: none;
      align-items: center;
      gap: 5px;
      flex-wrap: wrap;
      margin: -2px 0 8px;
      padding: 6px 8px;
      border-radius: 8px;
      background: var(--um-surface);
      border: 1px solid var(--um-border);
      font-size: 11px;
      color: var(--um-muted);
    }
    .custom-range-row.show {
      display: flex;
    }
    .date-input {
      height: 24px;
      padding: 0 6px;
      border-radius: 6px;
      border: 1px solid var(--um-border);
      background: var(--um-bg);
      color: var(--um-fg);
      font-family: var(--um-mono);
      font-size: 11px;
    }
    .rate-group-row {
      cursor: pointer;
    }
    .rate-group-row:hover td {
      background: var(--um-surface-hover);
    }
    .rate-caret {
      display: inline-block;
      width: 12px;
      color: var(--um-muted);
      font-size: 10px;
    }
    .rate-tier-cnt {
      font-size: 10px;
      font-weight: 500;
      color: var(--um-muted);
      margin-left: 4px;
    }
    .rate-child-row td {
      background: var(--um-surface-2);
      font-size: 11px;
      padding-top: 5px;
      padding-bottom: 5px;
    }
    .rate-child-model {
      padding-left: 20px !important;
      font-family: var(--um-mono);
      color: var(--um-fg-2);
    }
    .rates-tbl th, .rates-tbl td {
      padding: 5px 6px;
      font-size: 11px;
    }

    .chart-card {
      position: relative;
      padding: 10px 10px 8px;
      margin-bottom: 10px;
    }
    .chart-legend {
      display: flex;
      flex-wrap: wrap;
      gap: 6px 12px;
      font-size: 11px;
      color: var(--um-muted);
      margin-bottom: 6px;
    }
    .leg-item {
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }
    .leg-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      flex-shrink: 0;
    }
    .svg-host {
      position: relative;
      width: 100%;
      min-height: 170px;
    }
    .svg-host svg {
      display: block;
      width: 100%;
      height: auto;
      overflow: visible;
    }
    .chart-tooltip {
      position: absolute;
      top: 8px;
      left: 8px;
      z-index: 15;
      pointer-events: none;
      background: var(--um-glass);
      backdrop-filter: blur(8px);
      -webkit-backdrop-filter: blur(8px);
      border: 1px solid var(--um-border-strong);
      border-radius: 8px;
      padding: 6px 9px;
      box-shadow: var(--um-shadow-md);
      font-size: 11px;
      line-height: 1.45;
      min-width: 165px;
      max-width: 245px;
      opacity: 0;
      transition: opacity 0.1s ease;
    }
    .chart-tooltip.show { opacity: 1; }
    .tt-time {
      font-family: var(--um-mono);
      font-weight: 700;
      font-size: 11px;
      margin-bottom: 3px;
      display: flex;
      justify-content: space-between;
      gap: 8px;
    }
    .tt-row {
      display: flex;
      justify-content: space-between;
      gap: 10px;
      font-family: var(--um-mono);
      font-size: 10.5px;
    }

    .model-bars {
      display: flex;
      flex-direction: column;
      gap: 7px;
      margin-bottom: 10px;
    }
    .mbar-row {
      display: flex;
      flex-direction: column;
      gap: 4px;
      padding: 8px 10px;
      border-radius: 9px;
      background: var(--um-surface);
      border: 1px solid var(--um-border);
    }
    .mbar-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 11.5px;
    }
    .mbar-name {
      font-weight: 600;
      font-family: var(--um-mono);
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .mbar-track {
      height: 7px;
      width: 100%;
      border-radius: 99px;
      background: var(--um-surface-2);
      overflow: hidden;
    }
    .mbar-fill {
      height: 100%;
      border-radius: 99px;
      background: linear-gradient(90deg, var(--um-local), var(--um-g5));
    }
    .mbar-fill.claude-bar-0 { background: linear-gradient(90deg, var(--um-claude-0a), var(--um-claude-0b)); }
    .mbar-fill.claude-bar-1 { background: linear-gradient(90deg, var(--um-claude-1a), var(--um-claude-1b)); }
    .mbar-fill.claude-bar-2 { background: linear-gradient(90deg, var(--um-claude-2a), var(--um-claude-2b)); }
    .mbar-fill.claude-bar-3 { background: linear-gradient(90deg, var(--um-claude-3a), var(--um-claude-3b)); }
    .mbar-fill.claude-bar-4 { background: linear-gradient(90deg, var(--um-claude-4a), var(--um-claude-4b)); }
    .models-meta-line {
      margin: -4px 0 8px;
      font-size: 11px;
      color: var(--um-muted);
      font-family: var(--um-mono);
    }
    .mbar-sub {
      display: flex;
      justify-content: space-between;
      font-size: 10.5px;
      color: var(--um-muted);
      font-family: var(--um-mono);
      flex-wrap: wrap;
      gap: 4px;
    }

    .ops-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 7px;
      margin-bottom: 8px;
    }
    .toast {
      font-size: 11.5px;
      color: var(--um-local);
      min-height: 18px;
      margin-bottom: 8px;
      font-family: var(--um-mono);
    }
    .diag-row {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 10px;
      padding: 5px 0;
      border-bottom: 1px solid var(--um-border);
      font-size: 11.5px;
    }
    .diag-row:last-child { border-bottom: none; }
    .diag-k { color: var(--um-muted); flex-shrink: 0; }
    .diag-v {
      font-family: var(--um-mono);
      text-align: right;
      word-break: break-all;
      color: var(--um-fg);
    }
    select {
      background: var(--um-surface);
      color: var(--um-fg);
      border: 1px solid var(--um-border);
      border-radius: 7px;
      padding: 4px 9px;
      font-size: 12px;
      font-family: var(--um-mono);
    }
    pre.daily-pre {
      margin: 8px 0 0;
      padding: 10px;
      background: var(--um-surface);
      border: 1px solid var(--um-border);
      border-radius: 10px;
      font-family: var(--um-mono);
      font-size: 11px;
      line-height: 1.5;
      overflow-x: auto;
      max-height: 280px;
      white-space: pre;
    }
    .empty {
      color: var(--um-muted);
      padding: 14px 10px;
      text-align: center;
      font-size: 11.5px;
    }

    /* Sessions & Subagents Tab (harmonized with My Usage card/bar system) */
    .sess-controls {
      display: flex;
      flex-direction: column;
      gap: 6px;
      margin-bottom: 10px;
    }
    .sess-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      flex-wrap: wrap;
    }
    .sess-filter-row {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .sess-select {
      height: 26px;
      padding: 0 8px;
      font-size: 11px;
      font-family: var(--um-sans);
      border-radius: 7px;
      background: var(--um-surface);
      color: var(--um-fg);
      border: 1px solid var(--um-border);
    }
    .sess-input {
      flex: 1 1 130px;
      min-width: 110px;
      height: 26px;
      background: var(--um-surface);
      color: var(--um-fg);
      border: 1px solid var(--um-border);
      border-radius: 7px;
      padding: 0 8px;
      font-size: 11px;
      font-family: var(--um-sans);
    }
    .sess-sum-card {
      padding: 10px 11px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .sess-sum-lbl {
      font-size: 11px;
      font-weight: 500;
      color: var(--um-muted);
    }
    .sess-sum-val {
      font-family: var(--um-mono);
      font-size: 15.5px;
      font-weight: 700;
      letter-spacing: -0.02em;
      color: var(--um-fg);
    }
    .sess-sum-sub {
      font-family: var(--um-mono);
      font-size: 10.5px;
      color: var(--um-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .proj-bars {
      display: flex;
      flex-direction: column;
      gap: 7px;
      margin-bottom: 10px;
    }
    .proj-chip-row {
      display: flex;
      flex-direction: column;
      gap: 4px;
      padding: 8px 10px;
      border-radius: 9px;
      background: var(--um-surface);
      border: 1px solid var(--um-border);
      cursor: pointer;
      transition: border-color 0.15s, background 0.15s;
    }
    .proj-chip-row:hover {
      background: var(--um-surface-hover);
      border-color: var(--um-border-strong);
    }
    .proj-chip-row.active {
      border-color: var(--um-local);
      box-shadow: 0 0 0 1px color-mix(in srgb, var(--um-local) 38%, transparent);
    }
    .proj-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 11.5px;
    }
    .proj-track {
      height: 7px;
      width: 100%;
      border-radius: 99px;
      background: var(--um-surface-2);
      overflow: hidden;
    }
    .proj-fill {
      height: 100%;
      border-radius: 99px;
      background: linear-gradient(90deg, var(--um-local), var(--um-g5));
    }
    .sess-tree-list {
      display: flex;
      flex-direction: column;
      gap: 7px;
    }
    .sess-card {
      background: var(--um-surface);
      border: 1px solid var(--um-border);
      border-radius: 9px;
      padding: 8px 10px;
      transition: border-color 0.15s;
    }
    .sess-card:hover {
      border-color: var(--um-border-strong);
    }
    .sess-head {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 6px 8px;
      align-items: center;
    }
    .sess-title-line {
      display: flex;
      align-items: center;
      gap: 6px;
      min-width: 0;
      flex-wrap: wrap;
    }
    .sess-title {
      font-weight: 600;
      font-size: 11.5px;
      color: var(--um-fg);
      word-break: break-word;
    }
    .sess-id {
      font-family: var(--um-mono);
      font-size: 10px;
      color: var(--um-muted);
    }
    .sess-right {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-shrink: 0;
    }
    .sess-cost {
      text-align: right;
      font-family: var(--um-mono);
    }
    .sess-cost-main {
      font-size: 11.5px;
      font-weight: 700;
      color: var(--um-fg);
    }
    .sess-cost-sub {
      font-size: 10px;
      color: var(--um-muted);
    }
    .sess-meta-line {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
      margin-top: 4px;
      font-size: 10.5px;
      color: var(--um-muted);
      font-family: var(--um-mono);
    }
    .btn-xs {
      padding: 2px 7px;
      font-size: 10.5px;
      border-radius: 6px;
    }
    .sess-children {
      margin-top: 7px;
      padding-left: 10px;
      border-left: 2px solid var(--um-border);
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .sess-child-card {
      padding: 7px 9px;
      border-radius: 8px;
      background: var(--um-surface-2);
      border: 1px solid var(--um-border);
    }
    .sess-detail-box {
      margin-top: 8px;
      padding: 8px 9px;
      border-radius: 8px;
      background: var(--um-surface-2);
      border: 1px solid var(--um-border);
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .sess-det-sec-title {
      font-size: 11px;
      font-weight: 600;
      color: var(--um-fg-2);
      margin-bottom: 4px;
    }
    .sess-health-grid {
      display: flex;
      flex-wrap: wrap;
      gap: 5px 10px;
      font-family: var(--um-mono);
      font-size: 10.5px;
      color: var(--um-fg-2);
    }
    .sess-mini-tbl th, .sess-mini-tbl td {
      padding: 5px 7px;
      font-size: 10.5px;
    }
    .acct-bar {
      display: flex;
      align-items: center;
      gap: 6px;
      margin-top: 6px;
      padding: 4px 8px;
      border-radius: 7px;
      border: 1px solid var(--um-border);
      background: var(--um-bg-2);
      font-size: 11px;
    }
    .acct-bar[hidden] { display: none; }
    .acct-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      flex-shrink: 0;
      background: var(--um-muted);
    }
    .acct-dot.live { background: #16a34a; }
    .acct-dot.hist { background: #d97706; }
    .acct-select {
      flex: 1;
      min-width: 0;
      max-width: 240px;
      padding: 2px 6px;
      font-size: 11px;
      background: transparent;
      border: 1px solid transparent;
      color: var(--um-fg);
      border-radius: 4px;
      cursor: pointer;
    }
    .acct-select:hover, .acct-select:focus {
      border-color: var(--um-border);
      background: var(--um-bg);
    }
    .btn-xs {
      padding: 2px 7px;
      font-size: 10.5px;
      line-height: 1.3;
    }
    .acct-banner {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 8px;
      padding: 7px 10px;
      border-radius: 7px;
      border: 1px solid rgba(217, 119, 6, 0.35);
      background: rgba(217, 119, 6, 0.08);
      color: var(--um-fg-2);
      font-size: 11px;
      line-height: 1.4;
    }
    .acct-banner[hidden] { display: none; }
  </style>
</head>
<body>
  <div class="app-shell">
  <div class="header-sticky">
    <div class="topbar">
      <div class="brand">
        <span id="liveDot" class="brand-dot offline"></span>
        <span class="brand-title">UsageMonitor</span>
        <span id="liveSourceTag" class="meta-pill" title="-">-</span>
      </div>
      <div class="top-actions">
        <span id="hookBadge" class="pill">-</span>
        <button id="langToggleBtn" class="btn btn-icon" title="Switch language">中/EN</button>
        <button id="refreshBtn" class="btn btn-icon" title="Refresh">↻</button>
      </div>
    </div>
    <div class="seg-tabs">
      <button class="tab active" data-tab="overview" id="tabOverview">总览</button>
      <button class="tab" data-tab="monitor" id="tabMonitor">趋势与分账</button>
      <button class="tab" data-tab="ledger" id="tabLedger">我的用量</button>
      <button class="tab" data-tab="sessions" id="tabSessions">会话透视</button>
      <button class="tab" data-tab="settings" id="tabSettings">设置与诊断</button>
    </div>
    <div id="accountBar" class="acct-bar" hidden>
      <span id="acctDot" class="acct-dot live"></span>
      <select id="accountSelect" class="acct-select" aria-label="Account"></select>
      <span id="acctPlanPill" class="meta-pill"></span>
      <button id="btnClaimLegacy" class="btn btn-xs" hidden>认领历史</button>
      <button id="btnAcctBackLive" class="btn btn-xs" hidden>切回当前</button>
    </div>
  </div>

  <!-- TAB 1: OVERVIEW -->
  <div id="pane-overview" class="pane active">
    <div id="acctHistBanner" class="acct-banner" hidden></div>
    <div class="sec-head">
      <span class="sec-title" id="secRemTitle">当前剩余额度</span>
      <span id="metaLine" class="sec-sub">-</span>
    </div>
    <div id="poolsGrid" class="grid-2"></div>

    <div class="sec-head">
      <span class="sec-title" id="secWhoTitle">这周谁用了多少？</span>
      <span id="weekSinceTag" class="sec-sub"></span>
    </div>
    <div id="reconcileCard" class="card"></div>

    <div class="sec-head">
      <span class="sec-title" id="secExtTitle">最近别人啥时候在用</span>
      <div class="seg-mini" id="overviewBurstGroup">
        <button class="active" data-obw="24h" id="btnObw24h">近24小时</button>
        <button data-obw="7d" id="btnObw7d">近7天</button>
      </div>
    </div>
    <div class="models-meta-line" id="burstsMetaSub"></div>
    <div id="burstsFeed" class="burst-list"></div>

    <div class="sec-head">
      <span class="sec-title" id="secBillTitle">我的简明账单 (Gemini 周额度)</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th id="thPeriod">时间</th>
            <th class="num" id="thTurnsSteps">对话/步数</th>
            <th class="num" id="thTokens">Token</th>
            <th class="num" id="thMine">我用的</th>
            <th class="num" id="thOther">别人用的</th>
            <th class="num" id="thPoolTot">账号共用</th>
          </tr>
        </thead>
        <tbody id="periodBody"></tbody>
      </table>
    </div>
  </div>

  <!-- TAB 2: MONITOR CHARTS & EVENTS -->
  <div id="pane-monitor" class="pane">
    <div class="toolbar">
      <div class="range-bar">
        <span class="toolbar-lbl" id="lblWin">区间:</span>
        <div class="seg-mini" id="winGroup">
          <button class="active" data-win="24h" id="btnWin24h">24h</button>
          <button data-win="7d" id="btnWin7d">7d</button>
          <button data-win="custom" id="btnWinCustom">自定义</button>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
        <div class="seg-mini" id="poolGroup">
          <button class="active" data-pool="gemini" id="btnPoolGem">Gemini</button>
          <button data-pool="cg" id="btnPoolCg">Claude/GPT</button>
          <button data-pool="both" id="btnPoolBoth">全部</button>
        </div>
        <label class="toggle-chk" id="lblRawNoise">
          <input type="checkbox" id="chkRawNoise" />
          <span id="txtRawNoise">对比原始数据</span>
        </label>
      </div>
    </div>
    <div id="monCustomRow" class="custom-range-row">
      <input type="date" id="monDateStart" class="date-input" />
      <span>–</span>
      <input type="date" id="monDateEnd" class="date-input" />
      <button class="btn btn-xs" id="btnMonCustomAll">全部</button>
    </div>

    <div class="card chart-card">
      <div class="sec-head" style="margin:0 0 6px;">
        <span class="sec-title" id="chartLineTitle">额度剩余走势</span>
        <span id="chgMeta" class="sec-sub">-</span>
      </div>
      <div class="chart-legend" id="lineLegend"></div>
      <div class="svg-host" id="lineChartHost">
        <div id="lineTooltip" class="chart-tooltip"></div>
      </div>
    </div>

    <div class="card chart-card">
      <div class="sec-head" style="margin:0 0 6px;">
        <span class="sec-title" id="barTitle">每小时谁用了多少</span>
        <div class="seg-mini" id="barPoolGroup">
          <button class="active" data-bpool="gw" id="btnBarGw">Gemini 这周</button>
          <button data-bpool="cw" id="btnBarCw">Claude/GPT 这周</button>
        </div>
      </div>
      <div class="chart-legend">
        <span class="leg-item"><i class="leg-dot" style="background:var(--um-local)"></i><span id="legMine">我用的</span></span>
        <span class="leg-item"><i class="leg-dot" style="background:var(--um-ext)"></i><span id="legExt">别人用的</span></span>
        <span class="leg-item"><i class="leg-dot" style="background:var(--um-off)"></i><span id="legSleep">离线时</span></span>
      </div>
      <div class="svg-host" id="barChartHost">
        <div id="barTooltip" class="chart-tooltip"></div>
      </div>
      <div id="barOverlayHint" style="display:none;font-size:10.5px;color:var(--um-muted);margin:-2px 0 6px;font-family:var(--um-mono);"></div>
    </div>

    <div class="sec-head">
      <span class="sec-title" id="secChangesTitle">每次扣额记录</span>
      <div class="seg-mini" id="chgFilterGroup">
        <button class="active" data-cfilter="all" id="btnChgAll">全部</button>
        <button data-cfilter="ext" id="btnChgExt">仅他人消耗</button>
        <button data-cfilter="reset" id="btnChgReset">重置</button>
      </div>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th id="thChgTime">时间</th>
            <th class="num" id="thChgGw">Gem 这周 剩</th>
            <th class="num" id="thChgCw">C/G 这周 剩</th>
            <th id="thChgTag">当时情况</th>
          </tr>
        </thead>
        <tbody id="changesBody"></tbody>
      </table>
    </div>
  </div>

  <!-- TAB 3: LEDGER & MODELS -->
  <div id="pane-ledger" class="pane">
    <div class="toolbar">
      <div class="range-bar">
        <span class="toolbar-lbl" id="lblLedWin">区间:</span>
        <div class="seg-mini" id="ledgerWinGroup">
          <button data-lwin="24h" id="btnLwin24h">24h</button>
          <button class="active" data-lwin="7d" id="btnLwin7d">7d</button>
          <button data-lwin="custom" id="btnLwinCustom">自定义</button>
        </div>
      </div>
      <div class="seg-mini" id="modelSortGroup">
        <button class="active" data-msort="quota" id="btnModelSortQuota">按耗额</button>
        <button data-msort="token" id="btnModelSortToken">按Token</button>
      </div>
    </div>
    <div id="ledCustomRow" class="custom-range-row">
      <input type="date" id="ledDateStart" class="date-input" />
      <span>–</span>
      <input type="date" id="ledDateEnd" class="date-input" />
      <button class="btn btn-xs" id="btnLedCustomAll">全部</button>
    </div>
    <div class="sec-head" style="margin-top:4px;">
      <span class="sec-title" id="secModelsTitle">我最常用哪些模型</span>
      <span id="ledgerSumTag" class="sec-sub"></span>
    </div>
    <div class="models-meta-line" id="modelsMetaSub">In:Cache:Out = 1:0.05:5</div>
    <div id="modelBars" class="model-bars"></div>

    <div class="sec-head">
      <span class="sec-title" id="secRecentTurnsTitle">我最近的对话记录 (最近 25 组)</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th id="thRecTime">时间</th>
            <th id="thRecWs">项目</th>
            <th id="thRecModel">模型</th>
            <th class="num" id="thRecSteps">步数</th>
            <th class="num" id="thRecMine">我用的</th>
            <th class="num" id="thRecObs">接口测得</th>
            <th id="thRecNote">说明</th>
          </tr>
        </thead>
        <tbody id="recentBody"></tbody>
      </table>
    </div>
  </div>

  <!-- TAB 4: SESSIONS & SUBAGENTS -->
  <div id="pane-sessions" class="pane">
    <div class="sess-controls">
      <div class="sess-row">
        <div class="range-bar">
          <div class="seg-mini" id="sessWinGroup">
            <button data-swin="24h" id="btnSwin24h">24h</button>
            <button class="active" data-swin="7d" id="btnSwin7d">7d</button>
            <button data-swin="custom" id="btnSwinCustom">自定义</button>
          </div>
        </div>
        <select id="sessSortSelect" class="sess-select" title="Sort">
          <option value="tree_quota" id="optSortTree">按总耗额</option>
          <option value="subagent_quota" id="optSortSub">按子代理耗额</option>
          <option value="tokens" id="optSortTok">按 Token</option>
          <option value="recent" id="optSortRec">按最近活跃</option>
        </select>
      </div>
      <div id="sessCustomRow" class="custom-range-row" style="margin:0;">
        <input type="date" id="sessDateStart" class="date-input" />
        <span>–</span>
        <input type="date" id="sessDateEnd" class="date-input" />
        <button class="btn btn-xs" id="btnSessCustomAll">全部</button>
      </div>
      <div class="sess-filter-row">
        <select id="sessProjSelect" class="sess-select" style="max-width:44%;">
          <option value="" id="optProjAll">全部项目</option>
        </select>
        <input id="sessSearchInput" class="sess-input" type="search" placeholder="搜索标题 / ID / 模型..." />
        <label class="toggle-chk">
          <input type="checkbox" id="chkGroupOrphans" checked />
          <span id="txtGroupOrphans">折叠后台代理</span>
        </label>
      </div>
    </div>

    <div class="sec-head" style="margin-top:4px;">
      <span class="sec-title" id="secSessSummaryTitle">会话与子代理概览</span>
      <span id="sessMetaLine" class="sec-sub">-</span>
    </div>
    <div id="sessSummaryGrid" class="grid-2" style="margin-bottom:8px;"></div>
    <div id="sessRecHint" class="models-meta-line" style="display:none;margin-top:0;"></div>

    <div class="sec-head">
      <span class="sec-title" id="secSessProjTitle">按项目消耗分布 (点击筛选)</span>
      <span id="sessProjClearHint" class="sec-sub"></span>
    </div>
    <div id="sessProjectsCard" class="proj-bars"></div>

    <div class="sec-head">
      <span class="sec-title" id="secSessTreeTitle">会话与子代理树 (点击展开与详情)</span>
      <span id="sessCountSub" class="sec-sub">-</span>
    </div>
    <div id="sessTreeList" class="sess-tree-list"></div>
  </div>

  <!-- TAB 5: SETTINGS & DIAGNOSTICS -->
  <div id="pane-settings" class="pane">
    <div class="sec-head">
      <span class="sec-title" id="secControlsTitle">控制与操作</span>
      <select id="langSelect">
        <option value="auto">Auto (System)</option>
        <option value="zh-CN">简体中文</option>
        <option value="en">English</option>
      </select>
    </div>
    <div class="ops-grid">
      <button class="btn" id="btnToggleHook">开/关自动记账</button>
      <button class="btn" id="btnBackfill">补录缺失 Token</button>
      <button class="btn btn-primary" id="btnCopySummary">复制文本摘要</button>
      <button class="btn" id="btnDownloadSummary">下载 .txt 摘要</button>
      <button class="btn" id="btnUnclaimLegacy" hidden style="grid-column:1 / -1">解除历史账号绑定</button>
    </div>
    <div id="opsToast" class="toast"></div>

    <div class="sec-head">
      <span class="sec-title" id="secPresetTitle">冷启动模型单价预设</span>
    </div>
    <div class="card">
      <select id="presetSelect" style="width:100%;margin-bottom:6px;">
        <option value="none" id="optPresetNone">关闭 — 仅按本机实测自动校准</option>
        <option value="ultra_5x" id="optPresetUltra5x">Google AI Ultra 5x (carbon 1.0% · neon 0.5% · hydrogen 0.25%)</option>
        <option value="ultra_20x" id="optPresetUltra20x">Google AI Ultra 20x (carbon 0.25% · neon 0.125% · hydrogen 0.0625%)</option>
      </select>
      <div id="presetNote" style="font-size:11px;color:var(--um-muted);line-height:1.45;">
        仅适用于 Ultra 5x / 20x 用户冷启动；Pro 与免费用户请保持关闭。有本地实测样本时自动覆盖；gemini-4-argon 暂不预置，会在首轮实测后自动校准。
      </div>
    </div>

    <div class="sec-head">
      <span class="sec-title" id="secRatesTitle">当前识别模型标价</span>
      <span id="ratesMetaSub" class="sec-sub">周额度 / 1M Token (1:0.05:5)</span>
    </div>
    <div class="table-wrap" style="margin-bottom:6px;">
      <table class="rates-tbl">
        <thead>
          <tr>
            <th id="thRateModel">模型</th>
            <th class="num" id="thRateIn">In</th>
            <th class="num" id="thRateCache">Cache</th>
            <th class="num" id="thRateOut">Out</th>
            <th id="thRateStatus">状态</th>
          </tr>
        </thead>
        <tbody id="ratesBody"></tbody>
      </table>
    </div>

    <div class="sec-head">
      <span class="sec-title" id="secDiagTitle">运行诊断</span>
    </div>
    <div id="diagCard" class="card"></div>

    <pre id="summaryPreview" class="daily-pre" style="display:none;"></pre>
  </div>
  </div>

  <script>
    const params = new URLSearchParams(window.location.search);
    const uiToken = params.get('token') || '';
    let activeTab = 'overview';
    let currentWindow = '24h';
    let monStartDate = '';
    let monEndDate = '';
    const _savedLedWin = localStorage.getItem('um_ledger_win');
    let ledgerWindow = ['24h', '7d', 'custom'].includes(_savedLedWin) ? _savedLedWin : '7d';
    let ledStartDate = '';
    let ledEndDate = '';
    let overviewBurstWindow = '24h';
    let linePoolMode = 'gemini';
    let barPoolMode = 'gw';
    let chgFilter = 'all';
    let modelSortMode = localStorage.getItem('um_model_sort') === 'token' ? 'token' : 'quota';
    let showRawNoise = false;
    let latestData = null;
    let fullHydrated = false;
    let dashReqSeq = 0;
    let bootUiVersion = '';
    let langPref = localStorage.getItem('um_lang') || 'auto';
    let sessWindow = '7d';
    let sessStartDate = '';
    let sessEndDate = '';
    let sessProject = '';
    let selectedAccountId = localStorage.getItem('um_account') || 'auto';
    let lastRenderedAccountId = '';
    const ratesToggleOverride = new Map();
    let sessQuery = '';
    let sessSortBy = 'tree_quota';
    let sessGroupOrphans = true;
    let sessOverviewData = null;
    const sessExpanded = new Set();
    const sessDetailOpen = new Set();
    const sessDetailCache = {};
    const sessShowAllChildren = new Set();
    let sessReqSeq = 0;

    const I18N = {
      'zh-CN': {
        tabOverview: '总览',
        tabMonitor: '趋势与分账',
        tabLedger: '我的用量',
        tabSessions: '会话透视',
        tabSettings: '设置与诊断',
        liveOnline: '实时已连',
        liveOffline: '离线',
        liveOfflineTip: '本地接口离线',
        hookOn: '自动记账 开',
        hookOff: '自动记账 关',
        refreshTip: '立即刷新',
        secRem: '当前剩余额度',
        secWho: '这周谁用了多少？',
        secExt: '最近别人啥时候在用',
        secBill: '我的简明账单 (Gemini 周额度)',
        winToday: '今天',
        win24h: '24h',
        win7d: '7d',
        winCustom: '自定义',
        winAll: '全部',
        allPools: '全部',
        thPeriod: '时间',
        thTurnsSteps: '对话/步数',
        thMine: '我用的',
        thOther: '别人用的',
        thPoolTot: '账号共用',
        rowToday: '今天',
        rowWeek: '这周',
        healthy: '充裕',
        tight: '偏紧',
        low: '告急',
        exhausted: '已用完',
        disabled: '已停用',
        usedWord: '已用',
        resetWord: '重置',
        remWord: '剩',
        totUsedWord: '共耗',
        rolling5h: '5小时滚动额度',
        weeklyPool: '周额度池',
        poolSplitHint: (l, e) => `我 ${l} · 别人 ${e}`,
        poolSplitHold: p => ` · 预扣 ~${p}%`,
        noLivePools: '暂无实时额度数据',
        paygoNotice: '当前账号为按量付费模式 (Pay-As-You-Go)，无周期性共享额度池；「我的用量」中的本地 Token 记账仍正常工作。',
        weekSince: s => `本周期自 ${s} 起`,
        myShare: p => `我占 ${p}%`,
        extShare: p => `别人占 ${p}%`,
        chipMine: '我用的',
        chipExtOn: '别人用的(电脑开着时)',
        chipExtOff: '离线时',
        recNote: '按你电脑的 Token 记录算「我用的」，其余扣额计入「别人用的 / 离线时」。',
        pendingPreresNote: p => `当前含未结算预扣约 ${p}%（已按本机 Token 暂修正）`,
        tokenCorrNote: p => `已按本机 Token 修正预扣错位 ${p}%`,
        covPartialNote: s => `监控自 ${s} 起覆盖（分账按同区间对齐）`,
        liveOverlayNote: (n, p) => `已实时归入 ${n} 个进行中/待入账并发会话 (-${p}%)`,
        uncalOverlayNote: tok => `另有 ${tok} 待校准 Token 暂不计入 %（可到设置页选 Ultra 预设）`,
        gemWeekTitle: 'Gemini 这周',
        cgWeekTitle: 'Claude/GPT 这周',
        pillIdle: '我没用电脑时',
        pillSleep: '离线时',
        pillConc: '与你同时用',
        pillMixedConc: '含与你同时用',
        pillDual: '双池',
        durApprox: d => `持续约 ${d}`,
        sub5hPool: s => `5小时池 ${s}`,
        subConc: s => `含并发 ${s}`,
        weeklyUnit: '周额度',
        fiveHUnit: '5小时',
        noExtBursts: '这段时间没人偷偷用你的额度',
        burstsMeta: (w, n, parts) => `${w} 共 ${n} 次${parts ? ' · ' + parts : ''}`,
        lookRecent: '区间:',
        compareRaw: '对比原始数据',
        compareRawTip: '叠加官方未过滤跳变的原始曲线',
        lineTitle: '额度剩余走势',
        filteredNoise: n => `已自动过滤 ${n} 次系统误报跳变`,
        noLineData: '这段时间记录太少，暂时画不出曲线',
        noBarData: '这段时间暂无数据',
        barDayGem: '每天谁用了多少 (Gemini)',
        barDayCg: '每天谁用了多少 (Claude/GPT)',
        barHourGem: '每小时谁用了多少 (Gemini)',
        barHourCg: '每小时谁用了多少 (Claude/GPT)',
        chartSleep: '离线时',
        stSleepWake: '离线恢复',
        stIdle: '我没用电脑',
        stActive: '你正在用',
        barTotal: v => `共 ${v}`,
        secChanges: '每次扣额记录',
        filterExt: '仅他人消耗',
        filterReset: '重置',
        thChgTime: '时间',
        thChgGw: 'Gem 这周 剩',
        thChgCw: 'C/G 这周 剩',
        thChgTag: '当时情况',
        noChanges: '当前筛选下没有扣额记录',
        secModels: '我最常用哪些模型',
        ledgerSummaryLine: (turns, steps, tok, wk) => `${turns} 轮 / ${steps} 步 · ${tok} · ${wk}`,
        sortByQuota: '按耗额',
        sortByToken: '按Token',
        modelsMetaToken: '按总 Token (In+Cache+Out) 排序',
        modelsMetaTokenWithVer: v => `按总 Token 排序 · 缓存命中仅统计 v${v}`,
        tokBreakdown: (i, c, o) => `In ${i} / C ${c} / Out ${o}`,
        pendingCal: '待采集',
        estSibling: '* 参考同系',
        estPreset: '* 预设初值',
        ratePrev: p => ` (原${p})`,
        modelSub: (t, s, hit) => `${t} 次对话 / ${s} 步 · 缓存命中 ${hit}%`,
        modelSubNoCurCache: (t, s) => `${t} 次对话 / ${s} 步 · 缓存命中 - (当前版本暂无)`,
        modelsMetaWithVer: v => `In:Cache:Out = 1:0.05:5 · 缓存命中仅统计 v${v}`,
        ratePer1M: r => `每1M耗额 ${r}`,
        noModels: '暂无模型用量记录',
        secRecent: '我最近的对话记录 (最近 25 组)',
        thRecTime: '时间',
        thRecWs: '项目',
        thRecModel: '模型',
        thRecSteps: '步数',
        thRecObs: '接口测得',
        thRecNote: '说明',
        contamPill: '撞车偏高',
        contamTip: '你发消息时刚好有别人在用或系统抖动，请以「我用的」为准',
        normalPill: '正常',
        noTurns: '暂无对话记录',
        secControls: '控制与操作',
        btnToggleHook: '开/关自动记账',
        btnBackfill: '补录缺失 Token',
        btnCopySummary: '复制文本摘要',
        btnDownloadSummary: '下载 .txt 摘要',
        secPreset: '冷启动模型单价预设',
        presetNone: '关闭 — 仅按本机实测自动校准（推荐 Pro / 免费用户）',
        presetUltra5x: 'Google AI Ultra 5x（carbon 2.0% · neon 0.5% · hydrogen 0.25%）',
        presetUltra20x: 'Google AI Ultra 20x（carbon 0.5% · neon 0.125% · hydrogen 0.0625%）',
        presetNote: '仅适用于 Ultra 5x / 20x 用户冷启动估算；Pro 与免费用户请保持关闭。积累到本机干净实测样本后会自动覆盖预设；gemini-4-argon 暂不预置，会在首轮实测后自动校准。',
        presetSaved: p => `已切换单价预设: ${p}`,
        secRates: '当前识别模型标价',
        ratesUnit: '周额度 / 1M Token (1:0.05:5)',
        thRateModel: '模型',
        thRateIn: 'In',
        thRateCache: 'Cache',
        thRateOut: 'Out',
        thRateStatus: '状态',
        rateCalibrated: n => `已校准(${n})`,
        rateSibling: '同系',
        ratePresetBadge: '预设',
        ratePendingBadge: '待采集',
        rateAvgTag: '均值',
        rateTierCount: n => `${n}档`,
        noRates: '暂无已识别模型',
        secDiag: '运行诊断',
        running: '执行中...',
        done: '已完成',
        opFailed: m => `操作失败: ${m}`,
        copiedSummary: '已复制当前摘要到剪贴板',
        copyFailed: '复制失败',
        downloadedSummary: f => `已下载 ${f}`,
        diagVer: '插件版本',
        diagAppVer: 'Antigravity 版本',
        diagBill: '计费模式',
        diagPreset: '冷启动预设',
        diagPresetVal: p => p === 'ultra_5x' ? 'Ultra 5x' : (p === 'ultra_20x' ? 'Ultra 20x' : '关闭 (纯自校准)'),
        diagRatioGem: 'Gemini 5h:周 比例',
        diagRatioCg: 'C/G 5h:周 比例',
        diagCal: (r, n, ok) => ok ? `${r}:1 (已校准 n=${n})` : `${r}:1 (默认兜底 n=${n})`,
        diagPools: '识别到的额度池',
        diagCounts: '本地账本 / 监控采样',
        diagTranscriptSync: '转录补录轮次',
        diagDir: '数据存储目录',
        diagEnv: '运行环境',
        diagAccount: '当前账号',
        diagAccountsCount: '已识别账号数',
        diagLegacyBound: '历史数据归属',
        acctAuto: lbl => lbl ? `自动跟随 (${lbl})` : '自动跟随当前',
        acctLegacy: '历史未标记 (Legacy)',
        acctActiveTag: '当前',
        acctBackLive: '切回当前',
        acctClaimLegacy: '认领历史',
        acctUnclaimLegacy: '解除历史账号绑定',
        acctClaimLegacyDone: '已将历史未标记数据归入当前账号',
        acctUnclaimLegacyDone: '已解除历史数据绑定，旧数据恢复为 Legacy',
        acctHistBanner: cur => `正在查看历史账号存档（当前登录：${cur}）`,
        secRemHistTitle: '上次记录水位',
        updatedAt: t => `更新于 ${t}`,
        lastUpdatedAt: t => `上次更新 ${t}`,
        syncingSuffix: ' · 同步中...',
        loadingDetails: '正在加载分账与账单...',
        refreshFail: m => `刷新失败: ${m}`,
        tagReset: '额度重置',
        tagResetGw: 'Gemini 周重置',
        tagResetG5: 'Gemini 5h 重置',
        tagResetCw: 'C/G 周重置',
        tagResetC5: 'C/G 5h 重置',
        tagResetBothWk: 'C/G & Gem 周重置',
        tagResetBoth5h: 'C/G & Gem 5h 重置',
        tagResetGemBoth: 'Gemini 周/5h 重置',
        tagResetCgBoth: 'C/G 周/5h 重置',
        tagResetPool: { gw: 'Gem 周', g5: 'Gem 5h', cw: 'C/G 周', c5: 'C/G 5h' },
        tagResetMulti: s => `${s} 重置`,
        tagResetInPlace: ' (原地)',
        tagSleep: d => `离线时(${d})`,
        tagExtIdle: d => `别人用了(闲置${d})`,
        tagExt: '别人用了',
        tagExtDur: d => `别人用了 · ${d}`,
        tagActive: '你正在用',
        tagActiveDur: d => `你正在用 · ${d}`,
        tagActiveConc: (dStr, concStr) => `你正在用${dStr ? ' · ' + dStr : ''} · 含并发 -${concStr}%`,
        tagConcOnly: (dStr, concStr) => `并发外部${dStr ? ' · ' + dStr : ''} -${concStr}%`,
        tagJustNow: s => `你刚用完(${s}秒前)`,
        sessWin24h: '24h',
        sessWin7d: '7d',
        sessWinCustom: '自定义',
        optSortTree: '按总耗额',
        optSortSub: '按子代理耗额',
        optSortTok: '按 Token',
        optSortRec: '按最近活跃',
        optProjAll: '全部项目',
        sessSearchPh: '搜索标题 / ID / 模型...',
        txtGroupOrphans: '折叠后台代理',
        secSessSummaryTitle: '会话与子代理概览',
        secSessProjTitle: '按项目消耗分布 (点击筛选)',
        secSessTreeTitle: '会话与子代理树 (点击展开与详情)',
        sessClickClear: '点已选项目可取消筛选',
        sessCardCount: '活跃会话 / 子代理',
        sessCardCountSub: (n, r, c) => `共 ${n} 个节点 · 已校准 ${c} 个模型`,
        sessCardSpend: '周额度估算消耗',
        sessCardUncal: t => `另有待校准 Token ${t}`,
        sessCardAllCal: '当前活跃步骤均已纳入估算',
        sessCardSubShare: '子代理占比',
        sessCardSubSub: (wk, tk) => `子代理 ${wk} · ${tk}`,
        sessCardRec: '与主账本对账',
        sessCardRecDiff: (l, d) => `主账本 ${l} · 差值 ${d}`,
        sessCardRecNoLedger: '全部窗口不作局部对账',
        sessRecNote: '差异通常来自进行中轮次或补录前后台子代理',
        sessNoData: '当前筛选下没有匹配的会话记录',
        sessLoading: '正在加载会话透视...',
        sessLoadFail: m => `加载会话透视失败: ${m}`,
        sessProjMeta: (s, sub, st, tk) => `${s} 会话 / ${sub} 子代理 · ${st} 步 · ${tk}`,
        sessBgGroupBadge: '后台代理组',
        sessBgGroupTitle: p => `后台/工作流代理 (${p})`,
        sessSubBadge: n => `${n} 子代理`,
        sessChainTag: '链',
        sessSubSharePill: p => `子代理 ${p}%`,
        sessDetailBtn: '详情',
        sessDetailHideBtn: '收起',
        sessUncalMark: '含待校准模型',
        sessStepsHit: (st, tok, hit) => `${st} 步 · ${tok} · 命中 ${hit}`,
        sessShowMoreChildren: n => `展开剩余 ${n} 个子代理...`,
        sessDetHealth: '上下文健康度',
        sessDetModels: '分模型明细 (含 Plan/Execute 混跑)',
        sessDetTools: 'Top 调用工具 (按所在推理步均摊)',
        sessDetSteps: '最烧钱单步 Top 5',
        sessDetHealthRow: (h, avgP, maxP, comp, err) => `命中 ${h} · 均Ctx ${avgP} · 峰Ctx ${maxP} · 压缩 ${comp} · 报错 ${err}`,
        sessThModel: '模型',
        sessThSteps: '步',
        sessThTok: 'Token',
        sessThQuota: '周耗额',
        sessThTool: '工具',
        sessThCalls: '次(步)',
        sessThAttrTok: '关联Tok',
        sessThAttrQuota: '关联耗额',
        sessThStepNo: '步',
        sessThStepTime: '时间',
        sessThStepNode: '节点',
        sessThStepTools: '工具/状态',
        sessChkFlag: '压缩',
        sessErrFlag: '报错',
        sessOutsideProj: '无绑定项目',
      },
      'en': {
        tabOverview: 'Overview',
        tabMonitor: 'Trends & Split',
        tabLedger: 'My Usage',
        tabSessions: 'Sessions',
        tabSettings: 'Settings & Diag',
        liveOnline: 'Live',
        liveOffline: 'Offline',
        liveOfflineTip: 'Local LS bridge offline',
        hookOn: 'Hook ON',
        hookOff: 'Hook OFF',
        refreshTip: 'Refresh now',
        secRem: 'Remaining Quota',
        secWho: 'Weekly Attribution',
        secExt: 'Recent External Usage',
        secBill: 'My Ledger Summary (Gemini Weekly)',
        winToday: 'Today',
        win24h: '24h',
        win7d: '7d',
        winCustom: 'Custom',
        winAll: 'All',
        allPools: 'All',
        thPeriod: 'Period',
        thTurnsSteps: 'Turns/Steps',
        thMine: 'Mine',
        thOther: 'External',
        thPoolTot: 'Pool Total',
        rowToday: 'Today',
        rowWeek: 'This Week',
        healthy: 'Healthy',
        tight: 'Tight',
        low: 'Low',
        exhausted: 'Exhausted',
        disabled: 'Disabled',
        usedWord: 'Used',
        resetWord: 'resets',
        remWord: 'Left',
        totUsedWord: 'Total',
        rolling5h: '5h rolling quota',
        weeklyPool: 'Weekly quota pool',
        poolSplitHint: (l, e) => `Mine ${l} · Ext ${e}`,
        poolSplitHold: p => ` · Hold ~${p}%`,
        noLivePools: 'No live quota pools available',
        paygoNotice: 'Account uses Pay-As-You-Go billing with no periodic quota pools. Local token tracking in "My Usage" remains active.',
        weekSince: s => `Cycle since ${s}`,
        myShare: p => `Mine ${p}%`,
        extShare: p => `Ext ${p}%`,
        chipMine: 'Mine',
        chipExtOn: 'External (while awake)',
        chipExtOff: 'While offline',
        recNote: '"Mine" is derived from local token usage; remaining pool deductions count as external / offline.',
        pendingPreresNote: p => `Includes ~${p}% pending pre-reservation (adjusted via local tokens)`,
        tokenCorrNote: p => `Adjusted ${p}% pre-reservation shift via local tokens`,
        covPartialNote: s => `Monitor coverage starts ${s} (reconciled over same span)`,
        liveOverlayNote: (n, p) => `Includes ${n} in-flight/unsynced local session(s) (-${p}%)`,
        uncalOverlayNote: tok => `${tok} uncalibrated tokens excluded from % (check rate preset in Settings)`,
        gemWeekTitle: 'Gemini Weekly',
        cgWeekTitle: 'Claude/GPT Weekly',
        pillIdle: 'While idle',
        pillSleep: 'While offline',
        pillConc: 'Concurrent',
        pillMixedConc: 'Incl. concurrent',
        pillDual: 'Both pools',
        durApprox: d => `~${d}`,
        sub5hPool: s => `5h pool ${s}`,
        subConc: s => `concurrent ${s}`,
        weeklyUnit: 'Weekly',
        fiveHUnit: '5h',
        noExtBursts: 'No external pool consumption detected in this window',
        burstsMeta: (w, n, parts) => `${w} · ${n} event${n === 1 ? '' : 's'}${parts ? ' · ' + parts : ''}`,
        lookRecent: 'Range:',
        compareRaw: 'Raw overlay',
        compareRawTip: 'Overlay unfiltered raw quota series with server noise spikes',
        lineTitle: 'Remaining Quota Trend',
        filteredNoise: n => `Filtered ${n} server rollback/spike noise ticks`,
        noLineData: 'Not enough monitor samples to plot trend yet',
        noBarData: 'No bucket data in this range',
        barDayGem: 'Daily Split (Gemini)',
        barDayCg: 'Daily Split (Claude/GPT)',
        barHourGem: 'Hourly Split (Gemini)',
        barHourCg: 'Hourly Split (Claude/GPT)',
        chartSleep: 'Offline',
        stSleepWake: 'Back online',
        stIdle: 'Idle',
        stActive: 'Active',
        barTotal: v => `Total ${v}`,
        secChanges: 'Deduction Log',
        filterExt: 'External only',
        filterReset: 'Resets',
        thChgTime: 'Time',
        thChgGw: 'Gem Wk Left',
        thChgCw: 'C/G Wk Left',
        thChgTag: 'Context',
        noChanges: 'No matching deduction events',
        secModels: 'Calibrated Model Usage',
        ledgerSummaryLine: (turns, steps, tok, wk) => `${turns} turns / ${steps} steps · ${tok} · ${wk}`,
        sortByQuota: 'By Quota',
        sortByToken: 'By Tokens',
        modelsMetaToken: 'Sorted by total tokens (In+Cache+Out)',
        modelsMetaTokenWithVer: v => `Sorted by total tokens · Cache hit: v${v} only`,
        tokBreakdown: (i, c, o) => `In ${i} / C ${c} / Out ${o}`,
        pendingCal: 'pending',
        estSibling: '* family fallback',
        estPreset: '* preset prior',
        ratePrev: p => ` (prev ${p})`,
        modelSub: (t, s, hit) => `${t} turns / ${s} steps · Cache hit ${hit}%`,
        modelSubNoCurCache: (t, s) => `${t} turns / ${s} steps · Cache hit - (no current-ver data)`,
        modelsMetaWithVer: v => `In:Cache:Out = 1:0.05:5 · Cache hit: v${v} only`,
        ratePer1M: r => `${r} / 1M EqIn`,
        noModels: 'No model usage recorded yet',
        secRecent: 'Recent Conversations (Last 25)',
        thRecTime: 'Time',
        thRecWs: 'Workspace',
        thRecModel: 'Model',
        thRecSteps: 'Steps',
        thRecObs: 'Measured',
        thRecNote: 'Status',
        contamPill: 'Concurrent/Spike',
        contamTip: 'Measured delta exceeded local theoretical spend (concurrent user or spike)',
        normalPill: 'OK',
        noTurns: 'No conversations recorded yet',
        secControls: 'Controls & Actions',
        btnToggleHook: 'Toggle Hook',
        btnBackfill: 'Backfill Tokens',
        btnCopySummary: 'Copy Text Summary',
        btnDownloadSummary: 'Download .txt Summary',
        secPreset: 'Cold-Start Model Rate Preset',
        presetNone: 'Off — Self-calibrate from local data only (Pro / Free)',
        presetUltra5x: 'Google AI Ultra 5x (carbon 2.0% · neon 0.5% · hydrogen 0.25%)',
        presetUltra20x: 'Google AI Ultra 20x (carbon 0.5% · neon 0.125% · hydrogen 0.0625%)',
        presetNote: 'Applies to Google AI Ultra 5x / 20x cold start only; keep Off for Pro & Free tiers. Local clean samples always override presets automatically. gemini-4-argon stays un-seeded until observed locally.',
        presetSaved: p => `Rate preset updated: ${p}`,
        secRates: 'Recognized Model Rates',
        ratesUnit: 'Weekly % / 1M Tok (1:0.05:5)',
        thRateModel: 'Model',
        thRateIn: 'In',
        thRateCache: 'Cache',
        thRateOut: 'Out',
        thRateStatus: 'Status',
        rateCalibrated: n => `Cal(${n})`,
        rateSibling: 'Fallback',
        ratePresetBadge: 'Preset',
        ratePendingBadge: 'Pending',
        rateAvgTag: 'avg',
        rateTierCount: n => `${n} tiers`,
        noRates: 'No recognized models yet',
        secDiag: 'Diagnostics',
        running: 'Running...',
        done: 'Done',
        opFailed: m => `Action failed: ${m}`,
        copiedSummary: 'Summary copied to clipboard',
        copyFailed: 'Copy failed',
        downloadedSummary: f => `Downloaded ${f}`,
        diagVer: 'Plugin Version',
        diagAppVer: 'Antigravity Version',
        diagBill: 'Billing Mode',
        diagPreset: 'Rate Preset',
        diagPresetVal: p => p === 'ultra_5x' ? 'Ultra 5x' : (p === 'ultra_20x' ? 'Ultra 20x' : 'Off (self-calibrated)'),
        diagRatioGem: 'Gemini 5h:Weekly Ratio',
        diagRatioCg: 'C/G 5h:Weekly Ratio',
        diagCal: (r, n, ok) => ok ? `${r}:1 (calibrated n=${n})` : `${r}:1 (default n=${n})`,
        diagPools: 'Detected Pools',
        diagCounts: 'Ledger / Monitor Rows',
        diagTranscriptSync: 'Transcript-Synced Turns',
        diagDir: 'Runtime Data Dir',
        diagEnv: 'Platform / Python',
        diagAccount: 'Account',
        diagAccountsCount: 'Detected Accounts',
        diagLegacyBound: 'Legacy History Bound',
        acctAuto: lbl => lbl ? `Auto (${lbl})` : 'Auto (Active)',
        acctLegacy: 'Legacy (Untagged)',
        acctActiveTag: 'Active',
        acctBackLive: 'Back to Live',
        acctClaimLegacy: 'Claim Legacy',
        acctUnclaimLegacy: 'Unbind Legacy History',
        acctClaimLegacyDone: 'Linked legacy untagged history to this account',
        acctUnclaimLegacyDone: 'Unlinked legacy history back to standalone Legacy archive',
        acctHistBanner: cur => `Viewing historical account archive (signed in: ${cur})`,
        secRemHistTitle: 'Last Recorded Quota',
        updatedAt: t => `Updated ${t}`,
        lastUpdatedAt: t => `Last updated ${t}`,
        syncingSuffix: ' · Syncing...',
        loadingDetails: 'Loading attribution & ledger...',
        refreshFail: m => `Refresh failed: ${m}`,
        tagReset: 'Quota Reset',
        tagResetGw: 'Gemini Wk Reset',
        tagResetG5: 'Gemini 5h Reset',
        tagResetCw: 'C/G Wk Reset',
        tagResetC5: 'C/G 5h Reset',
        tagResetBothWk: 'Gem & C/G Wk Reset',
        tagResetBoth5h: 'Gem & C/G 5h Reset',
        tagResetGemBoth: 'Gemini Wk/5h Reset',
        tagResetCgBoth: 'C/G Wk/5h Reset',
        tagResetPool: { gw: 'Gem Wk', g5: 'Gem 5h', cw: 'C/G Wk', c5: 'C/G 5h' },
        tagResetMulti: s => `${s} Reset`,
        tagResetInPlace: ' (in-place)',
        tagSleep: d => `Offline (${d})`,
        tagExtIdle: d => `External (idle ${d})`,
        tagExt: 'External',
        tagExtDur: d => `External · ${d}`,
        tagActive: 'Active',
        tagActiveDur: d => `Active · ${d}`,
        tagActiveConc: (dStr, concStr) => `Active${dStr ? ' · ' + dStr : ''} · +${concStr}% ext`,
        tagConcOnly: (dStr, concStr) => `Concurrent ext${dStr ? ' · ' + dStr : ''} -${concStr}%`,
        tagJustNow: s => `Recent (${s}s ago)`,
        sessWin24h: '24h',
        sessWin7d: '7d',
        sessWinCustom: 'Custom',
        optSortTree: 'Tree Spend',
        optSortSub: 'Subagent Spend',
        optSortTok: 'Tokens',
        optSortRec: 'Most Recent',
        optProjAll: 'All Projects',
        sessSearchPh: 'Search title / ID / model...',
        txtGroupOrphans: 'Group background agents',
        secSessSummaryTitle: 'Session & Subagent Overview',
        secSessProjTitle: 'Usage by Project (Click to Filter)',
        secSessTreeTitle: 'Session & Subagent Trees',
        sessClickClear: 'Click active project again to clear',
        sessCardCount: 'Active Roots / Subagents',
        sessCardCountSub: (n, r, c) => `${n} nodes · ${c} calibrated models`,
        sessCardSpend: 'Estimated Weekly Spend',
        sessCardUncal: t => `+${t} uncalibrated tokens`,
        sessCardAllCal: 'All active steps calibrated/estimated',
        sessCardSubShare: 'Subagent Share',
        sessCardSubSub: (wk, tk) => `Subagents ${wk} · ${tk}`,
        sessCardRec: 'Reconcile vs Ledger',
        sessCardRecDiff: (l, d) => `Ledger ${l} · Diff ${d}`,
        sessCardRecNoLedger: 'Skipped for full-history view',
        sessRecNote: 'Diff typically reflects in-flight turns or pre-hook runs',
        sessNoData: 'No matching sessions in this filter',
        sessLoading: 'Loading session telemetry...',
        sessLoadFail: m => `Failed to load sessions: ${m}`,
        sessProjMeta: (s, sub, st, tk) => `${s} roots / ${sub} sub · ${st} steps · ${tk}`,
        sessBgGroupBadge: 'BG Group',
        sessBgGroupTitle: p => `Background / Workflow Agents (${p})`,
        sessSubBadge: n => `${n} sub`,
        sessChainTag: 'chain',
        sessSubSharePill: p => `Sub ${p}%`,
        sessDetailBtn: 'Detail',
        sessDetailHideBtn: 'Hide',
        sessUncalMark: 'has uncalibrated',
        sessStepsHit: (st, tok, hit) => `${st} steps · ${tok} · Hit ${hit}`,
        sessShowMoreChildren: n => `Show ${n} more subagents...`,
        sessDetHealth: 'Context Health',
        sessDetModels: 'Per-Model Breakdown',
        sessDetTools: 'Top Tools (step-split attribution)',
        sessDetSteps: 'Top 5 Costliest Steps',
        sessDetHealthRow: (h, avgP, maxP, comp, err) => `Hit ${h} · AvgCtx ${avgP} · MaxCtx ${maxP} · Comp ${comp} · Err ${err}`,
        sessThModel: 'Model',
        sessThSteps: 'Steps',
        sessThTok: 'Tokens',
        sessThQuota: 'Weekly',
        sessThTool: 'Tool',
        sessThCalls: 'Calls',
        sessThAttrTok: 'Attr Tok',
        sessThAttrQuota: 'Attr %',
        sessThStepNo: 'Step',
        sessThStepTime: 'Time',
        sessThStepNode: 'Node',
        sessThStepTools: 'Tools / Flags',
        sessChkFlag: 'CHK',
        sessErrFlag: 'ERR',
        sessOutsideProj: 'Unbound Project',
      },
    };

    function effLang() {
      if (langPref === 'en' || langPref === 'zh-CN') return langPref;
      return String(navigator.language || '').toLowerCase().startsWith('zh') ? 'zh-CN' : 'en';
    }
    function T() {
      return I18N[effLang()] || I18N['en'];
    }

    function applyStaticI18n() {
      const t = T();
      document.documentElement.lang = effLang();
      document.getElementById('tabOverview').textContent = t.tabOverview;
      document.getElementById('tabMonitor').textContent = t.tabMonitor;
      document.getElementById('tabLedger').textContent = t.tabLedger;
      document.getElementById('tabSessions').textContent = t.tabSessions;
      document.getElementById('tabSettings').textContent = t.tabSettings;
      document.getElementById('refreshBtn').title = t.refreshTip;
      document.getElementById('langToggleBtn').textContent = effLang() === 'zh-CN' ? 'EN' : '中文';
      document.getElementById('langSelect').value = langPref;

      document.getElementById('secRemTitle').textContent = t.secRem;
      document.getElementById('secWhoTitle').textContent = t.secWho;
      document.getElementById('secExtTitle').textContent = t.secExt;
      document.getElementById('secBillTitle').textContent = t.secBill;
      document.getElementById('btnObw24h').textContent = t.win24h;
      document.getElementById('btnObw7d').textContent = t.win7d;
      document.getElementById('thPeriod').textContent = t.thPeriod;
      document.getElementById('thTurnsSteps').textContent = t.thTurnsSteps;
      document.getElementById('thMine').textContent = t.thMine;
      document.getElementById('thOther').textContent = t.thOther;
      document.getElementById('thPoolTot').textContent = t.thPoolTot;

      document.getElementById('lblWin').textContent = t.lookRecent;
      document.getElementById('btnWin24h').textContent = t.win24h;
      document.getElementById('btnWin7d').textContent = t.win7d;
      document.getElementById('btnWinCustom').textContent = t.winCustom;
      document.getElementById('btnMonCustomAll').textContent = t.winAll;
      document.getElementById('btnPoolBoth').textContent = t.allPools;
      document.getElementById('lblRawNoise').title = t.compareRawTip;
      document.getElementById('txtRawNoise').textContent = t.compareRaw;
      document.getElementById('chartLineTitle').textContent = t.lineTitle;
      document.getElementById('btnBarGw').textContent = t.gemWeekTitle;
      document.getElementById('btnBarCw').textContent = t.cgWeekTitle;
      document.getElementById('legMine').textContent = t.chipMine;
      document.getElementById('legExt').textContent = t.pillConc === 'Concurrent' ? 'External' : '别人用的';
      document.getElementById('legSleep').textContent = t.chipExtOff;
      document.getElementById('secChangesTitle').textContent = t.secChanges;
      document.getElementById('btnChgAll').textContent = t.allPools;
      document.getElementById('btnChgExt').textContent = t.filterExt;
      document.getElementById('btnChgReset').textContent = t.filterReset;
      document.getElementById('thChgTime').textContent = t.thChgTime;
      document.getElementById('thChgGw').textContent = t.thChgGw;
      document.getElementById('thChgCw').textContent = t.thChgCw;
      document.getElementById('thChgTag').textContent = t.thChgTag;

      document.getElementById('lblLedWin').textContent = t.lookRecent;
      document.getElementById('btnLwin24h').textContent = t.win24h;
      document.getElementById('btnLwin7d').textContent = t.win7d;
      document.getElementById('btnLwinCustom').textContent = t.winCustom;
      document.getElementById('btnLedCustomAll').textContent = t.winAll;
      document.getElementById('secModelsTitle').textContent = t.secModels;
      const btnQuota = document.getElementById('btnModelSortQuota');
      const btnToken = document.getElementById('btnModelSortToken');
      if (btnQuota && btnToken) {
        btnQuota.textContent = t.sortByQuota;
        btnToken.textContent = t.sortByToken;
        btnQuota.classList.toggle('active', modelSortMode === 'quota');
        btnToken.classList.toggle('active', modelSortMode === 'token');
      }
      document.getElementById('secRecentTurnsTitle').textContent = t.secRecent;
      document.getElementById('thRecTime').textContent = t.thRecTime;
      document.getElementById('thRecWs').textContent = t.thRecWs;
      document.getElementById('thRecModel').textContent = t.thRecModel;
      document.getElementById('thRecSteps').textContent = t.thRecSteps;
      document.getElementById('thRecMine').textContent = t.thMine;
      document.getElementById('thRecObs').textContent = t.thRecObs;
      document.getElementById('thRecNote').textContent = t.thRecNote;

      document.getElementById('secControlsTitle').textContent = t.secControls;
      document.getElementById('btnToggleHook').textContent = t.btnToggleHook;
      document.getElementById('btnBackfill').textContent = t.btnBackfill;
      document.getElementById('btnCopySummary').textContent = t.btnCopySummary;
      document.getElementById('btnDownloadSummary').textContent = t.btnDownloadSummary;
      document.getElementById('secPresetTitle').textContent = t.secPreset;
      document.getElementById('optPresetNone').textContent = t.presetNone;
      document.getElementById('optPresetUltra5x').textContent = t.presetUltra5x;
      document.getElementById('optPresetUltra20x').textContent = t.presetUltra20x;
      document.getElementById('presetNote').textContent = t.presetNote;
      const backBtn = document.getElementById('btnAcctBackLive');
      if (backBtn) backBtn.textContent = t.acctBackLive;
      const claimBtn = document.getElementById('btnClaimLegacy');
      if (claimBtn) claimBtn.textContent = t.acctClaimLegacy;
      const unclaimBtn = document.getElementById('btnUnclaimLegacy');
      if (unclaimBtn) unclaimBtn.textContent = t.acctUnclaimLegacy;
      document.getElementById('secRatesTitle').textContent = t.secRates;
      document.getElementById('ratesMetaSub').textContent = t.ratesUnit;
      document.getElementById('thRateModel').textContent = t.thRateModel;
      document.getElementById('thRateIn').textContent = t.thRateIn;
      document.getElementById('thRateCache').textContent = t.thRateCache;
      document.getElementById('thRateOut').textContent = t.thRateOut;
      document.getElementById('thRateStatus').textContent = t.thRateStatus;
      document.getElementById('secDiagTitle').textContent = t.secDiag;

      document.getElementById('btnSwin24h').textContent = t.sessWin24h;
      document.getElementById('btnSwin7d').textContent = t.sessWin7d;
      document.getElementById('btnSwinCustom').textContent = t.sessWinCustom;
      document.getElementById('btnSessCustomAll').textContent = t.winAll;
      document.getElementById('optSortTree').textContent = t.optSortTree;
      document.getElementById('optSortSub').textContent = t.optSortSub;
      document.getElementById('optSortTok').textContent = t.optSortTok;
      document.getElementById('optSortRec').textContent = t.optSortRec;
      const optProjAll = document.getElementById('optProjAll');
      if (optProjAll) optProjAll.textContent = t.optProjAll;
      document.getElementById('sessSearchInput').placeholder = t.sessSearchPh;
      document.getElementById('txtGroupOrphans').textContent = t.txtGroupOrphans;
      document.getElementById('secSessSummaryTitle').textContent = t.secSessSummaryTitle;
      document.getElementById('secSessProjTitle').textContent = t.secSessProjTitle;
      document.getElementById('secSessTreeTitle').textContent = t.secSessTreeTitle;
      document.getElementById('sessProjClearHint').textContent = sessProject ? t.sessClickClear : '';
    }

    const _themeCanvas = document.createElement('canvas');
    _themeCanvas.width = 1;
    _themeCanvas.height = 1;
    const _themeCtx = _themeCanvas.getContext('2d');

    function _colorToRgba(str) {
      if (!str) return null;
      const raw = String(str).trim();
      if (!raw || raw === 'transparent' || raw === 'none') return { r: 0, g: 0, b: 0, a: 0 };
      if (_themeCtx) {
        try {
          _themeCtx.clearRect(0, 0, 1, 1);
          _themeCtx.fillStyle = '#010203';
          _themeCtx.fillStyle = raw;
          _themeCtx.fillRect(0, 0, 1, 1);
          const d = _themeCtx.getImageData(0, 0, 1, 1).data;
          return { r: d[0], g: d[1], b: d[2], a: d[3] / 255 };
        } catch (_e) {
          // fallback below
        }
      }
      const m = raw.match(/rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:[\s,/]+([\d.]+))?/i);
      if (m) {
        return { r: Number(m[1]), g: Number(m[2]), b: Number(m[3]), a: m[4] !== undefined ? Number(m[4]) : 1 };
      }
      return null;
    }

    function syncThemeFromHost() {
      let isDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
      const rootStyle = getComputedStyle(document.documentElement);
      const bodyStyle = document.body ? getComputedStyle(document.body) : null;
      const hostBgVar = rootStyle.getPropertyValue('--background').trim();
      const hostFgVar = rootStyle.getPropertyValue('--foreground').trim();
      const bg = _colorToRgba(hostBgVar || (bodyStyle && bodyStyle.backgroundColor));
      const fg = _colorToRgba(hostFgVar || (bodyStyle && bodyStyle.color));
      if (bg && bg.a > 0.1) {
        const bgLum = (0.299 * bg.r + 0.587 * bg.g + 0.114 * bg.b) / 255;
        isDark = bgLum < 0.5;
      } else if (fg && fg.a > 0.1) {
        const fgLum = (0.299 * fg.r + 0.587 * fg.g + 0.114 * fg.b) / 255;
        isDark = fgLum > 0.5;
      }
      document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
    }
    syncThemeFromHost();
    document.addEventListener('DOMContentLoaded', syncThemeFromHost);
    setTimeout(syncThemeFromHost, 50);
    setTimeout(syncThemeFromHost, 250);
    window.addEventListener('message', ev => {
      if (ev.data && ev.data.type === 'theme-change') setTimeout(syncThemeFromHost, 20);
    });
    if (typeof MutationObserver !== 'undefined') {
      new MutationObserver(syncThemeFromHost).observe(document.documentElement, {
        attributes: true,
        attributeFilter: ['style', 'class'],
      });
    }
    if (window.matchMedia) {
      window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', syncThemeFromHost);
    }

    function esc(s) {
      return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }
    function fmtTok(n) {
      n = Number(n || 0);
      if (n >= 1e6) return (n / 1e6).toFixed(2) + 'M';
      if (n >= 1e3) return (n / 1e3).toFixed(1) + 'k';
      return String(Math.round(n));
    }
    function fmtSpend(v, digits = 2, suffix = '') {
      if (v === null || v === undefined || Number.isNaN(Number(v))) return '-';
      const n = Number(v);
      if (Math.abs(n) <= 1e-5) return (0).toFixed(digits) + '%' + suffix;
      return `-${Math.abs(n).toFixed(digits)}%${suffix}`;
    }
    function fmtNegDelta(v) {
      const n = Number(v || 0);
      const abs = Math.abs(n);
      if (abs < 0.0005) return '';
      const digits = abs < 0.01 ? 3 : 2;
      return n > 0 ? ` (-${abs.toFixed(digits)}%)` : ` (+${abs.toFixed(digits)}%)`;
    }
    function fmtSpendStr(str) {
      const s = String(str ?? '').trim();
      if (!s || !s.includes('%')) return s || '-';
      const m = s.match(/^([+-]?[\d.]+)%(.*)$/);
      if (!m) return s;
      const n = Number(m[1]);
      if (Number.isNaN(n) || Math.abs(n) <= 1e-5) return s;
      return `-${Math.abs(n).toFixed(4)}%${m[2]}`;
    }
    function fmtDuration(mins) {
      mins = Number(mins || 0);
      if (mins >= 60) {
        const h = Math.floor(mins / 60);
        const m = mins % 60;
        return m > 0 ? `${h}h${m}m` : `${h}h`;
      }
      return `${mins}m`;
    }
    function fmtGapSec(sec) {
      const mins = Math.max(1, Math.round(Number(sec || 0) / 60));
      return fmtDuration(mins);
    }

    function localizePoolLabel(key, rawLabel) {
      const isZh = effLang() === 'zh-CN';
      const zhMap = {
        gemini_5h: 'Gemini 5小时',
        gemini_weekly: 'Gemini 这周',
        gemini_argon_5h: 'Argon 5小时',
        gemini_argon_weekly: 'Argon 这周',
        claude_gpt_5h: 'Claude/GPT 5小时',
        claude_gpt_weekly: 'Claude/GPT 这周',
      };
      const enMap = {
        gemini_5h: 'Gemini 5h',
        gemini_weekly: 'Gemini Weekly',
        gemini_argon_5h: 'Argon 5h',
        gemini_argon_weekly: 'Argon Weekly',
        claude_gpt_5h: 'Claude/GPT 5h',
        claude_gpt_weekly: 'Claude/GPT Weekly',
      };
      return (isZh ? zhMap[key] : enMap[key]) || rawLabel || key;
    }

    function formatResetTag(r, t) {
      const pools = Array.isArray(r.resetPools) ? r.resetPools : [];
      const inPlace = Array.isArray(r.inPlacePools) && r.inPlacePools.length > 0;
      const suffix = inPlace ? t.tagResetInPlace : '';
      if (!pools.length) return t.tagReset + suffix;
      const key = pools.join(',');
      if (key === 'gw') return t.tagResetGw + suffix;
      if (key === 'g5') return t.tagResetG5 + suffix;
      if (key === 'cw') return t.tagResetCw + suffix;
      if (key === 'c5') return t.tagResetC5 + suffix;
      if (key === 'gw,cw') return t.tagResetBothWk + suffix;
      if (key === 'g5,c5') return t.tagResetBoth5h + suffix;
      if (key === 'gw,g5') return t.tagResetGemBoth + suffix;
      if (key === 'cw,c5') return t.tagResetCgBoth + suffix;
      const names = pools.map(p => (t.tagResetPool && t.tagResetPool[p]) || p);
      return t.tagResetMulti(names.join(' + ')) + suffix;
    }

    function formatChangeTime(r) {
      const startIso = String(r.startIso || r.iso || '');
      const endIso = String(r.endIso || r.iso || '');
      if (r.kind === 'reset' || !startIso || startIso === endIso) {
        return endIso.slice(5, 19);
      }
      if (startIso.slice(0, 16) === endIso.slice(0, 16)) {
        return Number(r.tickCount || 1) > 1 ? endIso.slice(5, 16) : endIso.slice(5, 19);
      }
      if (startIso.slice(0, 10) === endIso.slice(0, 10)) {
        return `${startIso.slice(5, 16)}–${endIso.slice(11, 16)}`;
      }
      return `${startIso.slice(5, 16)}–${endIso.slice(5, 16)}`;
    }

    function localizeChangeTag(r) {
      const t = T();
      if (r.kind === 'offline') return t.tagSleep(fmtGapSec(r.gapSec));
      if (r.kind === 'reset') return formatResetTag(r, t);
      const durMin = Number(r.durationMin || 0);
      const durStr = durMin >= 2 ? fmtDuration(durMin) : '';
      if (r.kind === 'concurrent') {
        const concVal = Number(r.concurrentGwDelta || r.dgw || 0);
        return t.tagConcOnly(durStr, concVal.toFixed(2));
      }
      if (r.kind === 'idle') {
        if (durStr) return t.tagExtDur(durStr);
        return r.idleSec !== null && r.idleSec !== undefined
          ? t.tagExtIdle(fmtGapSec(r.idleSec))
          : t.tagExt;
      }
      if (r.hasConcurrent && Number(r.concurrentGwDelta || 0) >= 0.005) {
        return t.tagActiveConc(durStr, Number(r.concurrentGwDelta).toFixed(2));
      }
      if (durStr) return t.tagActiveDur(durStr);
      const act = Number(r.localActive || 0);
      if (act > 0 || (r.idleSec !== null && r.idleSec !== undefined && Number(r.idleSec) <= 65)) {
        return t.tagActive;
      }
      if (r.idleSec !== null && r.idleSec !== undefined) {
        return t.tagJustNow(Math.round(Number(r.idleSec)));
      }
      return t.tagActive;
    }

    function localizeTurnStatus(st) {
      if (effLang() === 'zh-CN') return st;
      return String(st || 'OK')
        .replace('正常', 'OK')
        .replace('跨休眠剔除', 'Offline-gap skipped')
        .replace('假重置已剔除', 'Rollback skipped')
        .replace('跨周重置', 'Cycle reset')
        .replace('转录补录', 'Transcript sync')
        .replace('并发重叠', 'Overlapping')
        .replace('含并发/脉冲', 'Concurrent/Spike')
        .replace('含压缩', 'Compacted')
        .replace(/含Pro规划\((\d+)步\)/g, 'Pro plan ($1 steps)')
        .replace(/混合\((\d+)模型\)/g, 'Mixed ($1 models)')
        .replace(/子代理波次\((\d+)\)/g, 'Subagent wave ($1)');
    }

    async function postApi(path, body = {}) {
      const headers = { 'Content-Type': 'application/json' };
      if (uiToken) headers['x-sidecar-token'] = uiToken;
      const res = await fetch(path, { method: 'POST', headers, body: JSON.stringify(body) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    }

    function renderBurstsFeed(d) {
      const t = T();
      const m = d.monitor || {};
      const bursts = overviewBurstWindow === '7d'
        ? (m.externalBursts7d || m.externalBursts || [])
        : (m.externalBursts24h || m.externalBursts || []);
      const winLbl = overviewBurstWindow === '7d' ? t.win7d : t.win24h;
      const sumGw = bursts.reduce((s, b) => s + Number(b.gwDelta || 0), 0);
      const sumCw = bursts.reduce((s, b) => s + Number(b.cwDelta || 0), 0);
      const summaryParts = [];
      if (sumGw >= 0.005) summaryParts.push(`Gemini -${sumGw.toFixed(2)}%`);
      if (sumCw >= 0.005) summaryParts.push(`C/G -${sumCw.toFixed(2)}%`);
      const metaEl = document.getElementById('burstsMetaSub');
      if (metaEl) {
        metaEl.textContent = bursts.length ? t.burstsMeta(winLbl, bursts.length, summaryParts.join(' · ')) : '';
      }
      const feedEl = document.getElementById('burstsFeed');
      feedEl.classList.toggle('scrollable', bursts.length > 6);
      feedEl.scrollTop = 0;
      feedEl.innerHTML = bursts.length ? bursts.map(b => {
        const isOff = b.kind === 'offline';
        let kindPill = `<span class="pill ext">${esc(t.pillIdle)}</span>`;
        if (isOff) {
          kindPill = `<span class="pill off">${esc(t.pillSleep)}</span>`;
        } else if (b.hasConcurrent && !b.hasIdleOnline) {
          kindPill = `<span class="pill warn">${esc(t.pillConc)}</span>`;
        } else if (b.hasConcurrent && b.hasIdleOnline) {
          kindPill = `<span class="pill ext">${esc(t.pillMixedConc)}</span>`;
        }
        const poolPill = b.pool === 'claude_gpt'
          ? '<span class="pill warn">Claude/GPT</span>'
          : (b.pool === 'both' ? `<span class="pill danger">${esc(t.pillDual)}</span>` : '<span class="pill local">Gemini</span>');
        const gemRatio = Number(((d.diagnostics || {}).geminiRatio || {}).ratio || 4) || 4;
        const valParts = [];
        if (b.gwDelta > 0) valParts.push(`-${b.gwDelta.toFixed(2)}%`);
        else if (b.g5Delta > 0) valParts.push(`~-${(b.g5Delta / gemRatio).toFixed(2)}%`);
        if (b.cwDelta > 0) valParts.push(`C/G -${b.cwDelta.toFixed(2)}%`);
        const sShort = b.startIso.slice(5, 16);
        const eShort = b.endIso.slice(5, 16);
        let tRange = sShort;
        if (sShort !== eShort) {
          tRange = isOff ? `${sShort} → ${eShort}` : `${sShort}–${b.endIso.slice(11, 16)}`;
        }
        return `
          <div class="burst-item">
            <div class="burst-main">
              <div class="burst-time">
                <span>${esc(tRange)}</span>
                ${kindPill}
                ${poolPill}
              </div>
              <div class="burst-sub">
                <span>${esc(t.durApprox(fmtDuration(b.durationMin)))}</span>
                ${b.hasConcurrent && b.concurrentGwDelta > 0.01 ? `<span>${esc(t.subConc(`-${b.concurrentGwDelta.toFixed(2)}%`))}</span>` : ''}
              </div>
            </div>
            <div class="burst-val" style="color:${isOff ? 'var(--um-off)' : 'var(--um-ext)'}">
              ${esc(valParts.join(' · ') || '-')}
            </div>
          </div>
        `;
      }).join('') : `<div class="card empty">${esc(t.noExtBursts)}</div>`;
    }

    function renderOverview(d) {
      const t = T();
      const live = d.live || {};
      const pools = live.pools || {};
      const poolOrder = live.poolOrder || Object.keys(pools);
      const isOnline = Boolean(live.source && live.source !== 'offline');
      document.getElementById('liveDot').className = 'brand-dot' + (isOnline ? '' : ' offline');
      const liveTagEl = document.getElementById('liveSourceTag');
      liveTagEl.textContent = isOnline ? t.liveOnline : t.liveOffline;
      liveTagEl.title = isOnline ? `${live.source} · ${live.ms}ms` : t.liveOfflineTip;

      const hb = document.getElementById('hookBadge');
      hb.textContent = d.hookEnabled ? t.hookOn : t.hookOff;
      hb.className = 'pill ' + (d.hookEnabled ? 'ok' : 'danger');

      const isPartial = Boolean(d.partial);
      const recWk = (d.reconciliation || {}).week || {};
      const gemRec = recWk.gemini || {};
      const cgRec = recWk.claude_gpt || {};

      const grid = document.getElementById('poolsGrid');
      if (live.billingMode === 'paygo' && !poolOrder.length) {
        grid.innerHTML = `<div class="card empty" style="grid-column:1 / -1;">${esc(t.paygoNotice)}</div>`;
      } else {
        const cards = [];
        for (const k of poolOrder) {
          const p = pools[k];
          if (!p) continue;
          const used = Math.max(0, Math.min(100, Number(p.used || 0)));
          const rem = (p.remaining !== undefined && p.remaining !== null)
            ? Math.max(0, Math.min(100, Number(p.remaining)))
            : Math.max(0, 100 - used);
          let badge = `<span class="pill ok">${esc(t.healthy)}</span>`;
          let remColor = 'var(--um-fg)';
          let barColor = 'var(--um-ok)';
          if (p.disabled) {
            badge = `<span class="pill">${esc(t.disabled)}</span>`;
            remColor = 'var(--um-muted)';
            barColor = 'var(--um-muted)';
          } else if (rem <= 0.1) {
            badge = `<span class="pill danger">${esc(t.exhausted)}</span>`;
            remColor = 'var(--um-danger)';
            barColor = 'var(--um-danger)';
          } else if (rem < 15) {
            badge = `<span class="pill danger">${esc(t.low)}</span>`;
            remColor = 'var(--um-danger)';
            barColor = 'var(--um-danger)';
          } else if (rem < 40) {
            badge = `<span class="pill warn">${esc(t.tight)}</span>`;
            remColor = 'var(--um-warn)';
            barColor = 'var(--um-warn)';
          }

          const barHtml = `<div class="dual-seg" style="width:${rem.toFixed(2)}%;background:${barColor}"></div>`;
          let splitHint = `<span>${esc(p.cadence === '5h' ? t.rolling5h : t.weeklyPool)}</span>`;
          const wkRec = (!isPartial && k === 'gemini_weekly') ? gemRec : ((!isPartial && k === 'claude_gpt_weekly') ? cgRec : null);
          if (wkRec) {
            const isPartialPool = k === 'claude_gpt_weekly'
              ? Boolean(recWk.claudeGptCoveragePartial !== undefined ? recWk.claudeGptCoveragePartial : recWk.coveragePartial)
              : Boolean(recWk.coveragePartial);
            const pendingPre = Number(wkRec.pendingPreReservation || 0);
            const useMonTot = pendingPre >= 0.05 || isPartialPool;
            const baseTot = useMonTot ? Number(wkRec.poolTotal || 0) : used;
            const loc = Math.min(baseTot, Number(wkRec.localEst || 0));
            const ext = Math.max(0, baseTot - loc);
            const holdSuffix = pendingPre >= 0.05 ? t.poolSplitHold(pendingPre.toFixed(1)) : '';
            splitHint = `<span>${esc(t.poolSplitHint(fmtSpend(loc, 1), fmtSpend(ext, 1)) + holdSuffix)}</span>`;
          }

          cards.push(`
            <div class="card pool-card">
              <div class="pool-top">
                <span class="pool-name" title="${esc(p.bucketId || k)}">${esc(localizePoolLabel(k, p.label))}</span>
                ${badge}
              </div>
              <div class="pool-hero">
                <span class="pool-pct" style="color:${remColor}">${rem.toFixed(3)}%</span>
                <span class="pool-rem">${esc(t.usedWord)} ${fmtSpend(used, 3)}</span>
              </div>
              <div class="dual-bar">${barHtml}</div>
              <div class="pool-foot">
                ${splitHint}
                <span>${esc(p.resetShort)} ${esc(t.resetWord)}</span>
              </div>
            </div>
          `);
        }
        grid.innerHTML = cards.length ? cards.join('') : `<div class="empty" style="grid-column:1 / -1;">${esc(t.noLivePools)}</div>`;
      }

      if (isPartial) {
        document.getElementById('weekSinceTag').textContent = '';
        document.getElementById('reconcileCard').innerHTML = `<div class="empty">${esc(t.loadingDetails)}</div>`;
        const bMeta = document.getElementById('burstsMetaSub');
        if (bMeta) bMeta.textContent = '';
        document.getElementById('burstsFeed').innerHTML = `<div class="card empty">${esc(t.loadingDetails)}</div>`;
        document.getElementById('periodBody').innerHTML = `<tr><td colspan="6" class="empty">${esc(t.loadingDetails)}</td></tr>`;
        return;
      }

      document.getElementById('weekSinceTag').textContent =
        recWk.geminiSince ? t.weekSince(recWk.geminiSince.slice(5, 16)) : '';

      const renderRecBlock = (title, rec, liveUsedFallback, hasFb, isPartial) => {
        const pendingPreres = Number(rec.pendingPreReservation || 0);
        const useMonSpan = (pendingPreres > 0.05) || Boolean(isPartial);
        const tot = useMonSpan
          ? Number(rec.poolTotal || 0)
          : Math.max(Number(rec.poolTotal || 0), Number(liveUsedFallback || 0));
        const remBase = (isPartial && liveUsedFallback !== undefined && liveUsedFallback !== null)
          ? Number(liveUsedFallback)
          : tot;
        const rem = Math.max(0, 100 - remBase);
        const loc = Number(rec.localEst || 0);
        const off = Number(rec.monOffline || 0);
        const extTotal = Math.max(0, tot - loc);
        const extOff = Math.min(extTotal, off);
        const extOn = Math.max(0, extTotal - extOff);
        const denom = Math.max(tot, loc + extTotal, 1e-6);
        const wLoc = Math.min(100, (loc / denom) * 100);
        const wExtOn = Math.min(100 - wLoc, (extOn / denom) * 100);
        const wExtOff = Math.min(100 - wLoc - wExtOn, (extOff / denom) * 100);
        const locPct = tot > 1e-5 ? Math.min(100, (loc / tot) * 100) : 0;
        const extPct = tot > 1e-5 ? Math.max(0, 100 - locPct) : 0;

        return `
          <div class="rec-block">
            <div class="rec-head">
              <span class="rec-title">${esc(title)} · ${esc(t.remWord)} ${rem.toFixed(1)}% <span style="color:var(--um-muted);font-weight:500">(${esc(t.totUsedWord)} ${fmtSpend(tot, 1)})</span></span>
              <div class="rec-split">
                <span class="pill local">${esc(t.myShare(locPct.toFixed(0)))}</span>
                <span class="pill ext">${esc(t.extShare(extPct.toFixed(0)))}</span>
              </div>
            </div>
            <div class="rec-bar">
              <div class="dual-seg" style="width:${wLoc.toFixed(2)}%;background:var(--um-local)"></div>
              <div class="dual-seg" style="width:${wExtOn.toFixed(2)}%;background:var(--um-ext)"></div>
              <div class="dual-seg" style="width:${wExtOff.toFixed(2)}%;background:var(--um-off)"></div>
            </div>
            <div class="rec-chips">
              <span class="chip-item"><i class="swatch" style="background:var(--um-local)"></i>${esc(t.chipMine)} ${fmtSpend(loc, 2, hasFb ? '*' : '')}</span>
              <span class="chip-item"><i class="swatch" style="background:var(--um-ext)"></i>${esc(t.chipExtOn)} ${fmtSpend(extOn, 2)}</span>
              <span class="chip-item"><i class="swatch" style="background:var(--um-off)"></i>${esc(t.chipExtOff)} ${fmtSpend(extOff, 2)}</span>
            </div>
          </div>
        `;
      };

      const liveOv = d.liveOverlay || {};
      const liveEstTot = Number(liveOv.estGw || 0) + Number(liveOv.estCw || 0);
      const recNotes = [t.recNote];
      if (recWk.coveragePartial && recWk.coverageSinceIso) {
        recNotes.push(t.covPartialNote(recWk.coverageSinceIso.slice(5, 16)));
      }
      if (liveEstTot >= 0.001) {
        recNotes.push(t.liveOverlayNote(liveOv.turns || liveOv.activeHooks || 0, liveEstTot.toFixed(2)));
      } else if (Number(liveOv.activeHooks || 0) > 0 && Number(liveOv.uncalibratedTok || 0) > 0) {
        recNotes.push(t.uncalOverlayNote(fmtTok(liveOv.uncalibratedTok)));
      } else if (Number(liveOv.uncalibratedTok || 0) > 1000000) {
        recNotes.push(t.uncalOverlayNote(fmtTok(liveOv.uncalibratedTok)));
      }
      if (Number(gemRec.tokenCorrectedGw || 0) > 0.01) {
        recNotes.push(t.tokenCorrNote(Number(gemRec.tokenCorrectedGw).toFixed(2)));
      }
      if (Number(gemRec.pendingPreReservation || 0) > 0.05) {
        recNotes.push(t.pendingPreresNote(Number(gemRec.pendingPreReservation).toFixed(2)));
      }
      const cgPartial = Boolean(
        recWk.claudeGptCoveragePartial !== undefined ? recWk.claudeGptCoveragePartial : recWk.coveragePartial
      );
      document.getElementById('reconcileCard').innerHTML =
        renderRecBlock(t.gemWeekTitle, gemRec, (pools.gemini_weekly || {}).used, recWk.hasFallbackEst, recWk.coveragePartial) +
        renderRecBlock(t.cgWeekTitle, cgRec, (pools.claude_gpt_weekly || {}).used, false, cgPartial) +
        `<div class="rec-note">${esc(recNotes.join(' · '))}</div>`;

      renderBurstsFeed(d);

      const recToday = ((d.reconciliation || {}).today || {}).gemini || {};
      const rows = [
        [t.rowToday, d.periods.today, recToday],
        [t.rowWeek, d.periods.week, gemRec],
      ];
      document.getElementById('periodBody').innerHTML = rows.map(([name, s, r]) => {
        const tok = (s.inTok + s.crTok + s.outTok) > 0
          ? `${fmtTok(s.inTok)}/${fmtTok(s.crTok)}/${fmtTok(s.outTok)}` : '-';
        const ext = Number(r.externalTotal || 0);
        const tot = Number(r.poolTotal || s.span || 0);
        return `
          <tr>
            <td><strong>${esc(name)}</strong></td>
            <td class="num">${s.turns}/${s.steps}</td>
            <td class="num">${esc(tok)}</td>
            <td class="num">${fmtSpend(s.localEst, 4, s.hasFallbackEst ? '*' : '')}</td>
            <td class="num" style="color:${ext > 0.05 ? 'var(--um-ext)' : 'inherit'}">${fmtSpend(ext, 2)}</td>
            <td class="num">${fmtSpend(tot, 2)}</td>
          </tr>
        `;
      }).join('');
    }

    function niceMax(val) {
      if (val <= 5) return 5;
      if (val <= 10) return 10;
      if (val <= 20) return 20;
      if (val <= 25) return 25;
      if (val <= 40) return 40;
      if (val <= 50) return 50;
      if (val <= 75) return 75;
      return 100;
    }

    function renderLineChart(series, windowRange, windowKey) {
      const t = T();
      const host = document.getElementById('lineChartHost');
      const tip = document.getElementById('lineTooltip');
      Array.from(host.querySelectorAll('svg, .empty')).forEach(el => el.remove());

      if (!series || series.length === 0) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.textContent = t.noLineData;
        host.appendChild(empty);
        tip.classList.remove('show');
        return;
      }

      const showGem = linePoolMode === 'gemini' || linePoolMode === 'both';
      const showCg = linePoolMode === 'cg' || linePoolMode === 'both';

      const legItems = [];
      if (showGem) {
        legItems.push(`<span class="leg-item"><i class="leg-dot" style="background:var(--um-local)"></i>${esc(t.gemWeekTitle)}</span>`);
      }
      if (showCg) {
        legItems.push(`<span class="leg-item"><i class="leg-dot" style="background:var(--um-cg)"></i>${esc(t.cgWeekTitle)}</span>`);
      }
      legItems.push(`<span class="leg-item"><i class="leg-dot" style="background:var(--um-muted);opacity:0.45"></i>${esc(t.pillIdle)}</span>`);
      legItems.push(`<span class="leg-item"><i class="leg-dot" style="background:var(--um-off);opacity:0.55"></i>${esc(t.chartSleep)}</span>`);
      document.getElementById('lineLegend').innerHTML = legItems.join('');

      const W = Math.max(300, Math.floor(host.clientWidth || 440));
      const H = 215;
      const padL = 38, padR = 10, padT = 12, padB = 24;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;

      const remOf = v => Math.max(0, Math.min(100, 100 - Number(v || 0)));
      series = series.map(p => Object.assign({}, p, {
        ts: Number(p.ts),
        gapBeforeSec: Number(p.gapBeforeSec || 0),
        gw: remOf(p.gw),
        cw: remOf(p.cw),
        rawGw: remOf(p.rawGw),
        rawCw: remOf(p.rawCw)
      }));
      const firstPt = series[0];
      const lastPt = series[series.length - 1];
      const effWin = (windowKey !== undefined && windowKey !== null && windowKey !== '')
        ? String(windowKey)
        : String(currentWindow || '');
      const wr = windowRange && typeof windowRange === 'object' ? windowRange : null;
      const wrStart = wr && wr.startTs !== undefined && wr.startTs !== null ? Number(wr.startTs) : NaN;
      const wrEnd = wr && wr.endTs !== undefined && wr.endTs !== null ? Number(wr.endTs) : NaN;
      const hasWindowRange = effWin !== 'all'
        && Number.isFinite(wrStart)
        && Number.isFinite(wrEnd)
        && wrEnd > wrStart;
      const tMin = hasWindowRange ? Math.min(wrStart, firstPt.ts) : firstPt.ts;
      const tMax = hasWindowRange
        ? Math.max(tMin + 60, Math.max(wrEnd, lastPt.ts))
        : Math.max(tMin + 60, lastPt.ts);
      const spanSec = tMax - tMin;
      let minRem = 100;
      for (const p of series) {
        if (showGem) minRem = Math.min(minRem, p.gw, showRawNoise ? p.rawGw : 100);
        if (showCg) minRem = Math.min(minRem, p.cw, showRawNoise ? p.rawCw : 100);
      }
      const yMin = minRem >= 50 ? Math.max(0, Math.floor((minRem - 5) / 10) * 10) : 0;
      const yMax = 100;
      const ySpan = Math.max(10, yMax - yMin);
      const xOf = ts => padL + ((ts - tMin) / spanSec) * plotW;
      const yOf = v => padT + plotH - (Math.max(0, Math.min(ySpan, v - yMin)) / ySpan) * plotH;

      let bandsSvg = '';
      const pushOfflineBand = (startTs, endTs, kind) => {
        if (!(endTs > startTs)) return;
        const gx1 = xOf(startTs), gx2 = xOf(endTs);
        const gw = Math.max(2, gx2 - gx1);
        const drawX = Math.min(gx1, padL + plotW - gw);
        bandsSvg += `<rect data-offline-band="${kind}" x="${drawX.toFixed(1)}" y="${padT}" width="${gw.toFixed(1)}" height="${plotH}" fill="url(#sleepHatch)" />`;
        if (gw > 28) {
          bandsSvg += `<text x="${(drawX + gw / 2).toFixed(1)}" y="${(padT + 13).toFixed(1)}" text-anchor="middle" font-size="9" fill="var(--um-off)" opacity="0.9">${esc(t.chartSleep)}</text>`;
        }
      };

      if (firstPt.ts - tMin > 300 && (firstPt.offlineGap || firstPt.gapBeforeSec > 300)) {
        const leadStartTs = Math.max(tMin, firstPt.gapBeforeSec > 0 ? firstPt.ts - firstPt.gapBeforeSec : tMin);
        pushOfflineBand(leadStartTs, firstPt.ts, 'leading');
      }

      let bStart = null;
      for (let i = 0; i < series.length; i++) {
        const p = series[i];
        if (i > 0 && p.offlineGap) {
          const sleepStartTs = p.gapBeforeSec > 0 ? Math.max(series[i - 1].ts, p.ts - p.gapBeforeSec) : series[i - 1].ts;
          if (bStart !== null) {
            const x1 = xOf(bStart), x2 = xOf(sleepStartTs);
            if (x2 > x1) bandsSvg += `<rect x="${x1.toFixed(1)}" y="${padT}" width="${(x2 - x1).toFixed(1)}" height="${plotH}" fill="var(--um-idle-band)" />`;
            bStart = null;
          }
          pushOfflineBand(sleepStartTs, p.ts, 'gap');
          if (p.idle) bStart = p.ts;
          continue;
        }
        if (p.idle && bStart === null) bStart = p.ts;
        if (!p.idle && bStart !== null) {
          const x1 = xOf(bStart), x2 = xOf(p.ts);
          if (x2 > x1) bandsSvg += `<rect x="${x1.toFixed(1)}" y="${padT}" width="${(x2 - x1).toFixed(1)}" height="${plotH}" fill="var(--um-idle-band)" />`;
          bStart = null;
        }
      }
      if (bStart !== null) {
        const x1 = xOf(bStart), x2 = xOf(lastPt.ts);
        if (x2 > x1) bandsSvg += `<rect x="${x1.toFixed(1)}" y="${padT}" width="${(x2 - x1).toFixed(1)}" height="${plotH}" fill="var(--um-idle-band)" />`;
      }
      if (tMax - lastPt.ts > 300) {
        pushOfflineBand(lastPt.ts, tMax, 'trailing');
      }

      let resetsSvg = '';
      for (let i = 1; i < series.length; i++) {
        const p = series[i];
        if (p.resetGw || p.resetCw) {
          const rx = xOf(p.ts).toFixed(1);
          resetsSvg += `<line x1="${rx}" y1="${padT}" x2="${rx}" y2="${padT + plotH}" stroke="var(--um-danger)" stroke-width="1" stroke-dasharray="3,3" opacity="0.65" />`;
        }
      }

      function buildPaths(key, resetFlagKey, withArea) {
        let lineD = '';
        let bridgeD = '';
        let areaD = '';
        let segPts = [];
        const flushSeg = () => {
          if (segPts.length === 0) return;
          lineD += segPts.map((pt, idx) => `${idx === 0 ? 'M' : 'L'}${pt[0].toFixed(1)},${pt[1].toFixed(1)}`).join(' ') + ' ';
          if (withArea && segPts.length >= 2) {
            const baseY = (padT + plotH).toFixed(1);
            areaD += `M${segPts[0][0].toFixed(1)},${baseY} ` +
              segPts.map(pt => `L${pt[0].toFixed(1)},${pt[1].toFixed(1)}`).join(' ') +
              ` L${segPts[segPts.length - 1][0].toFixed(1)},${baseY} Z `;
          }
        };
        for (let i = 0; i < series.length; i++) {
          const p = series[i];
          const x = xOf(p.ts);
          const y = yOf(p[key]);
          const breakGap = i > 0 && Boolean(p.offlineGap);
          const breakRst = i > 0 && resetFlagKey && p[resetFlagKey];
          if (breakGap || breakRst) {
            flushSeg();
            if (breakGap) {
              const px = xOf(series[i - 1].ts), py = yOf(series[i - 1][key]);
              bridgeD += `M${px.toFixed(1)},${py.toFixed(1)} L${x.toFixed(1)},${y.toFixed(1)} `;
            }
            segPts = [[x, y]];
          } else {
            segPts.push([x, y]);
          }
        }
        flushSeg();
        return { lineD, bridgeD, areaD };
      }

      const yGrid = [0, 0.25, 0.5, 0.75, 1].map(f => {
        const v = yMin + ySpan * f;
        const y = yOf(v);
        return `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--um-grid-line)" stroke-dasharray="${f === 0 ? '' : '2,3'}" />
                <text x="${padL - 5}" y="${(y + 3).toFixed(1)}" text-anchor="end" font-size="9.5" font-family="var(--um-mono)" fill="var(--um-muted)">${Math.round(v)}%</text>`;
      }).join('');

      const isMultiDay = spanSec > 36 * 3600;
      const pad2 = n => String(n).padStart(2, '0');
      const fmtTick = tsSec => {
        const d = new Date(tsSec * 1000);
        return isMultiDay
          ? `${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
          : `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
      };
      const fmtTipTs = tsSec => {
        const d = new Date(tsSec * 1000);
        return `${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`;
      };
      const tickFracs = plotW >= 290 ? [0, 0.25, 0.5, 0.75, 1] : [0, 0.5, 1];
      const xLabels = tickFracs.map(f => {
        const ts = tMin + f * spanSec;
        const x = xOf(ts);
        const anchor = f === 0 ? 'start' : (f === 1 ? 'end' : 'middle');
        return `<text class="x-tick" x="${x.toFixed(1)}" y="${H - 6}" text-anchor="${anchor}" font-size="9.5" font-family="var(--um-mono)" fill="var(--um-muted)">${esc(fmtTick(ts))}</text>`;
      }).join('');

      let pathsSvg = '';
      if (showRawNoise) {
        if (showGem) {
          const rgw = buildPaths('rawGw', null, false);
          if (rgw.lineD) pathsSvg += `<path d="${rgw.lineD}" fill="none" stroke="var(--um-local)" stroke-width="1" stroke-dasharray="2,2" opacity="0.40" />`;
        }
        if (showCg) {
          const rcw = buildPaths('rawCw', null, false);
          if (rcw.lineD) pathsSvg += `<path d="${rcw.lineD}" fill="none" stroke="var(--um-cg)" stroke-width="1" stroke-dasharray="2,2" opacity="0.40" />`;
        }
      }
      if (showCg) {
        const cwP = buildPaths('cw', 'resetCw', !showGem);
        if (cwP.areaD) pathsSvg += `<path d="${cwP.areaD}" fill="url(#gradCg)" />`;
        if (cwP.bridgeD) pathsSvg += `<path d="${cwP.bridgeD}" fill="none" stroke="var(--um-cg)" stroke-width="1.2" stroke-dasharray="2,4" opacity="0.55" />`;
        pathsSvg += `<path d="${cwP.lineD}" fill="none" stroke="var(--um-cg)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />`;
      }
      if (showGem) {
        const gwP = buildPaths('gw', 'resetGw', true);
        if (gwP.areaD) pathsSvg += `<path d="${gwP.areaD}" fill="url(#gradGem)" />`;
        if (gwP.bridgeD) pathsSvg += `<path d="${gwP.bridgeD}" fill="none" stroke="var(--um-local)" stroke-width="1.3" stroke-dasharray="2,4" opacity="0.60" />`;
        pathsSvg += `<path d="${gwP.lineD}" fill="none" stroke="var(--um-local)" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round" />`;
      }
      if (series.length === 1) {
        const cx = xOf(firstPt.ts).toFixed(1);
        if (showCg) {
          pathsSvg += `<circle class="single-pt-cw" cx="${cx}" cy="${yOf(firstPt.cw).toFixed(1)}" r="3.6" fill="var(--um-cg)" stroke="var(--um-bg)" stroke-width="1.5" />`;
        }
        if (showGem) {
          pathsSvg += `<circle class="single-pt-gw" cx="${cx}" cy="${yOf(firstPt.gw).toFixed(1)}" r="3.8" fill="var(--um-local)" stroke="var(--um-bg)" stroke-width="1.5" />`;
        }
      }

      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
      svg.setAttribute('width', String(W));
      svg.setAttribute('height', String(H));
      svg.innerHTML = `
        <defs>
          <linearGradient id="gradGem" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="var(--um-local)" stop-opacity="0.22" />
            <stop offset="100%" stop-color="var(--um-local)" stop-opacity="0.01" />
          </linearGradient>
          <linearGradient id="gradCg" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="var(--um-cg)" stop-opacity="0.20" />
            <stop offset="100%" stop-color="var(--um-cg)" stop-opacity="0.01" />
          </linearGradient>
          <pattern id="sleepHatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="var(--um-sleep-band)" />
            <line x1="0" y1="0" x2="0" y2="6" stroke="var(--um-off)" stroke-width="1" opacity="0.22" />
          </pattern>
        </defs>
        ${bandsSvg}
        ${yGrid}
        ${resetsSvg}
        ${pathsSvg}
        <line id="lineCross" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="var(--um-fg)" stroke-width="1" stroke-dasharray="2,2" opacity="0.5" visibility="hidden" />
        <circle id="dotGw" r="3.8" fill="var(--um-local)" stroke="var(--um-bg)" stroke-width="1.5" visibility="hidden" />
        <circle id="dotCw" r="3.6" fill="var(--um-cg)" stroke="var(--um-bg)" stroke-width="1.5" visibility="hidden" />
        ${xLabels}
      `;
      host.insertBefore(svg, tip);

      const cross = svg.getElementById('lineCross');
      const dGw = svg.getElementById('dotGw');
      const dCw = svg.getElementById('dotCw');

      const handleMove = clientX => {
        const rect = svg.getBoundingClientRect();
        if (!rect || !Number.isFinite(rect.width) || rect.width <= 0) return;
        const relX = ((clientX - rect.left) / rect.width) * W;
        const ratio = Math.max(0, Math.min(1, (relX - padL) / plotW));
        const targetTs = tMin + ratio * spanSec;
        let best = series[0], bestDist = Infinity;
        for (const p of series) {
          const dist = Math.abs(p.ts - targetTs);
          if (dist < bestDist) { bestDist = dist; best = p; }
        }
        const cx = xOf(best.ts);
        if (!Number.isFinite(cx)) return;
        cross.setAttribute('x1', cx.toFixed(1));
        cross.setAttribute('x2', cx.toFixed(1));
        cross.setAttribute('visibility', 'visible');

        if (showGem) {
          dGw.setAttribute('cx', cx.toFixed(1)); dGw.setAttribute('cy', yOf(best.gw).toFixed(1)); dGw.setAttribute('visibility', 'visible');
        } else {
          dGw.setAttribute('visibility', 'hidden');
        }
        if (showCg) {
          dCw.setAttribute('cx', cx.toFixed(1)); dCw.setAttribute('cy', yOf(best.cw).toFixed(1)); dCw.setAttribute('visibility', 'visible');
        } else {
          dCw.setAttribute('visibility', 'hidden');
        }

        const st = best.offlineGap ? t.stSleepWake : (best.idle ? t.stIdle : t.stActive);
        const bestTime = best.iso ? String(best.iso).slice(5, 19) : fmtTipTs(best.ts);
        tip.innerHTML = `
          <div class="tt-time"><span>${esc(bestTime)}</span><span style="color:var(--um-muted)">${esc(st)}</span></div>
          ${showGem ? `<div class="tt-row"><span style="color:var(--um-local)">Gem Wk</span><span>${esc(t.remWord)} ${best.gw.toFixed(2)}%${esc(fmtNegDelta(best.dgw))}</span></div>` : ''}
          ${showCg ? `<div class="tt-row"><span style="color:var(--um-cg)">C/G Wk</span><span>${esc(t.remWord)} ${best.cw.toFixed(2)}%${esc(fmtNegDelta(best.dcw))}</span></div>` : ''}
        `;
        tip.classList.add('show');
        const tipW = tip.offsetWidth || 180;
        const leftPx = (cx / W) * rect.width;
        const clamped = leftPx + 12 + tipW > rect.width
          ? Math.max(4, leftPx - tipW - 10)
          : Math.max(4, Math.min(rect.width - tipW - 4, leftPx + 10));
        tip.style.left = `${clamped.toFixed(0)}px`;
        tip.style.top = '8px';
      };

      svg.addEventListener('mousemove', e => handleMove(e.clientX));
      svg.addEventListener('touchmove', e => {
        if (e.touches && e.touches[0]) handleMove(e.touches[0].clientX);
      }, { passive: true });
      svg.addEventListener('mouseleave', () => {
        cross.setAttribute('visibility', 'hidden');
        dGw.setAttribute('visibility', 'hidden');
        dCw.setAttribute('visibility', 'hidden');
        tip.classList.remove('show');
      });
    }

    function renderBarChart(buckets) {
      const t = T();
      const host = document.getElementById('barChartHost');
      const tip = document.getElementById('barTooltip');
      Array.from(host.querySelectorAll('svg, .empty')).forEach(el => el.remove());

      const isGw = barPoolMode === 'gw';
      const isDailyWin = buckets && buckets.length > 0
        ? String(buckets[0].key || '').length === 10
        : (currentWindow !== '24h' && currentWindow !== 'today');
      document.getElementById('barTitle').textContent = isDailyWin
        ? (isGw ? t.barDayGem : t.barDayCg)
        : (isGw ? t.barHourGem : t.barHourCg);

      if (!buckets || !buckets.length) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.textContent = t.noBarData;
        host.appendChild(empty);
        tip.classList.remove('show');
        return;
      }

      const kLoc = isGw ? 'gwLocal' : 'cwLocal';
      const kOn = isGw ? 'gwExtOnline' : 'cwExtOnline';
      const kOff = isGw ? 'gwExtOffline' : 'cwExtOffline';
      const kTot = isGw ? 'gwTotal' : 'cwTotal';

      const W = Math.max(300, Math.floor(host.clientWidth || 440));
      const H = 175;
      const padL = 38, padR = 10, padT = 10, padB = 22;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;

      let maxTot = 1;
      for (const b of buckets) maxTot = Math.max(maxTot, Number(b[kTot] || 0));
      const yMax = niceMax(maxTot * 1.12);
      const yOf = v => padT + plotH - (Math.max(0, Math.min(yMax, v)) / yMax) * plotH;

      const yGrid = [0, 0.5, 1].map(f => {
        const v = yMax * f;
        const y = yOf(v);
        const yLbl = v === 0 ? '0%' : `-${v >= 10 ? Math.round(v) : v.toFixed(1)}%`;
        return `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--um-grid-line)" stroke-dasharray="${f === 0 ? '' : '2,3'}" />
                <text x="${padL - 5}" y="${(y + 3).toFixed(1)}" text-anchor="end" font-size="9.5" font-family="var(--um-mono)" fill="var(--um-muted)">${yLbl}</text>`;
      }).join('');

      const n = buckets.length;
      const slotW = plotW / n;
      const barW = Math.max(4, Math.min(24, slotW * 0.62));
      const stride = n > 14 ? Math.ceil(n / 6) : (n > 8 ? 2 : 1);

      let barsSvg = '';
      let xLbls = '';
      buckets.forEach((b, i) => {
        const cx = padL + (i + 0.5) * slotW;
        const x = cx - barW / 2;
        const vLoc = Number(b[kLoc] || 0);
        const vOn = Number(b[kOn] || 0);
        const vOff = Number(b[kOff] || 0);

        const y0 = yOf(0);
        const y1 = yOf(vLoc);
        const y2 = yOf(vLoc + vOn);
        const y3 = yOf(vLoc + vOn + vOff);

        barsSvg += `<rect class="bar-hit" data-bi="${i}" x="${(padL + i * slotW).toFixed(1)}" y="${padT}" width="${slotW.toFixed(1)}" height="${plotH}" fill="transparent" />`;
        if (vLoc > 1e-4) barsSvg += `<rect x="${x.toFixed(1)}" y="${y1.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(1.5, y0 - y1).toFixed(1)}" rx="1.5" fill="var(--um-local)" pointer-events="none" />`;
        if (vOn > 1e-4) barsSvg += `<rect x="${x.toFixed(1)}" y="${y2.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(1.5, y1 - y2).toFixed(1)}" rx="1.5" fill="var(--um-ext)" pointer-events="none" />`;
        if (vOff > 1e-4) barsSvg += `<rect x="${x.toFixed(1)}" y="${y3.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(1.5, y2 - y3).toFixed(1)}" rx="1.5" fill="var(--um-off)" pointer-events="none" />`;

        if (i % stride === 0 || i === n - 1) {
          xLbls += `<text x="${cx.toFixed(1)}" y="${H - 5}" text-anchor="middle" font-size="9.5" font-family="var(--um-mono)" fill="var(--um-muted)">${esc(b.label)}</text>`;
        }
      });

      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
      svg.setAttribute('width', String(W));
      svg.setAttribute('height', String(H));
      svg.innerHTML = `${yGrid}${barsSvg}${xLbls}`;
      host.insertBefore(svg, tip);

      svg.addEventListener('mousemove', e => {
        const rect = svg.getBoundingClientRect();
        const relX = ((e.clientX - rect.left) / rect.width) * W;
        const idx = Math.max(0, Math.min(n - 1, Math.floor((relX - padL) / slotW)));
        const b = buckets[idx];
        if (!b) return;
        tip.innerHTML = `
          <div class="tt-time"><span>${esc(b.key)}</span><span>${esc(t.barTotal(fmtSpend(b[kTot], 2)))}</span></div>
          <div class="tt-row"><span style="color:var(--um-local)">${esc(t.chipMine)}</span><span>${fmtSpend(b[kLoc], 2)}</span></div>
          <div class="tt-row"><span style="color:var(--um-ext)">${esc(t.thOther)}</span><span>${fmtSpend(b[kOn], 2)}</span></div>
          <div class="tt-row"><span style="color:var(--um-off)">${esc(t.chipExtOff)}</span><span>${fmtSpend(b[kOff], 2)}</span></div>
        `;
        tip.classList.add('show');
        const tipW = tip.offsetWidth || 165;
        const cxPx = ((padL + (idx + 0.5) * slotW) / W) * rect.width;
        const left = cxPx + 10 + tipW > rect.width ? Math.max(4, cxPx - tipW - 8) : Math.min(rect.width - tipW - 4, cxPx + 8);
        tip.style.left = `${left.toFixed(0)}px`;
        tip.style.top = '6px';
      });
      svg.addEventListener('mouseleave', () => tip.classList.remove('show'));
    }

    function renderChangesTable(d) {
      const t = T();
      const m = d.monitor || {};
      const chgs = (m.recentChanges || []).filter(r => (
        r.kind === 'reset'
        || Number(r.dgw || 0) >= 0.0005
        || Number(r.dcw || 0) >= 0.0005
        || (r.hasConcurrent && Number(r.concurrentGwDelta || 0) >= 0.005)
      ));
      const filtered = chgs.filter(r => {
        if (chgFilter === 'ext') {
          return r.kind === 'idle' || r.kind === 'offline' || r.kind === 'concurrent' || Boolean(r.hasConcurrent);
        }
        if (chgFilter === 'reset') return r.kind === 'reset';
        return true;
      });
      document.getElementById('changesBody').innerHTML = filtered.length ? filtered.map(r => {
        let badgeCls = 'local';
        if (r.kind === 'offline') badgeCls = 'off';
        else if (r.kind === 'idle') badgeCls = 'ext';
        else if (r.kind === 'reset') badgeCls = 'danger';
        else if (r.kind === 'concurrent') badgeCls = 'warn';
        else if (r.hasConcurrent) badgeCls = chgFilter === 'ext' ? 'ext' : 'warn';

        const gwRem = Math.max(0, 100 - Number(r.gw || 0));
        const cwRem = Math.max(0, 100 - Number(r.cw || 0));
        let gwCell = `${gwRem.toFixed(1)}%${fmtNegDelta(r.dgw)}`;
        let cwCell = `${cwRem.toFixed(1)}%${fmtNegDelta(r.dcw)}`;
        if (r.kind === 'reset') {
          const rPools = new Set(Array.isArray(r.resetPools) ? r.resetPools : []);
          if (rPools.has('gw') && r.prevGw !== null && r.prevGw !== undefined && Number(r.prevGw) > Number(r.gw || 0) + 0.5) {
            const prevGwRem = Math.max(0, 100 - Number(r.prevGw));
            gwCell = `${prevGwRem.toFixed(1)}% → ${gwRem.toFixed(1)}%`;
          } else {
            gwCell = `${gwRem.toFixed(1)}%`;
          }
          if (rPools.has('cw') && r.prevCw !== null && r.prevCw !== undefined && Number(r.prevCw) > Number(r.cw || 0) + 0.5) {
            const prevCwRem = Math.max(0, 100 - Number(r.prevCw));
            cwCell = `${prevCwRem.toFixed(1)}% → ${cwRem.toFixed(1)}%`;
          } else {
            cwCell = `${cwRem.toFixed(1)}%`;
          }
        } else if (chgFilter === 'ext' && r.kind === 'active' && r.hasConcurrent && Number(r.concurrentGwDelta || 0) >= 0.005) {
          gwCell = `${gwRem.toFixed(1)}%${fmtNegDelta(r.concurrentGwDelta)}`;
          cwCell = `${cwRem.toFixed(1)}%`;
        }
        return `
          <tr>
            <td>${esc(formatChangeTime(r))}</td>
            <td class="num">${esc(gwCell)}</td>
            <td class="num">${esc(cwCell)}</td>
            <td><span class="pill ${badgeCls}">${esc(localizeChangeTag(r))}</span></td>
          </tr>
        `;
      }).join('') : `<tr><td colspan="4" class="empty">${esc(t.noChanges)}</td></tr>`;
    }

    function todayDateStr() {
      const now = new Date();
      const pad = n => String(n).padStart(2, '0');
      return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
    }

    function dateStrToStartTs(s) {
      if (!s || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return null;
      const [y, m, d] = s.split('-').map(Number);
      return Math.floor(new Date(y, m - 1, d, 0, 0, 0).getTime() / 1000);
    }

    function dateStrToEndTs(s) {
      if (!s || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return null;
      if (s >= todayDateStr()) return null;
      const [y, m, d] = s.split('-').map(Number);
      return Math.floor(new Date(y, m - 1, d, 23, 59, 59).getTime() / 1000);
    }

    function syncCustomDateRow(rowId, startId, endId, isCustom, startVal, endVal, earliestDate) {
      const row = document.getElementById(rowId);
      if (row) row.classList.toggle('show', Boolean(isCustom));
      const sEl = document.getElementById(startId);
      const eEl = document.getElementById(endId);
      const today = todayDateStr();
      if (sEl) {
        if (earliestDate) sEl.min = earliestDate;
        sEl.max = today;
        if (startVal) sEl.value = startVal;
      }
      if (eEl) {
        if (earliestDate) eEl.min = earliestDate;
        eEl.max = today;
        if (endVal) eEl.value = endVal;
      }
    }

    function renderMonitor(d) {
      const t = T();
      const m = d.monitor || {};
      const liveOv = d.liveOverlay || {};
      const wr = m.windowRange || {};
      if (currentWindow === 'custom') {
        if (!monStartDate && (wr.startDate || wr.earliestDate)) monStartDate = wr.startDate || wr.earliestDate;
        if (!monEndDate && wr.endDate) monEndDate = wr.endDate;
      }
      syncCustomDateRow('monCustomRow', 'monDateStart', 'monDateEnd', currentWindow === 'custom', monStartDate, monEndDate, wr.earliestDate);
      document.getElementById('chgMeta').textContent = t.filteredNoise(m.rollbackCountWin || 0);
      const hintEl = document.getElementById('barOverlayHint');
      if (hintEl) {
        const parts = [];
        const liveEstTot = Number(liveOv.estGw || 0) + Number(liveOv.estCw || 0);
        if (liveEstTot >= 0.001) {
          parts.push(t.liveOverlayNote(liveOv.turns || liveOv.activeHooks || 0, liveEstTot.toFixed(2)));
        }
        if (Number(liveOv.uncalibratedTok || 0) > 1000000) {
          parts.push(t.uncalOverlayNote(fmtTok(liveOv.uncalibratedTok)));
        }
        if (parts.length) {
          hintEl.textContent = parts.join(' · ');
          hintEl.style.display = 'block';
        } else {
          hintEl.style.display = 'none';
        }
      }
      renderLineChart(m.series || [], wr, m.window || currentWindow);
      renderBarChart(m.buckets || []);
      renderChangesTable(d);
    }

    function getModelTotalTok(m) {
      if (m && m.totalTok !== undefined && m.totalTok !== null) return Number(m.totalTok) || 0;
      return (Number(m && m.inTok) || 0) + (Number(m && m.crTok) || 0) + (Number(m && m.outTok) || 0);
    }

    function isClaudeModel(name) {
      return String(name || '').toLowerCase().includes('claude');
    }

    function pickClaudeBarClass(modelName, usedSlots) {
      const low = String(modelName || '').toLowerCase();
      let slot = -1;
      if (low.includes('opus')) slot = 0;
      else if (low.includes('sonnet')) slot = 1;
      else if (low.includes('haiku')) slot = 2;
      else {
        let h = 0;
        for (let i = 0; i < low.length; i++) h = (h * 31 + low.charCodeAt(i)) >>> 0;
        slot = h % 5;
      }
      if (usedSlots.has(slot)) {
        for (let k = 1; k <= 5; k++) {
          const cand = (slot + k) % 5;
          if (!usedSlots.has(cand)) {
            slot = cand;
            break;
          }
        }
      }
      usedSlots.add(slot);
      return `claude-bar-${slot}`;
    }

    function renderLedger(d) {
      const t = T();
      document.querySelectorAll('#ledgerWinGroup button').forEach(b => {
        b.classList.toggle('active', b.dataset.lwin === ledgerWindow);
      });
      const lr = d.ledgerRange || {};
      if (ledgerWindow === 'custom') {
        if (!ledStartDate && (lr.startDate || lr.earliestDate)) ledStartDate = lr.startDate || lr.earliestDate;
        if (!ledEndDate && lr.endDate) ledEndDate = lr.endDate;
      }
      syncCustomDateRow('ledCustomRow', 'ledDateStart', 'ledDateEnd', ledgerWindow === 'custom', ledStartDate, ledEndDate, lr.earliestDate);
      const lSum = d.ledgerSummary || {};
      const sumTag = document.getElementById('ledgerSumTag');
      if (sumTag) {
        const totWk = Number(lSum.estGw || 0) + Number(lSum.estCg || 0);
        sumTag.textContent = (lSum.turns || lSum.steps)
          ? t.ledgerSummaryLine(lSum.turns || 0, lSum.steps || 0, fmtTok(lSum.totalTok || 0), fmtSpend(totWk, 2))
          : '';
      }
      const isTokSort = modelSortMode === 'token';
      const modelsSubEl = document.getElementById('modelsMetaSub');
      if (modelsSubEl) {
        if (isTokSort) {
          modelsSubEl.textContent = d.cacheFilterVersion
            ? t.modelsMetaTokenWithVer(d.cacheFilterVersion)
            : t.modelsMetaToken;
        } else {
          modelsSubEl.textContent = d.cacheFilterVersion
            ? t.modelsMetaWithVer(d.cacheFilterVersion)
            : 'In:Cache:Out = 1:0.05:5';
        }
      }
      const rawModels = Array.isArray(d.models) ? d.models : [];
      const claudeClassMap = {};
      const usedClaudeSlots = new Set();
      rawModels.slice().sort((a, b) => String(a.model || '').localeCompare(String(b.model || ''))).forEach(m => {
        if (isClaudeModel(m.model)) {
          claudeClassMap[m.model] = pickClaudeBarClass(m.model, usedClaudeSlots);
        }
      });
      const grandTotalTok = rawModels.reduce((s, m) => s + getModelTotalTok(m), 0);
      const models = isTokSort
        ? rawModels.slice().sort((a, b) => (getModelTotalTok(b) - getModelTotalTok(a)) || ((b.turns || 0) - (a.turns || 0)) || ((b.steps || 0) - (a.steps || 0)))
        : rawModels;
      document.getElementById('modelBars').innerHTML = models.length ? models.map(m => {
        const estTag = m.rateKind === 'preset' ? t.estPreset : (m.estimated ? t.estSibling : '');
        const shiftTag = (m.rateShifted && m.prevRateWeekly !== null && m.prevRateWeekly !== undefined)
          ? t.ratePrev(Number(m.prevRateWeekly).toFixed(2))
          : '';
        const rateTxt = m.rateWeekly !== null
          ? `${fmtSpend(m.rateWeekly, 4)}${shiftTag}${estTag}`
          : t.pendingCal;
        const estTxt = m.estGw !== null ? `${fmtSpend(m.estGw, 4)}${m.estimated ? '*' : ''}` : '-';
        const totTok = getModelTotalTok(m);
        const wPct = isTokSort
          ? Math.max(0, Math.min(100, m.tokSharePct !== undefined && m.tokSharePct !== null ? Number(m.tokSharePct) : (grandTotalTok > 0 ? (100 * totTok / grandTotalTok) : 0)))
          : Math.max(0, Math.min(100, Number(m.sharePct || 0)));
        const fillW = wPct > 0 ? Math.max(0.8, wPct) : 0;
        const barCls = `mbar-fill${claudeClassMap[m.model] ? ' ' + claudeClassMap[m.model] : ''}`;
        const primaryValHtml = isTokSort
          ? `${esc(fmtTok(totTok))} <span style="color:var(--um-muted);font-weight:400">(${wPct.toFixed(1)}%)</span>`
          : `${esc(estTxt)} <span style="color:var(--um-muted);font-weight:400">(${wPct.toFixed(1)}%)</span>`;
        const rightSubTxt = isTokSort
          ? t.tokBreakdown(fmtTok(m.inTok), fmtTok(m.crTok), fmtTok(m.outTok))
          : t.ratePer1M(rateTxt);
        const subTxt = (m.hitPct === null || m.hitPct === undefined)
          ? t.modelSubNoCurCache(m.turns, m.steps)
          : t.modelSub(m.turns, m.steps, Number(m.hitPct).toFixed(1));
        return `
          <div class="mbar-row">
            <div class="mbar-top">
              <span class="mbar-name">${esc(m.model)}</span>
              <span style="font-family:var(--um-mono);font-weight:700">${primaryValHtml}</span>
            </div>
            <div class="mbar-track"><div class="${barCls}" style="width:${fillW.toFixed(1)}%"></div></div>
            <div class="mbar-sub">
              <span>${esc(subTxt)}</span>
              <span>${esc(rightSubTxt)}</span>
            </div>
          </div>
        `;
      }).join('') : `<div class="card empty">${esc(t.noModels)}</div>`;

      const turns = d.recentTurns || [];
      document.getElementById('recentBody').innerHTML = turns.length ? turns.map(turn => {
        const rowCls = turn.contaminated ? 'row-warn' : '';
        const stLocal = localizeTurnStatus(turn.status);
        let stPill = `<span class="pill">${esc(stLocal)}</span>`;
        if (turn.contaminated) {
          stPill = `<span class="pill warn" title="${esc(t.contamTip)}">${esc(t.contamPill)}</span>`;
        } else if (turn.status === '转录补录') {
          stPill = `<span class="pill local">${esc(stLocal)}</span>`;
        } else if (turn.status === '正常') {
          stPill = `<span class="pill ok">${esc(t.normalPill)}</span>`;
        }
        return `
          <tr class="${rowCls}">
            <td>${esc(turn.endIso.slice(5, 16))}</td>
            <td>${esc(turn.workspace.slice(0, 12))}</td>
            <td>${esc(turn.model)}</td>
            <td class="num">${turn.steps}</td>
            <td class="num">${esc(fmtSpendStr(turn.est))}</td>
            <td class="num">${esc(fmtSpendStr(turn.obs))}</td>
            <td>${stPill}</td>
          </tr>
        `;
      }).join('') : `<tr><td colspan="7" class="empty">${esc(t.noTurns)}</td></tr>`;
    }

    function splitModelTier(modelName) {
      const s = String(modelName || '');
      const m = s.match(/^(.*?)-(tiered-(?:minimal|low|medium|high|xhigh|max|thinking)|minimal|low|medium|high|xhigh|max|thinking)$/i);
      if (m && m[1]) return { base: m[1], tier: m[2].toLowerCase() };
      return { base: s, tier: '' };
    }

    function fmtRatePct(v, prefix = '') {
      if (v === null || v === undefined || Number.isNaN(Number(v))) return '-';
      const n = Number(v);
      if (Math.abs(n) < 1e-6) return `${prefix}0%`;
      if (Math.abs(n) >= 1) return `${prefix}${n.toFixed(2)}%`;
      const raw = Math.abs(n) >= 0.1 ? n.toFixed(3) : n.toFixed(4);
      let trimmed = raw.replace(/0+$/, '');
      const dec = trimmed.split('.')[1] || '';
      if (dec.length < 2) trimmed = n.toFixed(2);
      return `${prefix}${trimmed}%`;
    }

    function rateTriple(r) {
      const base = (r && r.rateWeekly !== null && r.rateWeekly !== undefined) ? Number(r.rateWeekly) : null;
      const rIn = (r && r.rateIn !== null && r.rateIn !== undefined) ? Number(r.rateIn) : base;
      const rCache = (r && r.rateCache !== null && r.rateCache !== undefined) ? Number(r.rateCache) : (base !== null ? base * 0.05 : null);
      const rOut = (r && r.rateOut !== null && r.rateOut !== undefined) ? Number(r.rateOut) : (base !== null ? base * 5.0 : null);
      return { rIn, rCache, rOut };
    }

    function buildGroupedModelRates(rateList) {
      const order = [];
      const byBase = new Map();
      for (const r of (rateList || [])) {
        const sp = splitModelTier(r.model);
        let grp = byBase.get(sp.base);
        if (!grp) {
          grp = { base: sp.base, items: [] };
          byBase.set(sp.base, grp);
          order.push(grp);
        }
        grp.items.push(Object.assign({}, r, { tier: sp.tier }));
      }
      return order.map(grp => {
        if (grp.items.length < 2) {
          return { isGroup: false, base: grp.base, item: grp.items[0] };
        }
        const triples = grp.items.map(rateTriple);
        const ins = triples.map(x => x.rIn).filter(v => v !== null && Number.isFinite(v));
        const caches = triples.map(x => x.rCache).filter(v => v !== null && Number.isFinite(v));
        const outs = triples.map(x => x.rOut).filter(v => v !== null && Number.isFinite(v));
        const allRated = ins.length === grp.items.length && ins.length > 0;
        let sameRates = false;
        let avgIn = null, avgCache = null, avgOut = null;
        if (ins.length > 0) {
          const minR = Math.min(...ins);
          const maxR = Math.max(...ins);
          const tol = Math.max(0.005, 0.01 * maxR);
          sameRates = allRated && (maxR - minR) <= tol;
          avgIn = ins.reduce((a, b) => a + b, 0) / ins.length;
          avgCache = caches.length ? (caches.reduce((a, b) => a + b, 0) / caches.length) : avgIn * 0.05;
          avgOut = outs.length ? (outs.reduce((a, b) => a + b, 0) / outs.length) : avgIn * 5.0;
        }
        const totalSamples = grp.items.reduce((s, x) => s + Number(x.samples || 0), 0);
        const hasCal = grp.items.some(x => x.rateKind === 'calibrated');
        const hasSib = grp.items.some(x => x.rateKind === 'sibling');
        const hasPre = grp.items.some(x => x.rateKind === 'preset');
        const aggKind = hasCal ? 'calibrated' : (hasSib ? 'sibling' : (hasPre ? 'preset' : 'pending'));
        return {
          isGroup: true,
          base: grp.base,
          items: grp.items,
          sameRates,
          avgIn,
          avgCache,
          avgOut,
          totalSamples,
          aggKind,
        };
      });
    }

    function fmtRateStatusPill(rateKind, samples, t) {
      if (rateKind === 'calibrated') return `<span class="pill ok">${esc(t.rateCalibrated(samples || 0))}</span>`;
      if (rateKind === 'sibling') return `<span class="pill local">${esc(t.rateSibling)}</span>`;
      if (rateKind === 'preset') return `<span class="pill warn">${esc(t.ratePresetBadge)}</span>`;
      return `<span class="pill">${esc(t.ratePendingBadge)}</span>`;
    }

    function renderSettingsDiag(d) {
      const t = T();
      const diag = d.diagnostics || {};
      const activePreset = diag.ratePreset || d.ratePreset || 'none';
      const presetSel = document.getElementById('presetSelect');
      if (presetSel) presetSel.value = activePreset;
      const gR = diag.geminiRatio || { ratio: 4.0, samples: 0, calibrated: false };
      const cR = diag.cgRatio || { ratio: 4.0, samples: 0, calibrated: false };
      const poolsTxt = (diag.poolKeys && diag.poolKeys.length) ? diag.poolKeys.join(', ') : '-';
      const acctInfo = d.account || {};
      const legBoundId = acctInfo.legacyAccountId || '';
      const legBoundObj = legBoundId ? (acctInfo.accounts || []).find(a => a.accountId === legBoundId) : null;
      const unclaimBtn = document.getElementById('btnUnclaimLegacy');
      if (unclaimBtn) unclaimBtn.hidden = !legBoundId;
      const rows = [
        [t.diagVer, `v${diag.version || '0.4.2'}`],
        [t.diagAppVer, diag.appVersion ? `v${diag.appVersion}${diag.appVersionSince ? ' (' + diag.appVersionSince.slice(5, 16) + ')' : ''}` : '-'],
        [t.diagAccount, `${diag.accountLabel || diag.accountId || '-'}${diag.planName || diag.plan ? ' (' + (diag.planName || diag.plan) + ')' : ''}`],
        [t.diagAccountsCount, String(diag.accountCount || 0)],
        ...(legBoundId ? [[t.diagLegacyBound, (legBoundObj && legBoundObj.label) ? `${legBoundObj.label} (${legBoundId})` : legBoundId]] : []),
        [t.diagBill, `${diag.billingMode || '-'}${diag.plan ? ' (' + diag.plan + ')' : ''}`],
        [t.diagPreset, t.diagPresetVal(activePreset)],
        [t.diagRatioGem, t.diagCal(Number(gR.ratio || 4).toFixed(2), gR.samples || 0, gR.calibrated)],
        [t.diagRatioCg, t.diagCal(Number(cR.ratio || 4).toFixed(2), cR.samples || 0, cR.calibrated)],
        [t.diagPools, poolsTxt],
        [t.diagCounts, `${diag.ledgerCount || 0} / ${diag.monitorCount || 0}`],
        ...(diag.transcriptSyncTurns > 0 ? [[t.diagTranscriptSync, String(diag.transcriptSyncTurns)]] : []),
        [t.diagEnv, `${diag.platform || '-'} · Python ${diag.pythonVersion || '-'}`],
        [t.diagDir, diag.dataDir || '-'],
      ];
      document.getElementById('diagCard').innerHTML = rows.map(([k, v]) => `
        <div class="diag-row">
          <span class="diag-k">${esc(k)}</span>
          <span class="diag-v">${esc(v)}</span>
        </div>
      `).join('');

      const ratesEl = document.getElementById('ratesBody');
      if (ratesEl) {
        const groups = buildGroupedModelRates(Array.isArray(diag.modelRates) ? diag.modelRates : []);
        if (!groups.length) {
          ratesEl.innerHTML = `<tr><td colspan="5" class="empty">${esc(t.noRates)}</td></tr>`;
          return;
        }
        const outRows = [];
        for (const g of groups) {
          if (!g.isGroup) {
            const r = g.item;
            const tr = rateTriple(r);
            const shiftTip = (r.rateShifted && r.prevRateWeekly !== null && r.prevRateWeekly !== undefined)
              ? t.ratePrev(Number(r.prevRateWeekly).toFixed(2))
              : '';
            outRows.push(`
              <tr>
                <td style="font-family:var(--um-mono);font-weight:600" title="${esc(r.model + shiftTip)}">${esc(r.model)}</td>
                <td class="num" title="${esc(shiftTip)}">${esc(tr.rIn !== null ? fmtRatePct(tr.rIn) : t.pendingCal)}</td>
                <td class="num">${esc(tr.rCache !== null ? fmtRatePct(tr.rCache) : '-')}</td>
                <td class="num">${esc(tr.rOut !== null ? fmtRatePct(tr.rOut) : '-')}</td>
                <td>${fmtRateStatusPill(r.rateKind, r.samples, t)}</td>
              </tr>
            `);
            continue;
          }
          const defaultExp = !g.sameRates;
          const isExp = ratesToggleOverride.has(g.base) ? ratesToggleOverride.get(g.base) : defaultExp;
          const pfx = g.sameRates ? '' : '~';
          const avgBadge = (!g.sameRates && g.avgIn !== null) ? `<span class="rate-tier-cnt">${esc(t.rateAvgTag)}</span>` : '';
          outRows.push(`
            <tr class="rate-group-row" data-rate-group="${esc(g.base)}" data-default-exp="${defaultExp ? '1' : '0'}">
              <td style="font-family:var(--um-mono);font-weight:600">
                <span class="rate-caret">${isExp ? '▾' : '▸'}</span>${esc(g.base)}<span class="rate-tier-cnt">(${esc(t.rateTierCount(g.items.length))})</span>${avgBadge}
              </td>
              <td class="num">${esc(g.avgIn !== null ? fmtRatePct(g.avgIn, pfx) : t.pendingCal)}</td>
              <td class="num">${esc(g.avgCache !== null ? fmtRatePct(g.avgCache, pfx) : '-')}</td>
              <td class="num">${esc(g.avgOut !== null ? fmtRatePct(g.avgOut, pfx) : '-')}</td>
              <td>${fmtRateStatusPill(g.aggKind, g.totalSamples, t)}</td>
            </tr>
          `);
          if (isExp) {
            for (const r of g.items) {
              const tr = rateTriple(r);
              const shiftTip = (r.rateShifted && r.prevRateWeekly !== null && r.prevRateWeekly !== undefined)
                ? t.ratePrev(Number(r.prevRateWeekly).toFixed(2))
                : '';
              outRows.push(`
                <tr class="rate-child-row">
                  <td class="rate-child-model" title="${esc(r.model + shiftTip)}">${esc(r.tier ? '-' + r.tier : r.model)}</td>
                  <td class="num" title="${esc(shiftTip)}">${esc(tr.rIn !== null ? fmtRatePct(tr.rIn) : t.pendingCal)}</td>
                  <td class="num">${esc(tr.rCache !== null ? fmtRatePct(tr.rCache) : '-')}</td>
                  <td class="num">${esc(tr.rOut !== null ? fmtRatePct(tr.rOut) : '-')}</td>
                  <td>${fmtRateStatusPill(r.rateKind, r.samples, t)}</td>
                </tr>
              `);
            }
          }
        }
        ratesEl.innerHTML = outRows.join('');
      }
    }

    function fmtAccountOptionLabel(a, t) {
      const base = a.isLegacy ? t.acctLegacy : (a.label || a.accountId);
      const tier = a.planName || a.plan || '';
      const parts = [base];
      if (tier && !a.isLegacy) parts.push(tier);
      if (a.isLive) parts.push(t.acctActiveTag);
      return parts.join(' · ');
    }

    function fmtShortUpdatedIso(isoStr) {
      if (!isoStr) return '-';
      const s = String(isoStr).replace('T', ' ');
      if (s.length >= 19) return s.slice(5, 19);
      if (s.length >= 16) return s.slice(5, 16);
      return s;
    }

    function fmtUpdatedMeta(d, t) {
      const acct = (d && d.account) || {};
      const suffix = (d && d.fromCache) ? t.syncingSuffix : '';
      if (acct.isViewingActive === false) {
        const lastIso = (d && d.live && d.live.updatedAt) || acct.lastSeenIso || '';
        return t.lastUpdatedAt(fmtShortUpdatedIso(lastIso)) + suffix;
      }
      if (d && d.fromCache) {
        const srcIso = (d.partial && d.live && d.live.updatedAt) || d.generatedAt || '';
        const s = String(srcIso).replace('T', ' ');
        const tm = s.length >= 19 ? s.slice(11, 19) : s;
        return t.updatedAt(tm) + suffix;
      }
      return t.updatedAt(((d && d.generatedAt) || '').slice(11, 19));
    }

    function renderAccountBar(d) {
      const t = T();
      const acct = d.account || {};
      const list = Array.isArray(acct.accounts) ? acct.accounts : [];
      const barEl = document.getElementById('accountBar');
      const selEl = document.getElementById('accountSelect');
      const dotEl = document.getElementById('acctDot');
      const pillEl = document.getElementById('acctPlanPill');
      const claimBtn = document.getElementById('btnClaimLegacy');
      const backBtn = document.getElementById('btnAcctBackLive');
      const bannerEl = document.getElementById('acctHistBanner');
      const remTitleEl = document.getElementById('secRemTitle');
      const isViewingActive = acct.isViewingActive !== false;

      if (remTitleEl) remTitleEl.textContent = isViewingActive ? t.secRem : t.secRemHistTitle;
      if (!barEl || !selEl) return;

      const showBar = list.length > 0;
      barEl.hidden = !showBar;
      if (dotEl) {
        dotEl.className = 'acct-dot ' + (isViewingActive ? 'live' : 'hist');
      }
      if (pillEl) {
        const tierTxt = acct.planName || acct.plan || acct.billingMode || '';
        pillEl.textContent = tierTxt || '-';
        pillEl.hidden = !tierTxt;
      }
      if (claimBtn) {
        const hasRealTarget = Boolean(
          (acct.selectedId && acct.selectedId !== 'legacy') ||
          (acct.activeId && acct.activeId !== 'legacy')
        );
        claimBtn.hidden = !(acct.hasUnclaimedLegacy && hasRealTarget);
      }
      if (backBtn) backBtn.hidden = isViewingActive;

      const activeObj = list.find(a => a.isLive || a.accountId === acct.activeId);
      const autoLbl = activeObj ? (activeObj.isLegacy ? t.acctLegacy : (activeObj.label || activeObj.accountId)) : '';
      const opts = [`<option value="auto">${esc(t.acctAuto(autoLbl))}</option>`];
      for (const a of list) {
        opts.push(`<option value="${esc(a.accountId)}">${esc(fmtAccountOptionLabel(a, t))}</option>`);
      }
      selEl.innerHTML = opts.join('');
      const hasSel = selectedAccountId === 'auto' || list.some(a => a.accountId === selectedAccountId);
      selEl.value = hasSel ? selectedAccountId : 'auto';

      if (bannerEl) {
        if (!isViewingActive && activeObj) {
          const curDesc = fmtAccountOptionLabel(activeObj, t);
          bannerEl.textContent = t.acctHistBanner(curDesc);
          bannerEl.hidden = false;
        } else {
          bannerEl.hidden = true;
          bannerEl.textContent = '';
        }
      }
    }

    function renderActiveTabFromLatest() {
      if (!latestData) return;
      if (activeTab === 'overview') {
        renderOverview(latestData);
      } else if (activeTab === 'monitor') {
        if (fullHydrated) renderMonitor(latestData);
      } else if (activeTab === 'ledger') {
        if (fullHydrated) renderLedger(latestData);
      } else if (activeTab === 'settings') {
        if (fullHydrated) renderSettingsDiag(latestData);
      }
    }

    function renderAllFromLatest() {
      const t = T();
      if (latestData) {
        document.getElementById('metaLine').textContent = fmtUpdatedMeta(latestData, t);
        renderAccountBar(latestData);
        renderActiveTabFromLatest();
      }
      if (activeTab === 'sessions' && sessOverviewData) renderSessionsPane(sessOverviewData);
    }

    async function postSessionApi(path, fallbackAction, body = {}) {
      const headers = { 'Content-Type': 'application/json' };
      if (uiToken) headers['x-sidecar-token'] = uiToken;
      const res = await fetch(path, { method: 'POST', headers, body: JSON.stringify(body) });
      if (res.status === 404) {
        return postApi('/api/action', { action: fallbackAction, ...body });
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    }

    function fmtProjName(raw) {
      const t = T();
      if (!raw || raw === 'outside-of-project') return t.sessOutsideProj;
      return raw;
    }

    function renderSessionDetailHtml(det) {
      const t = T();
      if (!det || !det.ok) {
        return `<div class="sess-detail-box"><span class="sess-sum-sub">${esc((det && det.error) || 'unavailable')}</span></div>`;
      }
      const h = det.contextHealth || {};
      const hitStr = h.cacheHitPct !== null && h.cacheHitPct !== undefined ? `${Number(h.cacheHitPct).toFixed(1)}%` : '-';
      const healthHtml = `
        <div>
          <div class="sess-det-sec-title">${esc(t.sessDetHealth)}</div>
          <div class="sess-health-grid">
            <span>${esc(t.sessDetHealthRow(hitStr, fmtTok(h.avgPromptTok || 0), fmtTok(h.maxPromptTok || 0), h.compactions || 0, h.errorSteps || 0))}</span>
          </div>
        </div>
      `;

      const models = det.models || [];
      const modelsHtml = models.length ? `
        <div>
          <div class="sess-det-sec-title">${esc(t.sessDetModels)}</div>
          <div class="table-wrap">
            <table class="sess-mini-tbl">
              <thead>
                <tr>
                  <th>${esc(t.sessThModel)}</th>
                  <th class="num">${esc(t.sessThSteps)}</th>
                  <th class="num">${esc(t.sessThTok)}</th>
                  <th class="num">${esc(t.sessThQuota)}</th>
                </tr>
              </thead>
              <tbody>
                ${models.map(m => {
                  const qTxt = m.rateQuality === 'uncalibrated' ? t.pendingCal : fmtSpend(m.weeklyPct, 4);
                  const star = (m.rateQuality === 'sibling' || m.rateQuality === 'preset') ? '*' : '';
                  return `<tr>
                    <td>${esc(m.model)}</td>
                    <td class="num">${m.steps}</td>
                    <td class="num">${esc(fmtTok(m.totTok))}</td>
                    <td class="num">${esc(qTxt + star)}</td>
                  </tr>`;
                }).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : '';

      const tools = (det.tools || []).slice(0, 8);
      const toolsHtml = tools.length ? `
        <div>
          <div class="sess-det-sec-title">${esc(t.sessDetTools)}</div>
          <div class="table-wrap">
            <table class="sess-mini-tbl">
              <thead>
                <tr>
                  <th>${esc(t.sessThTool)}</th>
                  <th class="num">${esc(t.sessThCalls)}</th>
                  <th class="num">${esc(t.sessThAttrTok)}</th>
                  <th class="num">${esc(t.sessThAttrQuota)}</th>
                </tr>
              </thead>
              <tbody>
                ${tools.map(tl => `<tr>
                  <td>${esc(tl.tool)}</td>
                  <td class="num">${tl.calls}(${tl.steps})</td>
                  <td class="num">${esc(fmtTok(tl.attrTok))}</td>
                  <td class="num">${esc(fmtSpend(tl.attrWeeklyPct, 4))}</td>
                </tr>`).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : '';

      const steps = (det.expensiveSteps || []).slice(0, 5);
      const stepsHtml = steps.length ? `
        <div>
          <div class="sess-det-sec-title">${esc(t.sessDetSteps)}</div>
          <div class="table-wrap">
            <table class="sess-mini-tbl">
              <thead>
                <tr>
                  <th class="num">${esc(t.sessThStepNo)}</th>
                  <th>${esc(t.sessThStepTime)}</th>
                  <th>${esc(t.sessThModel)}</th>
                  <th class="num">${esc(t.sessThTok)}</th>
                  <th class="num">${esc(t.sessThQuota)}</th>
                  <th>${esc(t.sessThStepTools)}</th>
                </tr>
              </thead>
              <tbody>
                ${steps.map(sr => {
                  const flags = [];
                  if (sr.isCheckpoint) flags.push(`[${t.sessChkFlag}]`);
                  if (sr.isError) flags.push(`[${t.sessErrFlag}]`);
                  const tlTxt = [...(sr.tools || []), ...flags].join(', ') || '-';
                  const qTxt = sr.rateQuality === 'uncalibrated' ? t.pendingCal : fmtSpend(sr.weeklyPct, 4);
                  return `<tr>
                    <td class="num">#${sr.step}</td>
                    <td>${esc(sr.iso)}</td>
                    <td>${esc(sr.model.replace(/^gemini-4-/, ''))}</td>
                    <td class="num">${esc(`${fmtTok(sr.inTok)}/${fmtTok(sr.crTok)}/${fmtTok(sr.outTok)}`)}</td>
                    <td class="num">${esc(qTxt)}</td>
                    <td>${esc(tlTxt)}</td>
                  </tr>`;
                }).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : '';

      return `<div class="sess-detail-box">${healthHtml}${modelsHtml}${toolsHtml}${stepsHtml}</div>`;
    }

    function renderSessionChildrenHtml(children, depth, parentTreeWk) {
      const t = T();
      if (!children || !children.length) return '';
      const parentId = children[0].parentId || '';
      const showAll = sessShowAllChildren.has(parentId);
      const cap = showAll ? children.length : 15;
      const visible = children.slice(0, cap);

      let html = `<div class="sess-children">`;
      for (const ch of visible) {
        const tm = ch.tree || {};
        const hitStr = tm.cacheHitPct !== null && tm.cacheHitPct !== undefined ? `${Number(tm.cacheHitPct).toFixed(1)}%` : '-';
        const shareOfParent = parentTreeWk > 1e-9 ? `${(100 * (tm.weeklyPct || 0) / parentTreeWk).toFixed(1)}%` : '';
        const rolePill = ch.agentName ? `<span class="pill">${esc(ch.agentName)}</span>` : '';
        const chainPill = ch.linkSource === 'transcript' ? `<span class="pill local">${esc(t.sessChainTag)}</span>` : '';
        const qSpend = tm.weeklyPct > 1e-6 ? fmtSpend(tm.weeklyPct, 4) : (tm.uncalibratedTok > 0 ? t.pendingCal : fmtSpend(0, 4));
        const hasGrandChildren = (ch.children || []).length > 0;
        const isExp = sessExpanded.has(ch.id);
        const isDetOpen = sessDetailOpen.has(ch.id);
        const detHtml = isDetOpen
          ? (sessDetailCache[ch.id] ? renderSessionDetailHtml(sessDetailCache[ch.id]) : `<div class="sess-detail-box"><span class="sess-sum-sub">${esc(t.sessLoading)}</span></div>`)
          : '';

        html += `
          <div class="sess-child-card">
            <div class="sess-head">
              <div class="sess-title-line">
                ${hasGrandChildren ? `<button class="btn btn-xs" data-toggle-expand="${esc(ch.id)}">${isExp ? '▾' : '▸'} ${(ch.children || []).length}</button>` : ''}
                ${rolePill}
                ${chainPill}
                <span class="sess-title">${esc(ch.title)}</span>
                <span class="sess-id">[${esc(ch.shortId)}]</span>
              </div>
              <div class="sess-right">
                <div class="sess-cost">
                  <div class="sess-cost-main">${esc(qSpend)}${shareOfParent ? ` <span class="sess-cost-sub">(${esc(shareOfParent)})</span>` : ''}</div>
                </div>
                <button class="btn btn-xs" data-toggle-detail="${esc(ch.id)}">${esc(isDetOpen ? t.sessDetailHideBtn : t.sessDetailBtn)}</button>
              </div>
            </div>
            <div class="sess-meta-line">
              <span>${esc(ch.mainModel || '-')} · ${esc(t.sessStepsHit(tm.steps || 0, fmtTok(tm.totTok || 0), hitStr))}</span>
              <span>${esc(ch.winLastIso || '-')}</span>
            </div>
            ${detHtml}
            ${(hasGrandChildren && isExp) ? renderSessionChildrenHtml(ch.children, depth + 1, tm.weeklyPct || 0) : ''}
          </div>
        `;
      }
      if (children.length > cap) {
        html += `<button class="btn btn-xs" data-show-all-children="${esc(parentId)}">${esc(t.sessShowMoreChildren(children.length - cap))}</button>`;
      }
      html += `</div>`;
      return html;
    }

    function renderSessionsPane(d) {
      const t = T();
      if (!d || !d.ok) return;

      if (sessWindow === 'custom') {
        if (!sessStartDate && (d.windowStartDate || d.earliestDate)) sessStartDate = d.windowStartDate || d.earliestDate;
        if (!sessEndDate && d.windowEndDate) sessEndDate = d.windowEndDate;
      }
      syncCustomDateRow('sessCustomRow', 'sessDateStart', 'sessDateEnd', sessWindow === 'custom', sessStartDate, sessEndDate, d.earliestDate);
      const sessUpdTxt = (latestData && latestData.account && latestData.account.isViewingActive === false)
        ? fmtUpdatedMeta(latestData, t)
        : t.updatedAt((d.generatedAt || '').slice(11, 19));
      document.getElementById('sessMetaLine').textContent = `${sessUpdTxt} · ${d.windowSinceIso || '-'}`;
      const sum = d.summary || {};
      const cal = d.calibration || {};
      const rec = d.reconciliation || {};

      const spendSub = (sum.uncalibratedTok || 0) > 0
        ? t.sessCardUncal(fmtTok(sum.uncalibratedTok))
        : t.sessCardAllCal;

      let recMain = '-';
      let recSub = t.sessCardRecNoLedger;
      let showRecNote = false;
      if (rec.ledgerLocalEstGw !== null && rec.ledgerLocalEstGw !== undefined) {
        const diffVal = Number(rec.diffGw || 0);
        const diffStr = `${diffVal >= 0 ? '+' : '-'}${Math.abs(diffVal).toFixed(4)}%`;
        recMain = diffStr;
        recSub = t.sessCardRecDiff(fmtSpend(rec.ledgerLocalEstGw, 4), diffStr);
        showRecNote = Math.abs(diffVal) >= 0.005;
      }

      document.getElementById('sessSummaryGrid').innerHTML = `
        <div class="card sess-sum-card">
          <div class="sess-sum-lbl">${esc(t.sessCardCount)}</div>
          <div class="sess-sum-val">${sum.rootSessions || 0} / ${sum.subagentNodes || 0}</div>
          <div class="sess-sum-sub">${esc(t.sessCardCountSub(sum.activeNodesTotal || 0, sum.rootSessions || 0, cal.calibratedModelCount || 0))}</div>
        </div>
        <div class="card sess-sum-card">
          <div class="sess-sum-lbl">${esc(t.sessCardSpend)}</div>
          <div class="sess-sum-val">${esc(fmtSpend(sum.weeklyPct || 0, 4))}</div>
          <div class="sess-sum-sub">${esc(spendSub)}</div>
        </div>
        <div class="card sess-sum-card">
          <div class="sess-sum-lbl">${esc(t.sessCardSubShare)}</div>
          <div class="sess-sum-val">${Number(sum.subagentSharePct || 0).toFixed(1)}%</div>
          <div class="sess-sum-sub">${esc(t.sessCardSubSub(fmtSpend(sum.subagentWeeklyPct || 0, 4), fmtTok(sum.subagentTok || 0)))}</div>
        </div>
        <div class="card sess-sum-card">
          <div class="sess-sum-lbl">${esc(t.sessCardRec)}</div>
          <div class="sess-sum-val">${esc(recMain)}</div>
          <div class="sess-sum-sub">${esc(recSub)}</div>
        </div>
      `;
      const recHintEl = document.getElementById('sessRecHint');
      if (recHintEl) {
        recHintEl.textContent = showRecNote ? t.sessRecNote : '';
        recHintEl.style.display = showRecNote ? 'block' : 'none';
      }

      // Populate project dropdown dynamically while preserving active selection
      const projects = Array.isArray(d.projects) ? d.projects : [];
      const projSel = document.getElementById('sessProjSelect');
      if (projSel) {
        const curVal = sessProject;
        projSel.innerHTML = `<option value="" id="optProjAll">${esc(t.optProjAll)} (${projects.length})</option>` + projects.map(p => (
          `<option value="${esc(p.project)}">${esc(fmtProjName(p.project))} (${p.weeklyPct > 1e-5 ? fmtSpend(p.weeklyPct, 3) : fmtTok(p.totTok)})</option>`
        )).join('');
        projSel.value = projects.some(p => p.project === curVal) ? curVal : '';
      }
      document.getElementById('sessProjClearHint').textContent = sessProject ? t.sessClickClear : '';

      const projHost = document.getElementById('sessProjectsCard');
      projHost.innerHTML = projects.length ? projects.slice(0, 8).map(p => {
        const isAct = sessProject === p.project;
        const pct = Math.max(0, Math.min(100, Number(p.sharePct || 0)));
        const primaryTxt = p.weeklyPct > 1e-5 ? fmtSpend(p.weeklyPct, 4) : fmtTok(p.totTok);
        return `
          <div class="proj-chip-row${isAct ? ' active' : ''}" data-proj-filter="${esc(p.project)}">
            <div class="proj-top">
              <span class="mbar-name">${esc(fmtProjName(p.project))}</span>
              <span style="font-family:var(--um-mono);font-weight:700">${esc(primaryTxt)} <span style="color:var(--um-muted);font-weight:400">(${pct.toFixed(1)}%)</span></span>
            </div>
            <div class="proj-track"><div class="proj-fill" style="width:${(pct > 0 ? Math.max(1.5, pct) : 0).toFixed(1)}%"></div></div>
            <div class="mbar-sub">
              <span>${esc(t.sessProjMeta(p.sessions, p.subagents, p.steps, fmtTok(p.totTok)))}</span>
            </div>
          </div>
        `;
      }).join('') : `<div class="card empty">${esc(t.sessNoData)}</div>`;

      const sessions = Array.isArray(d.sessions) ? d.sessions : [];
      document.getElementById('sessCountSub').textContent = `${sessions.length} / ${sum.matchedTrees || sessions.length}`;

      const treeHost = document.getElementById('sessTreeList');
      treeHost.innerHTML = sessions.length ? sessions.map(s => {
        const tm = s.tree || {};
        const hitStr = tm.cacheHitPct !== null && tm.cacheHitPct !== undefined ? `${Number(tm.cacheHitPct).toFixed(1)}%` : '-';
        const chCount = (s.children || []).length;
        const isExp = sessExpanded.has(s.id);
        const isDetOpen = sessDetailOpen.has(s.id);
        const detHtml = isDetOpen
          ? (sessDetailCache[s.id] ? renderSessionDetailHtml(sessDetailCache[s.id]) : `<div class="sess-detail-box"><span class="sess-sum-sub">${esc(t.sessLoading)}</span></div>`)
          : '';
        const qSpend = tm.weeklyPct > 1e-6 ? fmtSpend(tm.weeklyPct, 4) : (tm.uncalibratedTok > 0 ? t.pendingCal : fmtSpend(0, 4));
        const uncalBadge = (tm.uncalibratedTok || 0) > 0
          ? `<span class="pill warn">${esc(t.sessUncalMark)}</span>`
          : '';
        const subShareBadge = (tm.subagentSharePct || 0) > 0.1
          ? `<span class="pill">${esc(t.sessSubSharePill(Number(tm.subagentSharePct).toFixed(1)))}</span>`
          : '';
        const dispTitle = s.isSyntheticGroup ? t.sessBgGroupTitle(fmtProjName(s.projectName)) : s.title;

        return `
          <div class="sess-card">
            <div class="sess-head">
              <div class="sess-title-line">
                ${chCount > 0 ? `<button class="btn btn-xs" data-toggle-expand="${esc(s.id)}">${isExp ? '▾' : '▸'} ${esc(t.sessSubBadge(tm.activeDescendantCount || chCount))}</button>` : ''}
                ${s.isSyntheticGroup ? `<span class="pill">${esc(t.sessBgGroupBadge)}</span>` : ''}
                <span class="sess-title">${esc(dispTitle)}</span>
                <span class="sess-id">[${esc(s.shortId)}]</span>
                ${subShareBadge}
                ${uncalBadge}
              </div>
              <div class="sess-right">
                <div class="sess-cost">
                  <div class="sess-cost-main">${esc(qSpend)}</div>
                </div>
                <button class="btn btn-xs" data-toggle-detail="${esc(s.id)}">${esc(isDetOpen ? t.sessDetailHideBtn : t.sessDetailBtn)}</button>
              </div>
            </div>
            <div class="sess-meta-line">
              <span>${esc(fmtProjName(s.projectName))} · ${esc(s.mainModel || '-')} · ${esc(t.sessStepsHit(tm.steps || 0, fmtTok(tm.totTok || 0), hitStr))}</span>
              <span>${esc(s.winLastIso || '-')}</span>
            </div>
            ${detHtml}
            ${(chCount > 0 && isExp) ? renderSessionChildrenHtml(s.children, 1, tm.weeklyPct || 0) : ''}
          </div>
        `;
      }).join('') : `<div class="card empty">${esc(t.sessNoData)}</div>`;
    }

    async function loadSessionsData(clearDetailCache = false) {
      const t = T();
      const seq = ++sessReqSeq;
      if (clearDetailCache) {
        Object.keys(sessDetailCache).forEach(k => delete sessDetailCache[k]);
      }
      const metaEl = document.getElementById('sessMetaLine');
      if (metaEl && !sessOverviewData) metaEl.textContent = t.sessLoading;
      try {
        const data = await postSessionApi('/api/sessions', 'sessions_overview', {
          window: sessWindow,
          sinceTs: sessWindow === 'custom' ? dateStrToStartTs(sessStartDate) : null,
          untilTs: sessWindow === 'custom' ? dateStrToEndTs(sessEndDate) : null,
          project: sessProject,
          query: sessQuery,
          sortBy: sessSortBy,
          limit: 50,
          groupOrphans: sessGroupOrphans,
          accountId: selectedAccountId,
        });
        if (seq !== sessReqSeq) return;
        sessOverviewData = data;
        renderSessionsPane(data);
        for (const openId of Array.from(sessDetailOpen)) {
          if (!sessDetailCache[openId]) {
            loadSessionDetail(openId);
          }
        }
      } catch (err) {
        if (seq !== sessReqSeq) return;
        if (metaEl) metaEl.textContent = t.sessLoadFail(err.message);
      }
    }

    async function loadSessionDetail(convId) {
      const reqWin = sessWindow;
      const reqStart = sessStartDate;
      const reqEnd = sessEndDate;
      const reqOrph = sessGroupOrphans;
      try {
        const det = await postSessionApi('/api/session_detail', 'session_detail', {
          id: convId,
          window: reqWin,
          sinceTs: reqWin === 'custom' ? dateStrToStartTs(reqStart) : null,
          untilTs: reqWin === 'custom' ? dateStrToEndTs(reqEnd) : null,
          topSteps: 5,
          topTools: 10,
          groupOrphans: reqOrph,
          accountId: selectedAccountId,
        });
        if (sessWindow !== reqWin || sessStartDate !== reqStart || sessEndDate !== reqEnd || sessGroupOrphans !== reqOrph) return;
        sessDetailCache[convId] = det;
        if (sessOverviewData) renderSessionsPane(sessOverviewData);
      } catch (err) {
        if (sessWindow !== reqWin || sessStartDate !== reqStart || sessEndDate !== reqEnd || sessGroupOrphans !== reqOrph) return;
        sessDetailCache[convId] = { ok: false, error: err.message };
        if (sessOverviewData) renderSessionsPane(sessOverviewData);
      }
    }

    function _nextPaintFrame() {
      return new Promise(resolve => {
        if (typeof requestAnimationFrame === 'function') {
          requestAnimationFrame(() => setTimeout(resolve, 0));
        } else {
          setTimeout(resolve, 0);
        }
      });
    }

    async function refreshAll(opts = {}) {
      const t = T();
      const btn = document.getElementById('refreshBtn');
      const seq = ++dashReqSeq;
      const fastFirst = Boolean(opts && opts.fastOverviewFirst);
      const preferCachedLive = Boolean(opts && opts.preferCachedLive);
      btn.disabled = true;
      try {
        if (fastFirst) {
          try {
            const ov = await postApi('/api/overview', { accountId: selectedAccountId });
            if (seq !== dashReqSeq) return;
            if (ov && ov.ok) {
              if (ov.uiVersion) {
                if (!bootUiVersion) bootUiVersion = ov.uiVersion;
                else if (ov.uiVersion !== bootUiVersion) {
                  window.location.reload();
                  return;
                }
              }
              latestData = ov;
              fullHydrated = false;
              renderAllFromLatest();
              await _nextPaintFrame();
              if (seq !== dashReqSeq) return;
            }
          } catch (_ovErr) {
            // Fail-open: proceed directly to full dashboard fetch
          }
        }

        const data = await postApi('/api/dashboard', {
          window: currentWindow,
          recent: 25,
          sinceTs: currentWindow === 'custom' ? dateStrToStartTs(monStartDate) : null,
          untilTs: currentWindow === 'custom' ? dateStrToEndTs(monEndDate) : null,
          ledgerWindow,
          ledgerSinceTs: ledgerWindow === 'custom' ? dateStrToStartTs(ledStartDate) : null,
          ledgerUntilTs: ledgerWindow === 'custom' ? dateStrToEndTs(ledEndDate) : null,
          accountId: selectedAccountId,
          preferCachedLive,
        });
        if (seq !== dashReqSeq) return;
        if (data.uiVersion) {
          if (!bootUiVersion) bootUiVersion = data.uiVersion;
          else if (data.uiVersion !== bootUiVersion) {
            window.location.reload();
            return;
          }
        }
        const newAid = (data.account && data.account.selectedId) || '';
        const switched = Boolean(lastRenderedAccountId && newAid && lastRenderedAccountId !== newAid);
        lastRenderedAccountId = newAid;
        latestData = data;
        fullHydrated = true;
        if (switched) {
          Object.keys(sessDetailCache).forEach(k => delete sessDetailCache[k]);
          ratesToggleOverride.clear();
          sessOverviewData = null;
        }
        renderAllFromLatest();
        if (switched && activeTab === 'sessions') {
          loadSessionsData(true);
        }
      } catch (err) {
        if (seq !== dashReqSeq) return;
        document.getElementById('metaLine').textContent = t.refreshFail(err.message);
      } finally {
        if (seq === dashReqSeq) btn.disabled = false;
      }
    }

    async function triggerAction(action, bodyParams = {}) {
      const t = T();
      const toast = document.getElementById('opsToast');
      toast.textContent = t.running;
      try {
        const res = await postApi('/api/action', { action, ...bodyParams });
        toast.textContent = res.message || (res.ok ? t.done : res.error);
        await refreshAll();
      } catch (err) {
        toast.textContent = t.opFailed(err.message);
      }
    }

    async function exportSummary(downloadFile) {
      const t = T();
      const toast = document.getElementById('opsToast');
      const pre = document.getElementById('summaryPreview');
      toast.textContent = t.running;
      try {
        const res = await postApi('/api/action', { action: 'export_summary', lang: effLang(), accountId: selectedAccountId });
        const content = res.content || '';
        pre.style.display = 'block';
        pre.textContent = content;
        if (downloadFile) {
          const fname = res.filename || 'agy-usage-summary.txt';
          const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = fname;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
          toast.textContent = t.downloadedSummary(fname);
        } else {
          try {
            await navigator.clipboard.writeText(content);
            toast.textContent = t.copiedSummary;
          } catch (_e) {
            toast.textContent = t.copyFailed;
          }
        }
      } catch (err) {
        toast.textContent = t.opFailed(err.message);
      }
    }

    document.querySelectorAll('.tab').forEach(el => {
      el.addEventListener('click', () => {
        document.querySelectorAll('.tab').forEach(tb => tb.classList.remove('active'));
        document.querySelectorAll('.pane').forEach(p => p.classList.remove('active'));
        el.classList.add('active');
        activeTab = el.dataset.tab;
        document.getElementById('pane-' + activeTab).classList.add('active');
        if (activeTab === 'sessions') {
          loadSessionsData(false);
        } else {
          renderActiveTabFromLatest();
        }
      });
    });

    document.querySelectorAll('#sessWinGroup button').forEach(el => {
      el.addEventListener('click', () => {
        document.querySelectorAll('#sessWinGroup button').forEach(b => b.classList.remove('active'));
        el.classList.add('active');
        sessWindow = el.dataset.swin;
        if (sessWindow === 'custom') {
          if (!sessStartDate && sessOverviewData && sessOverviewData.earliestDate) sessStartDate = sessOverviewData.earliestDate;
          if (!sessEndDate) sessEndDate = todayDateStr();
        }
        syncCustomDateRow('sessCustomRow', 'sessDateStart', 'sessDateEnd', sessWindow === 'custom', sessStartDate, sessEndDate, sessOverviewData && sessOverviewData.earliestDate);
        loadSessionsData(true);
      });
    });

    document.getElementById('sessDateStart').addEventListener('change', e => {
      sessStartDate = String(e.target.value || '');
      if (sessWindow === 'custom') loadSessionsData(true);
    });
    document.getElementById('sessDateEnd').addEventListener('change', e => {
      sessEndDate = String(e.target.value || '');
      if (sessWindow === 'custom') loadSessionsData(true);
    });
    document.getElementById('btnSessCustomAll').addEventListener('click', () => {
      sessStartDate = (sessOverviewData && sessOverviewData.earliestDate) || '';
      sessEndDate = todayDateStr();
      syncCustomDateRow('sessCustomRow', 'sessDateStart', 'sessDateEnd', true, sessStartDate, sessEndDate, sessOverviewData && sessOverviewData.earliestDate);
      loadSessionsData(true);
    });

    document.getElementById('sessSortSelect').addEventListener('change', e => {
      sessSortBy = e.target.value || 'tree_quota';
      loadSessionsData(false);
    });

    document.getElementById('sessProjSelect').addEventListener('change', e => {
      sessProject = e.target.value || '';
      loadSessionsData(false);
    });

    let _sessSearchTimer = null;
    document.getElementById('sessSearchInput').addEventListener('input', e => {
      sessQuery = String(e.target.value || '');
      if (_sessSearchTimer) clearTimeout(_sessSearchTimer);
      _sessSearchTimer = setTimeout(() => loadSessionsData(false), 250);
    });

    document.getElementById('chkGroupOrphans').addEventListener('change', e => {
      sessGroupOrphans = Boolean(e.target.checked);
      loadSessionsData(true);
    });

    document.getElementById('sessProjectsCard').addEventListener('click', e => {
      const card = e.target.closest('[data-proj-filter]');
      if (!card) return;
      const pName = card.dataset.projFilter || '';
      sessProject = (sessProject === pName) ? '' : pName;
      loadSessionsData(false);
    });

    document.getElementById('sessTreeList').addEventListener('click', e => {
      const expBtn = e.target.closest('[data-toggle-expand]');
      if (expBtn) {
        const cid = expBtn.dataset.toggleExpand;
        if (sessExpanded.has(cid)) sessExpanded.delete(cid);
        else sessExpanded.add(cid);
        if (sessOverviewData) renderSessionsPane(sessOverviewData);
        return;
      }
      const detBtn = e.target.closest('[data-toggle-detail]');
      if (detBtn) {
        const cid = detBtn.dataset.toggleDetail;
        if (sessDetailOpen.has(cid)) {
          sessDetailOpen.delete(cid);
        } else {
          sessDetailOpen.add(cid);
          if (!sessDetailCache[cid]) loadSessionDetail(cid);
        }
        if (sessOverviewData) renderSessionsPane(sessOverviewData);
        return;
      }
      const moreBtn = e.target.closest('[data-show-all-children]');
      if (moreBtn) {
        sessShowAllChildren.add(moreBtn.dataset.showAllChildren);
        if (sessOverviewData) renderSessionsPane(sessOverviewData);
      }
    });

    document.querySelectorAll('#overviewBurstGroup button').forEach(el => {
      el.addEventListener('click', () => {
        document.querySelectorAll('#overviewBurstGroup button').forEach(b => b.classList.remove('active'));
        el.classList.add('active');
        overviewBurstWindow = el.dataset.obw;
        if (latestData) renderBurstsFeed(latestData);
      });
    });

    document.querySelectorAll('#winGroup button').forEach(el => {
      el.addEventListener('click', () => {
        document.querySelectorAll('#winGroup button').forEach(b => b.classList.remove('active'));
        el.classList.add('active');
        currentWindow = el.dataset.win;
        const wr = (latestData && latestData.monitor && latestData.monitor.windowRange) || {};
        if (currentWindow === 'custom') {
          if (!monStartDate && wr.earliestDate) monStartDate = wr.earliestDate;
          if (!monEndDate) monEndDate = todayDateStr();
        }
        syncCustomDateRow('monCustomRow', 'monDateStart', 'monDateEnd', currentWindow === 'custom', monStartDate, monEndDate, wr.earliestDate);
        refreshAll({ preferCachedLive: true });
      });
    });

    document.getElementById('monDateStart').addEventListener('change', e => {
      monStartDate = String(e.target.value || '');
      if (currentWindow === 'custom') refreshAll({ preferCachedLive: true });
    });
    document.getElementById('monDateEnd').addEventListener('change', e => {
      monEndDate = String(e.target.value || '');
      if (currentWindow === 'custom') refreshAll({ preferCachedLive: true });
    });
    document.getElementById('btnMonCustomAll').addEventListener('click', () => {
      const wr = (latestData && latestData.monitor && latestData.monitor.windowRange) || {};
      monStartDate = wr.earliestDate || '';
      monEndDate = todayDateStr();
      syncCustomDateRow('monCustomRow', 'monDateStart', 'monDateEnd', true, monStartDate, monEndDate, wr.earliestDate);
      refreshAll({ preferCachedLive: true });
    });

    document.querySelectorAll('#ledgerWinGroup button').forEach(el => {
      el.addEventListener('click', () => {
        document.querySelectorAll('#ledgerWinGroup button').forEach(b => b.classList.remove('active'));
        el.classList.add('active');
        ledgerWindow = el.dataset.lwin;
        localStorage.setItem('um_ledger_win', ledgerWindow);
        const lr = (latestData && latestData.ledgerRange) || {};
        if (ledgerWindow === 'custom') {
          if (!ledStartDate && lr.earliestDate) ledStartDate = lr.earliestDate;
          if (!ledEndDate) ledEndDate = todayDateStr();
        }
        syncCustomDateRow('ledCustomRow', 'ledDateStart', 'ledDateEnd', ledgerWindow === 'custom', ledStartDate, ledEndDate, lr.earliestDate);
        refreshAll({ preferCachedLive: true });
      });
    });

    document.getElementById('ledDateStart').addEventListener('change', e => {
      ledStartDate = String(e.target.value || '');
      if (ledgerWindow === 'custom') refreshAll({ preferCachedLive: true });
    });
    document.getElementById('ledDateEnd').addEventListener('change', e => {
      ledEndDate = String(e.target.value || '');
      if (ledgerWindow === 'custom') refreshAll({ preferCachedLive: true });
    });
    document.getElementById('btnLedCustomAll').addEventListener('click', () => {
      const lr = (latestData && latestData.ledgerRange) || {};
      ledStartDate = lr.earliestDate || '';
      ledEndDate = todayDateStr();
      syncCustomDateRow('ledCustomRow', 'ledDateStart', 'ledDateEnd', true, ledStartDate, ledEndDate, lr.earliestDate);
      refreshAll({ preferCachedLive: true });
    });

    document.getElementById('ratesBody').addEventListener('click', e => {
      const row = e.target.closest('tr[data-rate-group]');
      if (!row) return;
      const base = row.dataset.rateGroup;
      const defaultExp = row.dataset.defaultExp === '1';
      const cur = ratesToggleOverride.has(base) ? ratesToggleOverride.get(base) : defaultExp;
      ratesToggleOverride.set(base, !cur);
      if (latestData) renderSettingsDiag(latestData);
    });

    document.querySelectorAll('#poolGroup button').forEach(el => {
      el.addEventListener('click', () => {
        document.querySelectorAll('#poolGroup button').forEach(b => b.classList.remove('active'));
        el.classList.add('active');
        linePoolMode = el.dataset.pool;
        if (latestData) {
          const m = latestData.monitor || {};
          renderLineChart(m.series || [], m.windowRange || {}, m.window || currentWindow);
        }
      });
    });

    document.querySelectorAll('#barPoolGroup button').forEach(el => {
      el.addEventListener('click', () => {
        document.querySelectorAll('#barPoolGroup button').forEach(b => b.classList.remove('active'));
        el.classList.add('active');
        barPoolMode = el.dataset.bpool;
        if (latestData) renderBarChart((latestData.monitor || {}).buckets || []);
      });
    });

    document.querySelectorAll('#chgFilterGroup button').forEach(el => {
      el.addEventListener('click', () => {
        document.querySelectorAll('#chgFilterGroup button').forEach(b => b.classList.remove('active'));
        el.classList.add('active');
        chgFilter = el.dataset.cfilter;
        if (latestData) renderChangesTable(latestData);
      });
    });

    document.querySelectorAll('#modelSortGroup button').forEach(el => {
      el.addEventListener('click', () => {
        document.querySelectorAll('#modelSortGroup button').forEach(b => b.classList.remove('active'));
        el.classList.add('active');
        modelSortMode = el.dataset.msort === 'token' ? 'token' : 'quota';
        localStorage.setItem('um_model_sort', modelSortMode);
        if (latestData) renderLedger(latestData);
      });
    });

    document.getElementById('chkRawNoise').addEventListener('change', e => {
      showRawNoise = Boolean(e.target.checked);
      if (latestData) {
        const m = latestData.monitor || {};
        renderLineChart(m.series || [], m.windowRange || {}, m.window || currentWindow);
      }
    });

    document.getElementById('langToggleBtn').addEventListener('click', () => {
      langPref = effLang() === 'zh-CN' ? 'en' : 'zh-CN';
      localStorage.setItem('um_lang', langPref);
      applyStaticI18n();
      renderAllFromLatest();
    });

    document.getElementById('langSelect').addEventListener('change', e => {
      langPref = e.target.value || 'auto';
      localStorage.setItem('um_lang', langPref);
      applyStaticI18n();
      renderAllFromLatest();
    });

    document.getElementById('refreshBtn').addEventListener('click', () => {
      refreshAll();
      if (activeTab === 'sessions') loadSessionsData(true);
    });
    document.getElementById('btnToggleHook').addEventListener('click', () => triggerAction('toggle_hook'));
    document.getElementById('btnBackfill').addEventListener('click', () => triggerAction('backfill'));
    document.getElementById('btnCopySummary').addEventListener('click', () => exportSummary(false));
    document.getElementById('btnDownloadSummary').addEventListener('click', () => exportSummary(true));
    const _acctSel = document.getElementById('accountSelect');
    if (_acctSel) {
      _acctSel.addEventListener('change', e => {
        selectedAccountId = e.target.value || 'auto';
        localStorage.setItem('um_account', selectedAccountId);
        Object.keys(sessDetailCache).forEach(k => delete sessDetailCache[k]);
        ratesToggleOverride.clear();
        sessOverviewData = null;
        refreshAll({ fastOverviewFirst: true });
        if (activeTab === 'sessions') loadSessionsData(true);
      });
    }
    const _btnClaimLegacy = document.getElementById('btnClaimLegacy');
    if (_btnClaimLegacy) {
      _btnClaimLegacy.addEventListener('click', async () => {
        const t = T();
        const acct = (latestData && latestData.account) || {};
        const targetAid = (acct.selectedId && acct.selectedId !== 'legacy')
          ? acct.selectedId
          : (acct.activeId && acct.activeId !== 'legacy' ? acct.activeId : 'auto');
        await triggerAction('claim_legacy', { accountId: targetAid });
        selectedAccountId = targetAid || 'auto';
        localStorage.setItem('um_account', selectedAccountId);
        Object.keys(sessDetailCache).forEach(k => delete sessDetailCache[k]);
        ratesToggleOverride.clear();
        sessOverviewData = null;
        await refreshAll();
        if (activeTab === 'sessions') loadSessionsData(true);
        const toast = document.getElementById('opsToast');
        if (toast) toast.textContent = t.acctClaimLegacyDone;
      });
    }
    const _btnUnclaimLegacy = document.getElementById('btnUnclaimLegacy');
    if (_btnUnclaimLegacy) {
      _btnUnclaimLegacy.addEventListener('click', async () => {
        const t = T();
        await triggerAction('unclaim_legacy', {});
        Object.keys(sessDetailCache).forEach(k => delete sessDetailCache[k]);
        ratesToggleOverride.clear();
        sessOverviewData = null;
        await refreshAll();
        if (activeTab === 'sessions') loadSessionsData(true);
        const toast = document.getElementById('opsToast');
        if (toast) toast.textContent = t.acctUnclaimLegacyDone;
      });
    }
    const _btnAcctLive = document.getElementById('btnAcctBackLive');
    if (_btnAcctLive) {
      _btnAcctLive.addEventListener('click', () => {
        selectedAccountId = 'auto';
        localStorage.setItem('um_account', 'auto');
        Object.keys(sessDetailCache).forEach(k => delete sessDetailCache[k]);
        ratesToggleOverride.clear();
        sessOverviewData = null;
        refreshAll({ fastOverviewFirst: true });
        if (activeTab === 'sessions') loadSessionsData(true);
      });
    }
    document.getElementById('presetSelect').addEventListener('change', async e => {
      const t = T();
      const val = e.target.value || 'none';
      const targetAid = (latestData && latestData.account && latestData.account.selectedId) || selectedAccountId;
      await triggerAction('set_preset', { preset: val, accountId: targetAid });
      const toast = document.getElementById('opsToast');
      if (toast && !toast.textContent.startsWith('Action failed') && !toast.textContent.startsWith('操作失败')) {
        toast.textContent = t.presetSaved(val);
      }
    });

    if (typeof ResizeObserver !== 'undefined') {
      const ro = new ResizeObserver(() => {
        if (activeTab === 'monitor' && latestData && fullHydrated) renderMonitor(latestData);
      });
      ro.observe(document.getElementById('pane-monitor'));
    }

    applyStaticI18n();
    refreshAll({ fastOverviewFirst: true });
    setInterval(() => {
      if (!document.hidden) refreshAll();
    }, 30000);
  </script>
</body>
</html>
"""
