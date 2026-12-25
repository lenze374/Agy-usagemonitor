#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Structured data aggregation, bilingual in-memory summary & control actions
for the Antigravity Usage Monitor Extensions Web UI.
Zero automatic disk report exports; zero external dependencies.
"""

import importlib
import io
import os
import sys
import threading
import time
from contextlib import redirect_stdout
from datetime import datetime, timedelta

SRC_DIR = os.path.dirname(os.path.realpath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from __init__ import __version__
import agy_monitor
import agy_usage
from common import (
    CANONICAL_POOL_ORDER,
    LEGACY_ACCOUNT_ID,
    UNKNOWN_ACCOUNT_ID,
    detect_antigravity_app_version,
    fetch_quota_best,
    get_legacy_account_alias,
    is_current_app_version_row,
    load_accounts_registry,
    maybe_auto_claim_legacy_account,
    parse_iso_epoch,
    parse_local_naive,
    record_account_seen,
    row_account_id,
    set_legacy_account_alias,
)
from paths import ACCOUNTS_PATH, ACTIVE_DIR, DATA_DIR, HOOKS_JSON_PATH, LEDGER_PATH, MONITOR_LOG

DEFAULT_POOL_LABELS = {
    "gemini_5h": "Gemini 5h",
    "gemini_weekly": "Gemini Weekly",
    "gemini_argon_5h": "Argon 5h",
    "gemini_argon_weekly": "Argon Weekly",
    "claude_gpt_5h": "Claude/GPT 5h",
    "claude_gpt_weekly": "Claude/GPT Weekly",
}

_DATA_CACHE_LOCK = threading.Lock()
_MAX_CORR_CACHE_ENTRIES = 16
_MAX_OVERVIEW_CACHE_ENTRIES = 16
_MON_ROWS_CACHE = {"key": None, "rows": None}
_CLEAN_TL_CACHE = {"key": None, "rows": None}
_CORR_TL_CACHE = {}
_OVERVIEW_SNAP_CACHE = {}
_LAST_LIVE_SNAP = {"snap": None, "ts": 0.0}


def get_last_live_snap(max_age_sec=None):
    """Return the most recent live quota snapshot observed by `build_dashboard_payload`."""
    with _DATA_CACHE_LOCK:
        snap = _LAST_LIVE_SNAP["snap"]
        ts = _LAST_LIVE_SNAP["ts"]
    if not snap:
        return None
    if max_age_sec is not None and (time.time() - ts) > float(max_age_sec):
        return None
    return snap


def _clear_caches():
    agy_usage.clear_shared_runtime_caches()
    st_mod = sys.modules.get("session_telemetry")
    if st_mod is not None and hasattr(st_mod, "clear_caches"):
        st_mod.clear_caches()
    with _DATA_CACHE_LOCK:
        _MON_ROWS_CACHE["key"] = None
        _MON_ROWS_CACHE["rows"] = None
        _CLEAN_TL_CACHE["key"] = None
        _CLEAN_TL_CACHE["rows"] = None
        _CORR_TL_CACHE.clear()
        _OVERVIEW_SNAP_CACHE.clear()


def _file_stat_key(path):
    return agy_usage._file_stat_key(path)


def _load_monitor_rows_cached(monitor_log):
    return agy_usage.load_monitor_rows_cached(monitor_log)


def _clean_monitor_timeline_cached(monitor_log, mon_all, five_h_to_weekly=0.25, account_id=None):
    return agy_usage.clean_monitor_timeline_cached(
        monitor_log, mon_all=mon_all, five_h_to_weekly=five_h_to_weekly, account_id=account_id
    )


def _apply_token_corr_cached(
    mon_key,
    ledger_key,
    raw_clean_all,
    ledger_rows,
    weekly_rates,
    five_h_to_weekly,
    rate_preset,
    rate_schedules=None,
    live_sig=None,
    account_id="",
):
    if not raw_clean_all:
        return [], {"tokenCorrectedGw": 0.0, "pendingPreReservationGw": 0.0}
    sched_sig = tuple(
        (
            k,
            round(float(v.get("shiftTs") or 0.0), 3),
            round(float(v.get("prevRate") or 0.0), 6),
            round(float(v.get("newRate") or 0.0), 6),
        )
        for k, v in sorted((rate_schedules or {}).items())
    )
    aid_key = str(account_id or "").strip()
    legacy_alias = get_legacy_account_alias()
    cache_key = (
        (
            mon_key,
            ledger_key,
            aid_key,
            legacy_alias,
            round(float(five_h_to_weekly), 6),
            str(rate_preset or "none"),
            sched_sig,
            live_sig,
        )
        if (mon_key is not None and ledger_key is not None)
        else None
    )
    if cache_key is not None:
        with _DATA_CACHE_LOCK:
            cached = _CORR_TL_CACHE.get(cache_key)
            if cached is not None:
                return cached
    res = agy_usage.apply_local_token_correction(
        raw_clean_all,
        ledger_rows,
        weekly_rates,
        five_h_to_weekly=five_h_to_weekly,
        rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )
    if cache_key is not None:
        with _DATA_CACHE_LOCK:
            if len(_CORR_TL_CACHE) >= _MAX_CORR_CACHE_ENTRIES and cache_key not in _CORR_TL_CACHE:
                try:
                    _CORR_TL_CACHE.pop(next(iter(_CORR_TL_CACHE)))
                except StopIteration:
                    pass
            _CORR_TL_CACHE[cache_key] = res
    return res


def _fmt_reset_short(iso_str):
    dt = parse_local_naive(iso_str)
    return dt.strftime("%m-%d %H:%M") if dt else "-"


def _build_model_rows(
    rows,
    weekly_rates,
    model_samples,
    rate_preset="none",
    app_ver_info=None,
    rate_schedules=None,
):
    by_model = {}
    for r in rows:
        if r.get("status") == "long_gap":
            continue
        is_cur_ver = is_current_app_version_row(r, app_ver_info)
        r_ts = agy_usage._turn_epoch(r)
        hook_m = str(r.get("model") or "auto")
        by_m = agy_usage.split_turn_steps_by_model(r)
        if by_m:
            turn_target = hook_m if hook_m in by_m else sorted(by_m.keys())[0]
            for m_k, tok_m in by_m.items():
                gm = by_model.setdefault(
                    m_k,
                    {
                        "turns": 0, "steps": 0, "in": 0, "cr": 0, "out": 0,
                        "cur_in": 0, "cur_cr": 0, "cur_steps": 0, "est_gw": 0.0,
                    },
                )
                if m_k == turn_target:
                    gm["turns"] += 1
                gm["steps"] += tok_m["count"]
                gm["in"] += tok_m["input"]
                gm["cr"] += tok_m["cacheRead"]
                gm["out"] += tok_m["output"]
                if is_cur_ver:
                    gm["cur_in"] += tok_m["input"]
                    gm["cur_cr"] += tok_m["cacheRead"]
                    gm["cur_steps"] += tok_m["count"]
                w_step, _, _ = agy_usage.resolve_model_rate(
                    m_k, weekly_rates, rate_preset=rate_preset, at_ts=r_ts, rate_schedules=rate_schedules
                )
                if w_step is not None:
                    eq_step = (
                        agy_usage.W_INPUT * tok_m["input"]
                        + agy_usage.W_CACHE * tok_m["cacheRead"]
                        + agy_usage.W_OUTPUT * tok_m["output"]
                    ) / 1_000_000.0
                    gm["est_gw"] += eq_step * w_step
            continue

        g = by_model.setdefault(
            hook_m,
            {
                "turns": 0, "steps": 0, "in": 0, "cr": 0, "out": 0,
                "cur_in": 0, "cur_cr": 0, "cur_steps": 0, "est_gw": 0.0,
            },
        )
        g["turns"] += 1
        st_cnt = int(r.get("invocations", 1))
        g["steps"] += st_cnt
        tok = r.get("tokens") or {}
        in_t = int(tok.get("input") or 0)
        cr_t = int(tok.get("cacheRead") or 0)
        out_t = int(tok.get("output") or 0)
        g["in"] += in_t
        g["cr"] += cr_t
        g["out"] += out_t
        if is_cur_ver:
            g["cur_in"] += in_t
            g["cur_cr"] += cr_t
            g["cur_steps"] += st_cnt
        w_turn, _, _ = agy_usage.resolve_model_rate(
            hook_m, weekly_rates, rate_preset=rate_preset, at_ts=r_ts, rate_schedules=rate_schedules
        )
        if w_turn is not None:
            eq_turn = (
                agy_usage.W_INPUT * in_t
                + agy_usage.W_CACHE * cr_t
                + agy_usage.W_OUTPUT * out_t
            ) / 1_000_000.0
            g["est_gw"] += eq_turn * w_turn

    out = []
    tot_est_all = 0.0
    tot_tok_all = 0
    for m in sorted(by_model.keys()):
        g = by_model[m]
        tot_prompt = g["in"] + g["cr"]
        tot_tok = tot_prompt + g["out"]
        tot_tok_all += tot_tok
        cur_prompt = g["cur_in"] + g["cur_cr"]
        hit_pct = round(100.0 * g["cur_cr"] / cur_prompt, 1) if cur_prompt > 0 else None
        w_rate, is_est_fb, src_m = agy_usage.resolve_model_rate(
            m, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
        )
        n_clean = len(model_samples.get(m, []))
        shifted_info = (rate_schedules or {}).get(src_m) if (not str(src_m).startswith("preset:")) else None
        est_gw = round(g["est_gw"], 4) if (w_rate is not None and tot_tok > 0) else None
        if est_gw is not None:
            tot_est_all += est_gw
        if w_rate is None:
            rate_kind = "pending"
        elif str(src_m).startswith("preset:"):
            rate_kind = "preset"
        elif is_est_fb:
            rate_kind = "sibling"
        else:
            rate_kind = "calibrated"
        out.append(
            {
                "model": m,
                "pool": "claude_gpt" if agy_usage.is_third_party_model(m) else "gemini",
                "turns": g["turns"],
                "steps": g["steps"],
                "inTok": g["in"],
                "crTok": g["cr"],
                "outTok": g["out"],
                "totalTok": tot_tok,
                "hitPct": hit_pct,
                "cacheVerSteps": g["cur_steps"],
                "rateWeekly": round(w_rate, 4) if w_rate is not None else None,
                "estimated": is_est_fb,
                "rateKind": rate_kind,
                "rateSource": src_m,
                "rateShifted": bool(shifted_info),
                "prevRateWeekly": round(shifted_info["prevRate"], 4) if shifted_info else None,
                "rateShiftIso": shifted_info.get("shiftIso") if shifted_info else None,
                "samples": n_clean,
                "estGw": est_gw,
            }
        )
    for row in out:
        ev = row["estGw"]
        row["sharePct"] = round(100.0 * ev / tot_est_all, 1) if (ev is not None and tot_est_all > 1e-6) else 0.0
        row["tokSharePct"] = round(100.0 * row["totalTok"] / tot_tok_all, 1) if tot_tok_all > 0 else 0.0
    out.sort(key=lambda x: (x["estGw"] is None, -(x["estGw"] or 0.0), -x["turns"]))
    return out


def _build_recent_rows(
    rows,
    overlapping,
    weekly_rates,
    recent_n=25,
    five_h_to_weekly=agy_usage.FIVE_H_TO_WEEKLY,
    rate_preset="none",
    rate_schedules=None,
):
    items = agy_usage.build_recent_display_items(rows, expand_subagents=False)
    shown = items[-recent_n:] if recent_n > 0 else []
    result = []
    for item in reversed(shown):
        met = agy_usage.compute_display_item_metrics(
            item,
            overlapping,
            weekly_rates,
            five_h_to_weekly=five_h_to_weekly,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )
        result.append(
            {
                "endIso": (item["endIso"] or "")[:19].replace("T", " "),
                "workspace": item["workspace"],
                "model": met["m_disp"],
                "steps": met["steps"],
                "tokens": met["tok_str"],
                "est": met["est_str"].strip(),
                "obs": met["obs_str"].strip(),
                "status": met["st_label"],
                "contaminated": bool(met.get("contaminated")),
                "estEstimated": bool(met.get("est_estimated")),
            }
        )
    return result


def _downsample_clean_series(clean_rows, max_points=320):
    """Preserve all cleaned change points, resets, and offline gap endpoints up to max_points."""
    n = len(clean_rows)
    if n == 0:
        return []
    if n <= max_points:
        indices = list(range(n))
    else:
        step = max(1, n // max_points)
        idx_set = set(range(0, n, step))
        idx_set.add(n - 1)
        for i, c in enumerate(clean_rows):
            has_chg = any(c[k] > 1e-5 for k in ("dg5", "dgw", "dc5", "dcw"))
            has_rst = any(c["window_resets"].values()) or any(c["reset_flags"].values())
            if has_chg or has_rst or c["offline_gap"]:
                idx_set.add(i)
                if i > 0:
                    idx_set.add(i - 1)
        indices = sorted(idx_set)
        if len(indices) > max_points * 2:
            stride = max(1, len(indices) // (max_points * 2))
            kept_set = set()
            for pos, orig_i in enumerate(indices):
                c = clean_rows[orig_i]
                if c["offline_gap"] or any(c["window_resets"].values()):
                    kept_set.add(orig_i)
                    if orig_i > 0:
                        kept_set.add(orig_i - 1)
                elif pos % stride == 0:
                    kept_set.add(orig_i)
            kept_set.add(n - 1)
            indices = sorted(kept_set)

    pts = []
    for i in indices:
        c = clean_rows[i]
        gap_before = float(c.get("gap_sec") or 0.0)
        pts.append(
            {
                "ts": round(float(c["ts"]), 3),
                "iso": (c["iso"] or "")[:19].replace("T", " "),
                "g5": round(float(c["g5"]), 4),
                "gw": round(float(c["gw"]), 4),
                "c5": round(float(c["c5"]), 4),
                "cw": round(float(c["cw"]), 4),
                "rawG5": round(float(c["raw_g5"]), 4),
                "rawGw": round(float(c["raw_gw"]), 4),
                "rawCw": round(float(c["raw_cw"]), 4),
                "dg5": round(float(c["dg5"]), 4),
                "dgw": round(float(c["dgw"]), 4),
                "dcw": round(float(c["dcw"]), 4),
                "idle": bool(c["idle"]),
                "gapBeforeSec": round(gap_before, 1),
                "offlineGap": bool(c["offline_gap"]),
                "resetG5": bool(c["window_resets"]["g5"]),
                "resetGw": bool(c["window_resets"]["gw"]),
                "resetCw": bool(c["window_resets"]["cw"]),
                "events": [str(e) for e in (c["events"] or [])],
            }
        )
    return pts


def _build_recognized_model_rates(
    ledger_rows,
    weekly_rates,
    model_samples,
    rate_preset="none",
    rate_schedules=None,
):
    """Build complete table of currently recognized/calibrated model rates (independent of ledger window)."""
    seen = set()
    for m in (weekly_rates or {}).keys():
        if m:
            seen.add(str(m))
    for m in (model_samples or {}).keys():
        if m:
            seen.add(str(m))
    for r in ledger_rows or []:
        if r.get("status") == "long_gap":
            continue
        hm = str(r.get("model") or "").strip()
        if hm:
            seen.add(hm)
        by_m = agy_usage.split_turn_steps_by_model(r)
        for mk in (by_m or {}).keys():
            if mk:
                seen.add(str(mk))

    out = []
    for m in sorted(seen):
        w_rate, is_est_fb, src_m = agy_usage.resolve_model_rate(
            m, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
        )
        n_clean = len((model_samples or {}).get(m, []))
        shifted_info = (rate_schedules or {}).get(src_m) if (not str(src_m).startswith("preset:")) else None
        if w_rate is None:
            rate_kind = "pending"
        elif str(src_m).startswith("preset:"):
            rate_kind = "preset"
        elif is_est_fb:
            rate_kind = "sibling"
        else:
            rate_kind = "calibrated"
        out.append(
            {
                "model": m,
                "pool": "claude_gpt" if agy_usage.is_third_party_model(m) else "gemini",
                "rateWeekly": round(float(w_rate), 4) if w_rate is not None else None,
                "rateIn": round(float(w_rate) * agy_usage.W_INPUT, 4) if w_rate is not None else None,
                "rateCache": round(float(w_rate) * agy_usage.W_CACHE, 5) if w_rate is not None else None,
                "rateOut": round(float(w_rate) * agy_usage.W_OUTPUT, 4) if w_rate is not None else None,
                "rateKind": rate_kind,
                "rateSource": src_m or "",
                "samples": n_clean,
                "rateShifted": bool(shifted_info),
                "prevRateWeekly": round(float(shifted_info["prevRate"]), 4) if shifted_info else None,
                "rateShiftIso": shifted_info.get("shiftIso") if shifted_info else None,
            }
        )
    kind_rank = {"calibrated": 0, "sibling": 1, "preset": 2, "pending": 3}
    out.sort(
        key=lambda x: (
            kind_rank.get(x["rateKind"], 9),
            0 if x["pool"] == "gemini" else 1,
            -(x["rateWeekly"] if x["rateWeekly"] is not None else -1.0),
            x["model"],
        )
    )
    return out


def _resolve_range(window, now, earliest_ts=None, since_ts=None, until_ts=None, default_window="24h"):
    """Resolve unified window ('24h'/'7d'/'custom' + legacy 'today'/'week'/'30d'/'all')."""
    w = str(window or default_window).strip().lower()
    if w not in ("today", "24h", "7d", "30d", "week", "all", "custom"):
        w = default_window

    now_ts = now.timestamp()
    shifted = False
    if w == "all":
        end_dt = now
        if earliest_ts is not None and earliest_ts > 0 and earliest_ts < now_ts:
            start_dt = datetime.fromtimestamp(float(earliest_ts))
        else:
            start_dt = now - timedelta(days=7)
        return w, start_dt, end_dt, start_dt.timestamp(), now_ts, False

    if until_ts is not None:
        try:
            u_val = float(until_ts)
            if u_val > 0 and u_val < now_ts - 60.0:
                end_dt = datetime.fromtimestamp(u_val)
                shifted = True
            else:
                end_dt = now
        except (TypeError, ValueError):
            end_dt = now
    else:
        end_dt = now

    if w == "custom":
        start_dt = None
        if since_ts is not None:
            try:
                s_val = float(since_ts)
                if s_val > 0:
                    start_dt = datetime.fromtimestamp(s_val)
            except (TypeError, ValueError):
                start_dt = None
        if start_dt is None:
            if earliest_ts is not None and earliest_ts > 0 and earliest_ts < end_dt.timestamp():
                start_dt = datetime.fromtimestamp(float(earliest_ts))
            else:
                start_dt = end_dt - timedelta(days=7)
        if start_dt > end_dt:
            start_dt = end_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        return w, start_dt, end_dt, start_dt.timestamp(), end_dt.timestamp(), shifted

    if w == "today":
        start_dt = end_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    elif w == "7d" or w == "week":
        start_dt = end_dt - timedelta(days=7)
    elif w == "30d":
        start_dt = end_dt - timedelta(days=30)
    else:
        w = "24h"
        start_dt = end_dt - timedelta(hours=24)

    return w, start_dt, end_dt, start_dt.timestamp(), end_dt.timestamp(), shifted


def _build_attribution_buckets(
    window, now_dt, win_start_dt, ledger_rows, clean_rows, weekly_rates, rate_preset="none", rate_schedules=None
):
    """Build hourly (`today`/`24h`/short custom) or daily (`7d`/`30d`/`all`/multi-day custom) stacked attribution buckets."""
    buckets = []
    bmap = {}
    span_sec = max(0.0, (now_dt - win_start_dt).total_seconds())
    use_daily = window in ("7d", "30d", "all", "week") or (window == "custom" and span_sec > 36.0 * 3600.0)
    if use_daily:
        start_day = win_start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        cur = start_day
        end_day = now_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        while cur <= end_day:
            key = cur.strftime("%Y-%m-%d")
            obj = {
                "key": key,
                "label": cur.strftime("%m-%d"),
                "gwLocal": 0.0,
                "gwMonActiveIdle": 0.0,
                "gwExtOffline": 0.0,
                "cwLocal": 0.0,
                "cwMonActiveIdle": 0.0,
                "cwExtOffline": 0.0,
            }
            buckets.append(obj)
            bmap[key] = obj
            cur += timedelta(days=1)
        key_fn = lambda dt: dt.strftime("%Y-%m-%d")
    else:
        cur = win_start_dt.replace(minute=0, second=0, microsecond=0)
        end_hr = now_dt.replace(minute=0, second=0, microsecond=0)
        while cur <= end_hr:
            key = cur.strftime("%Y-%m-%d %H")
            obj = {
                "key": key,
                "label": cur.strftime("%H:00"),
                "gwLocal": 0.0,
                "gwMonActiveIdle": 0.0,
                "gwExtOffline": 0.0,
                "cwLocal": 0.0,
                "cwMonActiveIdle": 0.0,
                "cwExtOffline": 0.0,
            }
            buckets.append(obj)
            bmap[key] = obj
            cur += timedelta(hours=1)
        key_fn = lambda dt: dt.strftime("%Y-%m-%d %H")

    for r in ledger_rows or []:
        if r.get("status") == "long_gap":
            continue
        end_dt = parse_local_naive(r.get("endIso") or r.get("startIso"))
        if not end_dt or end_dt < win_start_dt or end_dt > now_dt:
            continue
        b = bmap.get(key_fn(end_dt))
        if not b:
            continue
        pool_est = agy_usage.row_theoretical_weekly_by_pool(
            r, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
        )
        if pool_est["hasGem"] and pool_est["gemini"] is not None:
            b["gwLocal"] += pool_est["gemini"]
        if pool_est["hasCg"] and pool_est["claude_gpt"] is not None:
            b["cwLocal"] += pool_est["claude_gpt"]

    n_clean = len(clean_rows or [])
    for idx, c in enumerate(clean_rows or []):
        dt = parse_local_naive(c.get("iso"))
        if not dt:
            continue
        b = bmap.get(key_fn(dt))
        if not b:
            continue
        if c["dgw"] > 0:
            if "dgw_active" in c and "dgw_idle_on" in c and "dgw_offline" in c:
                b["gwExtOffline"] += float(c["dgw_offline"] or 0.0)
                active_plus_idle = float(c["dgw_active"] or 0.0) + float(c["dgw_idle_on"] or 0.0)
                b["gwMonActiveIdle"] += active_plus_idle
            elif agy_monitor.is_offline_gap_tick(c, pool_key="gw"):
                b["gwExtOffline"] += c["dgw"]
            else:
                distributed = False
                if c.get("raw_gw", c["gw"]) > c["gw"] + 0.01 and (idx + 1) < n_clean:
                    plat_val = c["gw"]
                    spanned_keys = []
                    seen_keys = set()
                    cur_key = b["key"]
                    spanned_keys.append(cur_key)
                    seen_keys.add(cur_key)
                    for j in range(idx + 1, n_clean):
                        cj = clean_rows[j]
                        if cj["pool_gaps"]["gw"] > 300.0 or (cj.get("window_resets") or {}).get("gw"):
                            break
                        if abs(cj["gw"] - plat_val) > 1e-4:
                            break
                        if cj.get("raw_gw", cj["gw"]) <= plat_val + 0.01:
                            break
                        dt_j = parse_local_naive(cj.get("iso"))
                        if dt_j:
                            kj = key_fn(dt_j)
                            if kj in bmap and kj not in seen_keys:
                                spanned_keys.append(kj)
                                seen_keys.add(kj)
                    if len(spanned_keys) >= 2:
                        sum_loc = sum(bmap[k]["gwLocal"] for k in spanned_keys)
                        if sum_loc > 1e-5:
                            to_spread = min(c["dgw"], sum_loc)
                            for k in spanned_keys:
                                bmap[k]["gwMonActiveIdle"] += to_spread * (bmap[k]["gwLocal"] / sum_loc)
                            rem = c["dgw"] - to_spread
                            if rem > 1e-6:
                                b["gwMonActiveIdle"] += rem
                            distributed = True
                if not distributed:
                    b["gwMonActiveIdle"] += c["dgw"]
        if c["dcw"] > 0:
            if agy_monitor.is_offline_gap_tick(c, pool_key="cw"):
                pg_cw = float((c.get("pool_gaps") or {}).get("cw") or 0.0)
                cur_ts = float(c.get("ts") or 0.0)
                cw_loc_gap = (
                    agy_usage.local_weekly_in_range(
                        ledger_rows,
                        weekly_rates,
                        cur_ts - pg_cw,
                        cur_ts,
                        pool="claude_gpt",
                        rate_preset=rate_preset,
                        rate_schedules=rate_schedules,
                    )
                    if pg_cw > 0.0
                    else 0.0
                )
                loc_part = min(c["dcw"], max(0.0, cw_loc_gap))
                b["cwMonActiveIdle"] += loc_part
                b["cwExtOffline"] += max(0.0, c["dcw"] - loc_part)
            else:
                b["cwMonActiveIdle"] += c["dcw"]

    out = []
    for b in buckets:
        gw_loc = round(b["gwLocal"], 4)
        gw_off = round(b["gwExtOffline"], 4)
        gw_ext_on = round(max(0.0, b["gwMonActiveIdle"] - b["gwLocal"]), 4)
        gw_tot = round(gw_loc + gw_ext_on + gw_off, 4)

        cw_loc = round(b["cwLocal"], 4)
        cw_off = round(b["cwExtOffline"], 4)
        cw_ext_on = round(max(0.0, b["cwMonActiveIdle"] - b["cwLocal"]), 4)
        cw_tot = round(cw_loc + cw_ext_on + cw_off, 4)

        out.append(
            {
                "key": b["key"],
                "label": b["label"],
                "gwLocal": gw_loc,
                "gwExtOnline": gw_ext_on,
                "gwExtOffline": gw_off,
                "gwTotal": gw_tot,
                "cwLocal": cw_loc,
                "cwExtOnline": cw_ext_on,
                "cwExtOffline": cw_off,
                "cwTotal": cw_tot,
            }
        )
    return out


def _build_external_bursts(
    clean_rows,
    ledger_rows,
    weekly_rates=None,
    max_bursts=8,
    five_h_ratio=4.0,
    rate_preset="none",
    rate_schedules=None,
):
    """
    Group consecutive external consumption minutes (gap <= 20m) into readable event bursts.
    Bridges active clusters split across a constant suffix-min clamped plateau (`raw_gw > gw`).
    """
    weekly_rates = weekly_rates or {}
    five_h_to_w = 1.0 / max(0.5, float(five_h_ratio or 4.0))
    cg_intervals = []
    gem_turns = []
    for r in ledger_rows or []:
        if r.get("status") == "long_gap":
            continue
        s_ep = float(r.get("startTs") or parse_iso_epoch(r.get("startIso")) or 0.0)
        e_ep = float(r.get("ts") or parse_iso_epoch(r.get("endIso")) or s_ep)
        if e_ep <= 0:
            continue
        pool_est = agy_usage.row_theoretical_weekly_by_pool(
            r, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
        )
        if pool_est["hasCg"]:
            hook_m = str(r.get("model") or "auto").strip()
            cg_step_ts = []
            for st in (r.get("tokenSteps") or []):
                if not isinstance(st, dict):
                    continue
                sm = str(st.get("model") or hook_m or "auto").strip()
                if agy_usage.is_third_party_model(sm):
                    at_ep = parse_iso_epoch(st.get("at"))
                    if at_ep is not None:
                        cg_step_ts.append(float(at_ep))
            if cg_step_ts:
                cg_intervals.append((min(cg_step_ts) - 60.0, max(cg_step_ts) + 120.0))
            else:
                cg_intervals.append((s_ep - 60.0, e_ep + 120.0))
        if pool_est["hasGem"]:
            est = pool_est["gemini"]
            if est is None:
                if not pool_est["hasCg"]:
                    obs_v, _ = agy_usage.turn_measured_weekly_delta(r, five_h_to_weekly=five_h_to_w)
                    est = float(obs_v or 0.0)
                else:
                    gw_p = (r.get("pools") or {}).get("gemini_weekly") or {}
                    g5_p = (r.get("pools") or {}).get("gemini_5h") or {}
                    if gw_p.get("start") is not None and not gw_p.get("_false_reset"):
                        est = max(0.0, float(gw_p.get("delta") or 0.0))
                    elif g5_p.get("start") is not None and not g5_p.get("_false_reset"):
                        est = max(0.0, float(g5_p.get("delta") or 0.0)) * five_h_to_w
                    else:
                        est = 0.0
            gem_turns.append((s_ep, e_ep, float(est)))

    def _has_local_cg(ts_val):
        return any(a <= ts_val <= b for a, b in cg_intervals)

    conc_map = {}
    active_clusters = []
    cur_cl = None
    for idx, c in enumerate(clean_rows or []):
        is_active_tick = (not c["idle"]) and (c["pool_gaps"]["gw"] <= 300.0)
        if is_active_tick:
            if cur_cl is None or (c["ts"] - cur_cl["end"]) > 180.0:
                if cur_cl is not None:
                    active_clusters.append(cur_cl)
                cur_cl = {"start": c["ts"], "end": c["ts"], "indices": [idx]}
            else:
                cur_cl["end"] = c["ts"]
                cur_cl["indices"].append(idx)
        else:
            if cur_cl is not None:
                active_clusters.append(cur_cl)
                cur_cl = None
    if cur_cl is not None:
        active_clusters.append(cur_cl)

    def _can_bridge_clamped_plateau(prev_cl, next_cl):
        i0 = prev_cl["indices"][-1]
        i1 = next_cl["indices"][0]
        if i1 <= i0:
            return False
        plat = clean_rows[i0]["gw"]
        if clean_rows[i0].get("raw_gw", plat) <= plat + 1e-4:
            return False
        for k in range(i0 + 1, i1 + 1):
            ck = clean_rows[k]
            if ck["pool_gaps"]["gw"] > 300.0:
                return False
            if (ck.get("window_resets") or {}).get("gw"):
                return False
            if abs(ck["gw"] - plat) > 1e-4:
                return False
            if k < i1 and ck.get("raw_gw", ck["gw"]) <= plat + 1e-4:
                return False
        return True

    merged_clusters = []
    for cl in active_clusters:
        if merged_clusters and _can_bridge_clamped_plateau(merged_clusters[-1], cl):
            merged_clusters[-1]["end"] = cl["end"]
            merged_clusters[-1]["indices"].extend(cl["indices"])
        else:
            merged_clusters.append(cl)

    ratio_5h = float(five_h_ratio or 4.0)
    cluster_deficits = []
    for cl in merged_clusters:
        mon_gw = sum(clean_rows[i]["dgw"] for i in cl["indices"])
        local_gw = sum(
            est for s_ep, e_ep, est in gem_turns
            if e_ep >= (cl["start"] - 30.0) and s_ep <= (cl["end"] + 90.0)
        )
        excess = mon_gw - local_gw
        if mon_gw > 0.15 and excess > 0.15:
            for i in cl["indices"]:
                dgw_i = clean_rows[i]["dgw"]
                if dgw_i > 1e-4:
                    conc_gw = excess * (dgw_i / mon_gw)
                    conc_g5 = min(clean_rows[i]["dg5"], conc_gw * ratio_5h)
                    conc_map[i] = (conc_gw, conc_g5)
        elif (-excess) > 0.15:
            cluster_deficits.append({"start": cl["start"], "remainingDeficit": -excess})

    events = []
    for idx, c in enumerate(clean_rows or []):
        conc_gw, conc_g5 = conc_map.get(idx, (0.0, 0.0))
        has_token_corr = "dgw_idle_on" in c
        is_off_gap_gw = agy_monitor.is_offline_gap_tick(c, pool_key="gw")
        if has_token_corr:
            dgw_off = float(c.get("dgw_offline") or 0.0)
            dgw_idle_on = float(c.get("dgw_idle_on") or 0.0)
            is_off_gem = bool(dgw_off > 1e-4)
            idle_gem_gw = dgw_off if is_off_gem else dgw_idle_on
            idle_gem_g5 = (
                float(c["dg5"]) * (idle_gem_gw / float(c["dgw"]))
                if float(c.get("dgw") or 0.0) > 1e-6
                else (float(c["dg5"]) if (c["idle"] or is_off_gem) and idle_gem_gw > 1e-4 else 0.0)
            )
            is_idle_or_off_gem = is_off_gem or (
                (idle_gem_gw > 1e-4 or (idle_gem_g5 > 0.01 and not c.get("token_corrected_gw")))
                and bool(c["idle"])
            )
        else:
            is_off_gem = bool(is_off_gap_gw)
            idle_gem_gw = float(c["dgw"])
            idle_gem_g5 = float(c["dg5"])
            is_idle_or_off_gem = (c["dgw"] > 1e-4 or c["dg5"] > 0.01) and (bool(c["idle"]) or is_off_gem)

        is_conc_gem = conc_gw > 1e-4
        gem_gw_add = idle_gem_gw if is_idle_or_off_gem else conc_gw
        gem_g5_add = idle_gem_g5 if is_idle_or_off_gem else conc_g5

        # Fallback for direct callers without pre-applied `apply_local_token_correction`:
        if (
            not has_token_corr
            and is_idle_or_off_gem
            and c["idle"]
            and not is_off_gem
            and 0.98 <= c["dgw"] <= 1.05
            and 0.98 <= c["dg5"] <= 1.05
            and abs(c["dg5"] - c["dgw"]) <= 0.05
        ):
            for dcl in cluster_deficits:
                if dcl["remainingDeficit"] > 0.15 and 0.0 < (dcl["start"] - c["ts"]) <= 600.0:
                    absorbed = min(gem_gw_add, dcl["remainingDeficit"])
                    dcl["remainingDeficit"] -= absorbed
                    gem_gw_add = max(0.0, gem_gw_add - absorbed)
                    gem_g5_add = 0.0 if gem_gw_add < 0.02 else max(0.0, gem_g5_add - absorbed * ratio_5h)
                    break
            if gem_gw_add < 1e-4 and gem_g5_add < 0.01:
                is_idle_or_off_gem = False

        is_gem_ext = is_idle_or_off_gem or is_conc_gem
        is_off_cg = agy_monitor.is_offline_gap_tick(c, pool_key="cw")
        is_cg_ext = (c["dcw"] > 1e-4 or c["dc5"] > 0.01) and (
            c["idle"] or is_off_cg or not _has_local_cg(c["ts"])
        )
        cw_add = float(c["dcw"]) if is_cg_ext else 0.0
        if is_cg_ext and is_off_cg and c["dcw"] > 1e-4:
            pg_cw = float((c.get("pool_gaps") or {}).get("cw") or 0.0)
            if pg_cw > 0.0:
                cw_loc_gap = agy_usage.local_weekly_in_range(
                    ledger_rows,
                    weekly_rates,
                    float(c.get("ts") or 0.0) - pg_cw,
                    float(c.get("ts") or 0.0),
                    pool="claude_gpt",
                    rate_preset=rate_preset,
                    rate_schedules=rate_schedules,
                )
                cw_add = max(0.0, float(c["dcw"]) - max(0.0, cw_loc_gap))
                if cw_add <= 1e-4:
                    is_cg_ext = False
        if not (is_gem_ext or is_cg_ext):
            continue
        is_off = (is_idle_or_off_gem and is_off_gem) or (is_cg_ext and is_off_cg)
        events.append(
            (
                c,
                is_gem_ext,
                is_cg_ext,
                is_off,
                is_conc_gem,
                is_idle_or_off_gem and not is_off,
                gem_gw_add,
                gem_g5_add,
                conc_gw,
                cw_add,
                is_off_gem,
                is_off_cg,
            )
        )

    bursts = []
    cur = None
    for (
        c,
        is_gem,
        is_cg,
        is_off,
        is_conc,
        is_idle_on,
        gem_gw_add,
        gem_g5_add,
        conc_gw,
        cw_add,
        ev_off_gem,
        ev_off_cg,
    ) in events:
        kind = "offline" if is_off else "online"
        if (
            cur is not None
            and cur["kind"] == kind
            and not is_off
            and (c["ts"] - cur["endTs"]) <= 1200.0
        ):
            cur["endTs"] = c["ts"]
            cur["endIso"] = (c["iso"] or "")[:19].replace("T", " ")
            cur["gwDelta"] += gem_gw_add
            cur["g5Delta"] += gem_g5_add
            cur["cwDelta"] += cw_add
            cur["concurrentGwDelta"] += conc_gw
            cur["tickCount"] += 1
            if is_gem:
                cur["hasGem"] = True
            if is_cg:
                cur["hasCg"] = True
            if is_conc:
                cur["hasConcurrent"] = True
            if is_idle_on:
                cur["hasIdleOnline"] = True
        else:
            if cur is not None:
                bursts.append(cur)
            if is_off:
                pg = c.get("pool_gaps") or {}
                gaps_cand = []
                if is_gem and ev_off_gem:
                    gaps_cand.append(float(pg.get("gw") or 0.0))
                if is_cg and ev_off_cg:
                    gaps_cand.append(float(pg.get("cw") or 0.0))
                off_gap = (
                    max(gaps_cand)
                    if any(g > 0.0 for g in gaps_cand)
                    else float(c.get("gap_sec") or 0.0)
                )
                start_ts = c["ts"] - off_gap if off_gap > 0.0 else c["ts"]
            else:
                off_gap = 0.0
                start_ts = c["ts"]
            start_iso = (
                datetime.fromtimestamp(start_ts).strftime("%Y-%m-%d %H:%M:%S")
                if is_off and off_gap > 0.0
                else (c["iso"] or "")[:19].replace("T", " ")
            )
            cur = {
                "startTs": start_ts,
                "endTs": c["ts"],
                "startIso": start_iso,
                "endIso": (c["iso"] or "")[:19].replace("T", " "),
                "kind": kind,
                "hasGem": is_gem,
                "hasCg": is_cg,
                "hasConcurrent": bool(is_conc),
                "hasIdleOnline": bool(is_idle_on),
                "gwDelta": gem_gw_add,
                "g5Delta": gem_g5_add,
                "cwDelta": cw_add,
                "concurrentGwDelta": conc_gw,
                "tickCount": 1,
            }
    if cur is not None:
        bursts.append(cur)

    out = []
    for b in reversed(bursts):
        gw_val = round(b["gwDelta"], 4)
        cw_val = round(b["cwDelta"], 4)
        has_gem = bool(b["hasGem"]) and gw_val >= 0.005
        has_cg = bool(b["hasCg"]) and cw_val >= 0.005
        if not has_gem and not has_cg:
            continue
        if has_gem and has_cg:
            pool = "both"
        elif has_cg:
            pool = "claude_gpt"
        else:
            pool = "gemini"
        dur_min = max(1, int(round((b["endTs"] - b["startTs"]) / 60.0)))
        out.append(
            {
                "startIso": b["startIso"],
                "endIso": b["endIso"],
                "durationMin": dur_min,
                "kind": b["kind"],
                "pool": pool,
                "hasConcurrent": bool(b["hasConcurrent"]),
                "hasIdleOnline": bool(b["hasIdleOnline"]),
                "concurrentGwDelta": round(b["concurrentGwDelta"], 4) if has_gem else 0.0,
                "gwDelta": gw_val if has_gem else 0.0,
                "g5Delta": round(b["g5Delta"], 4) if has_gem else 0.0,
                "cwDelta": cw_val if has_cg else 0.0,
                "tickCount": b["tickCount"],
            }
        )
        if len(out) >= max_bursts:
            break
    return out


def _fmt_human_change_tag(
    r,
    c_item,
    kind,
    reset_pools=None,
    in_place_pools=None,
    duration_min=0,
    conc_gw=0.0,
    gap_sec=None,
):
    if kind == "offline":
        gs = gap_sec if gap_sec is not None else ((c_item or {}).get("gap_sec") or 0.0)
        return f"离线时({agy_monitor._fmt_gap_duration(float(gs))})"
    if kind == "reset":
        pools = list(reset_pools or [])
        suffix = " (原地)" if in_place_pools else ""
        if not pools:
            return f"额度重置{suffix}"
        key = ",".join(pools)
        exact = {
            "gw": "Gemini 周重置",
            "g5": "Gemini 5h 重置",
            "cw": "C/G 周重置",
            "c5": "C/G 5h 重置",
            "gw,cw": "C/G & Gem 周重置",
            "g5,c5": "C/G & Gem 5h 重置",
            "gw,g5": "Gemini 周/5h 重置",
            "cw,c5": "C/G 周/5h 重置",
        }
        if key in exact:
            return f"{exact[key]}{suffix}"
        short_map = {"gw": "Gem 周", "g5": "Gem 5h", "cw": "C/G 周", "c5": "C/G 5h"}
        return f"{' + '.join(short_map.get(p, p) for p in pools)} 重置{suffix}"
    dur_str = agy_monitor._fmt_gap_duration(duration_min * 60.0) if int(duration_min or 0) >= 2 else ""
    if kind == "concurrent":
        d_part = f" · {dur_str}" if dur_str else ""
        return f"并发外部{d_part} -{float(conc_gw or 0.0):.2f}%"
    idle_s = (r or {}).get("idleSec")
    if kind == "idle":
        if dur_str:
            return f"别人用了 · {dur_str}"
        if idle_s is not None:
            return f"别人用了(闲置{agy_monitor._fmt_gap_duration(float(idle_s))})"
        return "别人用了"
    if float(conc_gw or 0.0) >= 0.005:
        d_part = f" · {dur_str}" if dur_str else ""
        return f"你正在用{d_part} · 含并发 -{float(conc_gw):.2f}%"
    if dur_str:
        return f"你正在用 · {dur_str}"
    act = int((r or {}).get("localActive") or 0)
    if act > 0 or (idle_s is not None and float(idle_s) <= 65.0):
        return "你正在用"
    if idle_s is not None:
        return f"你刚用完({int(float(idle_s))}秒前)"
    return "你在使用"


def _build_recent_changes(clean_win, bursts_win, window, mon_span_days):
    """
    Build merged, starvation-free activity log entries for Trends & Split.
    - Never drops window resets on offline-gap ticks.
    - Merges consecutive idle runs (gap <= 20m) and active runs (gap <= 15m).
    - Suppresses sub-display (-0.00%) idle runs (< 0.005%).
    - Annotates active runs overlapping concurrent external bursts from `bursts_win`.
    - Guarantees retention of recent resets and external events alongside recent all-events.
    """
    clean_list = list(clean_win or [])
    events = []
    open_run = None
    seq_counter = 0

    def _next_seq():
        nonlocal seq_counter
        seq_counter += 1
        return seq_counter

    def _iso19(s):
        return (s or "")[:19].replace("T", " ")

    def _flush_open_run():
        nonlocal open_run
        if open_run is None:
            return
        k = open_run["kind"]
        if k == "idle":
            keep = (open_run["dgw"] >= 0.005 or open_run["dcw"] >= 0.005)
        else:
            keep = (open_run["dgw"] >= 0.0005 or open_run["dcw"] >= 0.0005)
        if keep:
            events.append(open_run)
        open_run = None

    for idx, c in enumerate(clean_list):
        prev_c = clean_list[idx - 1] if idx > 0 else None
        r = c.get("orig_row") or {}
        ts = float(c.get("ts") or 0.0)
        iso = _iso19(r.get("iso") or c.get("iso"))

        win_rst = c.get("window_resets") or {}
        inp_rst = c.get("in_place_resets") or {}
        reset_pools = [pk for pk in ("gw", "g5", "cw", "c5") if win_rst.get(pk)]
        in_place_pools = [pk for pk in reset_pools if inp_rst.get(pk)]
        is_rst = bool(reset_pools)

        off_gw = agy_monitor.is_offline_gap_tick(c, pool_key="gw")
        off_cw = agy_monitor.is_offline_gap_tick(c, pool_key="cw")

        has_tok_split = ("dgw_active" in c and "dgw_idle_on" in c and "dgw_offline" in c)
        if has_tok_split:
            dgw_active = max(0.0, float(c.get("dgw_active") or 0.0))
            dgw_idle_on = max(0.0, float(c.get("dgw_idle_on") or 0.0))
            dgw_offline = max(0.0, float(c.get("dgw_offline") or 0.0))
        else:
            dgw_val = max(0.0, float(c.get("dgw") or 0.0))
            if off_gw:
                dgw_offline, dgw_idle_on, dgw_active = dgw_val, 0.0, 0.0
            elif bool(c.get("idle")):
                dgw_offline, dgw_idle_on, dgw_active = 0.0, dgw_val, 0.0
            else:
                dgw_offline, dgw_idle_on, dgw_active = 0.0, 0.0, dgw_val

        dcw_val = max(0.0, float(c.get("dcw") or 0.0))
        dcw_offline = dcw_val if off_cw else 0.0
        dcw_online = 0.0 if off_cw else dcw_val

        has_off_gw = off_gw and dgw_offline >= 0.005
        has_off_cw = off_cw and dcw_offline >= 0.005
        is_off_event = has_off_gw or has_off_cw

        # Any reset or offline gap breaks open active/idle runs
        if is_rst or off_gw or off_cw:
            _flush_open_run()

        # 1) Reset event (never swallowed by offline_gap)
        if is_rst:
            prev_gw = round(float(prev_c["gw"]), 4) if prev_c is not None else None
            prev_cw = round(float(prev_c["cw"]), 4) if prev_c is not None else None
            events.append(
                {
                    "_startTs": ts,
                    "_endTs": ts,
                    "_seq": _next_seq(),
                    "_lastRow": r,
                    "_lastC": c,
                    "iso": iso,
                    "startIso": iso,
                    "endIso": iso,
                    "durationMin": 0,
                    "tickCount": 1,
                    "g5": float(c.get("g5") or 0.0),
                    "dg5": 0.0,
                    "gw": float(c.get("gw") or 0.0),
                    "dgw": 0.0,
                    "cw": float(c.get("cw") or 0.0),
                    "dcw": 0.0,
                    "rawDg5": float(r.get("dg5") or 0.0),
                    "rawDgw": float(r.get("dgw") or 0.0),
                    "idleSec": r.get("idleSec"),
                    "gapSec": c.get("gap_sec"),
                    "localActive": int(r.get("localActive") or 0),
                    "tag": agy_monitor.fmt_idle_tag(r),
                    "kind": "reset",
                    "resetPools": reset_pools,
                    "inPlacePools": in_place_pools,
                    "prevGw": prev_gw,
                    "prevCw": prev_cw,
                    "hasConcurrent": False,
                    "concurrentGwDelta": 0.0,
                }
            )

        # 2) Offline external consumption event
        if is_off_event:
            pg = c.get("pool_gaps") or {}
            gaps_cand = []
            if has_off_gw:
                gaps_cand.append(float(pg.get("gw") or 0.0))
            if has_off_cw:
                gaps_cand.append(float(pg.get("cw") or 0.0))
            off_gap = (
                max(gaps_cand)
                if any(g > 0.0 for g in gaps_cand)
                else float(c.get("gap_sec") or 0.0)
            )
            start_ts = ts - off_gap if off_gap > 0.0 else ts
            start_iso = (
                datetime.fromtimestamp(start_ts).strftime("%Y-%m-%d %H:%M:%S")
                if off_gap > 0.0
                else iso
            )
            dur_min = max(1, int(round(off_gap / 60.0))) if off_gap > 0.0 else 1
            events.append(
                {
                    "_startTs": start_ts,
                    "_endTs": ts,
                    "_seq": _next_seq(),
                    "_lastRow": r,
                    "_lastC": c,
                    "iso": iso,
                    "startIso": start_iso,
                    "endIso": iso,
                    "durationMin": dur_min,
                    "tickCount": 1,
                    "g5": float(c.get("g5") or 0.0),
                    "dg5": float(c.get("dg5") or 0.0) if has_off_gw else 0.0,
                    "gw": float(c.get("gw") or 0.0),
                    "dgw": dgw_offline if has_off_gw else 0.0,
                    "cw": float(c.get("cw") or 0.0),
                    "dcw": dcw_offline if has_off_cw else 0.0,
                    "rawDg5": float(r.get("dg5") or 0.0),
                    "rawDgw": float(r.get("dgw") or 0.0),
                    "idleSec": r.get("idleSec"),
                    "gapSec": round(off_gap, 1),
                    "localActive": int(r.get("localActive") or 0),
                    "tag": agy_monitor.fmt_idle_tag(r),
                    "kind": "offline",
                    "resetPools": [],
                    "inPlacePools": [],
                    "prevGw": None,
                    "prevCw": None,
                    "hasConcurrent": False,
                    "concurrentGwDelta": 0.0,
                }
            )

        # 3) Online consumption (active or idle)
        run_kind = None
        add_dgw = 0.0
        add_dcw = 0.0
        is_idle_tick = bool(c.get("idle"))
        if dgw_idle_on >= 0.005 or (dgw_idle_on > 1e-4 and dgw_active <= 1e-4):
            run_kind = "idle"
            add_dgw = dgw_idle_on
            add_dcw = dcw_online if is_idle_tick else 0.0
        elif dgw_active > 1e-4:
            run_kind = "active"
            add_dgw = dgw_active
            add_dcw = dcw_online
        elif dcw_online > 1e-4:
            run_kind = "idle" if is_idle_tick else "active"
            add_dgw = 0.0
            add_dcw = dcw_online

        if run_kind is None:
            continue

        merge_limit = 1200.0 if run_kind == "idle" else 900.0
        if (
            open_run is not None
            and open_run["kind"] == run_kind
            and (ts - open_run["_endTs"]) <= merge_limit
        ):
            open_run["_endTs"] = ts
            open_run["_lastRow"] = r
            open_run["_lastC"] = c
            open_run["iso"] = iso
            open_run["endIso"] = iso
            open_run["tickCount"] += 1
            open_run["g5"] = float(c.get("g5") or 0.0)
            open_run["gw"] = float(c.get("gw") or 0.0)
            open_run["cw"] = float(c.get("cw") or 0.0)
            open_run["dg5"] += float(c.get("dg5") or 0.0)
            open_run["dgw"] += add_dgw
            open_run["dcw"] += add_dcw
            open_run["rawDg5"] += float(r.get("dg5") or 0.0)
            open_run["rawDgw"] += float(r.get("dgw") or 0.0)
            open_run["idleSec"] = r.get("idleSec")
            open_run["gapSec"] = c.get("gap_sec")
            open_run["localActive"] = max(open_run["localActive"], int(r.get("localActive") or 0))
            open_run["tag"] = agy_monitor.fmt_idle_tag(r)
        else:
            _flush_open_run()
            open_run = {
                "_startTs": ts,
                "_endTs": ts,
                "_seq": _next_seq(),
                "_lastRow": r,
                "_lastC": c,
                "iso": iso,
                "startIso": iso,
                "endIso": iso,
                "durationMin": 1,
                "tickCount": 1,
                "g5": float(c.get("g5") or 0.0),
                "dg5": float(c.get("dg5") or 0.0),
                "gw": float(c.get("gw") or 0.0),
                "dgw": add_dgw,
                "cw": float(c.get("cw") or 0.0),
                "dcw": add_dcw,
                "rawDg5": float(r.get("dg5") or 0.0),
                "rawDgw": float(r.get("dgw") or 0.0),
                "idleSec": r.get("idleSec"),
                "gapSec": c.get("gap_sec"),
                "localActive": int(r.get("localActive") or 0),
                "tag": agy_monitor.fmt_idle_tag(r),
                "kind": run_kind,
                "resetPools": [],
                "inPlacePools": [],
                "prevGw": None,
                "prevCw": None,
                "hasConcurrent": False,
                "concurrentGwDelta": 0.0,
            }

    _flush_open_run()

    # 4) Annotate overlapping active runs with concurrent external bursts from `bursts_win`
    added_fallback_conc = False
    for b in bursts_win or []:
        if not b.get("hasConcurrent"):
            continue
        b_conc = float(b.get("concurrentGwDelta") or 0.0)
        if b_conc < 0.005:
            continue
        s_dt = parse_local_naive(b.get("startIso") or "")
        e_dt = parse_local_naive(b.get("endIso") or "")
        if s_dt is None or e_dt is None:
            continue
        b_start = s_dt.timestamp()
        b_end = e_dt.timestamp()
        overlapping = [
            ev for ev in events
            if ev["kind"] == "active"
            and ev["_endTs"] >= (b_start - 1.5)
            and ev["_startTs"] <= (b_end + 1.5)
        ]
        if overlapping:
            tot_dgw = sum(max(0.0, float(ev["dgw"])) for ev in overlapping)
            if tot_dgw > 1e-6:
                for ev in overlapping:
                    share = b_conc * (float(ev["dgw"]) / tot_dgw) if len(overlapping) > 1 else b_conc
                    new_conc = min(float(ev["dgw"]), float(ev.get("concurrentGwDelta") or 0.0) + share)
                    ev["concurrentGwDelta"] = new_conc
        else:
            # Fallback if concurrent burst did not overlap any emitted active run
            ref_c = None
            for c_item in clean_list:
                if float(c_item.get("ts") or 0.0) <= b_end + 1.5:
                    ref_c = c_item
                else:
                    break
            if ref_c is None and clean_list:
                ref_c = clean_list[0]
            ref_r = (ref_c or {}).get("orig_row") or {}
            end_iso = _iso19(b.get("endIso") or "")
            start_iso = _iso19(b.get("startIso") or end_iso)
            events.append(
                {
                    "_startTs": b_start,
                    "_endTs": b_end,
                    "_seq": _next_seq(),
                    "_lastRow": ref_r,
                    "_lastC": ref_c,
                    "iso": end_iso,
                    "startIso": start_iso,
                    "endIso": end_iso,
                    "durationMin": max(1, int(b.get("durationMin") or 1)),
                    "tickCount": max(1, int(b.get("tickCount") or 1)),
                    "g5": float((ref_c or {}).get("g5") or 0.0),
                    "dg5": float(b.get("g5Delta") or 0.0),
                    "gw": float((ref_c or {}).get("gw") or 0.0),
                    "dgw": b_conc,
                    "cw": float((ref_c or {}).get("cw") or 0.0),
                    "dcw": float(b.get("cwDelta") or 0.0),
                    "rawDg5": 0.0,
                    "rawDgw": 0.0,
                    "idleSec": ref_r.get("idleSec"),
                    "gapSec": (ref_c or {}).get("gap_sec"),
                    "localActive": int(ref_r.get("localActive") or 0),
                    "tag": agy_monitor.fmt_idle_tag(ref_r),
                    "kind": "concurrent",
                    "resetPools": [],
                    "inPlacePools": [],
                    "prevGw": None,
                    "prevCw": None,
                    "hasConcurrent": True,
                    "concurrentGwDelta": b_conc,
                }
            )
            added_fallback_conc = True

    if added_fallback_conc:
        events.sort(key=lambda e: (e["_endTs"], e["_seq"]))

    # Finalize durations, rounding, concurrent flags, and human tags
    for ev in events:
        if ev["kind"] in ("active", "idle"):
            span_s = max(0.0, float(ev["_endTs"]) - float(ev["_startTs"]))
            ev["durationMin"] = max(1, int(round(span_s / 60.0))) if span_s >= 30.0 else 1
        conc_v = round(float(ev.get("concurrentGwDelta") or 0.0), 4)
        if conc_v >= 0.005:
            ev["hasConcurrent"] = True
            ev["concurrentGwDelta"] = conc_v
        else:
            ev["hasConcurrent"] = False
            ev["concurrentGwDelta"] = 0.0
        ev["g5"] = round(float(ev["g5"]), 4)
        ev["dg5"] = round(float(ev["dg5"]), 4)
        ev["gw"] = round(float(ev["gw"]), 4)
        ev["dgw"] = round(float(ev["dgw"]), 4)
        ev["cw"] = round(float(ev["cw"]), 4)
        ev["dcw"] = round(float(ev["dcw"]), 4)
        ev["rawDg5"] = round(float(ev["rawDg5"]), 4)
        ev["rawDgw"] = round(float(ev["rawDgw"]), 4)
        ev["tagHuman"] = _fmt_human_change_tag(
            ev["_lastRow"],
            ev["_lastC"],
            ev["kind"],
            reset_pools=ev["resetPools"],
            in_place_pools=ev["inPlacePools"],
            duration_min=ev["durationMin"],
            conc_gw=ev["concurrentGwDelta"],
            gap_sec=ev.get("gapSec"),
        )

    # 5) Per-category guaranteed retention (no starvation of External or Resets!)
    n_ev = len(events)
    all_cap = 160 if (window in ("30d", "all") or mon_span_days > 7.5) else 120
    keep_idx = set(range(max(0, n_ev - all_cap), n_ev))
    rst_indices = [i for i, e in enumerate(events) if e["kind"] == "reset"]
    keep_idx.update(rst_indices[-80:])
    ext_indices = [
        i for i, e in enumerate(events)
        if e["kind"] in ("idle", "offline", "concurrent") or e.get("hasConcurrent")
    ]
    keep_idx.update(ext_indices[-80:])

    out = []
    for i in sorted(keep_idx, reverse=True):
        ev = events[i]
        out.append({k: v for k, v in ev.items() if not k.startswith("_")})
    return out


def _order_pool_keys(keys):
    seen = set()
    ordered = []
    for k in CANONICAL_POOL_ORDER:
        if k in keys and k not in seen:
            ordered.append(k)
            seen.add(k)
    for k in sorted(keys):
        if k not in seen:
            ordered.append(k)
            seen.add(k)
    return ordered


def _build_historical_snap(mon_rows, ledger_rows, acct_info):
    """Synthesize last-recorded quota snapshot for a historical (non-active) account."""
    acct_info = acct_info or {}
    last_mon = None
    for r in reversed(mon_rows or []):
        if isinstance(r, dict) and r.get("ok") and agy_monitor.is_valid_ok_record(r):
            last_mon = r
            break
    if last_mon is not None:
        if last_mon.get("billingMode") == "paygo":
            return {
                "source": "historical_account",
                "billingMode": "paygo",
                "plan": str(last_mon.get("plan") or acct_info.get("plan") or ""),
                "planName": str(acct_info.get("planName") or ""),
                "accountId": str(acct_info.get("accountId") or row_account_id(last_mon)),
                "accountLabel": str(acct_info.get("label") or ""),
                "pools": {},
                "poolOrder": [],
            }
        resets = last_mon.get("resets") or {}
        pools = {}
        mapping = (
            ("gemini_5h", "g5", "gemini-5h", "gemini", "5h"),
            ("gemini_weekly", "gw", "gemini-weekly", "gemini", "weekly"),
            ("claude_gpt_5h", "c5", "3p-5h", "claude_gpt", "5h"),
            ("claude_gpt_weekly", "cw", "3p-weekly", "claude_gpt", "weekly"),
        )
        for pkey, mkey, bid, fam, cad in mapping:
            val = round(max(0.0, min(100.0, float(last_mon.get(mkey) or 0.0))), 6)
            pools[pkey] = {
                "bucketId": bid,
                "family": fam,
                "cadence": cad,
                "usedPercent": val,
                "remainingPercent": round(max(0.0, 100.0 - val), 6),
                "resetsAt": str(resets.get(mkey) or ""),
                "description": "",
                "disabled": False,
            }
        for ek, ev in (last_mon.get("extraPools") or {}).items():
            if isinstance(ev, dict) and ev.get("used") is not None:
                val = round(max(0.0, min(100.0, float(ev.get("used") or 0.0))), 6)
                pools[ek] = {
                    "bucketId": ek,
                    "family": "other",
                    "cadence": "other",
                    "usedPercent": val,
                    "remainingPercent": round(max(0.0, 100.0 - val), 6),
                    "resetsAt": str(ev.get("resetsAt") or ""),
                    "description": "",
                    "disabled": False,
                }
        return {
            "source": "historical_account",
            "billingMode": "subscription",
            "plan": str(last_mon.get("plan") or acct_info.get("plan") or ""),
            "planName": str(acct_info.get("planName") or ""),
            "accountId": str(acct_info.get("accountId") or row_account_id(last_mon)),
            "accountLabel": str(acct_info.get("label") or ""),
            "updatedAt": str(last_mon.get("iso") or ""),
            "pools": pools,
            "poolOrder": _order_pool_keys(pools.keys()),
        }

    for r in reversed(ledger_rows or []):
        rp = r.get("pools") or {}
        if not rp:
            continue
        pools = {}
        for pkey in ("gemini_5h", "gemini_weekly", "claude_gpt_5h", "claude_gpt_weekly"):
            pv = rp.get(pkey)
            if isinstance(pv, dict) and pv.get("end") is not None:
                val = round(max(0.0, min(100.0, float(pv["end"]))), 6)
                pools[pkey] = {
                    "bucketId": pkey,
                    "family": "claude_gpt" if "claude" in pkey else "gemini",
                    "cadence": "5h" if "5h" in pkey else "weekly",
                    "usedPercent": val,
                    "remainingPercent": round(max(0.0, 100.0 - val), 6),
                    "resetsAt": str(pv.get("resetsAt") or ""),
                    "description": "",
                    "disabled": False,
                }
        if pools:
            return {
                "source": "historical_account",
                "billingMode": str(r.get("billingMode") or acct_info.get("billingMode") or "subscription"),
                "plan": str(r.get("plan") or acct_info.get("plan") or ""),
                "planName": str(r.get("planName") or acct_info.get("planName") or ""),
                "accountId": str(acct_info.get("accountId") or row_account_id(r)),
                "accountLabel": str(acct_info.get("label") or ""),
                "updatedAt": str(r.get("endIso") or ""),
                "pools": pools,
                "poolOrder": _order_pool_keys(pools.keys()),
            }

    return {
        "source": "historical_account",
        "billingMode": str(acct_info.get("billingMode") or "offline"),
        "plan": str(acct_info.get("plan") or ""),
        "planName": str(acct_info.get("planName") or ""),
        "accountId": str(acct_info.get("accountId") or ""),
        "accountLabel": str(acct_info.get("label") or ""),
        "pools": {},
        "poolOrder": [],
    }


def _sanitize_live_snap_against_clean(live_snap, clean_rows):
    """Replace stale pre-reset replica readings in live_snap with monotonic cleaned values."""
    if not isinstance(live_snap, dict) or not live_snap.get("pools") or not clean_rows:
        return live_snap
    core_map = (
        ("gemini_5h", "g5"),
        ("gemini_weekly", "gw"),
        ("claude_gpt_5h", "c5"),
        ("claude_gpt_weekly", "cw"),
    )
    latest_c = clean_rows[-1]
    live_aid = str(live_snap.get("accountId") or "").strip()
    clean_aid = str(latest_c.get("accountId") or "").strip()
    if live_aid and clean_aid and live_aid != clean_aid:
        return live_snap
    clean_resets = latest_c.get("resets") or {}
    latest_ts = float(latest_c.get("ts") or 0.0)
    is_latest_fresh = latest_ts > 0.0 and (time.time() - latest_ts) <= 180.0
    raw_pools = live_snap.get("pools") or {}
    new_pools = dict(raw_pools)
    changed = False

    for live_k, pk in core_map:
        lp = raw_pools.get(live_k)
        if not isinstance(lp, dict):
            continue
        win_conf = latest_c.get("window_confirmed")
        if isinstance(win_conf, dict) and win_conf.get(pk) is False:
            continue
        clean_res_s = str(clean_resets.get(pk) or "")
        clean_ep = parse_iso_epoch(clean_res_s) if clean_res_s else None
        live_res_s = str(lp.get("resetsAt") or "")
        live_ep = parse_iso_epoch(live_res_s) if live_res_s else None
        clean_v = float(latest_c.get(pk) or 0.0)
        live_v = float(lp.get("usedPercent") or 0.0) if lp.get("usedPercent") is not None else None

        is_stale = False
        if live_ep is not None and clean_ep is not None and live_ep < clean_ep - 120.0:
            is_stale = True
        elif (not clean_res_s) and clean_v < 1.0 and live_ep is not None and live_v is not None and live_v > 3.0:
            is_stale = True
        elif (
            is_latest_fresh
            and isinstance(win_conf, dict)
            and win_conf.get(pk) is True
            and live_ep is not None
            and clean_ep is not None
            and abs(live_ep - clean_ep) <= 120.0
            and live_v is not None
        ):
            rst_idx = None
            for back_i in range(len(clean_rows) - 1, 0, -1):
                if (clean_rows[back_i].get("window_resets") or {}).get(pk):
                    rst_idx = back_i
                    break
            if rst_idx is not None and (clean_rows[rst_idx].get("in_place_resets") or {}).get(pk):
                pre_v = float(clean_rows[rst_idx - 1].get(pk) or 0.0)
                if pre_v > 0.0 and live_v >= max(clean_v + 15.0, pre_v - 5.0):
                    is_stale = True

        if is_stale:
            upd = dict(lp)
            upd["usedPercent"] = round(clean_v, 6)
            upd["resetsAt"] = clean_res_s
            upd["staleReplicaFiltered"] = True
            new_pools[live_k] = upd
            changed = True

    if not changed:
        return live_snap
    out = dict(live_snap)
    out["pools"] = new_pools
    return out


def _format_live_pools_out(snap):
    """Format raw live/historical pool dict into UI-ready `(pool_order, pools_out)`."""
    pools_out = {}
    live_pools = (snap or {}).get("pools") or {}
    raw_order = (snap or {}).get("poolOrder") or list(live_pools.keys())
    pool_order = _order_pool_keys(raw_order)
    for key in pool_order:
        p = live_pools.get(key)
        if not isinstance(p, dict) or p.get("usedPercent") is None:
            continue
        used = round(float(p["usedPercent"]), 4)
        rem = round(max(0.0, 100.0 - used), 4)
        label = DEFAULT_POOL_LABELS.get(key) or p.get("groupLabel") or p.get("bucketId") or key
        pools_out[key] = {
            "key": key,
            "label": label,
            "bucketId": p.get("bucketId") or key,
            "family": p.get("family") or "other",
            "cadence": p.get("cadence") or "other",
            "used": used,
            "remaining": rem,
            "resetsAt": p.get("resetsAt") or "",
            "resetShort": _fmt_reset_short(p.get("resetsAt")),
            "description": p.get("description") or "",
            "disabled": bool(p.get("disabled")),
        }
    pool_order = [k for k in pool_order if k in pools_out]
    return pool_order, pools_out


def _get_ui_version():
    try:
        return str(int(os.stat(os.path.join(SRC_DIR, "dashboard_ui.py")).st_mtime))
    except OSError:
        return ""


def _store_overview_cache(selected_aid, viewing_live_account, legacy_alias, full_payload):
    """Cache the lightweight overview slice from a full dashboard build."""
    if not isinstance(full_payload, dict) or not full_payload.get("ok"):
        return
    mon = full_payload.get("monitor") or {}
    overview_slice = {
        "ok": True,
        "partial": False,
        "fromCache": True,
        "uiVersion": full_payload.get("uiVersion") or "",
        "generatedAt": full_payload.get("generatedAt") or "",
        "hookEnabled": bool(full_payload.get("hookEnabled")),
        "ratePreset": full_payload.get("ratePreset") or "none",
        "account": full_payload.get("account") or {},
        "live": full_payload.get("live") or {},
        "periods": full_payload.get("periods") or {},
        "reconciliation": full_payload.get("reconciliation") or {},
        "liveOverlay": full_payload.get("liveOverlay") or {},
        "monitor": {
            "externalBursts24h": mon.get("externalBursts24h") or [],
            "externalBursts7d": mon.get("externalBursts7d") or [],
        },
    }
    entry = {
        "payload": overview_slice,
        "cachedAtTs": time.time(),
        "selectedId": str(selected_aid or ""),
        "activeId": str((full_payload.get("account") or {}).get("activeId") or ""),
    }
    aid_key = str(selected_aid or "").strip()
    leg_key = str(legacy_alias or "").strip()
    with _DATA_CACHE_LOCK:
        if len(_OVERVIEW_SNAP_CACHE) >= _MAX_OVERVIEW_CACHE_ENTRIES:
            try:
                _OVERVIEW_SNAP_CACHE.pop(next(iter(_OVERVIEW_SNAP_CACHE)))
            except StopIteration:
                pass
        _OVERVIEW_SNAP_CACHE[(aid_key, leg_key)] = entry
        if viewing_live_account:
            _OVERVIEW_SNAP_CACHE[("__auto__", leg_key)] = entry


def _build_quick_accounts_from_registry(live_snap_hint=None, accounts_path=ACCOUNTS_PATH):
    """Fast O(1) account list built strictly from `accounts.json` + optional live snapshot."""
    reg = load_accounts_registry(path=accounts_path)
    reg_accounts = reg.get("accounts") or {}
    live_aid = str((live_snap_hint or {}).get("accountId") or "").strip()
    items = []
    seen = set()
    for aid, info in reg_accounts.items():
        if not isinstance(info, dict):
            continue
        aid_s = str(aid or "").strip()
        if not aid_s or aid_s == UNKNOWN_ACCOUNT_ID:
            continue
        seen.add(aid_s)
        is_live = bool(live_aid and aid_s == live_aid)
        items.append(
            {
                "accountId": aid_s,
                "label": str(info.get("label") or aid_s),
                "plan": str(info.get("plan") or ""),
                "planName": str(info.get("planName") or ""),
                "billingMode": str(info.get("billingMode") or ""),
                "isLive": is_live,
                "isLegacy": (aid_s == LEGACY_ACCOUNT_ID),
                "lastSeenTs": float(info.get("lastSeenTs") or 0.0),
                "lastSeenIso": str(info.get("lastSeenIso") or ""),
                "monitorTicks": 0,
                "ledgerTurns": 0,
            }
        )
    if live_aid and live_aid not in seen:
        now_ts = time.time()
        items.append(
            {
                "accountId": live_aid,
                "label": str((live_snap_hint or {}).get("accountLabel") or live_aid),
                "plan": str((live_snap_hint or {}).get("plan") or ""),
                "planName": str((live_snap_hint or {}).get("planName") or ""),
                "billingMode": str((live_snap_hint or {}).get("billingMode") or ""),
                "isLive": True,
                "isLegacy": False,
                "lastSeenTs": now_ts,
                "lastSeenIso": datetime.fromtimestamp(now_ts).astimezone().isoformat(timespec="seconds"),
                "monitorTicks": 0,
                "ledgerTurns": 0,
            }
        )
    items.sort(
        key=lambda x: (
            0 if x["isLive"] else (2 if x["isLegacy"] else 1),
            -float(x["lastSeenTs"] or 0.0),
            x["accountId"],
        )
    )
    return reg, items


def build_overview_fast_payload(account_id=None, live_snap_hint=None, max_cache_age_sec=180.0):
    """
    Ultra-fast overview endpoint (<5ms on warm cache, <15ms on cold start).
    - Warm hit: returns cached complete Overview (remaining pools, weekly attribution, bursts, ledger summary).
    - Cold fallback: reads only `accounts.json` + O(1) tail seek of `monitor.jsonl` (zero full-file scan or RPC)
      so the UI can immediately paint Remaining Quota cards while `/api/dashboard` hydrates in background.
    """
    req = str(account_id or "auto").strip() or "auto"
    legacy_alias = get_legacy_account_alias(path=ACCOUNTS_PATH)
    live_aid = str((live_snap_hint or {}).get("accountId") or "").strip()

    lookup_keys = []
    if req.lower() == "auto":
        if live_aid:
            lookup_keys.append((live_aid, legacy_alias))
        lookup_keys.append(("__auto__", legacy_alias))
    else:
        resolved_req = legacy_alias if (req.lower() == LEGACY_ACCOUNT_ID and legacy_alias) else req
        lookup_keys.append((resolved_req, legacy_alias))

    now_ts = time.time()
    cached_entry = None
    with _DATA_CACHE_LOCK:
        for k in lookup_keys:
            ent = _OVERVIEW_SNAP_CACHE.get(k)
            if ent is not None and (now_ts - float(ent.get("cachedAtTs") or 0.0)) <= float(max_cache_age_sec):
                # Guard against stale auto-cache after an account switch
                if req.lower() == "auto" and live_aid and ent.get("selectedId") and ent.get("selectedId") != live_aid:
                    continue
                cached_entry = ent
                break

    if cached_entry is not None:
        out = dict(cached_entry["payload"])
        out["fromCache"] = True
        out["partial"] = False
        # Overlay fresher live water levels if sidecar just ticked for this same account
        acct_out = out.get("account") or {}
        if (
            live_snap_hint
            and live_snap_hint.get("pools")
            and acct_out.get("isViewingActive") is not False
            and (not live_aid or live_aid == acct_out.get("selectedId"))
        ):
            pool_order, pools_out = _format_live_pools_out(live_snap_hint)
            if pools_out:
                live_copy = dict(out.get("live") or {})
                live_copy["poolOrder"] = pool_order
                live_copy["pools"] = pools_out
                if live_snap_hint.get("updatedAt"):
                    live_copy["updatedAt"] = live_snap_hint["updatedAt"]
                out["live"] = live_copy
        return out

    # Cold fast path: O(1) accounts.json + O(1) monitor.jsonl tail seek (no heavy scans, no RPC)
    now = datetime.now()
    reg, accounts_list = _build_quick_accounts_from_registry(
        live_snap_hint=live_snap_hint, accounts_path=ACCOUNTS_PATH
    )
    selected_aid = ""
    if req.lower() != "auto":
        req_low = req.lower()
        for a in accounts_list:
            if a["accountId"] == req or a["accountId"].lower() == req_low:
                selected_aid = a["accountId"]
                break
        if not selected_aid and req_low == LEGACY_ACCOUNT_ID:
            selected_aid = legacy_alias or LEGACY_ACCOUNT_ID
        if not selected_aid:
            for a in accounts_list:
                if a["accountId"].lower().startswith(req_low):
                    selected_aid = a["accountId"]
                    break
        if not selected_aid:
            selected_aid = req
    else:
        if live_aid:
            selected_aid = live_aid
        elif reg.get("lastActiveAccountId"):
            selected_aid = str(reg["lastActiveAccountId"])
        elif accounts_list:
            selected_aid = accounts_list[0]["accountId"]

    selected_acct = next((a for a in accounts_list if a["accountId"] == selected_aid), {})
    active_aid = live_aid or str(reg.get("lastActiveAccountId") or "") or selected_aid
    viewing_live_account = (not active_aid) or (selected_aid == active_aid)

    quick_snap = None
    if viewing_live_account and live_snap_hint and (live_snap_hint.get("pools") or live_snap_hint.get("billingMode") == "paygo"):
        quick_snap = live_snap_hint
    else:
        last_mon = agy_monitor.read_last_ok_record(
            monitor_log=MONITOR_LOG, account_id=(selected_aid or None)
        )
        if last_mon is not None:
            quick_snap = _build_historical_snap([last_mon], [], selected_acct)
            if viewing_live_account:
                quick_snap["source"] = "cached_monitor"
                if not selected_aid and last_mon.get("accountId"):
                    selected_aid = row_account_id(last_mon, legacy_alias=legacy_alias)

    pool_order, pools_out = _format_live_pools_out(quick_snap)
    selected_plan = str((quick_snap or {}).get("plan") or selected_acct.get("plan") or "")
    selected_plan_name = str((quick_snap or {}).get("planName") or selected_acct.get("planName") or "")
    selected_label = str(
        selected_acct.get("label")
        or (quick_snap or {}).get("accountLabel")
        or ("Legacy" if selected_aid == LEGACY_ACCOUNT_ID else selected_aid)
    )
    billing_mode = (quick_snap or {}).get("billingMode") or ("subscription" if pools_out else "offline")
    rate_preset = agy_usage.get_rate_preset(
        account_id=selected_aid, plan=selected_plan, plan_name=selected_plan_name
    )

    return {
        "ok": True,
        "partial": True,
        "fromCache": True,
        "uiVersion": _get_ui_version(),
        "generatedAt": now.strftime("%Y-%m-%d %H:%M:%S"),
        "hookEnabled": agy_usage.get_hook_enabled(HOOKS_JSON_PATH),
        "ratePreset": rate_preset,
        "account": {
            "selectedId": selected_aid,
            "requestedId": req,
            "activeId": active_aid,
            "isViewingActive": viewing_live_account,
            "label": selected_label,
            "plan": selected_plan,
            "planName": selected_plan_name,
            "billingMode": billing_mode,
            "lastSeenIso": str(selected_acct.get("lastSeenIso") or (quick_snap or {}).get("updatedAt") or ""),
            "legacyAccountId": legacy_alias,
            "hasUnclaimedLegacy": any(bool(a.get("isLegacy")) for a in accounts_list),
            "accounts": accounts_list,
        },
        "live": {
            "source": (quick_snap or {}).get("source") or "offline",
            "billingMode": billing_mode,
            "plan": selected_plan,
            "planName": selected_plan_name,
            "updatedAt": (quick_snap or {}).get("updatedAt") or str(selected_acct.get("lastSeenIso") or ""),
            "ms": 0,
            "poolOrder": pool_order,
            "pools": pools_out,
        },
    }


def warm_overview_cache(live_snap=None, account_id=None):
    """
    Fail-open background cache warmer invoked by the Sidecar ticker after each 60s tick.
    Keeps L1 timelines, calibration, token correction, and Overview snapshot hot in memory.
    """
    try:
        build_dashboard_payload(
            window="24h",
            recent_n=25,
            live=(live_snap is None),
            live_snap_override=live_snap,
            account_id=account_id,
        )
        return True
    except Exception:
        return False


def build_dashboard_payload(
    window="24h",
    recent_n=25,
    live=True,
    since_ts=None,
    until_ts=None,
    ledger_window="all",
    ledger_since_ts=None,
    ledger_until_ts=None,
    account_id=None,
    live_snap_override=None,
):
    """Build complete JSON payload for the Extensions sidebar dashboard."""
    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    app_ver_info = detect_antigravity_app_version()

    live_snap = None
    live_ms = 0
    if live_snap_override is not None:
        live_snap = live_snap_override
        live_ms = 0
    elif live:
        live_snap, live_ms = fetch_quota_best(timeout_sec=5.0)
        if live_snap:
            with _DATA_CACHE_LOCK:
                _LAST_LIVE_SNAP["snap"] = live_snap
                _LAST_LIVE_SNAP["ts"] = time.time()
        if live_snap and live_snap.get("accountId"):
            record_account_seen(
                live_snap["accountId"],
                account_label=live_snap.get("accountLabel") or "",
                plan=live_snap.get("plan") or "",
                plan_name=live_snap.get("planName") or "",
                billing_mode=live_snap.get("billingMode") or "",
            )

    mon_all_raw = _load_monitor_rows_cached(MONITOR_LOG)
    ledger_all_raw = agy_usage.load_raw_ledger_cached(LEDGER_PATH)
    if live_snap and live_snap.get("accountId"):
        claimed = maybe_auto_claim_legacy_account(
            live_snap["accountId"],
            live_snap.get("pools") or {},
            plan=live_snap.get("plan") or "",
            plan_name=live_snap.get("planName") or "",
            mon_rows=mon_all_raw,
            ledger_rows=ledger_all_raw,
            accounts_path=ACCOUNTS_PATH,
        )
        if claimed:
            _clear_caches()
            mon_all_raw = _load_monitor_rows_cached(MONITOR_LOG)
            ledger_all_raw = agy_usage.load_raw_ledger_cached(LEDGER_PATH)
    accounts_list = agy_usage.discover_accounts(
        mon_rows=mon_all_raw, ledger_rows=ledger_all_raw, live_snap=live_snap
    )
    req_acct_str = str(account_id or "auto").strip() or "auto"
    selected_aid = agy_usage.resolve_active_account_id(
        requested_account_id=account_id,
        mon_rows=mon_all_raw,
        ledger_rows=ledger_all_raw,
        live_snap=live_snap,
        accounts=accounts_list,
    )
    selected_acct = next((a for a in accounts_list if a["accountId"] == selected_aid), {})
    selected_plan = str(selected_acct.get("plan") or "")
    selected_plan_name = str(selected_acct.get("planName") or "")
    selected_label = str(
        selected_acct.get("label")
        or ("Legacy" if selected_aid == LEGACY_ACCOUNT_ID else selected_aid)
    )
    live_aid = str((live_snap or {}).get("accountId") or "").strip()
    active_aid = live_aid or selected_aid
    viewing_live_account = (not live_aid) or (selected_aid == live_aid)

    rate_preset = agy_usage.get_rate_preset(
        account_id=selected_aid, plan=selected_plan, plan_name=selected_plan_name
    )

    cal_snap = agy_usage.get_calibration_snapshot_cached(
        MONITOR_LOG, LEDGER_PATH, account_id=(selected_aid or None)
    )
    mon_stat_key = cal_snap["monStatKey"]
    ledger_stat_key = cal_snap["ledgerStatKey"]
    mon_all = cal_snap["monAll"]
    base_clean = cal_snap["baseClean"]
    ledger_rows = cal_snap["ledgerRows"]
    all_ledger_rows = cal_snap.get("allLedgerRows") if cal_snap.get("allLedgerRows") is not None else ledger_all_raw
    overlapping = cal_snap["overlapping"]
    gem_ratio = cal_snap["gemRatio"]
    gem_n = cal_snap["gemN"]
    gem_cal = cal_snap["gemCal"]
    cg_ratio = cal_snap["cgRatio"]
    cg_n = cal_snap["cgN"]
    cg_cal = cal_snap["cgCal"]
    weekly_rates = cal_snap["weeklyRates"]
    model_samples = cal_snap["modelSamples"]
    rate_schedules = cal_snap["rateSchedules"]
    five_h_to_w = 1.0 / gem_ratio

    effective_live_snap = (
        live_snap
        if viewing_live_account
        else _build_historical_snap(mon_all, ledger_rows, selected_acct)
    )

    earliest_mon_ts = None
    for r in mon_all:
        if r.get("ok"):
            rts = agy_monitor._row_ts(r)
            if rts > 0:
                earliest_mon_ts = rts
                break
    earliest_ledger_ts = None
    for r in ledger_rows:
        rts = agy_usage._turn_epoch(r)
        if rts and rts > 0:
            if earliest_ledger_ts is None or rts < earliest_ledger_ts:
                earliest_ledger_ts = rts

    window, win_start_dt, win_end_dt, cutoff_ts, win_end_ts, mon_shifted = _resolve_range(
        window,
        now,
        earliest_ts=earliest_mon_ts or earliest_ledger_ts,
        since_ts=since_ts,
        until_ts=until_ts,
        default_window="24h",
    )
    ledger_window, l_start_dt, l_end_dt, l_start_ts, l_end_ts, led_shifted = _resolve_range(
        ledger_window,
        now,
        earliest_ts=earliest_ledger_ts or earliest_mon_ts,
        since_ts=ledger_since_ts,
        until_ts=ledger_until_ts,
        default_window="all",
    )

    days7_start = now - timedelta(days=7)
    quota_wk_start = agy_usage.detect_quota_week_start(
        ledger_rows,
        days7_start,
        monitor_rows=mon_all,
        pool_key="gemini_weekly",
        clean_rows=base_clean,
        live_snap=effective_live_snap,
    )
    cg_wk_start = agy_usage.detect_quota_week_start(
        ledger_rows,
        days7_start,
        monitor_rows=mon_all,
        pool_key="claude_gpt_weekly",
        clean_rows=base_clean,
        live_snap=effective_live_snap,
    )

    if ledger_rows:
        today_sum = agy_usage.summarize_period(
            ledger_rows,
            today_start,
            weekly_rates,
            five_h_to_weekly=five_h_to_w,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )
        week_sum = agy_usage.summarize_period(
            ledger_rows,
            quota_wk_start,
            weekly_rates,
            five_h_to_weekly=five_h_to_w,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )
        if ledger_window == "all":
            ledger_rows_win = ledger_rows
        else:
            ledger_rows_win = [
                r for r in ledger_rows
                if (agy_usage._turn_epoch(r) or 0.0) >= l_start_ts
                and ((not led_shifted) or (agy_usage._turn_epoch(r) or 0.0) <= l_end_ts)
            ]
        model_rows = _build_model_rows(
            ledger_rows_win,
            weekly_rates,
            model_samples,
            rate_preset=rate_preset,
            app_ver_info=app_ver_info,
            rate_schedules=rate_schedules,
        )
        recent_rows = _build_recent_rows(
            ledger_rows_win,
            overlapping,
            weekly_rates,
            recent_n=recent_n,
            five_h_to_weekly=five_h_to_w,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )
        missing_tok = sum(1 for r in ledger_rows if not (r.get("tokens") or {}).get("billedSteps"))
    else:
        today_sum = {
            "turns": 0, "steps": 0, "cg_turns": 0, "cg_steps": 0,
            "in_tok": 0, "cr_tok": 0, "out_tok": 0,
            "local_est_gw": 0.0, "local_est_cw": 0.0, "has_fallback_est": False,
            "active_gw": 0.0, "span_gw": 0.0, "active_cw": 0.0, "span_cw": 0.0,
            "long_gap_count": 0, "false_reset_count": 0,
        }
        week_sum = dict(today_sum)
        ledger_rows_win = []
        model_rows = []
        recent_rows = []
        missing_tok = 0

    ledger_summary = {
        "turns": sum(m["turns"] for m in model_rows),
        "steps": sum(m["steps"] for m in model_rows),
        "inTok": sum(m["inTok"] for m in model_rows),
        "crTok": sum(m["crTok"] for m in model_rows),
        "outTok": sum(m["outTok"] for m in model_rows),
        "totalTok": sum(m["totalTok"] for m in model_rows),
        "estGw": round(sum((m["estGw"] or 0.0) for m in model_rows if m["pool"] != "claude_gpt"), 4),
        "estCg": round(sum((m["estGw"] or 0.0) for m in model_rows if m["pool"] == "claude_gpt"), 4),
    }
    recognized_rates = _build_recognized_model_rates(
        ledger_rows,
        weekly_rates,
        model_samples,
        rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )

    live_cutoff_ts = max(
        now.timestamp() - 7.0 * 86400.0,
        min(today_start, win_start_dt, quota_wk_start, cg_wk_start).timestamp(),
    )
    if viewing_live_account:
        live_anchors = agy_usage.build_account_time_anchors(
            mon_rows=mon_all_raw, ledger_rows=all_ledger_rows
        )
        live_rows = agy_usage.collect_live_unrecorded_turns(
            all_ledger_rows,
            live_cutoff_ts,
            account_id=(selected_aid or None),
            anchors=live_anchors,
            fallback_account_id=live_aid or selected_aid,
        )
    else:
        live_rows = []
    attr_rows = ledger_rows + live_rows
    live_steps_tot = sum(int((r.get("tokens") or {}).get("billedSteps") or 0) for r in live_rows)
    max_live_ts = max((float(r.get("ts") or 0.0) for r in live_rows), default=0.0)
    live_sig = (len(live_rows), live_steps_tot, round(max_live_ts, 1))

    raw_clean_all = (
        base_clean
        if abs(five_h_to_w - 0.25) < 1e-4
        else _clean_monitor_timeline_cached(
            MONITOR_LOG, mon_all_raw, five_h_to_weekly=five_h_to_w, account_id=(selected_aid or None)
        )
    )
    clean_all, _corr_meta = _apply_token_corr_cached(
        mon_stat_key,
        ledger_stat_key,
        raw_clean_all,
        attr_rows,
        weekly_rates,
        five_h_to_w,
        rate_preset,
        rate_schedules=rate_schedules,
        live_sig=live_sig,
        account_id=selected_aid,
    )
    if viewing_live_account:
        effective_live_snap = _sanitize_live_snap_against_clean(effective_live_snap, clean_all)

    # Dynamic multi-subscription pool rendering
    pool_order, pools_out = _format_live_pools_out(effective_live_snap)
    billing_mode = (effective_live_snap or {}).get("billingMode") or ("subscription" if pools_out else "offline")

    mon_until_arg = win_end_ts if mon_shifted else None
    mon_win = [
        r for r in mon_all
        if agy_monitor._row_ts(r) >= cutoff_ts
        and (mon_until_arg is None or agy_monitor._row_ts(r) <= mon_until_arg)
    ]
    win_summary = agy_monitor.summarize_clean_rows(
        mon_win, clean_all, since_ts=cutoff_ts, until_ts=(mon_until_arg + 1e-3 if mon_until_arg is not None else None)
    )
    all_summary = agy_monitor.summarize_clean_rows(mon_all, clean_all, include_raw_lists=False)
    ok_ticks_all = sum(
        1 for r in mon_all if isinstance(r, dict) and r.get("ok") and agy_monitor.is_valid_ok_record(r)
    )
    today_mon_summary = agy_monitor.summarize_clean_rows(
        mon_all, clean_all, since_ts=today_start.timestamp(), include_raw_lists=False
    )
    wk_gem_summary = agy_monitor.summarize_clean_rows(
        mon_all, clean_all, since_ts=quota_wk_start.timestamp(), include_raw_lists=False
    )
    wk_cg_summary = (
        wk_gem_summary
        if cg_wk_start == quota_wk_start
        else agy_monitor.summarize_clean_rows(
            mon_all, clean_all, since_ts=cg_wk_start.timestamp(), include_raw_lists=False
        )
    )
    ts_24h = (now - timedelta(hours=24)).timestamp()
    ts_7d = (now - timedelta(days=7)).timestamp()
    clean_24h = agy_monitor._slice_timeline_by_ts(clean_all, since_ts=ts_24h)
    clean_7d = agy_monitor._slice_timeline_by_ts(clean_all, since_ts=ts_7d)

    rec_today = agy_usage.reconcile_shared_pools(
        attr_rows, mon_all, weekly_rates, today_start,
        live_snap=effective_live_snap, mon_summary=today_mon_summary,
        five_h_to_weekly=five_h_to_w, rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )
    rec_wk_gem = agy_usage.reconcile_shared_pools(
        attr_rows, mon_all, weekly_rates, quota_wk_start,
        live_snap=effective_live_snap, mon_summary=wk_gem_summary,
        five_h_to_weekly=five_h_to_w, rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )
    rec_wk_cg = (
        rec_wk_gem
        if cg_wk_start == quota_wk_start
        else agy_usage.reconcile_shared_pools(
            attr_rows, mon_all, weekly_rates, cg_wk_start,
            live_snap=effective_live_snap, mon_summary=wk_cg_summary,
            five_h_to_weekly=five_h_to_w, rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )
    )
    rec_win = agy_usage.reconcile_shared_pools(
        attr_rows, mon_all, weekly_rates, win_start_dt,
        until_dt=(win_end_dt if mon_shifted else None),
        live_snap=(None if mon_shifted else effective_live_snap), mon_summary=win_summary,
        five_h_to_weekly=five_h_to_w, rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )

    # Compute live overlay & uncalibrated-token metrics for anti-misattribution hints
    active_hooks_cnt = 0
    if ACTIVE_DIR and os.path.isdir(ACTIVE_DIR):
        try:
            active_hooks_cnt = sum(1 for fn in os.listdir(ACTIVE_DIR) if fn.endswith(".json"))
        except OSError:
            active_hooks_cnt = 0

    eff_wk_cut = parse_local_naive(rec_wk_gem.get("coverageSinceIso") or "")
    eff_wk_ts = eff_wk_cut.timestamp() if eff_wk_cut else quota_wk_start.timestamp()
    live_convs_wk = set()
    live_steps_wk = 0
    live_est_gw = 0.0
    live_est_cw = 0.0
    for lr in live_rows:
        if float(lr.get("ts") or 0.0) < eff_wk_ts:
            continue
        live_convs_wk.add(lr.get("conversationUuid") or lr.get("conversationId") or "")
        live_steps_wk += int((lr.get("tokens") or {}).get("billedSteps") or 0)
        pool_est = agy_usage.row_theoretical_weekly_by_pool(
            lr, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
        )
        if pool_est["hasGem"] and pool_est["gemini"] is not None:
            live_est_gw += float(pool_est["gemini"])
        if pool_est["hasCg"] and pool_est["claude_gpt"] is not None:
            live_est_cw += float(pool_est["claude_gpt"])

    uncal_tok_win = 0
    for ar in attr_rows:
        if ar.get("status") == "long_gap" or float(ar.get("ts") or 0.0) < cutoff_ts:
            continue
        pool_est = agy_usage.row_theoretical_weekly_by_pool(
            ar, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
        )
        uncal_tok_win += int(pool_est.get("uncalibratedTok") or 0)

    live_overlay = {
        "turns": len(live_convs_wk),
        "steps": live_steps_wk,
        "estGw": round(live_est_gw, 4),
        "estCw": round(live_est_cw, 4),
        "uncalibratedTok": uncal_tok_win,
        "activeHooks": active_hooks_cnt,
    }

    clean_win = win_summary.get("clean_rows") or []
    mon_span_days = max(0.0, (win_end_ts - cutoff_ts) / 86400.0)

    ui_version = _get_ui_version()

    recent_fail_streak = 0
    for r in reversed(mon_all):
        if r.get("ok"):
            break
        recent_fail_streak += 1
    transcript_sync_turns = sum(1 for r in ledger_rows if r.get("status") == "transcript_only")
    legacy_alias_cur = get_legacy_account_alias(path=ACCOUNTS_PATH)

    bursts_24h = _build_external_bursts(
        clean_24h,
        attr_rows,
        weekly_rates,
        max_bursts=24,
        five_h_ratio=gem_ratio,
        rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )
    bursts_7d = _build_external_bursts(
        clean_7d,
        attr_rows,
        weekly_rates,
        max_bursts=60,
        five_h_ratio=gem_ratio,
        rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )
    if window == "24h" and not mon_shifted:
        bursts_win = bursts_24h
    elif window == "7d" and not mon_shifted:
        bursts_win = bursts_7d
    else:
        bursts_win = _build_external_bursts(
            clean_win,
            attr_rows,
            weekly_rates,
            max_bursts=120 if (window in ("30d", "all") or mon_span_days > 7.5) else (60 if (window == "7d" or mon_span_days > 2.0) else 24),
            five_h_ratio=gem_ratio,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )

    recent_changes = _build_recent_changes(clean_win, bursts_win, window, mon_span_days)

    payload = {
        "ok": True,
        "partial": False,
        "fromCache": False,
        "uiVersion": ui_version,
        "generatedAt": now.strftime("%Y-%m-%d %H:%M:%S"),
        "hookEnabled": agy_usage.get_hook_enabled(HOOKS_JSON_PATH),
        "ratePreset": rate_preset,
        "account": {
            "selectedId": selected_aid,
            "requestedId": req_acct_str,
            "activeId": active_aid,
            "isViewingActive": viewing_live_account,
            "label": selected_label,
            "plan": selected_plan,
            "planName": selected_plan_name,
            "billingMode": billing_mode,
            "lastSeenIso": str(selected_acct.get("lastSeenIso") or ""),
            "legacyAccountId": legacy_alias_cur,
            "hasUnclaimedLegacy": any(bool(a.get("isLegacy")) for a in accounts_list),
            "accounts": accounts_list,
        },
        "live": {
            "source": (effective_live_snap or {}).get("source") or "offline",
            "billingMode": billing_mode,
            "plan": (effective_live_snap or {}).get("plan") or selected_plan,
            "planName": (effective_live_snap or {}).get("planName") or selected_plan_name,
            "updatedAt": (effective_live_snap or {}).get("updatedAt") or str(selected_acct.get("lastSeenIso") or ""),
            "ms": live_ms if viewing_live_account else 0,
            "poolOrder": pool_order,
            "pools": pools_out,
        },
        "periods": {
            "today": {
                "turns": today_sum["turns"],
                "steps": today_sum["steps"],
                "inTok": today_sum["in_tok"],
                "crTok": today_sum["cr_tok"],
                "outTok": today_sum["out_tok"],
                "localEst": round(today_sum["local_est_gw"], 4),
                "localEstCg": round(today_sum["local_est_cw"], 4),
                "hasFallbackEst": bool(today_sum.get("has_fallback_est")),
                "active": round(today_sum["active_gw"], 4),
                "span": round(today_sum["span_gw"], 4),
            },
            "week": {
                "turns": week_sum["turns"],
                "steps": week_sum["steps"],
                "inTok": week_sum["in_tok"],
                "crTok": week_sum["cr_tok"],
                "outTok": week_sum["out_tok"],
                "localEst": round(week_sum["local_est_gw"], 4),
                "localEstCg": round(week_sum["local_est_cw"], 4),
                "hasFallbackEst": bool(week_sum.get("has_fallback_est")),
                "active": round(week_sum["active_gw"], 4),
                "span": round(week_sum["span_gw"], 4),
            },
        },
        "reconciliation": {
            "today": {
                "hasFallbackEst": rec_today["hasFallbackEst"],
                "coveragePartial": bool(rec_today.get("coveragePartial")),
                "coverageSinceIso": rec_today.get("coverageSinceIso") or rec_today.get("sinceIso") or "",
                "gemini": rec_today["gemini"],
                "claude_gpt": rec_today["claude_gpt"],
            },
            "week": {
                "geminiSince": rec_wk_gem["sinceIso"],
                "coveragePartial": bool(rec_wk_gem.get("coveragePartial")),
                "coverageSinceIso": rec_wk_gem.get("coverageSinceIso") or rec_wk_gem["sinceIso"],
                "claudeGptSince": rec_wk_cg["sinceIso"],
                "claudeGptCoveragePartial": bool(rec_wk_cg.get("coveragePartial")),
                "claudeGptCoverageSinceIso": rec_wk_cg.get("coverageSinceIso") or rec_wk_cg["sinceIso"],
                "hasFallbackEst": rec_wk_gem["hasFallbackEst"],
                "gemini": rec_wk_gem["gemini"],
                "claude_gpt": rec_wk_cg["claude_gpt"],
            },
            "window": {
                "hasFallbackEst": rec_win["hasFallbackEst"],
                "coveragePartial": bool(rec_win.get("coveragePartial")),
                "coverageSinceIso": rec_win.get("coverageSinceIso") or rec_win.get("sinceIso") or "",
                "gemini": rec_win["gemini"],
                "claude_gpt": rec_win["claude_gpt"],
            },
        },
        "liveOverlay": live_overlay,
        "monitor": {
            "window": window,
            "windowRange": {
                "startIso": win_start_dt.strftime("%Y-%m-%d %H:%M"),
                "endIso": win_end_dt.strftime("%Y-%m-%d %H:%M"),
                "startDate": win_start_dt.strftime("%Y-%m-%d"),
                "endDate": win_end_dt.strftime("%Y-%m-%d"),
                "startTs": round(cutoff_ts, 1),
                "endTs": round(win_end_ts, 1),
                "earliestIso": (
                    datetime.fromtimestamp(earliest_mon_ts).strftime("%Y-%m-%d %H:%M")
                    if earliest_mon_ts
                    else ""
                ),
                "earliestDate": (
                    datetime.fromtimestamp(earliest_mon_ts).strftime("%Y-%m-%d")
                    if earliest_mon_ts
                    else ""
                ),
                "hasOlder": bool(window != "all" and earliest_mon_ts and earliest_mon_ts < cutoff_ts - 60.0),
                "shifted": mon_shifted,
            },
            "totalTicksAll": all_summary["total_rows"],
            "okTicksAll": ok_ticks_all,
            "totalTicksWin": win_summary["total_rows"],
            "okTicksWin": len(win_summary["ok_rows"]),
            "changeCountWin": len(win_summary["chg_rows"]),
            "rollbackCountWin": len(win_summary["rollbacks"]),
            "attributionWin": {
                "activeGw": round(win_summary["active_gw_up"], 4),
                "idleGw": round(win_summary["idle_gw_up"], 4),
                "onlineIdleGw": round(win_summary["online_idle_gw_up"], 4),
                "offlineGw": round(win_summary["offline_gw_up"], 4),
                "activeCw": round(win_summary["active_cw_up"], 4),
                "idleCw": round(win_summary["idle_cw_up"], 4),
                "onlineIdleCw": round(win_summary["online_idle_cw_up"], 4),
                "offlineCw": round(win_summary["offline_cw_up"], 4),
            },
            "attributionAll": {
                "activeGw": round(all_summary["active_gw_up"], 4),
                "idleGw": round(all_summary["idle_gw_up"], 4),
                "onlineIdleGw": round(all_summary["online_idle_gw_up"], 4),
                "offlineGw": round(all_summary["offline_gw_up"], 4),
                "activeCw": round(all_summary["active_cw_up"], 4),
                "idleCw": round(all_summary["idle_cw_up"], 4),
                "onlineIdleCw": round(all_summary["online_idle_cw_up"], 4),
                "offlineCw": round(all_summary["offline_cw_up"], 4),
            },
            "series": _downsample_clean_series(clean_win),
            "buckets": _build_attribution_buckets(
                window,
                win_end_dt,
                win_start_dt,
                attr_rows,
                clean_win,
                weekly_rates,
                rate_preset=rate_preset,
                rate_schedules=rate_schedules,
            ),
            "externalBursts": bursts_win,
            "externalBursts24h": bursts_24h,
            "externalBursts7d": bursts_7d,
            "recentChanges": recent_changes,
        },
        "models": model_rows,
        "ledgerWindow": ledger_window,
        "ledgerRange": {
            "startIso": l_start_dt.strftime("%Y-%m-%d %H:%M"),
            "endIso": l_end_dt.strftime("%Y-%m-%d %H:%M"),
            "startDate": l_start_dt.strftime("%Y-%m-%d"),
            "endDate": l_end_dt.strftime("%Y-%m-%d"),
            "startTs": round(l_start_ts, 1),
            "endTs": round(l_end_ts, 1),
            "earliestIso": (
                datetime.fromtimestamp(earliest_ledger_ts).strftime("%Y-%m-%d %H:%M")
                if earliest_ledger_ts
                else ""
            ),
            "earliestDate": (
                datetime.fromtimestamp(earliest_ledger_ts).strftime("%Y-%m-%d")
                if earliest_ledger_ts
                else ""
            ),
            "hasOlder": bool(ledger_window != "all" and earliest_ledger_ts and earliest_ledger_ts < l_start_ts - 60.0),
            "shifted": led_shifted,
        },
        "ledgerSummary": ledger_summary,
        "cacheFilterVersion": app_ver_info.get("version") or "",
        "cacheFilterSince": app_ver_info.get("sinceIso") or "",
        "recentTurns": recent_rows,
        "missingTokens": missing_tok,
        "diagnostics": {
            "version": __version__,
            "appVersion": app_ver_info.get("version") or "",
            "appVersionSince": app_ver_info.get("sinceIso") or "",
            "dataDir": DATA_DIR,
            "platform": sys.platform,
            "pythonVersion": sys.version.split()[0],
            "billingMode": billing_mode,
            "plan": (effective_live_snap or {}).get("plan") or selected_plan,
            "planName": (effective_live_snap or {}).get("planName") or selected_plan_name,
            "accountId": selected_aid,
            "accountLabel": selected_label,
            "accountCount": len(accounts_list),
            "ratePreset": rate_preset,
            "poolKeys": pool_order,
            "geminiRatio": {"ratio": round(gem_ratio, 4), "samples": gem_n, "calibrated": gem_cal},
            "cgRatio": {"ratio": round(cg_ratio, 4), "samples": cg_n, "calibrated": cg_cal},
            "modelRates": recognized_rates,
            "ledgerCount": len(ledger_rows),
            "transcriptSyncTurns": transcript_sync_turns,
            "monitorCount": len(mon_all),
            "consecutiveMonFailures": recent_fail_streak,
        },
    }
    if (live or live_snap_override is not None or not viewing_live_account) and (
        pools_out or billing_mode == "paygo"
    ):
        _store_overview_cache(selected_aid, viewing_live_account, legacy_alias_cur, payload)
    return payload


def _render_in_memory_summary(lang="zh-CN", account_id=None):
    """Build a crisp plain-text summary strictly in memory (zero disk writes)."""
    payload = build_dashboard_payload(window="24h", recent_n=10, live=False, account_id=account_id)
    is_en = str(lang or "").lower().startswith("en")
    diag = payload["diagnostics"]
    acct = payload.get("account") or {}
    rec_wk = payload["reconciliation"]["week"]
    gem = rec_wk["gemini"]
    cg = rec_wk["claude_gpt"]
    today_p = payload["periods"]["today"]
    week_p = payload["periods"]["week"]

    acct_tag = acct.get("label") or acct.get("selectedId") or "-"
    lines = []
    if is_en:
        lines.append(f"Antigravity Usage Monitor Summary ({payload['generatedAt']})")
        lines.append(
            f"Version: v{diag['version']} | Account: {acct_tag} | Billing: {diag['billingMode']} | Preset: {diag.get('ratePreset', 'none')} | Gemini 5h:Weekly = {diag['geminiRatio']['ratio']:.2f}:1"
        )
        lines.append("")
        lines.append(f"[Today] Turns/Steps: {today_p['turns']}/{today_p['steps']} | Tokens: {today_p['inTok']:,}/{today_p['crTok']:,}/{today_p['outTok']:,} | Local Est: -{today_p['localEst']:.4f}%")
        lines.append(f"[This Week] Turns/Steps: {week_p['turns']}/{week_p['steps']} | Gemini Total: -{gem['poolTotal']:.3f}% (Local: -{gem['localEst']:.4f}%, External: -{gem['externalTotal']:.4f}%, Offline: -{gem['monOffline']:.4f}%)")
        if float(gem.get("tokenCorrectedGw") or 0.0) > 0.01:
            lines.append(f"  * Adjusted {gem['tokenCorrectedGw']:.2f}% pre-reservation shift via local tokens")
        if float(gem.get("pendingPreReservation") or 0.0) > 0.05:
            lines.append(f"  * Tail includes ~{gem['pendingPreReservation']:.2f}% pending pre-reservation (stripped via local tokens)")
        lines.append(f"[Claude/GPT Week] Total: -{cg['poolTotal']:.3f}% (Local: -{cg['localEst']:.4f}%, External: -{cg['externalTotal']:.4f}%)")
        lines.append("")
        lines.append("[Calibrated Models]")
        for m in payload["models"][:15]:
            suffix = " (preset)" if m.get("rateKind") == "preset" else (" (est)" if m.get("estimated") else "")
            if m["rateWeekly"] is not None:
                shift_note = f" (prev {m['prevRateWeekly']:.2f})" if m.get("rateShifted") and m.get("prevRateWeekly") is not None else ""
                r_str = f"{m['rateWeekly']:.4f}%/1M EqIn{shift_note}{suffix}"
            else:
                r_str = "pending"
            hit_str = f"{m['hitPct']:.1f}%" if m.get("hitPct") is not None else "-"
            lines.append(f"  - {m['model']}: {m['turns']}t/{m['steps']}s, hit={hit_str}, rate={r_str}")
    else:
        lines.append(f"Antigravity Usage Monitor 用量摘要 ({payload['generatedAt']})")
        lines.append(
            f"版本: v{diag['version']} | 账号: {acct_tag} | 计费模式: {diag['billingMode']} | 单价预设: {diag.get('ratePreset', 'none')} | Gemini 5h:周 比例 = {diag['geminiRatio']['ratio']:.2f}:1"
        )
        lines.append("")
        lines.append(f"[今日] 对话/步数: {today_p['turns']}/{today_p['steps']} | Token(In/Cache/Out): {today_p['inTok']:,}/{today_p['crTok']:,}/{today_p['outTok']:,} | 本机理论: -{today_p['localEst']:.4f}%")
        lines.append(f"[本周] 对话/步数: {week_p['turns']}/{week_p['steps']} | Gemini 全池: -{gem['poolTotal']:.3f}% (本机: -{gem['localEst']:.4f}%, 他人: -{gem['externalTotal']:.4f}%, 离线时: -{gem['monOffline']:.4f}%)")
        if float(gem.get("tokenCorrectedGw") or 0.0) > 0.01:
            lines.append(f"  * 已按本机 Token 修正预扣错位 {gem['tokenCorrectedGw']:.2f}%")
        if float(gem.get("pendingPreReservation") or 0.0) > 0.05:
            lines.append(f"  * 当前尾部含未结算预扣约 {gem['pendingPreReservation']:.2f}%（已按 Token 暂扣除）")
        lines.append(f"[Claude/GPT 本周] 全池: -{cg['poolTotal']:.3f}% (本机: -{cg['localEst']:.4f}%, 他人: -{cg['externalTotal']:.4f}%)")
        lines.append("")
        lines.append("[已校准模型]")
        for m in payload["models"][:15]:
            suffix = " (预设)" if m.get("rateKind") == "preset" else (" (估)" if m.get("estimated") else "")
            if m["rateWeekly"] is not None:
                shift_note = f" (原{m['prevRateWeekly']:.2f})" if m.get("rateShifted") and m.get("prevRateWeekly") is not None else ""
                r_str = f"{m['rateWeekly']:.4f}%/1M等效{shift_note}{suffix}"
            else:
                r_str = "待采集"
            hit_str = f"{m['hitPct']:.1f}%" if m.get("hitPct") is not None else "-"
            lines.append(f"  - {m['model']}: {m['turns']}轮/{m['steps']}步, 命中={hit_str}, 单价={r_str}")

    return "\n".join(lines) + "\n"


_SESS_MOD_MTIME = None


def _get_session_telemetry_module():
    global _SESS_MOD_MTIME
    import session_telemetry

    fpath = getattr(session_telemetry, "__file__", None)
    if fpath:
        try:
            mt = os.stat(fpath).st_mtime
            if _SESS_MOD_MTIME is not None and mt > _SESS_MOD_MTIME:
                session_telemetry = importlib.reload(session_telemetry)
            _SESS_MOD_MTIME = mt
        except Exception:
            pass
    return session_telemetry


def _parse_optional_int(val):
    if val is None or val == "":
        return None
    return int(val)


def _parse_optional_float(val):
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def perform_action(action, params=None):
    """Execute safe maintenance and read-only session telemetry actions triggered from the sidebar UI."""
    params = params or {}
    account_id = str(params.get("accountId") or "").strip() or None
    if action == "sessions_overview":
        st_mod = _get_session_telemetry_module()
        return st_mod.build_sessions_overview(
            window=str(params.get("window") or "7d"),
            project=str(params.get("project") or ""),
            query=str(params.get("query") or ""),
            sort_by=str(params.get("sortBy") or "tree_quota"),
            limit=int(params.get("limit") or 50),
            group_orphans=bool(params.get("groupOrphans", True)),
            days=_parse_optional_int(params.get("days")),
            since_ts=_parse_optional_float(params.get("sinceTs")),
            until_ts=_parse_optional_float(params.get("untilTs")),
            account_id=account_id,
        )
    if action == "session_detail":
        st_mod = _get_session_telemetry_module()
        return st_mod.build_session_detail(
            conv_id=str(params.get("id") or params.get("convId") or ""),
            window=str(params.get("window") or "all"),
            top_steps=int(params.get("topSteps") or 8),
            top_tools=int(params.get("topTools") or 12),
            days=_parse_optional_int(params.get("days")),
            group_orphans=bool(params.get("groupOrphans", True)),
            since_ts=_parse_optional_float(params.get("sinceTs")),
            until_ts=_parse_optional_float(params.get("untilTs")),
            account_id=account_id,
        )
    if action == "export_summary":
        lang = str(params.get("lang") or "zh-CN")
        today_str = datetime.now().strftime("%Y-%m-%d")
        return {
            "ok": True,
            "action": action,
            "filename": f"agy-usage-summary-{today_str}.txt",
            "content": _render_in_memory_summary(lang=lang, account_id=account_id),
        }
    if action == "backfill":
        buf = io.StringIO()
        with redirect_stdout(buf):
            agy_usage.run_backfill()
        msg = buf.getvalue().strip() or "Backfill check finished"
        return {"ok": True, "action": action, "message": msg}
    if action == "toggle_hook":
        cur = agy_usage.get_hook_enabled(HOOKS_JSON_PATH)
        target = params.get("enabled")
        new_val = (not cur) if target is None else bool(target)
        buf = io.StringIO()
        with redirect_stdout(buf):
            ok = bool(agy_usage.set_hook_enabled(new_val, HOOKS_JSON_PATH))
        msg = buf.getvalue().strip() or (
            ("Enabled (ON)" if new_val else "Paused (OFF)") if ok else "Failed to update hook configuration"
        )
        if not ok:
            return {
                "ok": False,
                "action": action,
                "hookEnabled": agy_usage.get_hook_enabled(HOOKS_JSON_PATH),
                "error": "hook_toggle_failed",
                "message": msg,
            }
        return {
            "ok": True,
            "action": action,
            "hookEnabled": agy_usage.get_hook_enabled(HOOKS_JSON_PATH),
            "message": msg,
        }
    if action == "claim_legacy":
        mon_raw = _load_monitor_rows_cached(MONITOR_LOG)
        led_raw = agy_usage.load_raw_ledger_cached(LEDGER_PATH)
        live_snap_cl, _ = fetch_quota_best(timeout_sec=2.0)
        req_aid = None if (not account_id or account_id.lower() in ("auto", LEGACY_ACCOUNT_ID)) else account_id
        target_aid, err_cl = agy_usage.resolve_existing_real_account(
            req_aid, mon_rows=mon_raw, ledger_rows=led_raw, live_snap=live_snap_cl, accounts_path=ACCOUNTS_PATH
        )
        if err_cl or not target_aid:
            return {"ok": False, "error": err_cl or "no_real_account_for_legacy_claim"}
        if not set_legacy_account_alias(target_aid, path=ACCOUNTS_PATH, disable_auto_claim=False):
            return {"ok": False, "error": "accounts_write_failed"}
        _clear_caches()
        return {
            "ok": True,
            "action": action,
            "legacyAccountId": target_aid,
            "message": f"Legacy history linked to {target_aid}",
        }
    if action == "unclaim_legacy":
        if not set_legacy_account_alias("", path=ACCOUNTS_PATH, disable_auto_claim=True):
            return {"ok": False, "error": "accounts_write_failed"}
        _clear_caches()
        return {
            "ok": True,
            "action": action,
            "legacyAccountId": "",
            "message": "Legacy history unlinked",
        }
    if action == "set_preset":
        preset = str(params.get("preset") or "none").strip()
        if preset not in agy_usage.VALID_RATE_PRESETS:
            return {"ok": False, "error": f"invalid_preset:{preset}"}
        target_aid = None
        if account_id and account_id.lower() != "auto":
            mon_raw = _load_monitor_rows_cached(MONITOR_LOG)
            led_raw = agy_usage.load_raw_ledger_cached(LEDGER_PATH)
            target_aid = agy_usage.resolve_active_account_id(
                requested_account_id=account_id, mon_rows=mon_raw, ledger_rows=led_raw
            )
        chosen = agy_usage.set_rate_preset(preset, account_id=target_aid)
        _clear_caches()
        return {
            "ok": True,
            "action": action,
            "accountId": target_aid or "",
            "ratePreset": chosen,
            "message": f"Rate preset updated: {chosen}" + (f" ({target_aid})" if target_aid else ""),
        }
    return {"ok": False, "error": f"unknown_action:{action}"}
