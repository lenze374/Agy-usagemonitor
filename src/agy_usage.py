#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CLI Viewer, Backfiller & Model Calibrator for Antigravity Local Quota + Token Tracker.
- Default mode (`agy-usage`) is 100% offline (reads local ledger.jsonl & monitor.jsonl only).
- Dynamically estimates the account's 5h:Weekly pool ratio (e.g. 4:1 on Ultra) instead of
  hardcoding a single tier, and supports weekly-only buckets (e.g. Argon).
- Compatible with Python 3.9+ across macOS, Linux, and Windows (stdlib only).
"""

import argparse
import bisect
import json
import os
import shutil
import statistics
import sys
import threading
import time
from datetime import datetime, timedelta

SRC_DIR = os.path.dirname(os.path.realpath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from common import (
    LEGACY_ACCOUNT_ID,
    UNKNOWN_ACCOUNT_ID,
    atomic_write_text,
    clear_legacy_alias_cache,
    detect_antigravity_app_version,
    disp_width,
    ensure_utf8_stdio,
    fetch_quota_best,
    file_lock,
    get_legacy_account_alias,
    is_current_app_version_row,
    is_non_ultra_plan,
    load_accounts_registry,
    maybe_auto_claim_legacy_account,
    pad_l,
    pad_r,
    parse_iso_epoch,
    parse_local_naive,
    record_account_seen,
    repair_mojibake_text,
    row_account_id,
    safe_print,
    set_legacy_account_alias,
)
from paths import (
    ACCOUNTS_PATH,
    ACTIVE_DIR,
    BRAIN_DIR,
    CONFIG_PATH,
    HOOKS_JSON_PATH,
    HOOK_KEY,
    LEDGER_PATH,
    MONITOR_LOG,
)

POOL_KEYS = ("gemini_5h", "gemini_weekly", "claude_gpt_5h", "claude_gpt_weekly")

# Empirical Gemini relative token weights:
# uncached input = 1.0, cache_read = 0.05 (95% discount), output (incl. thinking) = 5.0
W_INPUT = 1.0
W_CACHE = 0.05
W_OUTPUT = 5.0
DEFAULT_FIVE_H_RATIO = 4.0
FIVE_H_TO_WEEKLY = 1.0 / DEFAULT_FIVE_H_RATIO

VALID_RATE_PRESETS = ("none", "ultra_5x", "ultra_20x")
# Empirical cold-start Weekly % per 1M Equivalent Input rates for Google AI Ultra 5x.
# NOTE: Ultra presets do NOT apply to Google AI Pro or Free tiers (different pool capacities
# and separate Argon buckets). `gemini-4-argon-*` is intentionally omitted here because no
# verified Ultra empirical samples exist yet; it auto-calibrates on the first clean turn.
ULTRA_5X_FAMILY_PRIORS = (
    (("gemini-4-carbon",), 2.0),
    (("gemini-pro-orchestrator",), 1.0),
    (("gemini-4-neon",), 0.5),
    (("gemini-4-hydrogen", "gemini-flash-worker-agy"), 0.25),
)
# Ultra 20x pool capacity is 4x Ultra 5x -> Weekly % per 1M Equivalent Input is divided by 4.
PRESET_SCALE = {"ultra_5x": 1.0, "ultra_20x": 0.25}


def fmt_tok(n):
    n = int(n or 0)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def short_model(model_name):
    m = str(model_name or "-").strip()
    for prefix in ("gemini-4-", "gemini-"):
        if m.startswith(prefix):
            m = m[len(prefix) :]
            break
    m = (
        m.replace("pro-orchestrator", "pro-orchestr")
        .replace("flash-worker-agy", "flash-worker")
        .replace("-medium", "-med")
        .replace("-high", "-hi")
        .replace("-low", "-lo")
        .replace("-tiered", "-tier")
    )
    return m[:16]


def is_third_party_model(model_name):
    ml = str(model_name or "").lower()
    return any(tok in ml for tok in ("claude", "gpt", "o1", "o3", "o4"))


def split_orchestrator_hybrid_steps(r):
    """
    Detect legacy Orchestrator handoffs (`gemini-pro-orchestrator` -> `gemini-flash-worker-agy`)
    via the >15k non-compaction prompt drop when per-step `model` metadata is absent.
    """
    if str(r.get("model") or "") != "gemini-flash-worker-agy":
        return None, None
    tsteps = r.get("tokenSteps") or []
    if len(tsteps) < 2:
        return None, None
    for k in range(1, len(tsteps)):
        prev_s = tsteps[k - 1]
        cur_s = tsteps[k]
        if prev_s.get("type") == "CHECKPOINT" or cur_s.get("type") == "CHECKPOINT":
            continue
        prev_prompt = int(prev_s.get("in") or 0) + int(prev_s.get("cache") or 0)
        cur_prompt = int(cur_s.get("in") or 0) + int(cur_s.get("cache") or 0)
        if (prev_prompt - cur_prompt) > 15000:
            return tsteps[:k], tsteps[k:]
    return None, None


def sum_step_list_tokens(step_list):
    in_t = sum(int(s.get("in") or 0) for s in step_list)
    cr_t = sum(int(s.get("cache") or 0) for s in step_list)
    out_t = sum(int(s.get("out") or 0) for s in step_list)
    comp = sum(1 for s in step_list if s.get("type") == "CHECKPOINT")
    return {"input": in_t, "cacheRead": cr_t, "output": out_t, "compactions": comp, "count": len(step_list)}


def split_turn_steps_by_model(r):
    """
    Split a ledger turn's `tokenSteps` by per-step model when a turn spans multiple models
    (or when step models differ from the Stop hook's `r["model"]`).
    """
    tsteps = r.get("tokenSteps") or []
    hook_m = str(r.get("model") or "auto").strip()
    if any(isinstance(s, dict) and str(s.get("model") or "").strip() for s in tsteps):
        groups = {}
        for s in tsteps:
            if not isinstance(s, dict):
                continue
            sm = str(s.get("model") or hook_m or "auto").strip()
            groups.setdefault(sm, []).append(s)
        if len(groups) >= 2 or (len(groups) == 1 and next(iter(groups.keys())) != hook_m):
            return {m_k: sum_step_list_tokens(s_list) for m_k, s_list in groups.items()}
        return None

    p_steps, w_steps = split_orchestrator_hybrid_steps(r)
    if p_steps is not None and w_steps is not None:
        return {
            "gemini-pro-orchestrator": sum_step_list_tokens(p_steps),
            "gemini-flash-worker-agy": sum_step_list_tokens(w_steps),
        }
    return None


def eq_input_1m(tokens_dict):
    if not tokens_dict:
        return 0.0
    in_t = float(tokens_dict.get("input") or 0)
    cr_t = float(tokens_dict.get("cacheRead") or 0)
    out_t = float(tokens_dict.get("output") or 0)
    return (W_INPUT * in_t + W_CACHE * cr_t + W_OUTPUT * out_t) / 1_000_000.0


def load_user_config(config_path=None):
    """Read-only JSON loader for user preferences (`config.json`); fail-open with defaults."""
    path = config_path or CONFIG_PATH
    cfg = {"ratePreset": "none", "accountPresets": {}}
    if not path or not os.path.isfile(path):
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            cfg.update(raw)
    except Exception:
        return {"ratePreset": "none", "accountPresets": {}}
    if cfg.get("ratePreset") not in VALID_RATE_PRESETS:
        cfg["ratePreset"] = "none"
    raw_ap = cfg.get("accountPresets")
    norm_ap = {}
    if isinstance(raw_ap, dict):
        for k, v in raw_ap.items():
            ks = str(k or "").strip()
            vs = str(v or "").strip()
            if ks and vs in VALID_RATE_PRESETS:
                norm_ap[ks] = vs
    cfg["accountPresets"] = norm_ap
    return cfg


def get_rate_preset(config_path=None, account_id=None, plan="", plan_name=""):
    """Return active cold-start rate preset scoped to `account_id` and plan tier."""
    cfg = load_user_config(config_path=config_path)
    ap = cfg.get("accountPresets") or {}
    aid = str(account_id or "").strip()
    if aid and aid in ap:
        return ap[aid]
    if aid and aid == get_legacy_account_alias() and LEGACY_ACCOUNT_ID in ap:
        return ap[LEGACY_ACCOUNT_ID]
    if is_non_ultra_plan(plan=plan, plan_name=plan_name):
        return "none"
    return cfg.get("ratePreset", "none")


def set_rate_preset(preset, config_path=None, account_id=None):
    """Persist validated cold-start rate preset atomically (per-account when `account_id` is given)."""
    p = str(preset or "none").strip()
    if p not in VALID_RATE_PRESETS:
        raise ValueError(f"Invalid rate preset: {preset!r} (expected one of {VALID_RATE_PRESETS})")
    path = config_path or CONFIG_PATH
    cfg = load_user_config(config_path=path)
    aid = str(account_id or "").strip()
    if aid and aid != "all":
        ap = dict(cfg.get("accountPresets") or {})
        ap[aid] = p
        cfg["accountPresets"] = ap
    else:
        cfg["ratePreset"] = p
    atomic_write_text(path, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    return p


def discover_accounts(mon_rows=None, ledger_rows=None, live_snap=None, accounts_path=ACCOUNTS_PATH):
    """
    Merge live snapshot, local `accounts.json` registry, monitor rows, and ledger rows into
    an ordered list of privacy-safe account summary dicts.
    """
    reg = load_accounts_registry(path=accounts_path)
    reg_accts = reg.get("accounts") or {}
    legacy_alias = str(reg.get("legacyAccountId") or "").strip()
    live_aid = str((live_snap or {}).get("accountId") or "").strip()
    found = {}

    def _ensure(aid):
        rec = found.get(aid)
        if rec is None:
            rec = {
                "accountId": aid,
                "label": "",
                "plan": "",
                "planName": "",
                "billingMode": "",
                "isLegacy": aid == LEGACY_ACCOUNT_ID,
                "isLive": bool(live_aid and aid == live_aid),
                "lastSeenTs": 0.0,
                "lastSeenIso": "",
                "ledgerCount": 0,
                "monitorCount": 0,
            }
            found[aid] = rec
        return rec

    for aid, info in reg_accts.items():
        if not isinstance(info, dict):
            continue
        aid_s = str(aid or "").strip()
        if not aid_s or aid_s == UNKNOWN_ACCOUNT_ID:
            continue
        rec = _ensure(aid_s)
        rec["label"] = str(info.get("label") or rec["label"])
        rec["plan"] = str(info.get("plan") or rec["plan"])
        rec["planName"] = str(info.get("planName") or rec["planName"])
        rec["billingMode"] = str(info.get("billingMode") or rec["billingMode"])
        ts_v = float(info.get("lastSeenTs") or parse_iso_epoch(info.get("lastSeenIso")) or 0.0)
        if ts_v >= rec["lastSeenTs"]:
            rec["lastSeenTs"] = ts_v
            rec["lastSeenIso"] = str(info.get("lastSeenIso") or rec["lastSeenIso"])

    if live_aid and live_aid != UNKNOWN_ACCOUNT_ID:
        rec = _ensure(live_aid)
        rec["isLive"] = True
        rec["label"] = str(live_snap.get("accountLabel") or rec["label"])
        rec["plan"] = str(live_snap.get("plan") or rec["plan"])
        rec["planName"] = str(live_snap.get("planName") or rec["planName"])
        rec["billingMode"] = str(live_snap.get("billingMode") or rec["billingMode"])
        upd_iso = str(live_snap.get("updatedAt") or "")
        upd_ts = float(parse_iso_epoch(upd_iso) or time.time())
        if upd_ts >= rec["lastSeenTs"]:
            rec["lastSeenTs"] = upd_ts
            rec["lastSeenIso"] = upd_iso or datetime.fromtimestamp(upd_ts).astimezone().isoformat(timespec="seconds")

    for r in mon_rows or []:
        if not isinstance(r, dict) or not r.get("ok"):
            continue
        aid = row_account_id(r, legacy_alias=legacy_alias)
        if aid == UNKNOWN_ACCOUNT_ID:
            continue
        rec = _ensure(aid)
        rec["monitorCount"] += 1
        if r.get("plan") and not rec["plan"]:
            rec["plan"] = str(r.get("plan"))
        if r.get("billingMode") and not rec["billingMode"]:
            rec["billingMode"] = str(r.get("billingMode"))
        r_ts = float(r.get("ts") or parse_iso_epoch(r.get("iso")) or 0.0)
        if r_ts >= rec["lastSeenTs"]:
            rec["lastSeenTs"] = r_ts
            rec["lastSeenIso"] = str(r.get("iso") or rec["lastSeenIso"])

    for r in ledger_rows or []:
        if not isinstance(r, dict):
            continue
        aid = row_account_id(r, legacy_alias=legacy_alias)
        if aid == UNKNOWN_ACCOUNT_ID:
            continue
        rec = _ensure(aid)
        rec["ledgerCount"] += 1
        if r.get("plan") and not rec["plan"]:
            rec["plan"] = str(r.get("plan"))
        if r.get("planName") and not rec["planName"]:
            rec["planName"] = str(r.get("planName"))
        if r.get("billingMode") and not rec["billingMode"]:
            rec["billingMode"] = str(r.get("billingMode"))
        r_ts = float(r.get("ts") or parse_iso_epoch(r.get("endIso")) or 0.0)
        if r_ts >= rec["lastSeenTs"]:
            rec["lastSeenTs"] = r_ts
            rec["lastSeenIso"] = str(r.get("endIso") or rec["lastSeenIso"])

    items = list(found.values())
    items.sort(
        key=lambda x: (
            0 if x["isLive"] else (2 if x["isLegacy"] else 1),
            -float(x["lastSeenTs"] or 0.0),
            x["accountId"],
        )
    )
    return items


def resolve_active_account_id(
    requested_account_id=None,
    mon_rows=None,
    ledger_rows=None,
    live_snap=None,
    accounts_path=ACCOUNTS_PATH,
    accounts=None,
):
    """Resolve requested/auto account selector into a concrete accountId (or '' when empty)."""
    req = str(requested_account_id or "").strip()
    if accounts is None:
        accounts = discover_accounts(
            mon_rows=mon_rows,
            ledger_rows=ledger_rows,
            live_snap=live_snap,
            accounts_path=accounts_path,
        )
    if req and req.lower() != "auto":
        req_low = req.lower()
        for a in accounts:
            if a["accountId"] == req or a["accountId"].lower() == req_low:
                return a["accountId"]
        if req_low == LEGACY_ACCOUNT_ID:
            reg_l = load_accounts_registry(path=accounts_path)
            return str(reg_l.get("legacyAccountId") or "").strip() or LEGACY_ACCOUNT_ID
        for a in accounts:
            if a["accountId"].lower().startswith(req_low):
                return a["accountId"]
        for a in accounts:
            hay = f"{a.get('label') or ''} {a.get('planName') or ''} {a.get('plan') or ''}".lower()
            if req_low in hay:
                return a["accountId"]
        return req

    live_aid = str((live_snap or {}).get("accountId") or "").strip()
    if live_aid and live_aid != UNKNOWN_ACCOUNT_ID:
        return live_aid

    reg = load_accounts_registry(path=accounts_path)
    last_reg_aid = str(reg.get("lastActiveAccountId") or "").strip()
    if last_reg_aid and any(a["accountId"] == last_reg_aid for a in accounts):
        return last_reg_aid

    latest_ts = -1.0
    latest_aid = ""
    for r in mon_rows or []:
        if not isinstance(r, dict) or not r.get("ok"):
            continue
        r_aid = row_account_id(r)
        if r_aid == UNKNOWN_ACCOUNT_ID:
            continue
        r_ts = float(r.get("ts") or parse_iso_epoch(r.get("iso")) or 0.0)
        if r_ts >= latest_ts:
            latest_ts = r_ts
            latest_aid = r_aid
    for r in ledger_rows or []:
        if not isinstance(r, dict):
            continue
        r_aid = row_account_id(r)
        if r_aid == UNKNOWN_ACCOUNT_ID:
            continue
        r_ts = float(r.get("ts") or parse_iso_epoch(r.get("endIso")) or 0.0)
        if r_ts > latest_ts:
            latest_ts = r_ts
            latest_aid = r_aid
    if latest_aid:
        return latest_aid
    if accounts:
        return accounts[0]["accountId"]
    has_non_unknown = any(
        isinstance(r, dict) and row_account_id(r) != UNKNOWN_ACCOUNT_ID
        for r in (mon_rows or [])
    ) or any(
        isinstance(r, dict) and row_account_id(r) != UNKNOWN_ACCOUNT_ID
        for r in (ledger_rows or [])
    )
    return LEGACY_ACCOUNT_ID if has_non_unknown else ""


def resolve_existing_real_account(
    requested_account_id,
    mon_rows=None,
    ledger_rows=None,
    live_snap=None,
    accounts_path=ACCOUNTS_PATH,
):
    """
    Validate that an explicit account ID uniquely matches a real discovered account
    (excluding `legacy` and `UNKNOWN_ACCOUNT_ID`). Returns `(account_id, "")` or `("", err)`.
    """
    req = str(requested_account_id or "").strip()
    if not req or req.lower() == "auto":
        aid = resolve_active_account_id(
            requested_account_id=None,
            mon_rows=mon_rows,
            ledger_rows=ledger_rows,
            live_snap=live_snap,
            accounts_path=accounts_path,
        )
        if not aid or aid in (LEGACY_ACCOUNT_ID, UNKNOWN_ACCOUNT_ID):
            return "", "no_real_account_for_legacy_claim"
        return aid, ""
    req_low = req.lower()
    if req_low in (LEGACY_ACCOUNT_ID, UNKNOWN_ACCOUNT_ID):
        return "", f"invalid_account_for_legacy_claim:{req}"
    accts = [
        a
        for a in discover_accounts(
            mon_rows=mon_rows,
            ledger_rows=ledger_rows,
            live_snap=live_snap,
            accounts_path=accounts_path,
        )
        if a.get("accountId") and a["accountId"] not in (LEGACY_ACCOUNT_ID, UNKNOWN_ACCOUNT_ID)
    ]
    exact = [a["accountId"] for a in accts if a["accountId"].lower() == req_low]
    if len(exact) == 1:
        return exact[0], ""
    pref = [a["accountId"] for a in accts if a["accountId"].lower().startswith(req_low)]
    if len(pref) == 1:
        return pref[0], ""
    if len(pref) > 1:
        return "", f"ambiguous_account_id:{req}"
    return "", f"unknown_account_id:{req}"


def build_account_time_anchors(mon_rows=None, ledger_rows=None):
    """Build sorted `(ts, account_id)` anchor list from valid monitor & hook-recorded ledger rows."""
    anchors = []
    for r in mon_rows or []:
        if not isinstance(r, dict) or not r.get("ok"):
            continue
        r_aid = row_account_id(r)
        if r_aid == UNKNOWN_ACCOUNT_ID:
            continue
        r_ts = float(r.get("ts") or parse_iso_epoch(r.get("iso")) or 0.0)
        if r_ts > 0:
            anchors.append((r_ts, r_aid))
    for r in ledger_rows or []:
        if not isinstance(r, dict) or r.get("status") == "transcript_only":
            continue
        r_aid = row_account_id(r)
        if r_aid == UNKNOWN_ACCOUNT_ID:
            continue
        r_ts = float(r.get("ts") or parse_iso_epoch(r.get("endIso")) or 0.0)
        if r_ts > 0:
            anchors.append((r_ts, r_aid))
    anchors.sort(key=lambda x: x[0])
    return anchors


def infer_account_id_for_timestamp(ts_val, anchors, fallback_account_id=""):
    """
    Infer which account was active at `ts_val` using sorted `(ts, account_id)` anchors.
    Never mis-attributes pre-switch history to a newly signed-in account.
    """
    legacy_default = get_legacy_account_alias() or LEGACY_ACCOUNT_ID
    if not anchors:
        return fallback_account_id or legacy_default
    try:
        t = float(ts_val or 0.0)
    except (TypeError, ValueError):
        return fallback_account_id or legacy_default
    if t <= 0.0:
        return fallback_account_id or legacy_default

    ts_list = [a[0] for a in anchors]
    pos = bisect.bisect_right(ts_list, t)
    if pos == 0:
        first_ts, first_aid = anchors[0]
        if (first_ts - t) <= 300.0:
            return first_aid
        return legacy_default
    if pos >= len(anchors):
        last_ts, last_aid = anchors[-1]
        if fallback_account_id and (t - last_ts) > 120.0:
            return fallback_account_id
        return last_aid

    prev_ts, prev_aid = anchors[pos - 1]
    next_ts, next_aid = anchors[pos]
    if prev_aid == next_aid:
        return prev_aid
    if (t - prev_ts) <= 6.0 * 3600.0:
        return prev_aid
    return next_aid if (next_ts - t) <= 300.0 else prev_aid


def lookup_preset_model_rate(model_name, rate_preset="none"):
    """Return cold-start Weekly % per 1M Equivalent Input for `model_name` under `rate_preset`, or None."""
    scale = PRESET_SCALE.get(str(rate_preset or "none"))
    if scale is None:
        return None
    ml = str(model_name or "").strip().lower()
    if not ml:
        return None
    for prefixes, base_rate in ULTRA_5X_FAMILY_PRIORS:
        for pref in prefixes:
            if ml == pref or ml.startswith(pref + "-"):
                return round(base_rate * scale, 6)
    return None


def _turn_epoch(r):
    ep = r.get("startTs") or parse_iso_epoch(r.get("startIso"))
    if ep is None:
        ep = r.get("ts") or parse_iso_epoch(r.get("endIso"))
    return float(ep) if ep is not None else None


def resolve_model_rate(model_name, weekly_rates, rate_preset="none", at_ts=None, rate_schedules=None):
    """
    Resolve Weekly % per 1M Equivalent Input rate for `model_name`:
      1. Exact locally calibrated model rate
      2. Same-family locally calibrated sibling fallback
      3. Optional cold-start preset (Ultra 5x / Ultra 20x only)
    When `at_ts` and `rate_schedules` are supplied and `src_m` has a detected
    regime shift, returns the rate active at `at_ts` instead of only the latest rate.
    """
    m = str(model_name or "auto").strip()
    rate_val = None
    is_est = False
    src_m = ""
    if m in weekly_rates:
        rate_val, is_est, src_m = weekly_rates[m], False, m
    else:
        _effort_tiers = ("high", "medium", "xhigh", "low", "lite")
        parts = m.split("-")
        fam_prefixes = []
        if len(parts) >= 3 and parts[-1] in _effort_tiers:
            base_parts = parts[:-1]
            fam_prefixes.append("-".join(base_parts) + "-")
            if len(base_parts) >= 3 and base_parts[-1] == "tiered":
                fam_prefixes.append("-".join(base_parts[:-1]) + "-")
        elif len(parts) >= 3:
            fam_prefixes.append("-".join(parts[:3]) + "-")

        for fam_prefix in fam_prefixes:
            for tier in _effort_tiers:
                cand = fam_prefix + tier
                if cand in weekly_rates:
                    rate_val, is_est, src_m = weekly_rates[cand], True, cand
                    break
            if rate_val is not None:
                break
            for k in sorted(weekly_rates.keys()):
                if k.startswith(fam_prefix):
                    rate_val, is_est, src_m = weekly_rates[k], True, k
                    break
            if rate_val is not None:
                break

    if rate_val is None:
        prior = lookup_preset_model_rate(m, rate_preset=rate_preset)
        if prior is not None:
            return prior, True, f"preset:{rate_preset}"
        return None, False, ""

    if at_ts is not None and rate_schedules and src_m in rate_schedules:
        segs = (rate_schedules[src_m] or {}).get("segments") or ()
        if segs:
            t_val = float(at_ts)
            chosen = segs[0][1]
            for seg_ts, seg_rate in segs:
                if t_val >= float(seg_ts) - 1e-6:
                    chosen = seg_rate
                else:
                    break
            return chosen, is_est, src_m

    return rate_val, is_est, src_m


def row_theoretical_weekly_info(r, weekly_rates, rate_preset="none", rate_schedules=None):
    """Return `(theoretical_weekly_pct, is_estimated, source_model)` for a ledger turn."""
    at_ts = _turn_epoch(r) if rate_schedules else None
    by_m = split_turn_steps_by_model(r)
    if by_m:
        total_val = 0.0
        any_est = False
        for m_i, tok_m in by_m.items():
            w_rate, is_est, _ = resolve_model_rate(
                m_i, weekly_rates, rate_preset=rate_preset, at_ts=at_ts, rate_schedules=rate_schedules
            )
            if w_rate is None:
                return None, False, ""
            total_val += eq_input_1m(tok_m) * w_rate
            any_est = any_est or is_est
        keys_set = set(by_m.keys())
        src = (
            "pro+flash"
            if keys_set == {"gemini-pro-orchestrator", "gemini-flash-worker-agy"}
            else "+".join(short_model(k) for k in sorted(keys_set))
        )
        return total_val, any_est, src

    m = str(r.get("model") or "auto")
    w_rate, is_est, src_m = resolve_model_rate(
        m, weekly_rates, rate_preset=rate_preset, at_ts=at_ts, rate_schedules=rate_schedules
    )
    if w_rate is None:
        return None, False, ""
    return eq_input_1m(r.get("tokens") or {}) * w_rate, is_est, src_m


def row_theoretical_weekly(r, weekly_rates, rate_preset="none", rate_schedules=None):
    val, _, _ = row_theoretical_weekly_info(
        r, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
    )
    return val


def _row_has_pool(r, pool):
    """Return True if a ledger turn has any steps belonging to `pool` (`gemini` or `claude_gpt`)."""
    want_3p = pool in ("claude_gpt", "3p", "cg")
    by_m = split_turn_steps_by_model(r)
    if by_m:
        return any(is_third_party_model(m_i) == want_3p for m_i in by_m.keys())
    return is_third_party_model(r.get("model")) == want_3p


def row_theoretical_weekly_by_pool(r, weekly_rates, rate_preset="none", rate_schedules=None):
    """
    Compute theoretical weekly quota spend split strictly by pool (`gemini` vs `claude_gpt`).
    An uncalibrated model in one pool never zeroes out calibrated steps in the other pool.
    Within a pool:
      - No steps for that pool -> value is `0.0`, `hasGem`/`hasCg` is False;
      - At least one calibrated step -> sums calibrated steps in that pool;
      - All steps in that pool uncalibrated -> value is `None`, `hasGem`/`hasCg` is True.
    """
    at_ts = _turn_epoch(r) if rate_schedules else None
    by_m = split_turn_steps_by_model(r)
    if by_m:
        gem_items = []
        cg_items = []
        for m_i, tok_m in by_m.items():
            if is_third_party_model(m_i):
                cg_items.append((m_i, tok_m))
            else:
                gem_items.append((m_i, tok_m))
        step_cnt_from_by_m = True
    else:
        m = str(r.get("model") or "auto")
        tok = r.get("tokens") or {}
        if is_third_party_model(m):
            gem_items = []
            cg_items = [(m, tok)]
        else:
            gem_items = [(m, tok)]
            cg_items = []
        step_cnt_from_by_m = False

    inv_cnt = int(r.get("invocations", 1))

    def _eval_pool(items):
        if not items:
            return 0.0, False, False, 0, 0
        total_val = 0.0
        any_est = False
        cal_any = False
        uncal_tok = 0
        if step_cnt_from_by_m:
            steps_n = sum(int(tok_m.get("count") or 0) for _, tok_m in items) or inv_cnt
        else:
            steps_n = inv_cnt
        for m_i, tok_m in items:
            w_rate, is_est, _ = resolve_model_rate(
                m_i, weekly_rates, rate_preset=rate_preset, at_ts=at_ts, rate_schedules=rate_schedules
            )
            if w_rate is not None:
                total_val += eq_input_1m(tok_m) * w_rate
                any_est = any_est or is_est
                cal_any = True
            else:
                if step_cnt_from_by_m:
                    uncal_tok += (
                        int(tok_m.get("input") or 0)
                        + int(tok_m.get("cacheRead") or 0)
                        + int(tok_m.get("output") or 0)
                    )
                else:
                    uncal_tok += int(
                        tok_m.get("total")
                        or (
                            int(tok_m.get("input") or 0)
                            + int(tok_m.get("cacheRead") or 0)
                            + int(tok_m.get("output") or 0)
                        )
                    )
        if not cal_any:
            return None, False, True, steps_n, uncal_tok
        return total_val, any_est, True, steps_n, uncal_tok

    gem_val, gem_fb, has_gem, gem_steps, gem_uncal = _eval_pool(gem_items)
    cg_val, cg_fb, has_cg, cg_steps, cg_uncal = _eval_pool(cg_items)
    return {
        "gemini": gem_val,
        "claude_gpt": cg_val,
        "hasFallbackGem": gem_fb,
        "hasFallbackCg": cg_fb,
        "hasGem": has_gem,
        "hasCg": has_cg,
        "gemSteps": gem_steps,
        "cgSteps": cg_steps,
        "uncalibratedTok": gem_uncal + cg_uncal,
    }


def row_pool_theoretical_weekly(r, pool, weekly_rates, rate_preset="none", rate_schedules=None):
    """Return theoretical weekly quota spend for `pool` (`gemini` or `claude_gpt`) only."""
    info = row_theoretical_weekly_by_pool(
        r, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
    )
    return info["claude_gpt"] if pool in ("claude_gpt", "3p", "cg") else info["gemini"]


def get_hook_enabled(hooks_json_path=HOOKS_JSON_PATH):
    if not os.path.exists(hooks_json_path):
        return False
    try:
        with open(hooks_json_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        hk = cfg.get(HOOK_KEY)
        if not isinstance(hk, dict):
            return False
        return hk.get("enabled", True) is not False
    except Exception:
        return False


def set_hook_enabled(enable, hooks_json_path=HOOKS_JSON_PATH):
    if not os.path.exists(hooks_json_path):
        safe_print(f"配置文件不存在: {hooks_json_path}")
        return False
    try:
        with open(hooks_json_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        safe_print(f"读取配置失败: {hooks_json_path} ({e})")
        return False
    if not isinstance(cfg, dict) or HOOK_KEY not in cfg or not isinstance(cfg[HOOK_KEY], dict):
        safe_print(f"未在 {hooks_json_path} 中找到 {HOOK_KEY}")
        return False
    cfg[HOOK_KEY]["enabled"] = bool(enable)
    try:
        atomic_write_text(hooks_json_path, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    except OSError as e:
        safe_print(f"写入配置失败: {hooks_json_path} ({e})")
        return False
    state_str = "已启用 (ON)" if enable else "已暂停 (OFF)"
    safe_print(f"全局额度追踪 Hook 状态: {state_str}")
    return True


def print_live_quota():
    try:
        snap, ms = fetch_quota_best(timeout_sec=5.0)
        if not snap:
            print("未能读取到 Antigravity 实时状态（请确认桌面端与 usage-monitor Sidecar 已打开）。\n")
            return
        print(f"=== 当前共享池实时水位 (--live, {ms}ms) ===")
        plan = snap.get("planName") or snap.get("plan") or "-"
        mode = snap.get("billingMode") or "-"
        acct_lbl = snap.get("accountLabel") or snap.get("accountId") or "-"
        print(f"账号: {acct_lbl} | 来源: {snap.get('source', '-')} | 模式: {mode} | 档位: {plan}")
        if mode == "paygo":
            print("  - 按量付费账号 (Pay-As-You-Go)：无周期性共享额度池，仅记录本地 Token。\n")
            return
        pools = snap.get("pools") or {}
        if not pools:
            print("  - 暂无额度池数据。\n")
            return
        order = snap.get("poolOrder") or list(pools.keys())
        for key in order:
            win = pools.get(key)
            if not isinstance(win, dict):
                continue
            used = float(win.get("usedPercent", 0.0))
            rem = max(0.0, 100.0 - used)
            desc = win.get("description") or f"Resets at {win.get('resetsAt', '-')}"
            print(f"  - {key:<20}: 剩余 {rem:7.3f}% | 已用 {used:7.3f}%  ({desc})")
        print()
    except Exception as e:
        print(f"实时读取失败: {e}\n")


def print_last_snapshot_banner(rows):
    if not rows:
        return
    last = None
    for r in reversed(rows):
        pools = r.get("pools") or {}
        if any(isinstance(pools.get(k), dict) and pools[k].get("end") is not None for k in POOL_KEYS):
            last = r
            break
    if last is None:
        return
    end_str = (last.get("endIso") or "")[:19].replace("T", " ")
    pools = last.get("pools") or {}
    g5 = pools.get("gemini_5h") or {}
    gw = pools.get("gemini_weekly") or {}
    c5 = pools.get("claude_gpt_5h") or {}
    cw = pools.get("claude_gpt_weekly") or {}

    def fmt_reset(p_obj):
        dt = parse_local_naive(p_obj.get("resetsAt"))
        return dt.strftime("%m-%d %H:%M") if dt else "-"

    g5_end = float(g5.get("end") or 0.0)
    gw_end = float(gw.get("end") or 0.0)
    c5_end = float(c5.get("end") or 0.0)
    cw_end = float(cw.get("end") or 0.0)
    print(
        f"最新账本共享池水位 (截至 {end_str}):\n"
        f"  • Gemini 池    : 周已用 {gw_end:7.4f}% (重置 {fmt_reset(gw)}) | "
        f"5h 已用 {g5_end:7.4f}% (重置 {fmt_reset(g5)})\n"
        f"  • Claude/GPT 池: 周已用 {cw_end:7.4f}% (重置 {fmt_reset(cw)}) | "
        f"5h 已用 {c5_end:7.4f}% (重置 {fmt_reset(c5)})"
    )


def load_entries(ledger_path=LEDGER_PATH):
    if not os.path.exists(ledger_path):
        return []
    rows = []
    with open(ledger_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def _step_identity_key(step_idx, at_str=""):
    s_num = int(step_idx)
    at_s = str(at_str or "").strip()
    return (s_num, at_s) if at_s else s_num


def _is_step_excluded(step_idx, at_str, exclude_steps):
    if not exclude_steps:
        return False
    s_num = int(step_idx)
    if s_num in exclude_steps:
        return True
    at_s = str(at_str or "").strip()
    return bool(at_s and (s_num, at_s) in exclude_steps)


def extract_tokens_by_window(transcript_path, start_epoch, end_epoch, exclude_steps=None):
    if not transcript_path or not os.path.isfile(transcript_path):
        return None, []
    min_ep = float(start_epoch) - 2.5
    max_ep = float(end_epoch) + 1.5
    token_steps = []
    seen = set()
    search_web_calls = 0
    error_steps = 0
    subagent_calls = 0
    try:
        with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                step_idx = obj.get("step_index")
                if step_idx is None:
                    continue
                try:
                    step_idx = int(step_idx)
                except (TypeError, ValueError):
                    continue
                at_str = str(obj.get("created_at") or "").strip()
                s_key = _step_identity_key(step_idx, at_str)
                if s_key in seen or _is_step_excluded(step_idx, at_str, exclude_steps):
                    continue
                c_ep = parse_iso_epoch(at_str)
                if c_ep is None or c_ep < min_ep or c_ep > max_ep:
                    continue

                if str(obj.get("status") or "").upper() == "ERROR" or bool(obj.get("error")):
                    error_steps += 1
                for tc in obj.get("tool_calls") or []:
                    if not isinstance(tc, dict):
                        continue
                    tname = str(tc.get("name") or tc.get("tool") or "").strip().lower()
                    if tname == "search_web":
                        search_web_calls += 1
                    elif tname == "invoke_subagent":
                        subagent_calls += 1

                try:
                    in_t = int(obj.get("input_tokens") or 0)
                    cr_t = int(obj.get("cache_read_tokens") or 0)
                    out_t = int(obj.get("output_tokens") or 0)
                except (TypeError, ValueError):
                    continue
                if in_t <= 0 and cr_t <= 0 and out_t <= 0:
                    continue
                seen.add(s_key)
                step_rec = {
                    "step": step_idx,
                    "at": at_str,
                    "type": str(obj.get("type") or ""),
                    "in": in_t,
                    "cache": cr_t,
                    "out": out_t,
                }
                step_model = str(obj.get("model") or "").strip()
                if step_model:
                    step_rec["model"] = step_model
                token_steps.append(step_rec)
    except Exception:
        return None, []

    if not token_steps:
        return None, []

    total_in = sum(s["in"] for s in token_steps)
    total_cr = sum(s["cache"] for s in token_steps)
    total_out = sum(s["out"] for s in token_steps)
    summary = {
        "input": total_in,
        "cacheRead": total_cr,
        "output": total_out,
        "total": total_in + total_cr + total_out,
        "billedSteps": len(token_steps),
        "compactions": sum(1 for s in token_steps if s["type"] == "CHECKPOINT"),
        "stepStart": token_steps[0]["step"],
        "stepEnd": token_steps[-1]["step"],
        "models": sorted({s["model"] for s in token_steps if s.get("model")}),
        "searchWebCalls": search_web_calls,
        "errorSteps": error_steps,
        "subagentCalls": subagent_calls,
    }
    return summary, token_steps


def enrich_turn_steps_from_transcript(transcript_path, existing_steps, step_start, step_end):
    """Backfill per-step `model` onto `tokenSteps` and collect tool/error markers losslessly."""
    if not transcript_path or not os.path.isfile(transcript_path):
        models_list = sorted({s["model"] for s in (existing_steps or []) if isinstance(s, dict) and s.get("model")})
        return False, models_list, 0, 0, 0

    s_min = int(step_start) if step_start is not None else None
    s_max = int(step_end) if step_end is not None else None
    if (s_min is None or s_max is None) and existing_steps:
        step_nums = [int(s["step"]) for s in existing_steps if isinstance(s, dict) and s.get("step") is not None]
        if step_nums:
            if s_min is None:
                s_min = min(step_nums)
            if s_max is None:
                s_max = max(step_nums)
    if s_min is None or s_max is None:
        models_list = sorted({s["model"] for s in (existing_steps or []) if isinstance(s, dict) and s.get("model")})
        return False, models_list, 0, 0, 0

    model_by_step = {}
    seen = set()
    search_web_calls = 0
    error_steps = 0
    subagent_calls = 0
    try:
        with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                step_idx = obj.get("step_index")
                if step_idx is None:
                    continue
                try:
                    step_idx = int(step_idx)
                except (TypeError, ValueError):
                    continue
                if step_idx < s_min or step_idx > s_max or step_idx in seen:
                    continue
                seen.add(step_idx)

                if str(obj.get("status") or "").upper() == "ERROR" or bool(obj.get("error")):
                    error_steps += 1
                for tc in obj.get("tool_calls") or []:
                    if not isinstance(tc, dict):
                        continue
                    tname = str(tc.get("name") or tc.get("tool") or "").strip().lower()
                    if tname == "search_web":
                        search_web_calls += 1
                    elif tname == "invoke_subagent":
                        subagent_calls += 1

                sm = str(obj.get("model") or "").strip()
                if sm:
                    model_by_step[step_idx] = sm
    except Exception:
        models_list = sorted({s["model"] for s in (existing_steps or []) if isinstance(s, dict) and s.get("model")})
        return False, models_list, 0, 0, 0

    changed = False
    for s in existing_steps or []:
        if not isinstance(s, dict):
            continue
        si = s.get("step")
        if si is not None and int(si) in model_by_step and not s.get("model"):
            s["model"] = model_by_step[int(si)]
            changed = True

    models_list = sorted({s["model"] for s in (existing_steps or []) if isinstance(s, dict) and s.get("model")})
    return changed, models_list, search_web_calls, error_steps, subagent_calls


def _collect_recorded_index(rows):
    recorded_steps = {}
    recorded_windows = {}
    conv_workspaces = {}
    for r in rows or []:
        cid = str(r.get("conversationId") or "").strip()
        cuuid = str(r.get("conversationUuid") or "").strip()
        keys = [k for k in (cuuid, cid, cid[:8] if cid else "", cuuid[:8] if cuuid else "") if k]
        ws = str(r.get("workspace") or "").strip()
        if ws and ws != "-":
            for k in keys:
                conv_workspaces.setdefault(k, ws)

        tsteps = r.get("tokenSteps") or []
        if tsteps:
            for k in keys:
                s_set = recorded_steps.setdefault(k, set())
                for s in tsteps:
                    if isinstance(s, dict) and s.get("step") is not None:
                        try:
                            s_set.add(_step_identity_key(s["step"], s.get("at") or ""))
                        except (TypeError, ValueError):
                            pass
        else:
            s_ep = r.get("startTs") or parse_iso_epoch(r.get("startIso"))
            e_ep = r.get("ts") or parse_iso_epoch(r.get("endIso"))
            if s_ep is not None and e_ep is not None:
                win = (float(s_ep) - 3.0, float(e_ep) + 3.0)
                for k in keys:
                    recorded_windows.setdefault(k, []).append(win)
    return recorded_steps, recorded_windows, conv_workspaces


_LIVE_TR_CACHE_LOCK = threading.Lock()
_LIVE_TR_CACHE = {}


def clear_live_transcript_cache():
    """Clear cached per-transcript parsed step list."""
    with _LIVE_TR_CACHE_LOCK:
        _LIVE_TR_CACHE.clear()


_RUNTIME_CACHE_LOCK = threading.Lock()
_MAX_MULTI_CACHE_ENTRIES = 16
_MON_ROWS_CACHE = {"key": None, "rows": None, "head": b""}
_CLEAN_TL_CACHE = {}
_LEDGER_RAW_CACHE = {"key": None, "rows": None, "head": b""}
_LEDGER_ANN_CACHE = {"key": None, "rows": None}
_CAL_SNAP_CACHE = {}


def _load_jsonl_snapshot(path, row_filter=None):
    """
    Read a JSONL file from a single binary handle and pair parsed rows with the exact
    `fstat()` metadata and newline-terminated `consumed` byte count (prevents cold-read
    append races from duplicating a line on the next incremental tail read).
    """
    if not path or not os.path.isfile(path):
        return [], None, b""
    real = os.path.realpath(path)
    try:
        with open(real, "rb") as f:
            fst = os.fstat(f.fileno())
            data = f.read()
    except OSError:
        return [], None, b""
    head = data[:64]
    last_nl = data.rfind(b"\n")
    has_trailing_partial = last_nl < len(data) - 1
    parse_buf = data[: last_nl + 1] if last_nl >= 0 else b""
    rows = []
    for raw_ln in parse_buf.splitlines():
        ln = raw_ln.decode("utf-8", errors="replace").strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if row_filter is not None and not row_filter(obj):
            continue
        rows.append(obj)
    if has_trailing_partial:
        tail_ln = data[last_nl + 1 :].decode("utf-8", errors="replace").strip()
        if tail_ln:
            try:
                obj = json.loads(tail_ln)
                if row_filter is None or row_filter(obj):
                    rows.append(obj)
            except Exception:
                pass
        # Do not cache a snapshot with an unterminated trailing line.
        return rows, None, head
    consumed = last_nl + 1 if last_nl >= 0 else 0
    snap_key = (real, fst.st_mtime_ns, consumed, getattr(fst, "st_ino", 0))
    return rows, snap_key, head


def _try_incremental_jsonl_append(path, prev_key, prev_rows, prev_head, cur_key, row_filter=None):
    """
    Fast append-only tail reader for JSONL logs when the file strictly grew in place.
    Returns `(new_rows, head_bytes)` on safe hit, or `None` to trigger a full reload.
    """
    if prev_key is None or prev_rows is None or cur_key is None:
        return None
    if prev_key[0] != cur_key[0]:
        return None
    prev_size = int(prev_key[2] or 0)
    cur_size = int(cur_key[2] or 0)
    if prev_size <= 0 or cur_size <= prev_size:
        return None
    if prev_key[3] != cur_key[3]:
        return None
    try:
        with open(path, "rb") as f:
            head_len = min(64, prev_size)
            cur_head = f.read(head_len)
            if cur_head != prev_head[:head_len]:
                return None
            f.seek(prev_size - 1)
            if f.read(1) != b"\n":
                return None
            delta = f.read(cur_size - prev_size)
        if not delta or len(delta) != (cur_size - prev_size) or not delta.endswith(b"\n"):
            return None
        appended = []
        for ln in delta.decode("utf-8", errors="replace").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            if row_filter is not None and not row_filter(obj):
                continue
            appended.append(obj)
        return list(prev_rows) + appended, prev_head
    except OSError:
        return None


def _cache_put_bounded(cache_dict, key, value, max_entries=_MAX_MULTI_CACHE_ENTRIES):
    if len(cache_dict) >= max_entries and key not in cache_dict:
        try:
            cache_dict.pop(next(iter(cache_dict)))
        except StopIteration:
            pass
    cache_dict[key] = value


def _copy_ledger_row_for_account(r):
    nc = dict(r)
    pools = r.get("pools")
    if isinstance(pools, dict):
        nc["pools"] = {pk: (dict(pv) if isinstance(pv, dict) else pv) for pk, pv in pools.items()}
    return nc


def _file_stat_key(path):
    """Return `(realpath, mtime_ns, size, ino)` for cache invalidation, or `None`."""
    if not path:
        return None
    try:
        real = os.path.realpath(path)
        st = os.stat(real)
        return (real, st.st_mtime_ns, st.st_size, getattr(st, "st_ino", 0))
    except OSError:
        return None


def clear_shared_runtime_caches():
    """Clear shared L1 monitor, ledger, calibration, and live-transcript caches."""
    clear_legacy_alias_cache()
    clear_live_transcript_cache()
    with _RUNTIME_CACHE_LOCK:
        _MON_ROWS_CACHE["key"] = None
        _MON_ROWS_CACHE["rows"] = None
        _MON_ROWS_CACHE["head"] = b""
        _CLEAN_TL_CACHE.clear()
        _LEDGER_RAW_CACHE["key"] = None
        _LEDGER_RAW_CACHE["rows"] = None
        _LEDGER_RAW_CACHE["head"] = b""
        _LEDGER_ANN_CACHE["key"] = None
        _LEDGER_ANN_CACHE["rows"] = None
        _CAL_SNAP_CACHE.clear()


def load_monitor_rows_cached(monitor_log=None):
    """Load `monitor.jsonl` using the shared L1 stat-keyed cache with incremental tail append."""
    import agy_monitor

    target = monitor_log or MONITOR_LOG
    key = _file_stat_key(target)
    prev_key = None
    prev_rows = None
    prev_head = b""
    if key is not None:
        with _RUNTIME_CACHE_LOCK:
            if _MON_ROWS_CACHE["key"] == key and _MON_ROWS_CACHE["rows"] is not None:
                return _MON_ROWS_CACHE["rows"]
            prev_key = _MON_ROWS_CACHE["key"]
            prev_rows = _MON_ROWS_CACHE["rows"]
            prev_head = _MON_ROWS_CACHE.get("head") or b""

    mon_filter = lambda obj: not (
        isinstance(obj, dict) and obj.get("ok") is True and not agy_monitor.is_valid_ok_record(obj)
    )
    inc = _try_incremental_jsonl_append(
        target,
        prev_key,
        prev_rows,
        prev_head,
        key,
        row_filter=mon_filter,
    )
    if inc is not None:
        rows, head = inc
        store_key = key
    else:
        rows, store_key, head = _load_jsonl_snapshot(target, row_filter=mon_filter)
    if store_key is not None:
        with _RUNTIME_CACHE_LOCK:
            _MON_ROWS_CACHE["key"] = store_key
            _MON_ROWS_CACHE["rows"] = rows
            _MON_ROWS_CACHE["head"] = head
    return rows


def load_raw_ledger_cached(ledger_path=None):
    """Load immutable raw `ledger.jsonl` rows using the shared L1 stat-keyed cache with incremental tail append."""
    target = ledger_path or LEDGER_PATH
    key = _file_stat_key(target)
    prev_key = None
    prev_rows = None
    prev_head = b""
    if key is not None:
        with _RUNTIME_CACHE_LOCK:
            if _LEDGER_RAW_CACHE["key"] == key and _LEDGER_RAW_CACHE["rows"] is not None:
                return _LEDGER_RAW_CACHE["rows"]
            prev_key = _LEDGER_RAW_CACHE["key"]
            prev_rows = _LEDGER_RAW_CACHE["rows"]
            prev_head = _LEDGER_RAW_CACHE.get("head") or b""

    inc = _try_incremental_jsonl_append(target, prev_key, prev_rows, prev_head, key)
    if inc is not None:
        rows, head = inc
        store_key = key
    else:
        rows, store_key, head = _load_jsonl_snapshot(target)
    if store_key is not None:
        with _RUNTIME_CACHE_LOCK:
            _LEDGER_RAW_CACHE["key"] = store_key
            _LEDGER_RAW_CACHE["rows"] = rows
            _LEDGER_RAW_CACHE["head"] = head
    return rows


def clean_monitor_timeline_cached(monitor_log=None, mon_all=None, five_h_to_weekly=0.25, account_id=None):
    """Denoise `monitor.jsonl` using the shared L1 stat-keyed multi-account cache."""
    import agy_monitor

    target = monitor_log or MONITOR_LOG
    if mon_all is None:
        mon_all = load_monitor_rows_cached(target)
    if not mon_all:
        return []
    aid_key = str(account_id or "").strip()
    legacy_alias = get_legacy_account_alias()
    stat_key = _file_stat_key(target)
    cache_key = (stat_key, round(float(five_h_to_weekly), 6), aid_key, legacy_alias) if stat_key is not None else None
    if cache_key is not None:
        with _RUNTIME_CACHE_LOCK:
            cached = _CLEAN_TL_CACHE.get(cache_key)
            if cached is not None:
                return cached
    cleaned = agy_monitor.clean_monitor_timeline(
        mon_all, five_h_to_weekly=five_h_to_weekly, account_id=(aid_key or None)
    )
    if cache_key is not None:
        with _RUNTIME_CACHE_LOCK:
            _cache_put_bounded(_CLEAN_TL_CACHE, cache_key, cleaned)
    return cleaned


def load_annotated_ledger_cached(ledger_path=None):
    """Load `ledger.jsonl` and annotate pool anomalies once per file version."""
    target = ledger_path or LEDGER_PATH
    key = _file_stat_key(target)
    if key is not None:
        with _RUNTIME_CACHE_LOCK:
            if _LEDGER_ANN_CACHE["key"] == key and _LEDGER_ANN_CACHE["rows"] is not None:
                return _LEDGER_ANN_CACHE["rows"]
    raw_rows = load_raw_ledger_cached(target)
    rows = [_copy_ledger_row_for_account(r) for r in raw_rows]
    if rows:
        annotate_pool_anomalies(rows)
    if key is not None:
        with _RUNTIME_CACHE_LOCK:
            _LEDGER_ANN_CACHE["key"] = key
            _LEDGER_ANN_CACHE["rows"] = rows
    return rows


def get_calibration_snapshot_cached(monitor_log=None, ledger_path=None, account_id=None):
    """
    Return read-only shared L1 snapshot of monitor rows, cleaned timeline,
    annotated ledger rows, 5h:weekly ratios, and calibrated model rates/schedules
    keyed by `(mon_stat_key, ledger_stat_key, account_id)`.
    """
    import agy_monitor

    mon_path = monitor_log or MONITOR_LOG
    led_path = ledger_path or LEDGER_PATH
    mon_key = _file_stat_key(mon_path)
    led_key = _file_stat_key(led_path)
    mon_all_raw = load_monitor_rows_cached(mon_path)
    ledger_all_raw = load_raw_ledger_cached(led_path)

    req_aid = str(account_id or "").strip()
    if req_aid == "all":
        eff_aid = "all"
    elif req_aid:
        eff_aid = req_aid
    else:
        distinct_aids = {
            row_account_id(r)
            for r in mon_all_raw
            if isinstance(r, dict) and r.get("ok") and agy_monitor.is_valid_ok_record(r)
        } | {row_account_id(r) for r in ledger_all_raw if isinstance(r, dict)}
        if len(distinct_aids) > 1:
            eff_aid = resolve_active_account_id(
                None, mon_rows=mon_all_raw, ledger_rows=ledger_all_raw
            )
        elif len(distinct_aids) == 1:
            eff_aid = next(iter(distinct_aids))
        else:
            eff_aid = ""

    legacy_alias = get_legacy_account_alias()
    snap_key = (mon_key, led_key, eff_aid, legacy_alias) if (mon_key is not None or led_key is not None) else None
    if snap_key is not None:
        with _RUNTIME_CACHE_LOCK:
            cached = _CAL_SNAP_CACHE.get(snap_key)
            if cached is not None:
                return cached

    if eff_aid and eff_aid != "all":
        mon_all = agy_monitor.filter_monitor_rows_by_account(mon_all_raw, eff_aid)
        ledger_rows = [_copy_ledger_row_for_account(r) for r in ledger_all_raw if row_account_id(r) == eff_aid]
        if ledger_rows:
            annotate_pool_anomalies(ledger_rows)
        base_clean = clean_monitor_timeline_cached(
            mon_path, mon_all=mon_all_raw, five_h_to_weekly=0.25, account_id=eff_aid
        )
    else:
        mon_all = mon_all_raw
        ledger_rows = load_annotated_ledger_cached(led_path)
        base_clean = clean_monitor_timeline_cached(mon_path, mon_all=mon_all_raw, five_h_to_weekly=0.25)

    if ledger_rows:
        overlapping, all_clusters = build_overlap_clusters(ledger_rows)
        gem_ratio, gem_n, gem_cal = estimate_five_h_ratio(
            ledger_rows, monitor_rows=mon_all, pool="gemini", clean_rows=base_clean
        )
        cg_ratio, cg_n, cg_cal = estimate_five_h_ratio(
            ledger_rows, monitor_rows=mon_all, pool="claude_gpt", clean_rows=base_clean
        )
        weekly_rates, model_samples, rate_schedules = calibrate_weekly_model_rates(
            ledger_rows,
            overlapping,
            all_clusters,
            monitor_rows=mon_all,
            clean_rows=base_clean,
            gem_ratio=gem_ratio,
            return_schedules=True,
        )
    else:
        overlapping, all_clusters = set(), []
        gem_ratio, gem_n, gem_cal = estimate_five_h_ratio(
            [], monitor_rows=mon_all, pool="gemini", clean_rows=base_clean
        )
        cg_ratio, cg_n, cg_cal = estimate_five_h_ratio(
            [], monitor_rows=mon_all, pool="claude_gpt", clean_rows=base_clean
        )
        weekly_rates, model_samples, rate_schedules = {}, {}, {}

    snap = {
        "accountId": eff_aid,
        "monStatKey": mon_key,
        "ledgerStatKey": led_key,
        "monAll": mon_all,
        "allMonAll": mon_all_raw,
        "baseClean": base_clean,
        "ledgerRows": ledger_rows,
        "allLedgerRows": ledger_all_raw,
        "overlapping": overlapping,
        "allClusters": all_clusters,
        "gemRatio": float(gem_ratio or DEFAULT_FIVE_H_RATIO),
        "gemN": int(gem_n or 0),
        "gemCal": bool(gem_cal),
        "cgRatio": float(cg_ratio or DEFAULT_FIVE_H_RATIO),
        "cgN": int(cg_n or 0),
        "cgCal": bool(cg_cal),
        "weeklyRates": weekly_rates,
        "modelSamples": model_samples,
        "rateSchedules": rate_schedules,
    }
    if snap_key is not None:
        with _RUNTIME_CACHE_LOCK:
            _cache_put_bounded(_CAL_SNAP_CACHE, snap_key, snap)
    return snap


def _read_transcript_billed_steps_cached(tp, mtime_ns, size):
    """Parse and cache billed steps from a compact transcript.jsonl keyed by `(mtime_ns, size)`."""
    cache_tp = os.path.normcase(os.path.abspath(tp))
    with _LIVE_TR_CACHE_LOCK:
        cached = _LIVE_TR_CACHE.get(cache_tp)
        if cached is not None and cached[0] == mtime_ns and cached[1] == size:
            return cached[2]

    parsed = []
    seen_keys = set()
    try:
        with open(tp, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if (
                    '"input_tokens"' not in line
                    and '"cache_read_tokens"' not in line
                    and '"output_tokens"' not in line
                    and '"CHECKPOINT"' not in line
                ):
                    continue
                s_ln = line.strip()
                if not s_ln:
                    continue
                try:
                    obj = json.loads(s_ln)
                except Exception:
                    continue
                if not isinstance(obj, dict) or obj.get("step_index") is None:
                    continue
                try:
                    step_idx = int(obj["step_index"])
                except (TypeError, ValueError):
                    continue
                try:
                    in_t = int(obj.get("input_tokens") or 0)
                    cr_t = int(obj.get("cache_read_tokens") or 0)
                    out_t = int(obj.get("output_tokens") or 0)
                except (TypeError, ValueError):
                    continue
                if in_t <= 0 and cr_t <= 0 and out_t <= 0:
                    continue
                at_str = str(obj.get("created_at") or "").strip()
                s_key = _step_identity_key(step_idx, at_str)
                if s_key in seen_keys:
                    continue
                seen_keys.add(s_key)
                ep = parse_iso_epoch(at_str)
                sm = str(obj.get("model") or "").strip()
                parsed.append([step_idx, ep, at_str, sm, in_t, cr_t, out_t])
    except Exception:
        return []

    first_m = ""
    for st in parsed:
        if st[3]:
            first_m = st[3]
            break
    last_m = first_m
    final_steps = []
    for st in parsed:
        m_val = st[3]
        if m_val:
            last_m = m_val
        else:
            m_val = last_m
        final_steps.append((st[0], st[1], st[2], m_val or "auto", st[4], st[5], st[6]))

    with _LIVE_TR_CACHE_LOCK:
        _LIVE_TR_CACHE[cache_tp] = (mtime_ns, size, final_steps)
    return final_steps


def collect_live_unrecorded_turns(
    ledger_rows,
    cutoff_ts,
    brain_dir=None,
    account_id=None,
    anchors=None,
    fallback_account_id="",
):
    """
    Pure read-only overlay of in-flight / not-yet-synced transcript steps since `cutoff_ts`.
    Returns virtual turn dicts (`status='in_flight'`) deduplicated against `ledger_rows`
    for attribution reconciliation and hourly buckets only (never persisted or used for calibration).
    """
    bdir = brain_dir or BRAIN_DIR
    if not bdir or not os.path.isdir(bdir):
        return []

    rec_steps_map, rec_wins_map, ws_map = _collect_recorded_index(ledger_rows or [])
    rec_ranges_map = {}
    for r in ledger_rows or []:
        if r.get("tokenSteps"):
            continue
        tok = r.get("tokens") or {}
        st_s = tok.get("stepStart")
        st_e = tok.get("stepEnd")
        if st_s is None or st_e is None:
            continue
        try:
            rng = (int(st_s), int(st_e))
        except (TypeError, ValueError):
            continue
        cuuid = str(r.get("conversationUuid") or "").strip()
        cid = str(r.get("conversationId") or "").strip()
        for k in (cuuid, cid, cid[:8] if cid else "", cuuid[:8] if cuuid else ""):
            if k:
                rec_ranges_map.setdefault(k, []).append(rng)

    cut = float(cutoff_ts or 0.0)
    virtual_rows = []
    try:
        entries = list(os.scandir(bdir))
    except OSError:
        return []

    for ent in entries:
        if not ent.is_dir():
            continue
        conv_uuid = ent.name
        tp = os.path.join(ent.path, ".system_generated", "logs", "transcript.jsonl")
        try:
            st = os.stat(tp)
        except OSError:
            continue
        if cut > 0.0 and st.st_mtime < (cut - 60.0):
            continue

        steps = _read_transcript_billed_steps_cached(tp, st.st_mtime_ns, st.st_size)
        if not steps:
            continue

        rec_steps = set()
        rec_steps.update(rec_steps_map.get(conv_uuid, ()))
        rec_steps.update(rec_steps_map.get(conv_uuid[:8], ()))
        rec_wins = list(rec_wins_map.get(conv_uuid, ())) + list(rec_wins_map.get(conv_uuid[:8], ()))
        rec_rngs = list(rec_ranges_map.get(conv_uuid, ())) + list(rec_ranges_map.get(conv_uuid[:8], ()))

        by_hr_model = {}
        for si, ep, at_str, m_name, in_t, cr_t, out_t in steps:
            eff_ep = float(ep) if ep is not None else float(st.st_mtime)
            if cut > 0.0 and eff_ep < cut:
                continue
            if _is_step_excluded(si, at_str, rec_steps):
                continue
            if rec_rngs and any(ra <= si <= rb for ra, rb in rec_rngs):
                continue
            if ep is not None and rec_wins and any(ws <= ep <= we for ws, we in rec_wins):
                continue
            hr_key = datetime.fromtimestamp(eff_ep).strftime("%Y-%m-%d %H")
            by_hr_model.setdefault((hr_key, m_name), []).append(
                (si, eff_ep, at_str, m_name, in_t, cr_t, out_t)
            )

        ws = ws_map.get(conv_uuid) or ws_map.get(conv_uuid[:8]) or "-"
        for (_hr_key, m_name), grp in by_hr_model.items():
            s_ep = min(x[1] for x in grp)
            e_ep = max(x[1] for x in grp)
            inferred_aid = (
                infer_account_id_for_timestamp(e_ep, anchors, fallback_account_id=fallback_account_id)
                if (anchors or fallback_account_id)
                else ""
            )
            if account_id and account_id != "all":
                eff_v_aid = inferred_aid or LEGACY_ACCOUNT_ID
                if eff_v_aid != account_id:
                    continue
            tin = sum(x[4] for x in grp)
            tcr = sum(x[5] for x in grp)
            tout = sum(x[6] for x in grp)
            v_row = {
                "ts": round(float(e_ep), 3),
                "startTs": round(float(s_ep), 3),
                "startIso": datetime.fromtimestamp(s_ep).astimezone().isoformat(timespec="seconds"),
                "endIso": datetime.fromtimestamp(e_ep).astimezone().isoformat(timespec="seconds"),
                "durationSec": round(max(0.0, e_ep - s_ep), 2),
                "conversationId": conv_uuid[:8],
                "conversationUuid": conv_uuid,
                "workspace": ws,
                "workspacePath": "",
                "model": m_name,
                "invocations": len(grp),
                "terminationReason": "IN_FLIGHT_OVERLAY",
                "status": "in_flight",
                "source": "live_transcript",
                "tokens": {
                    "input": tin,
                    "cacheRead": tcr,
                    "output": tout,
                    "total": tin + tcr + tout,
                    "billedSteps": len(grp),
                    "stepStart": grp[0][0],
                    "stepEnd": grp[-1][0],
                    "models": [m_name],
                },
                "tokenSteps": [
                    {"step": x[0], "at": x[2], "model": x[3], "in": x[4], "cache": x[5], "out": x[6]}
                    for x in grp
                ],
                "pools": {},
            }
            if inferred_aid and inferred_aid != LEGACY_ACCOUNT_ID:
                v_row["accountId"] = inferred_aid
            virtual_rows.append(v_row)
    return virtual_rows


def _build_synced_turn_entry(conv_uuid, group_items, workspace):
    token_steps = []
    step_epochs = []
    search_web_calls = 0
    error_steps = 0
    subagent_calls = 0
    last_model = ""
    for item in group_items:
        obj = item["obj"]
        if str(obj.get("status") or "").upper() == "ERROR" or bool(obj.get("error")):
            error_steps += 1
        for tc in obj.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            tname = str(tc.get("name") or tc.get("tool") or "").strip().lower()
            if tname == "search_web":
                search_web_calls += 1
            elif tname == "invoke_subagent":
                subagent_calls += 1
        if item["billed"]:
            in_t = item["in"]
            cr_t = item["cache"]
            out_t = item["out"]
            step_rec = {
                "step": item["step"],
                "at": str(obj.get("created_at") or ""),
                "type": str(obj.get("type") or ""),
                "in": in_t,
                "cache": cr_t,
                "out": out_t,
            }
            sm = str(obj.get("model") or "").strip()
            if sm:
                step_rec["model"] = sm
                last_model = sm
            token_steps.append(step_rec)
            if item["ep"] is not None:
                step_epochs.append(item["ep"])

    if not token_steps or not step_epochs:
        return None

    s_ep = min(step_epochs)
    e_ep = max(step_epochs)
    total_in = sum(s["in"] for s in token_steps)
    total_cr = sum(s["cache"] for s in token_steps)
    total_out = sum(s["out"] for s in token_steps)

    return {
        "ts": round(float(e_ep), 3),
        "startTs": round(float(s_ep), 3),
        "startIso": datetime.fromtimestamp(s_ep).astimezone().isoformat(timespec="seconds"),
        "endIso": datetime.fromtimestamp(e_ep).astimezone().isoformat(timespec="seconds"),
        "durationSec": round(max(0.0, e_ep - s_ep), 2),
        "conversationId": conv_uuid[:8],
        "conversationUuid": conv_uuid,
        "workspace": workspace or "-",
        "workspacePath": "",
        "model": last_model or "auto",
        "plan": "",
        "invocations": len(token_steps),
        "terminationReason": "TRANSCRIPT_SYNC",
        "status": "transcript_only",
        "source": "transcript_sync",
        "tokens": {
            "input": total_in,
            "cacheRead": total_cr,
            "output": total_out,
            "total": total_in + total_cr + total_out,
            "billedSteps": len(token_steps),
            "compactions": sum(1 for s in token_steps if s["type"] == "CHECKPOINT"),
            "stepStart": token_steps[0]["step"],
            "stepEnd": token_steps[-1]["step"],
            "models": sorted({s["model"] for s in token_steps if s.get("model")}),
            "searchWebCalls": search_web_calls,
            "errorSteps": error_steps,
            "subagentCalls": subagent_calls,
        },
        "tokenSteps": token_steps,
        "pools": {},
    }


def _collect_untracked_from_transcript(conv_uuid, tp, rec_steps, rec_wins, workspace):
    parsed = []
    last_by_step = {}
    try:
        with open(tp, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if not isinstance(obj, dict) or obj.get("step_index") is None:
                    continue
                try:
                    step_idx = int(obj["step_index"])
                except (TypeError, ValueError):
                    continue
                at_str = str(obj.get("created_at") or "").strip()
                try:
                    in_t = int(obj.get("input_tokens") or 0)
                    cr_t = int(obj.get("cache_read_tokens") or 0)
                    out_t = int(obj.get("output_tokens") or 0)
                except (TypeError, ValueError):
                    continue
                billed = (in_t > 0 or cr_t > 0 or out_t > 0)
                ep = parse_iso_epoch(at_str)
                item = {
                    "step": step_idx,
                    "at": at_str,
                    "ep": ep,
                    "type": str(obj.get("type") or ""),
                    "billed": billed,
                    "in": in_t,
                    "cache": cr_t,
                    "out": out_t,
                    "obj": obj,
                }
                prev_pos = last_by_step.get(step_idx)
                if prev_pos is not None:
                    prev_it = parsed[prev_pos]
                    same_instance = (
                        (at_str and at_str == prev_it["at"])
                        or (
                            not prev_it["billed"]
                            and billed
                            and (
                                ep is None
                                or prev_it["ep"] is None
                                or abs(ep - prev_it["ep"]) <= 60.0
                            )
                        )
                        or (not at_str and not prev_it["at"])
                    )
                    if same_instance:
                        if prev_it["billed"] or not billed:
                            continue
                        parsed[prev_pos] = item
                        continue
                last_by_step[step_idx] = len(parsed)
                parsed.append(item)
    except Exception:
        return []

    if not parsed:
        return []

    user_epoch = 0
    for it in parsed:
        if it["type"] == "USER_INPUT":
            user_epoch += 1
        it["user_epoch"] = user_epoch

    raw_groups = []
    cur_group = []
    prev_billed_epoch = None
    prev_billed_ep = None
    for it in parsed:
        st_idx = it["step"]
        ep = it["ep"]
        if it["billed"]:
            already_recorded = _is_step_excluded(st_idx, it["at"], rec_steps) or (
                ep is not None and any(ws <= ep <= we for ws, we in rec_wins)
            )
            if already_recorded:
                if cur_group:
                    raw_groups.append(cur_group)
                    cur_group = []
                prev_billed_epoch = None
                prev_billed_ep = None
                continue
            gap_split = (
                prev_billed_ep is not None
                and ep is not None
                and (ep - prev_billed_ep) > 120.0
            )
            user_split = (
                prev_billed_epoch is not None and it["user_epoch"] != prev_billed_epoch
            )
            if cur_group and (gap_split or user_split):
                raw_groups.append(cur_group)
                cur_group = []
            cur_group.append(it)
            prev_billed_epoch = it["user_epoch"]
            prev_billed_ep = ep
        else:
            if cur_group and it["user_epoch"] == prev_billed_epoch and (
                ep is None or prev_billed_ep is None or (ep - prev_billed_ep) <= 120.0
            ):
                cur_group.append(it)
    if cur_group:
        raw_groups.append(cur_group)

    entries = []
    for grp in raw_groups:
        ent = _build_synced_turn_entry(conv_uuid, grp, workspace)
        if ent is not None:
            entries.append(ent)
    return entries


def sync_untracked_transcripts(
    ledger_path=LEDGER_PATH,
    brain_dir=BRAIN_DIR,
    active_dir=ACTIVE_DIR,
    min_age_sec=90.0,
    now_ts=None,
    stale_active_sec=3600.0,
):
    """
    Discover settled untracked turns (e.g., subagents, swarms, interrupted turns, Hook-OFF)
    from `brain/<uuid>/.system_generated/logs/transcript.jsonl` and append deduplicated
    `status="transcript_only"` rows to `ledger.jsonl`.
    """
    if not os.path.isdir(brain_dir):
        return {"addedTurns": 0, "addedSteps": 0, "scannedFiles": 0}

    cur_ts = float(now_ts) if now_ts is not None else time.time()
    active_ids = set()
    stale_ws_map = {}
    if active_dir and os.path.isdir(active_dir):
        try:
            for fname in os.listdir(active_dir):
                if not fname.endswith(".json"):
                    continue
                stem = fname[:-5]
                af_path = os.path.join(active_dir, fname)
                af_mtime = 0.0
                try:
                    af_mtime = os.path.getmtime(af_path)
                except OSError:
                    af_mtime = cur_ts
                rec = {}
                cid = ""
                rec_ws = ""
                start_ts = 0.0
                try:
                    with open(af_path, "r", encoding="utf-8") as af:
                        rec = json.load(af) or {}
                    cid = str(rec.get("conversationId") or "").strip()
                    rec_ws = str(rec.get("workspace") or "").strip()
                    start_ts = float(rec.get("startTs") or 0.0)
                except Exception:
                    pass

                last_act_ts = max(af_mtime, start_ts)
                is_stale_file = (
                    stale_active_sec is not None
                    and (cur_ts - last_act_ts) >= float(stale_active_sec)
                )
                if is_stale_file:
                    tp_cand = str(rec.get("transcriptPath") or "").strip()
                    if tp_cand.endswith("transcript_full.jsonl"):
                        compact_cand = tp_cand[: -len("transcript_full.jsonl")] + "transcript.jsonl"
                        if os.path.isfile(compact_cand):
                            tp_cand = compact_cand
                    if (not tp_cand or not os.path.isfile(tp_cand)) and (cid or stem):
                        tp_cand = os.path.join(
                            brain_dir, cid or stem, ".system_generated", "logs", "transcript.jsonl"
                        )
                    tr_is_stale = True
                    if tp_cand and os.path.isfile(tp_cand):
                        try:
                            tr_is_stale = (cur_ts - os.path.getmtime(tp_cand)) >= float(stale_active_sec)
                        except OSError:
                            tr_is_stale = False
                    if tr_is_stale:
                        if rec_ws and rec_ws != "-":
                            for k_id in (stem, stem[:8], cid, cid[:8]):
                                if k_id:
                                    stale_ws_map[k_id] = rec_ws
                        try:
                            os.unlink(af_path)
                        except OSError:
                            pass
                        continue

                for k_id in (stem, stem[:8], cid, cid[:8]):
                    if k_id:
                        active_ids.add(k_id)
        except OSError:
            pass

    existing_rows = load_entries(ledger_path)
    rec_steps_map, rec_wins_map, ws_map = _collect_recorded_index(existing_rows)

    try:
        import agy_monitor

        mon_for_anchors = agy_monitor.load_monitor_rows()
    except Exception:
        mon_for_anchors = []
    time_anchors = build_account_time_anchors(mon_rows=mon_for_anchors, ledger_rows=existing_rows)
    fallback_aid = str(load_accounts_registry().get("lastActiveAccountId") or "").strip()

    candidate_entries = []
    scanned_files = 0
    try:
        names = sorted(os.listdir(brain_dir))
    except OSError:
        return {"addedTurns": 0, "addedSteps": 0, "scannedFiles": 0}

    for conv_uuid in names:
        if conv_uuid in active_ids or conv_uuid[:8] in active_ids:
            continue
        tp = os.path.join(brain_dir, conv_uuid, ".system_generated", "logs", "transcript.jsonl")
        if not os.path.isfile(tp):
            continue
        try:
            if (cur_ts - os.path.getmtime(tp)) < float(min_age_sec):
                continue
        except OSError:
            continue
        scanned_files += 1
        rec_steps = set()
        rec_steps.update(rec_steps_map.get(conv_uuid, ()))
        rec_steps.update(rec_steps_map.get(conv_uuid[:8], ()))
        rec_wins = list(rec_wins_map.get(conv_uuid, ())) + list(rec_wins_map.get(conv_uuid[:8], ()))
        ws = (
            ws_map.get(conv_uuid)
            or ws_map.get(conv_uuid[:8])
            or stale_ws_map.get(conv_uuid)
            or stale_ws_map.get(conv_uuid[:8])
            or "-"
        )
        new_ents = _collect_untracked_from_transcript(conv_uuid, tp, rec_steps, rec_wins, ws)
        for ent in new_ents:
            inferred_aid = infer_account_id_for_timestamp(
                ent.get("ts") or ent.get("startTs"), time_anchors, fallback_account_id=fallback_aid
            )
            if inferred_aid and inferred_aid != LEGACY_ACCOUNT_ID:
                ent["accountId"] = inferred_aid
        candidate_entries.extend(new_ents)

    if not candidate_entries:
        return {"addedTurns": 0, "addedSteps": 0, "scannedFiles": scanned_files}

    lock_path = ledger_path + ".lock"
    os.makedirs(os.path.dirname(os.path.abspath(ledger_path)), exist_ok=True)
    with file_lock(lock_path, timeout_sec=10.0):
        latest_rows = load_entries(ledger_path)
        latest_steps_map, latest_wins_map, _ = _collect_recorded_index(latest_rows)
        final_new = []
        for ent in candidate_entries:
            cuuid = ent["conversationUuid"]
            cid = ent["conversationId"]
            seen_s = set()
            seen_s.update(latest_steps_map.get(cuuid, ()))
            seen_s.update(latest_steps_map.get(cid, ()))
            wins = list(latest_wins_map.get(cuuid, ())) + list(latest_wins_map.get(cid, ()))
            ent_tsteps = ent.get("tokenSteps") or []
            if any(_is_step_excluded(s["step"], s.get("at") or "", seen_s) for s in ent_tsteps):
                continue
            mid_ep = ent["ts"]
            if any(ws_a <= mid_ep <= ws_b for ws_a, ws_b in wins):
                continue
            final_new.append(ent)
            for s in ent_tsteps:
                latest_steps_map.setdefault(cuuid, set()).add(_step_identity_key(s["step"], s.get("at") or ""))

        if not final_new:
            return {"addedTurns": 0, "addedSteps": 0, "scannedFiles": scanned_files}

        if os.path.exists(ledger_path):
            shutil.copy2(ledger_path, ledger_path + ".bak")

        merged = latest_rows + final_new
        merged.sort(
            key=lambda r: (
                float(r.get("ts") or parse_iso_epoch(r.get("endIso")) or 0.0),
                float(r.get("startTs") or parse_iso_epoch(r.get("startIso")) or 0.0),
            )
        )
        content = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in merged)
        atomic_write_text(ledger_path, content)
        added_steps = sum(int((r.get("tokens") or {}).get("billedSteps") or 0) for r in final_new)
        return {
            "addedTurns": len(final_new),
            "addedSteps": added_steps,
            "scannedFiles": scanned_files,
        }


def _ledger_row_identity(r):
    try:
        ts_val = round(float(r.get("ts") or 0.0), 3)
    except (TypeError, ValueError):
        ts_val = 0.0
    return (
        str(r.get("conversationId") or ""),
        str(r.get("startIso") or ""),
        str(r.get("endIso") or ""),
        ts_val,
        str(r.get("model") or ""),
    )


def run_backfill():
    brain_map = {}
    uuid_path_map = {}
    if os.path.isdir(BRAIN_DIR):
        for name in os.listdir(BRAIN_DIR):
            tp = os.path.join(BRAIN_DIR, name, ".system_generated", "logs", "transcript.jsonl")
            if os.path.isfile(tp):
                uuid_path_map[name] = tp
                brain_map.setdefault(name[:8], []).append((name, tp))

    rows = load_entries()
    rec_steps_map, _, _ = _collect_recorded_index(rows)
    patches = []
    updated = 0
    enriched = 0
    already = 0
    unmatched = 0

    for r in rows:
        ident = _ledger_row_identity(r)
        tok = r.get("tokens")
        if isinstance(tok, dict) and int(tok.get("billedSteps") or 0) > 0:
            already += 1
            tsteps = r.get("tokenSteps") or []
            needs_enrich = ("searchWebCalls" not in tok) or (
                any(isinstance(s, dict) and not s.get("model") for s in tsteps) and tok.get("models") is None
            )
            if needs_enrich:
                short_id = str(r.get("conversationId") or "")[:8]
                full_uuid = str(r.get("conversationUuid") or "")
                tp_cand = uuid_path_map.get(full_uuid)
                if not tp_cand:
                    cands = brain_map.get(short_id, [])
                    for cand_uuid, cand_tp in cands:
                        tp_cand = cand_tp
                        if not full_uuid:
                            full_uuid = cand_uuid
                        break
                if tp_cand:
                    _ch, models_list, sw_calls, err_steps, sub_calls = enrich_turn_steps_from_transcript(
                        tp_cand, tsteps, tok.get("stepStart"), tok.get("stepEnd")
                    )
                    patches.append((
                        "enrich",
                        ident,
                        {
                            "models": models_list,
                            "searchWebCalls": sw_calls,
                            "errorSteps": err_steps,
                            "subagentCalls": sub_calls,
                            "conversationUuid": full_uuid,
                            "tokenSteps": tsteps,
                        },
                    ))
                    enriched += 1
            continue

        short_id = str(r.get("conversationId") or "")[:8]
        start_ep = r.get("startTs") or parse_iso_epoch(r.get("startIso"))
        end_ep = r.get("ts") or parse_iso_epoch(r.get("endIso"))
        if not short_id or start_ep is None or end_ep is None:
            unmatched += 1
            continue

        candidates = brain_map.get(short_id, [])
        matched_summary = None
        matched_steps = []
        matched_uuid = ""
        for full_uuid, tp in candidates:
            excl = set(rec_steps_map.get(full_uuid, ())) | set(rec_steps_map.get(short_id, ()))
            s_obj, st_list = extract_tokens_by_window(tp, start_ep, end_ep, exclude_steps=excl)
            if s_obj and s_obj["billedSteps"] > 0:
                matched_summary = s_obj
                matched_steps = st_list
                matched_uuid = full_uuid
                break

        if matched_summary:
            patches.append((
                "backfill",
                ident,
                {
                    "startTs": round(float(start_ep), 3),
                    "conversationUuid": matched_uuid,
                    "tokens": matched_summary,
                    "tokenSteps": matched_steps,
                },
            ))
            for st_item in matched_steps:
                if isinstance(st_item, dict) and st_item.get("step") is not None:
                    s_key = _step_identity_key(st_item["step"], st_item.get("at") or "")
                    rec_steps_map.setdefault(matched_uuid, set()).add(s_key)
                    rec_steps_map.setdefault(short_id, set()).add(s_key)
            updated += 1
        else:
            unmatched += 1

    if patches:
        with file_lock(LEDGER_PATH + ".lock", timeout_sec=10.0):
            latest_rows = load_entries(LEDGER_PATH)
            id_to_indices = {}
            for li, lr in enumerate(latest_rows):
                id_to_indices.setdefault(_ledger_row_identity(lr), []).append(li)
            applied_updated = 0
            applied_enriched = 0
            for kind, ident, data in patches:
                idxs = id_to_indices.get(ident) or []
                if len(idxs) != 1:
                    continue
                target_r = latest_rows[idxs[0]]
                if kind == "backfill":
                    t_tok = target_r.get("tokens")
                    if isinstance(t_tok, dict) and int(t_tok.get("billedSteps") or 0) > 0:
                        continue
                    target_r["startTs"] = data["startTs"]
                    target_r["conversationUuid"] = data["conversationUuid"]
                    target_r["tokens"] = data["tokens"]
                    target_r["tokenSteps"] = data["tokenSteps"]
                    applied_updated += 1
                elif kind == "enrich":
                    t_tok = target_r.get("tokens")
                    if not isinstance(t_tok, dict) or int(t_tok.get("billedSteps") or 0) <= 0:
                        continue
                    t_tok["models"] = data["models"]
                    t_tok["searchWebCalls"] = data["searchWebCalls"]
                    t_tok["errorSteps"] = data["errorSteps"]
                    t_tok["subagentCalls"] = data["subagentCalls"]
                    target_r["tokenSteps"] = data["tokenSteps"]
                    if data["conversationUuid"] and not target_r.get("conversationUuid"):
                        target_r["conversationUuid"] = data["conversationUuid"]
                    applied_enriched += 1
            if applied_updated > 0 or applied_enriched > 0:
                if os.path.exists(LEDGER_PATH):
                    shutil.copy2(LEDGER_PATH, LEDGER_PATH + ".bak")
                content = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in latest_rows)
                atomic_write_text(LEDGER_PATH, content)
            updated = applied_updated
            enriched = applied_enriched

    sync_res = sync_untracked_transcripts(
        ledger_path=LEDGER_PATH,
        brain_dir=BRAIN_DIR,
        active_dir=ACTIVE_DIR,
    )
    added_turns = sync_res["addedTurns"]
    added_steps = sync_res["addedSteps"]

    if updated == 0 and enriched == 0 and added_turns == 0:
        safe_print(
            f"回填检查完成：已有 Token 明细 {already} 条，新增回填 0 条，补充标记 0 条，"
            f"未入账补录 0 条（未匹配 {unmatched} 条）。"
        )
        return

    safe_print(
        f"历史回填成功：补齐旧记录 {updated} 条，补充逐 step 模型与工具标记 {enriched} 条，"
        f"补录遗漏对话 {added_turns} 轮（{added_steps} 步），原有 {already} 条，未匹配 {unmatched} 条。\n"
        f"（原账本已自动备份至 {LEDGER_PATH}.bak）"
    )


def annotate_pool_anomalies(rows):
    """Classify turn-level resets vs rollbacks across chronological turns."""
    ordered = []
    for idx, r in enumerate(rows):
        s_ep = r.get("startTs") or parse_iso_epoch(r.get("startIso")) or 0.0
        e_ep = r.get("ts") or parse_iso_epoch(r.get("endIso")) or s_ep
        ordered.append((float(e_ep), float(s_ep), idx, r))
    ordered.sort(key=lambda x: (x[0], x[1], x[2]))

    cur_resets_at = {}
    high_water = {}
    win_epoch = {}
    prev_end_ep = {}

    for e_ep, s_ep, _idx, r in ordered:
        aid = row_account_id(r)
        pools = r.get("pools") or {}
        any_mid_reset = False
        any_false_reset = False

        for pk in POOL_KEYS:
            p = pools.get(pk)
            if not isinstance(p, dict) or p.get("start") is None or p.get("end") is None:
                continue
            state_k = (aid, pk)
            s_val = float(p["start"])
            e_val = float(p["end"])
            r_at = str(p.get("resetsAt") or "")
            raw_reset = bool(p.get("reset"))

            prev_r_at = cur_resets_at.get(state_k)
            prev_hw = high_water.get(state_k)
            last_ep = prev_end_ep.get(state_k)
            r_changed = bool(
                prev_r_at
                and r_at
                and (r_at != prev_r_at)
                and not ((prev_hw or 0.0) <= 1e-6 and s_val <= 1e-6 and e_val <= 1e-6)
            )

            between_reset = False
            mid_reset = False
            false_reset = False

            if raw_reset:
                if r_changed or ((not prev_r_at or not r_at) and e_val < 3.0 and (s_val - e_val) > 3.0):
                    mid_reset = True
                else:
                    false_reset = True
            else:
                if r_changed:
                    between_reset = True
                elif (not prev_r_at or not r_at) and (prev_hw is not None) and s_val < 1.0 and prev_hw > 3.0:
                    between_reset = True

            idle_reconciled = (
                (not between_reset)
                and (not mid_reset)
                and (not false_reset)
                and (not r_at)
                and (prev_hw is not None)
                and (last_ep is not None)
                and ((s_ep - last_ep) > 1800.0)
                and ((prev_hw - s_val) > 0.35)
            )

            if between_reset or mid_reset:
                win_epoch[state_k] = win_epoch.get(state_k, 0) + 1
                cur_resets_at[state_k] = r_at or prev_r_at
                prev_hw = None
            elif idle_reconciled:
                prev_hw = s_val
            elif r_at and not prev_r_at:
                cur_resets_at[state_k] = r_at

            stale_start = (
                (not between_reset)
                and (not mid_reset)
                and (not false_reset)
                and (prev_hw is not None)
                and (s_val < prev_hw - 1e-5)
            )

            p["_between_reset"] = between_reset
            p["_mid_reset"] = mid_reset
            p["_false_reset"] = false_reset
            p["_stale_start"] = stale_start
            p["_win_epoch"] = win_epoch.get(state_k, 0)

            if mid_reset:
                high_water[state_k] = e_val
                any_mid_reset = True
            elif false_reset:
                if prev_hw is not None:
                    high_water[state_k] = max(prev_hw, e_val)
                else:
                    high_water[state_k] = e_val
                any_false_reset = True
            else:
                base_hw = prev_hw if prev_hw is not None else s_val
                high_water[state_k] = e_val if r.get("status") == "long_gap" else max(base_hw, e_val)

            prev_end_ep[state_k] = e_ep

        r["_any_mid_reset"] = any_mid_reset
        r["_any_false_reset"] = any_false_reset


def build_overlap_clusters(rows):
    """Group rows whose [start, end] intervals overlap by >2.0s into connected clusters."""
    intervals = []
    for idx, r in enumerate(rows):
        s_ep = r.get("startTs") or parse_iso_epoch(r.get("startIso"))
        e_ep = r.get("ts") or parse_iso_epoch(r.get("endIso"))
        if s_ep is not None and e_ep is not None:
            intervals.append((float(s_ep), float(e_ep), idx, r))

    intervals.sort(key=lambda x: (x[0], x[1], x[2]))
    overlapping = set()
    n = len(intervals)
    for i in range(n):
        s1, e1, idx1, _ = intervals[i]
        limit = e1 - 2.0
        for j in range(i + 1, n):
            s2, e2, idx2, _ = intervals[j]
            if s2 >= limit:
                break
            if (e1 if e1 < e2 else e2) - s2 > 2.0:
                overlapping.add(idx1)
                overlapping.add(idx2)

    clusters = []
    for s_ep, e_ep, idx, r in intervals:
        if not clusters:
            clusters.append([s_ep, e_ep, [(idx, r)]])
        else:
            prev_s, prev_e, prev_items = clusters[-1]
            if prev_e - s_ep > 2.0:
                if e_ep > prev_e:
                    clusters[-1][1] = e_ep
                prev_items.append((idx, r))
            else:
                clusters.append([s_ep, e_ep, [(idx, r)]])
    return overlapping, clusters


def _robust_median(vals):
    if not vals:
        return None
    med = statistics.median(vals)
    if len(vals) < 4:
        return med
    mad = statistics.median(abs(v - med) for v in vals)
    if mad <= 1e-9:
        return med
    tol = max(3.5 * mad, 0.02 * abs(med))
    inliers = [v for v in vals if abs(v - med) <= tol]
    return statistics.median(inliers) if inliers else med


def estimate_five_h_ratio(rows, monitor_rows=None, pool="gemini", default_ratio=DEFAULT_FIVE_H_RATIO, clean_rows=None):
    """
    Dynamically estimate `Δ5h / ΔWeekly` (e.g. 4.0 on Google AI Ultra) from clean
    non-reset ledger turns and denoised monitor ticks.
    Returns `(ratio, sample_count, calibrated_bool)`.
    """
    samples = []
    is_3p = pool in ("claude_gpt", "3p", "cg")
    pk5 = "claude_gpt_5h" if is_3p else "gemini_5h"
    pkw = "claude_gpt_weekly" if is_3p else "gemini_weekly"

    for r in rows or []:
        if r.get("status") != "ok" or r.get("_any_mid_reset") or r.get("_any_false_reset"):
            continue
        m_name = str(r.get("model") or "")
        if is_third_party_model(m_name) != is_3p:
            continue
        pools = r.get("pools") or {}
        p5 = pools.get(pk5) or {}
        pw = pools.get(pkw) or {}
        if p5.get("_mid_reset") or p5.get("_false_reset") or pw.get("_mid_reset") or pw.get("_false_reset"):
            continue
        if p5.get("start") is None or pw.get("start") is None:
            continue
        d5 = float(p5.get("delta") or 0.0)
        dw = float(pw.get("delta") or 0.0)
        if dw >= 0.01 and d5 >= 0.02:
            ratio = d5 / dw
            if 0.5 <= ratio <= 20.0:
                samples.append(ratio)

    if clean_rows is None and monitor_rows:
        import agy_monitor

        clean_rows = agy_monitor.clean_monitor_timeline(monitor_rows)

    if clean_rows:
        dk5, dkw = ("dc5", "dcw") if is_3p else ("dg5", "dgw")
        rk5, rkw = ("c5", "cw") if is_3p else ("g5", "gw")
        for c in clean_rows:
            if c["window_resets"][rk5] or c["window_resets"][rkw]:
                continue
            if c["reset_flags"][rk5] or c["reset_flags"][rkw]:
                continue
            d5 = float(c.get(dk5) or 0.0)
            dw = float(c.get(dkw) or 0.0)
            if dw >= 0.01 and d5 >= 0.02:
                ratio = d5 / dw
                if 0.5 <= ratio <= 20.0:
                    samples.append(ratio)

    if len(samples) >= 3:
        med = _robust_median(samples)
        if med is not None and 0.5 <= med <= 20.0:
            return round(float(med), 6), len(samples), True
    return float(default_ratio), len(samples), False


def _is_quiet_golden_interval(
    s_ts, e_ts, s_gw, e_gw, s_g5, e_g5, mon_ts, mon_ok, is_3p=False, window_sec=150.0, weekly_only=False
):
    if not mon_ts or s_ts is None or e_ts is None:
        return False
    if s_gw is None or e_gw is None:
        return False
    if (not weekly_only) and (s_g5 is None or e_g5 is None):
        return False
    k5, kw = ("c5", "cw") if is_3p else ("g5", "gw")
    i0 = bisect.bisect_left(mon_ts, float(s_ts) - window_sec)
    i1 = bisect.bisect_right(mon_ts, float(s_ts) - 1.0)
    pre = mon_ok[i0:i1]
    j0 = bisect.bisect_left(mon_ts, float(e_ts) + 1.0)
    j1 = bisect.bisect_right(mon_ts, float(e_ts) + window_sec)
    post = mon_ok[j0:j1]
    if len(pre) < 2 or len(post) < 2:
        return False
    if any(m.get(kw) is None for m in pre) or any(m.get(kw) is None for m in post):
        return False
    pre_w = [float(m[kw]) for m in pre]
    post_w = [float(m[kw]) for m in post]
    if (max(pre_w) - min(pre_w)) >= 1e-4 or (max(post_w) - min(post_w)) >= 1e-4:
        return False
    if abs(pre_w[-1] - float(s_gw)) >= 1e-4 or abs(post_w[0] - float(e_gw)) >= 1e-4:
        return False

    if not weekly_only:
        if any(m.get(k5) is None for m in pre) or any(m.get(k5) is None for m in post):
            return False
        pre_5 = [float(m[k5]) for m in pre]
        post_5 = [float(m[k5]) for m in post]
        if (max(pre_5) - min(pre_5)) >= 1e-4 or (max(post_5) - min(post_5)) >= 1e-4:
            return False
        if abs(pre_5[-1] - float(s_g5)) >= 1e-4 or abs(post_5[0] - float(e_g5)) >= 1e-4:
            return False
    return True


def _collect_isolated_transcript_golden_samples(rows, mon_ts, mon_ok, gem_ratio, gem_5h_to_w):
    """
    Collect high-confidence golden samples from isolated `transcript_only` turns using
    1-minute monitor plateaus (requires >=2 flat pre-ticks and >=3 flat post-ticks).
    """
    if not mon_ts or not mon_ok or not rows:
        return {}

    intervals_by_pool = {False: [], True: []}
    for i, r in enumerate(rows):
        st = r.get("startTs") or parse_iso_epoch(r.get("startIso"))
        et = r.get("ts") or parse_iso_epoch(r.get("endIso")) or st
        if st is None or et is None:
            continue
        by_m = split_turn_steps_by_model(r)
        models_in_row = list(by_m.keys()) if by_m else [str(r.get("model") or "auto")]
        for is_3p in {is_third_party_model(mk) for mk in models_in_row}:
            intervals_by_pool[is_3p].append((float(st), float(et), i))

    collected = {}
    for idx, r in enumerate(rows):
        if r.get("status") != "transcript_only":
            continue
        tok = r.get("tokens") or {}
        if int(tok.get("searchWebCalls") or 0) > 0 or int(tok.get("errorSteps") or 0) > 0:
            continue
        eq1m = eq_input_1m(tok)
        if eq1m < 0.005:
            continue
        by_m = split_turn_steps_by_model(r)
        if by_m is not None and len(by_m) >= 2:
            continue
        m = next(iter(by_m.keys())) if (by_m and len(by_m) == 1) else str(r.get("model") or "auto")
        if not m or m == "auto":
            continue
        is_3p = is_third_party_model(m)
        s_ep = r.get("startTs") or parse_iso_epoch(r.get("startIso"))
        e_ep = r.get("ts") or parse_iso_epoch(r.get("endIso"))
        if s_ep is None or e_ep is None:
            continue
        s_ep = float(s_ep)
        e_ep = float(e_ep)
        if any(
            i != idx and ts_e >= s_ep - 90.0 and ts_s <= e_ep + 180.0
            for ts_s, ts_e, i in intervals_by_pool[is_3p]
        ):
            continue

        bi = bisect.bisect_right(mon_ts, s_ep - 1.0) - 1
        ai = bisect.bisect_left(mon_ts, e_ep + 1.0)
        if bi < 1 or ai + 2 >= len(mon_ok):
            continue
        mb0, mb1 = mon_ok[bi - 1], mon_ok[bi]
        ma0, ma1, ma2 = mon_ok[ai], mon_ok[ai + 1], mon_ok[ai + 2]
        if (s_ep - float(mb1["ts"])) > 180.0 or (float(ma0["ts"]) - e_ep) > 180.0:
            continue
        if (float(mb1["ts"]) - float(mb0["ts"])) > 180.0 or (float(ma2["ts"]) - float(ma0["ts"])) > 300.0:
            continue

        k5, kw = ("c5", "cw") if is_3p else ("g5", "gw")
        if any(x.get(kw) is None for x in (mb0, mb1, ma0, ma1, ma2)):
            continue
        r_pre = ((mb1.get("resets") or {}).get(kw)) or ""
        r_post = ((ma0.get("resets") or {}).get(kw)) or ""
        if r_pre != r_post:
            continue
        if any(
            any("reset" in str(ev) or "stale" in str(ev) for ev in (x.get("events") or []))
            for x in (mb0, mb1, ma0, ma1, ma2)
        ):
            continue
        pre_w0, pre_w1 = float(mb0[kw]), float(mb1[kw])
        post_ws = (float(ma0[kw]), float(ma1[kw]), float(ma2[kw]))
        if abs(pre_w0 - pre_w1) >= 1e-4 or (max(post_ws) - min(post_ws)) >= 1e-4:
            continue
        dw = float(ma0[kw]) - pre_w1
        if dw <= 0.0:
            continue

        if is_3p:
            val = dw / eq1m
        else:
            if any(x.get(k5) is None for x in (mb0, mb1, ma0, ma1, ma2)):
                continue
            pre_50, pre_51 = float(mb0[k5]), float(mb1[k5])
            post_5s = (float(ma0[k5]), float(ma1[k5]), float(ma2[k5]))
            if abs(pre_50 - pre_51) >= 1e-4 or (max(post_5s) - min(post_5s)) >= 1e-4:
                continue
            d5 = float(ma0[k5]) - pre_51
            if d5 <= 0.0 or abs((d5 / dw) - gem_ratio) / gem_ratio > 0.015:
                continue
            val = (d5 * gem_5h_to_w) / eq1m

        collected.setdefault(m, []).append((s_ep, val))
    return collected


def _detect_rate_regime_shift(samples):
    """
    Detect an unannounced regime step change in timestamped calibration samples
    `[(ts, val, is_golden), ...]`. Returns schedule metadata dict or None.
    """
    pts = sorted(samples, key=lambda x: x[0])
    n = len(pts)
    if n < 4:
        return None

    best = None
    for k in range(2, n - 1):
        head = pts[:k]
        tail = pts[k:]
        h_vals = [x[1] for x in head]
        t_vals = [x[1] for x in tail]
        h_g = [x[1] for x in head if x[2]]
        t_g = [x[1] for x in tail if x[2]]
        h_med = _robust_median(h_g if len(h_g) >= 2 else h_vals)
        t_med = _robust_median(t_g if len(t_g) >= 2 else t_vals)
        if not h_med or not t_med or h_med <= 1e-6 or t_med <= 1e-6:
            continue
        ratio = t_med / h_med
        if not (ratio >= 1.35 or ratio <= 1.0 / 1.35):
            continue

        tol_t = max(0.10 * t_med, 0.005)
        tol_h = max(0.15 * h_med, 0.005)
        tol_h_tight = max(0.12 * h_med, 0.005)
        t_inliers = [v for v in t_vals if abs(v - t_med) <= tol_t]
        h_inliers = [v for v in h_vals if abs(v - h_med) <= tol_h_tight]
        if len(t_inliers) < 2 or (len(t_inliers) / len(t_vals)) < 0.75:
            continue
        if len(h_inliers) < 2 or (len(h_inliers) / len(h_vals)) < 0.60:
            continue
        if abs(t_vals[0] - t_med) > tol_t or abs(t_vals[-1] - t_med) > tol_t:
            continue
        if any(abs(v - h_med) <= tol_h for v in t_vals):
            continue
        if not t_g and len(t_inliers) < 3:
            continue

        err = sum(min(abs(v - h_med) / h_med, 1.0) for v in h_vals) + sum(
            min(abs(v - t_med) / t_med, 1.0) for v in t_vals
        )
        if best is None or err < best[0]:
            best = (err, k, head, tail, h_med, t_med, t_g, t_vals)

    if best is None:
        return None
    _, _k, _head, tail, h_med, t_med, t_g, t_vals = best
    shift_ts = float(tail[0][0])
    return {
        "prevRate": h_med,
        "newRate": t_med,
        "shiftTs": shift_ts,
        "shiftIso": datetime.fromtimestamp(shift_ts).strftime("%Y-%m-%d %H:%M"),
        "segments": ((0.0, h_med), (shift_ts, t_med)),
        "activeSamples": list(t_g if len(t_g) >= 2 else t_vals),
    }


def calibrate_weekly_model_rates(
    rows,
    overlapping_indices,
    all_clusters,
    monitor_rows=None,
    clean_rows=None,
    gem_ratio=None,
    return_schedules=False,
):
    """
    Calibrate Weekly % per 1M Equivalent Input per model:
      - Uses dynamically inferred 5h:Weekly ratio (`estimate_five_h_ratio`) when 5h pool exists,
        preserving 4x precision while generalizing beyond AI Ultra (4:1).
      - Falls back cleanly to weekly-only delta when 5h pool is absent.
      - Prefers quiet-window golden samples (`monitor_rows`), supplements with isolated
        `transcript_only` monitor-verified samples, detects mid-history regime shifts
        (returning piecewise rate schedules when `return_schedules=True`), and runs Pass-2
        residual solver for clean mixed-model turns.
    """
    if gem_ratio is None:
        gem_ratio, _, _ = estimate_five_h_ratio(
            rows, monitor_rows=monitor_rows, pool="gemini", clean_rows=clean_rows
        )
    gem_5h_to_w = 1.0 / float(gem_ratio)

    mon_ok = []
    mon_ts = []
    if monitor_rows:
        mon_ok = sorted(
            (
                m
                for m in monitor_rows
                if m.get("ok")
                and m.get("billingMode") != "paygo"
                and m.get("gw") is not None
                and m.get("ts") is not None
            ),
            key=lambda x: float(x["ts"]),
        )
        mon_ts = [float(m["ts"]) for m in mon_ok]

    regular_samples = {}
    golden_samples = {}
    pass2_candidates = []

    for idx, r in enumerate(rows):
        if idx in overlapping_indices or r.get("status") != "ok":
            continue
        if r.get("_any_mid_reset"):
            continue
        tok = r.get("tokens") or {}
        if int(tok.get("searchWebCalls") or 0) > 0 or int(tok.get("errorSteps") or 0) > 0:
            continue
        eq1m = eq_input_1m(tok)
        if eq1m < 0.003:
            continue
        by_m = split_turn_steps_by_model(r)
        if by_m is not None and len(by_m) >= 2:
            pass2_candidates.append((r, by_m))
            continue

        m = next(iter(by_m.keys())) if (by_m and len(by_m) == 1) else str(r.get("model") or "auto")
        pools = r.get("pools") or {}
        s_ep = r.get("startTs") or parse_iso_epoch(r.get("startIso"))
        e_ep = r.get("ts") or parse_iso_epoch(r.get("endIso"))
        sample_ts = float(s_ep if s_ep is not None else (e_ep if e_ep is not None else 0.0))

        if is_third_party_model(m):
            p5 = pools.get("claude_gpt_5h") or {}
            pw = pools.get("claude_gpt_weekly") or {}
            if pw.get("_mid_reset") or pw.get("_false_reset") or pw.get("start") is None:
                continue
            dw = float(pw.get("delta") or 0.0)
            if dw < 0.0:
                continue
            val = dw / eq1m
            regular_samples.setdefault(m, []).append((sample_ts, val))
            weekly_only = p5.get("start") is None
            if _is_quiet_golden_interval(
                s_ep, e_ep, pw.get("start"), pw.get("end"), p5.get("start"), p5.get("end"),
                mon_ts, mon_ok, is_3p=True, weekly_only=weekly_only
            ):
                golden_samples.setdefault(m, []).append((sample_ts, val))
        else:
            p5 = pools.get("gemini_5h") or {}
            pw = pools.get("gemini_weekly") or {}
            if p5.get("_mid_reset") or p5.get("_false_reset") or pw.get("_false_reset"):
                continue
            if pw.get("start") is None:
                continue
            dw = float(pw.get("delta") or 0.0)
            has_5h = p5.get("start") is not None and p5.get("end") is not None
            if has_5h:
                d5 = float(p5.get("delta") or 0.0)
                if d5 < 0.0 or dw < 0.0:
                    continue
                if d5 == 0.0 and dw != 0.0:
                    continue
                if dw > 0.0 and abs((d5 / dw) - gem_ratio) / gem_ratio > 0.05:
                    continue
                val = (d5 * gem_5h_to_w) / eq1m
                regular_samples.setdefault(m, []).append((sample_ts, val))
                if (dw <= 0.0 or abs((d5 / dw) - gem_ratio) / gem_ratio <= 0.015) and _is_quiet_golden_interval(
                    s_ep, e_ep, pw.get("start"), pw.get("end"), p5.get("start"), p5.get("end"),
                    mon_ts, mon_ok, is_3p=False, weekly_only=False
                ):
                    golden_samples.setdefault(m, []).append((sample_ts, val))
            else:
                if dw < 0.0:
                    continue
                val = dw / eq1m
                regular_samples.setdefault(m, []).append((sample_ts, val))
                if _is_quiet_golden_interval(
                    s_ep, e_ep, pw.get("start"), pw.get("end"), None, None,
                    mon_ts, mon_ok, is_3p=False, weekly_only=True
                ):
                    golden_samples.setdefault(m, []).append((sample_ts, val))

    for s_ep, e_ep, items in all_clusters:
        if len(items) < 2:
            continue
        cluster_rows = [r for _, r in items]
        if any(
            r.get("status") != "ok"
            or r.get("_any_false_reset")
            or r.get("_any_mid_reset")
            or int((r.get("tokens") or {}).get("billedSteps") or 0) <= 0
            or int((r.get("tokens") or {}).get("searchWebCalls") or 0) > 0
            or int((r.get("tokens") or {}).get("errorSteps") or 0) > 0
            for r in cluster_rows
        ):
            continue

        row_models = set()
        has_mixed = False
        for r in cluster_rows:
            bm = split_turn_steps_by_model(r)
            if bm is not None and len(bm) >= 2:
                has_mixed = True
                break
            eff_m = next(iter(bm.keys())) if (bm and len(bm) == 1) else str(r.get("model") or "auto")
            row_models.add(eff_m)
        if has_mixed or len(row_models) != 1:
            continue
        m = next(iter(row_models))

        cluster_eq1m = sum(eq_input_1m(r.get("tokens") or {}) for r in cluster_rows)
        if cluster_eq1m < 0.005:
            continue

        is_3p_m = is_third_party_model(m)
        pk5 = "claude_gpt_5h" if is_3p_m else "gemini_5h"
        pkw = "claude_gpt_weekly" if is_3p_m else "gemini_weekly"

        s5_list, e5_list, sw_list, ew_list = [], [], [], []
        epochs_5h = set()
        for r in cluster_rows:
            p5 = (r.get("pools") or {}).get(pk5) or {}
            pw = (r.get("pools") or {}).get(pkw) or {}
            epochs_5h.add(p5.get("_win_epoch", 0))
            if p5.get("start") is not None and p5.get("end") is not None:
                s5_list.append(float(p5["start"]))
                e5_list.append(float(p5["end"]))
            if pw.get("start") is not None and pw.get("end") is not None:
                sw_list.append(float(pw["start"]))
                ew_list.append(float(pw["end"]))

        if not sw_list:
            continue

        s_wk, e_wk = min(sw_list), max(ew_list)
        c_dw = e_wk - s_wk
        if c_dw < -1e-6:
            continue
        c_dw = max(0.0, c_dw)

        has_5h = (len(epochs_5h) == 1 and len(s5_list) == len(cluster_rows))
        if has_5h:
            s_5h, e_5h = min(s5_list), max(e5_list)
            c_d5 = e_5h - s_5h
            if c_d5 < -1e-6:
                continue
            c_d5 = max(0.0, c_d5)
        else:
            s_5h = e_5h = None
            c_d5 = None

        c_ts = float(s_ep if s_ep is not None else (e_ep if e_ep is not None else 0.0))
        if is_3p_m:
            val = c_dw / cluster_eq1m
            regular_samples.setdefault(m, []).append((c_ts, val))
            if _is_quiet_golden_interval(
                s_ep, e_ep, s_wk, e_wk, s_5h, e_5h, mon_ts, mon_ok, is_3p=True, weekly_only=(not has_5h)
            ):
                golden_samples.setdefault(m, []).append((c_ts, val))
        elif has_5h:
            if c_d5 == 0.0 and c_dw != 0.0:
                continue
            if c_d5 > 0.0 and (c_dw <= 0.0 or abs((c_d5 / c_dw) - gem_ratio) / gem_ratio > 0.05):
                continue
            val = (c_d5 * gem_5h_to_w) / cluster_eq1m
            regular_samples.setdefault(m, []).append((c_ts, val))
            if (c_dw <= 0.0 or abs((c_d5 / c_dw) - gem_ratio) / gem_ratio <= 0.015) and _is_quiet_golden_interval(
                s_ep, e_ep, s_wk, e_wk, s_5h, e_5h, mon_ts, mon_ok, is_3p=False, weekly_only=False
            ):
                golden_samples.setdefault(m, []).append((c_ts, val))
        else:
            val = c_dw / cluster_eq1m
            regular_samples.setdefault(m, []).append((c_ts, val))
            if _is_quiet_golden_interval(
                s_ep, e_ep, s_wk, e_wk, None, None, mon_ts, mon_ok, is_3p=False, weekly_only=True
            ):
                golden_samples.setdefault(m, []).append((c_ts, val))

    # Merge isolated monitor-verified transcript_only golden samples when hook data is missing
    if mon_ok:
        ts_golden = _collect_isolated_transcript_golden_samples(
            rows, mon_ts, mon_ok, gem_ratio, gem_5h_to_w
        )
        for m, pts in ts_golden.items():
            regular_samples.setdefault(m, []).extend(pts)
            golden_samples.setdefault(m, []).extend(pts)

    rates_weekly = {}
    selected_samples = {}
    rate_schedules = {}
    for m in sorted(set(regular_samples.keys()) | set(golden_samples.keys())):
        g_pairs = golden_samples.get(m, [])
        r_pairs = regular_samples.get(m, [])
        g_set = set(g_pairs)
        combined = []
        seen_pairs = set()
        for pt in r_pairs:
            if pt not in seen_pairs:
                seen_pairs.add(pt)
                combined.append((pt[0], pt[1], pt in g_set))
        for pt in g_pairs:
            if pt not in seen_pairs:
                seen_pairs.add(pt)
                combined.append((pt[0], pt[1], True))

        shift = _detect_rate_regime_shift(combined)
        if shift is not None:
            rates_weekly[m] = shift["newRate"]
            selected_samples[m] = shift["activeSamples"]
            rate_schedules[m] = shift
            continue

        g_vals = [pt[1] for pt in g_pairs]
        r_vals = [pt[1] for pt in r_pairs]
        chosen = g_vals if (len(g_vals) >= 2 or (len(g_vals) == 1 and len(r_vals) <= 2)) else r_vals
        if chosen:
            selected_samples[m] = chosen
            rates_weekly[m] = _robust_median(chosen)

    # Pass 2: residual solver for clean mixed turns
    pass2_regular = {}
    pass2_golden = {}
    pass2_preres_fallback = {}
    for r, by_m in pass2_candidates:
        unknown = [mk for mk in by_m if mk not in rates_weekly]
        if len(unknown) != 1:
            continue
        mu = unknown[0]
        eq_u = eq_input_1m(by_m[mu])
        if eq_u < 0.02:
            continue

        pools = r.get("pools") or {}
        s_ep = r.get("startTs") or parse_iso_epoch(r.get("startIso"))
        e_ep = r.get("ts") or parse_iso_epoch(r.get("endIso"))
        mix_ts = float(s_ep if s_ep is not None else (e_ep if e_ep is not None else 0.0))
        is_3p_mu = is_third_party_model(mu)
        known_est = 0.0
        for mk in by_m:
            if mk == mu or is_third_party_model(mk) != is_3p_mu:
                continue
            r_mk, _, _ = resolve_model_rate(
                mk, rates_weekly, at_ts=mix_ts, rate_schedules=rate_schedules
            )
            known_est += eq_input_1m(by_m[mk]) * float(r_mk or 0.0)

        if is_third_party_model(mu):
            p5 = pools.get("claude_gpt_5h") or {}
            pw = pools.get("claude_gpt_weekly") or {}
            if pw.get("_mid_reset") or pw.get("_false_reset") or pw.get("start") is None:
                continue
            obs_w = float(pw.get("delta") or 0.0)
            if obs_w <= 0.0:
                continue
            resid = obs_w - known_est
            if resid >= 0.0:
                val = resid / eq_u
                pass2_regular.setdefault(mu, []).append(val)
                if _is_quiet_golden_interval(
                    s_ep, e_ep, pw.get("start"), pw.get("end"), p5.get("start"), p5.get("end"),
                    mon_ts, mon_ok, is_3p=True, weekly_only=(p5.get("start") is None)
                ):
                    pass2_golden.setdefault(mu, []).append(val)
        else:
            p5 = pools.get("gemini_5h") or {}
            pw = pools.get("gemini_weekly") or {}
            if p5.get("_mid_reset") or p5.get("_false_reset") or pw.get("_false_reset"):
                continue
            if pw.get("start") is None:
                continue
            dw = float(pw.get("delta") or 0.0)
            has_5h = p5.get("start") is not None and p5.get("end") is not None
            if has_5h:
                d5 = float(p5.get("delta") or 0.0)
                if d5 >= 0.0 and dw > 0.0 and abs((d5 / dw) - gem_ratio) / gem_ratio <= 0.05:
                    resid = (d5 * gem_5h_to_w) - known_est
                    if resid >= 0.0:
                        val = resid / eq_u
                        pass2_regular.setdefault(mu, []).append(val)
                        if abs((d5 / dw) - gem_ratio) / gem_ratio <= 0.015 and _is_quiet_golden_interval(
                            s_ep, e_ep, pw.get("start"), pw.get("end"), p5.get("start"), p5.get("end"),
                            mon_ts, mon_ok, is_3p=False, weekly_only=False
                        ):
                            pass2_golden.setdefault(mu, []).append(val)
                elif (
                    not p5.get("reset")
                    and not p5.get("_mid_reset")
                    and not p5.get("_false_reset")
                    and d5 >= 1.0
                    and dw > 0.0
                ):
                    preres_excess = dw - (d5 * gem_5h_to_w)
                    if 0.15 <= preres_excess <= 2.05:
                        resid = (d5 * gem_5h_to_w) - known_est
                        if resid > 0.0:
                            val = resid / eq_u
                            if val > 0.0:
                                pass2_preres_fallback.setdefault(mu, []).append(val)
            else:
                if dw <= 0.0:
                    continue
                resid = dw - known_est
                if resid >= 0.0:
                    val = resid / eq_u
                    pass2_regular.setdefault(mu, []).append(val)
                    if _is_quiet_golden_interval(
                        s_ep, e_ep, pw.get("start"), pw.get("end"), None, None,
                        mon_ts, mon_ok, is_3p=False, weekly_only=True
                    ):
                        pass2_golden.setdefault(mu, []).append(val)

    for mu in sorted(set(pass2_regular.keys()) | set(pass2_golden.keys()) | set(pass2_preres_fallback.keys())):
        if mu in rates_weekly:
            continue
        g_vals = pass2_golden.get(mu, [])
        r_vals = pass2_regular.get(mu, [])
        if g_vals or r_vals:
            chosen = g_vals if (len(g_vals) >= 2 or (len(g_vals) == 1 and len(r_vals) <= 2)) else r_vals
        else:
            chosen = pass2_preres_fallback.get(mu, [])
        if chosen:
            selected_samples[mu] = chosen
            rates_weekly[mu] = _robust_median(chosen)

    if return_schedules:
        return rates_weekly, selected_samples, rate_schedules
    return rates_weekly, selected_samples


def turn_measured_weekly_delta(r, five_h_to_weekly=FIVE_H_TO_WEEKLY):
    """Compute single-turn measured Weekly % delta using `five_h_to_weekly`."""
    m = str(r.get("model") or "auto")
    pools = r.get("pools") or {}
    if is_third_party_model(m):
        pw = pools.get("claude_gpt_weekly") or {}
        if pw.get("_false_reset"):
            return None, "false_reset"
        if pw.get("_mid_reset"):
            return max(0.0, float(pw.get("end") or 0.0)), "mid_reset"
        return max(0.0, float(pw.get("delta") or 0.0)), "ok"

    p5 = pools.get("gemini_5h") or {}
    pw = pools.get("gemini_weekly") or {}
    if pw.get("_false_reset"):
        if not p5.get("_mid_reset") and not p5.get("_false_reset") and p5.get("start") is not None:
            return max(0.0, float(p5.get("delta") or 0.0)) * five_h_to_weekly, "ok_from_5h"
        return None, "false_reset"
    if p5.get("_false_reset") and float(pw.get("delta") or 0.0) <= 0.0:
        return None, "false_reset"
    if pw.get("_mid_reset"):
        return max(0.0, float(pw.get("end") or 0.0)), "mid_reset"

    dw = max(0.0, float(pw.get("delta") or 0.0))
    if not p5.get("_mid_reset") and not p5.get("_false_reset") and p5.get("start") is not None:
        d5_w = max(0.0, float(p5.get("delta") or 0.0)) * five_h_to_weekly
        if abs(d5_w - dw) <= 0.002:
            return d5_w, "ok"
    return dw, ("5h_reset_ok" if p5.get("_mid_reset") else "ok")


def _compute_pool_active_and_span(
    valid_items,
    pool_key,
    weekly_rates,
    model_filter=None,
    five_h_to_weekly=FIVE_H_TO_WEEKLY,
    rate_preset="none",
    rate_schedules=None,
):
    """Compute `(active_delta, span_delta)` for a weekly pool (`gemini_weekly` or `claude_gpt_weekly`)."""
    win_bounds = {}
    win_order = []
    for _s_dt, _e_dt, r in valid_items:
        pw = (r.get("pools") or {}).get(pool_key) or {}
        if pw.get("start") is None or pw.get("end") is None:
            continue
        s_val = float(pw["start"])
        e_val = float(pw["end"])
        ep_key = pw.get("_win_epoch", 0)
        if ep_key not in win_bounds:
            win_order.append(ep_key)
            if pw.get("_mid_reset") or (pw.get("_between_reset") and len(win_order) > 1):
                base = 0.0
            elif pw.get("_false_reset"):
                base = e_val
            else:
                base = s_val
            win_bounds[ep_key] = [base, max(base, e_val)]
        else:
            win_bounds[ep_key][1] = max(win_bounds[ep_key][1], e_val)
    span_val = sum(max(0.0, win_bounds[k][1] - win_bounds[k][0]) for k in win_order)

    clusters = []
    for s_dt, e_dt, r in valid_items:
        if model_filter is not None and not model_filter(r):
            continue
        if not clusters:
            clusters.append([s_dt, e_dt, [r]])
        else:
            prev_s, prev_e, prev_list = clusters[-1]
            if (prev_e - s_dt).total_seconds() > 2.0:
                if e_dt > prev_e:
                    clusters[-1][1] = e_dt
                prev_list.append(r)
            else:
                clusters.append([s_dt, e_dt, [r]])

    active_val = 0.0
    cur_ep = None
    hw_val = None
    is_gemini = pool_key == "gemini_weekly"
    pk_5h = "gemini_5h" if is_gemini else "claude_gpt_5h"

    for _c_s, _c_e, c_rows in clusters:
        clean_starts = []
        ends = []
        mid_reset = False
        false_reset = False
        c_est = 0.0
        latest_ep = cur_ep
        s5_clean, e5_clean, ep5_set = [], [], set()

        pool_name = "gemini" if is_gemini else "claude_gpt"
        for r in c_rows:
            r_est = row_pool_theoretical_weekly(
                r, pool_name, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
            )
            if r_est is not None:
                c_est += r_est

            pw = (r.get("pools") or {}).get(pool_key) or {}
            p5 = (r.get("pools") or {}).get(pk_5h) or {}
            if pw.get("start") is not None and pw.get("end") is not None:
                s_val = float(pw["start"])
                e_val = float(pw["end"])
                row_ep = pw.get("_win_epoch", 0)
                if cur_ep is not None and row_ep != cur_ep and not pw.get("_mid_reset"):
                    hw_val = None
                latest_ep = row_ep
                if pw.get("_mid_reset"):
                    mid_reset = True
                elif pw.get("_false_reset"):
                    false_reset = True
                else:
                    clean_starts.append(s_val)
                ends.append(e_val)

            if (
                is_gemini
                and p5.get("start") is not None
                and p5.get("end") is not None
                and not p5.get("_mid_reset")
                and not p5.get("_false_reset")
                and not p5.get("_stale_start")
            ):
                ep5_set.add(p5.get("_win_epoch", 0))
                s5_clean.append(float(p5["start"]))
                e5_clean.append(float(p5["end"]))

        if not ends:
            continue

        max_end = max(ends)
        if mid_reset:
            active_val += max(0.0, max_end)
            hw_val = max_end
            cur_ep = latest_ep
            continue

        cur_ep = latest_ep
        raw_clean = 0.0
        used_stale_clamp = False
        if clean_starts:
            eff_s = min(clean_starts)
            if hw_val is not None and eff_s < hw_val:
                eff_s = hw_val
                used_stale_clamp = True
            raw_clean = max(0.0, max_end - eff_s)

        if false_reset:
            if is_gemini and len(ep5_set) == 1 and len(s5_clean) == len(c_rows):
                active_val += max(0.0, max(e5_clean) - min(s5_clean)) * five_h_to_weekly
            else:
                cap_from_prev = max(0.0, max_end - hw_val) if hw_val is not None else c_est
                active_val += max(raw_clean, min(cap_from_prev, c_est))
        else:
            if is_gemini and not used_stale_clamp and len(ep5_set) == 1 and len(s5_clean) == len(c_rows):
                d5_gw = max(0.0, max(e5_clean) - min(s5_clean)) * five_h_to_weekly
                if abs(d5_gw - raw_clean) <= 0.002:
                    raw_clean = d5_gw
            active_val += raw_clean

        hw_val = max(hw_val, max_end) if hw_val is not None else max_end

    return active_val, span_val


def summarize_period(
    rows,
    since_dt,
    weekly_rates,
    until_dt=None,
    five_h_to_weekly=FIVE_H_TO_WEEKLY,
    rate_preset="none",
    rate_schedules=None,
):
    turns = 0
    steps = 0
    cg_turns = 0
    cg_steps = 0
    long_gap_count = 0
    false_reset_count = 0
    in_tok = 0
    cr_tok = 0
    out_tok = 0
    local_est_gw = 0.0
    local_est_cw = 0.0
    has_fallback_est = False
    valid_items = []

    for r in rows:
        end_dt = parse_local_naive(r.get("endIso"))
        start_dt = parse_local_naive(r.get("startIso") or r.get("endIso"))
        if not end_dt or not start_dt or end_dt < since_dt:
            continue
        if until_dt is not None and end_dt >= until_dt:
            continue

        if r.get("status") == "long_gap":
            long_gap_count += 1
            continue

        if r.get("_any_false_reset"):
            false_reset_count += 1

        turns += 1
        step_cnt = int(r.get("invocations", 1))
        steps += step_cnt

        tok = r.get("tokens") or {}
        in_tok += int(tok.get("input") or 0)
        cr_tok += int(tok.get("cacheRead") or 0)
        out_tok += int(tok.get("output") or 0)

        pool_est = row_theoretical_weekly_by_pool(
            r, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
        )
        if pool_est["hasCg"]:
            cg_turns += 1
            cg_steps += pool_est["cgSteps"]
        if pool_est["hasGem"] and pool_est["gemini"] is not None:
            local_est_gw += pool_est["gemini"]
            if pool_est["hasFallbackGem"]:
                has_fallback_est = True
        if pool_est["hasCg"] and pool_est["claude_gpt"] is not None:
            local_est_cw += pool_est["claude_gpt"]
            if pool_est["hasFallbackCg"]:
                has_fallback_est = True

        valid_items.append((start_dt, end_dt, r))

    valid_items.sort(key=lambda x: (x[0], x[1]))

    active_gw, span_gw = _compute_pool_active_and_span(
        valid_items,
        "gemini_weekly",
        weekly_rates,
        model_filter=lambda r: _row_has_pool(r, "gemini"),
        five_h_to_weekly=five_h_to_weekly,
        rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )
    active_cw, span_cw = _compute_pool_active_and_span(
        valid_items,
        "claude_gpt_weekly",
        weekly_rates,
        model_filter=lambda r: _row_has_pool(r, "claude_gpt"),
        five_h_to_weekly=five_h_to_weekly,
        rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )

    return {
        "turns": turns,
        "steps": steps,
        "cg_turns": cg_turns,
        "cg_steps": cg_steps,
        "in_tok": in_tok,
        "cr_tok": cr_tok,
        "out_tok": out_tok,
        "local_est_gw": local_est_gw,
        "local_est_cw": local_est_cw,
        "has_fallback_est": has_fallback_est,
        "active_gw": active_gw,
        "span_gw": span_gw,
        "active_cw": active_cw,
        "span_cw": span_cw,
        "long_gap_count": long_gap_count,
        "false_reset_count": false_reset_count,
    }


def print_model_table(rows, weekly_rates, model_samples, rate_preset="none", rate_schedules=None):
    app_ver_info = detect_antigravity_app_version()
    cur_ver = app_ver_info.get("version") or ""
    by_model = {}
    for r in rows:
        if r.get("status") == "long_gap":
            continue
        is_cur_ver = is_current_app_version_row(r, app_ver_info)
        r_ts = _turn_epoch(r) if rate_schedules else None
        hook_m = str(r.get("model") or "auto")
        by_m = split_turn_steps_by_model(r)
        if by_m:
            turn_target = hook_m if hook_m in by_m else sorted(by_m.keys())[0]
            for m_k, tok_m in by_m.items():
                gm = by_model.setdefault(
                    m_k,
                    {
                        "turns": 0, "steps": 0, "in": 0, "cr": 0, "out": 0,
                        "cur_in": 0, "cur_cr": 0, "compactions": 0, "est_gw": 0.0,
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
                gm["compactions"] += tok_m["compactions"]
                step_rate, _, _ = resolve_model_rate(
                    m_k, weekly_rates, rate_preset=rate_preset, at_ts=r_ts, rate_schedules=rate_schedules
                )
                if step_rate is not None:
                    gm["est_gw"] += eq_input_1m(tok_m) * step_rate
            continue

        g = by_model.setdefault(
            hook_m,
            {
                "turns": 0, "steps": 0, "in": 0, "cr": 0, "out": 0,
                "cur_in": 0, "cur_cr": 0, "compactions": 0, "est_gw": 0.0,
            },
        )
        g["turns"] += 1
        g["steps"] += int(r.get("invocations", 1))
        tok = r.get("tokens") or {}
        in_t = int(tok.get("input") or 0)
        cr_t = int(tok.get("cacheRead") or 0)
        g["in"] += in_t
        g["cr"] += cr_t
        g["out"] += int(tok.get("output") or 0)
        if is_cur_ver:
            g["cur_in"] += in_t
            g["cur_cr"] += cr_t
        g["compactions"] += int(tok.get("compactions") or 0)
        turn_rate, _, _ = resolve_model_rate(
            hook_m, weekly_rates, rate_preset=rate_preset, at_ts=r_ts, rate_schedules=rate_schedules
        )
        if turn_rate is not None:
            g["est_gw"] += eq_input_1m(tok) * turn_rate

    if not by_model:
        return

    model_col_w = min(36, max(24, max(disp_width(m) for m in by_model.keys())))
    ver_note = f" | 缓存命中仅统计 v{cur_ver}" if cur_ver else ""
    print(f"\n=== 模型单价校准与累计消耗 (权重 In:Cache:Out = 1 : 0.05 : 5{ver_note}) ===")
    hdr = (
        f"{pad_r('模型', model_col_w)} | {pad_l('轮/步', 8)} | {pad_l('未缓存 In', 9)} | "
        f"{pad_l('缓存 Cache (命中率)', 19)} | {pad_l('输出 Out', 8)} | "
        f"{pad_l('单价 / 1M等效', 16)} | {pad_l('本机理论合计', 12)}"
    )
    print(hdr)
    print("-" * disp_width(hdr))

    tot_turns = 0
    tot_steps = 0
    tot_in = 0
    tot_cr = 0
    tot_out = 0
    tot_cur_in = 0
    tot_cur_cr = 0
    tot_gw = 0.0

    for m in sorted(by_model.keys()):
        g = by_model[m]
        tot_turns += g["turns"]
        tot_steps += g["steps"]
        tot_in += g["in"]
        tot_cr += g["cr"]
        tot_out += g["out"]
        tot_cur_in += g["cur_in"]
        tot_cur_cr += g["cur_cr"]

        tot_prompt = g["in"] + g["cr"]
        cur_prompt = g["cur_in"] + g["cur_cr"]
        if cur_prompt > 0:
            hit_pct = 100.0 * g["cur_cr"] / cur_prompt
            cache_str = f"{fmt_tok(g['cr'])} ({hit_pct:4.1f}%)"
        elif tot_prompt > 0:
            cache_str = f"{fmt_tok(g['cr'])} (  -  )"
        else:
            cache_str = "-"
        w_rate, is_est_fb, _src_m = resolve_model_rate(m, weekly_rates, rate_preset=rate_preset)
        n_clean = len(model_samples.get(m, []))
        shifted_info = (rate_schedules or {}).get(_src_m) if (not str(_src_m).startswith("preset:")) else None
        if w_rate is not None and str(_src_m).startswith("preset:"):
            rate_str = f"{w_rate:6.4f}%* (预设)"
        elif w_rate is not None and is_est_fb:
            rate_str = f"{w_rate:6.4f}%* (估)"
        elif w_rate is not None and shifted_info:
            rate_str = f"{w_rate:6.4f}%↑(原{shifted_info['prevRate']:.2f})"
        elif w_rate is not None:
            rate_str = f"{w_rate:6.4f}% (n={n_clean})"
        else:
            rate_str = "待采集"

        if w_rate is not None and (tot_prompt + g["out"]) > 0:
            m_gw = g["est_gw"]
            if not is_third_party_model(m):
                tot_gw += m_gw
            est_gw = f"{m_gw:10.4f}%*" if is_est_fb else f"{m_gw:11.4f}%"
        else:
            est_gw = "-"

        ts_str = f"{g['turns']}/{g['steps']}"
        print(
            f"{pad_r(m[:model_col_w], model_col_w)} | {pad_l(ts_str, 8)} | {pad_l(fmt_tok(g['in']), 9)} | "
            f"{pad_l(cache_str, 19)} | {pad_l(fmt_tok(g['out']), 8)} | "
            f"{pad_l(rate_str, 16)} | {pad_l(est_gw, 12)}"
        )

    print("-" * disp_width(hdr))
    all_prompt = tot_in + tot_cr
    cur_all_prompt = tot_cur_in + tot_cur_cr
    if cur_all_prompt > 0:
        all_hit = 100.0 * tot_cur_cr / cur_all_prompt
        all_cache_str = f"{fmt_tok(tot_cr)} ({all_hit:4.1f}%)"
    elif all_prompt > 0:
        all_cache_str = f"{fmt_tok(tot_cr)} (  -  )"
    else:
        all_cache_str = "-"
    all_ts = f"{tot_turns}/{tot_steps}"
    print(
        f"{pad_r('合计 (账本本机总计)', model_col_w)} | {pad_l(all_ts, 8)} | {pad_l(fmt_tok(tot_in), 9)} | "
        f"{pad_l(all_cache_str, 19)} | {pad_l(fmt_tok(tot_out), 8)} | "
        f"{pad_l('-', 16)} | {pad_l(f'{tot_gw:11.4f}%', 12)}"
    )


def build_recent_display_items(rows, expand_subagents):
    """Collapse consecutive subagent waves within 60s into a single summary row."""
    items = []
    for idx, r in enumerate(rows):
        is_sub = (r.get("terminationReason") == "TERMINAL_STEP_TYPE") and (r.get("status") == "ok")
        s_ep = r.get("startTs") or parse_iso_epoch(r.get("startIso")) or 0.0
        e_ep = r.get("ts") or parse_iso_epoch(r.get("endIso")) or s_ep

        if (
            not expand_subagents
            and is_sub
            and items
            and items[-1]["is_wave_candidate"]
            and items[-1]["workspace"] == (r.get("workspace") or "-")
            and items[-1]["model"] == str(r.get("model") or "auto")
            and (float(s_ep) - items[-1]["max_e_ep"]) <= 60.0
        ):
            grp = items[-1]
            grp["rows"].append((idx, r))
            grp["min_s_ep"] = min(grp["min_s_ep"], float(s_ep))
            grp["max_e_ep"] = max(grp["max_e_ep"], float(e_ep))
            grp["endIso"] = r.get("endIso") or grp["endIso"]
        else:
            items.append(
                {
                    "is_wave_candidate": is_sub,
                    "workspace": r.get("workspace") or "-",
                    "model": str(r.get("model") or "auto"),
                    "min_s_ep": float(s_ep),
                    "max_e_ep": float(e_ep),
                    "endIso": r.get("endIso") or "",
                    "rows": [(idx, r)],
                }
            )
    return items


def compute_display_item_metrics(
    item, overlapping, weekly_rates, five_h_to_weekly=FIVE_H_TO_WEEKLY, rate_preset="none", rate_schedules=None
):
    """Compute display metrics (model label, tokens, theoretical %, measured %, status) for a group."""
    grp_rows = item["rows"]
    m_full = item["model"]
    m_base = short_model(m_full)
    if len(grp_rows) > 1:
        suffix = f" x{len(grp_rows)}"
        m_disp = m_base[: max(1, 18 - len(suffix))] + suffix
    else:
        m_disp = m_base[:18]

    steps = sum(int(r.get("invocations", 1)) for _, r in grp_rows)
    in_t = sum(int((r.get("tokens") or {}).get("input") or 0) for _, r in grp_rows)
    cr_t = sum(int((r.get("tokens") or {}).get("cacheRead") or 0) for _, r in grp_rows)
    out_t = sum(int((r.get("tokens") or {}).get("output") or 0) for _, r in grp_rows)
    billed = sum(int((r.get("tokens") or {}).get("billedSteps") or 0) for _, r in grp_rows)
    compactions = sum(int((r.get("tokens") or {}).get("compactions") or 0) for _, r in grp_rows)

    tok_str = f"{fmt_tok(in_t)}/{fmt_tok(cr_t)}/{fmt_tok(out_t)}" if billed > 0 else "-"
    est_val = None
    est_estimated = False
    if len(grp_rows) == 1:
        single_est, is_est_fb, _ = row_theoretical_weekly_info(
            grp_rows[0][1], weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
        )
        if billed > 0 and single_est is not None:
            est_val = single_est
            est_estimated = is_est_fb
            est_str = f"{single_est:8.4f}%*" if is_est_fb else f"{single_est:9.4f}%"
        else:
            est_str = "-"
    else:
        w_rate, is_est_fb, _ = resolve_model_rate(
            m_full,
            weekly_rates,
            rate_preset=rate_preset,
            at_ts=item.get("min_s_ep"),
            rate_schedules=rate_schedules,
        )
        eq_m = (W_INPUT * in_t + W_CACHE * cr_t + W_OUTPUT * out_t) / 1_000_000.0
        if billed > 0 and w_rate is not None:
            est_val = eq_m * w_rate
            est_estimated = is_est_fb
            est_str = f"{est_val:8.4f}%*" if is_est_fb else f"{est_val:9.4f}%"
        else:
            est_str = "-"

    contaminated = False
    if len(grp_rows) == 1:
        abs_idx, r = grp_rows[0]
        by_m = split_turn_steps_by_model(r)
        st = r.get("status") or "ok"
        flags = []
        if by_m and len(by_m) >= 2:
            if set(by_m.keys()) == {"gemini-pro-orchestrator", "gemini-flash-worker-agy"}:
                m_disp = "pro+flash-worker"[:18]
                flags.append(f"含Pro规划({by_m['gemini-pro-orchestrator']['count']}步)")
            else:
                m_disp = "+".join(short_model(k)[:8] for k in sorted(by_m))[:18]
                flags.append(f"混合({len(by_m)}模型)")
        if st == "long_gap":
            obs_str = "  跨休眠  "
            flags.append("跨休眠剔除")
        elif st == "account_switch":
            obs_str = "  切账号  "
            flags.append("回合内切号")
        elif st == "transcript_only":
            obs_str = " 仅Token  "
            flags.append("转录补录")
        else:
            obs_val, obs_kind = turn_measured_weekly_delta(r, five_h_to_weekly=five_h_to_weekly)
            if obs_kind == "false_reset":
                obs_str = " 水位回退 "
                flags.append("假重置已剔除")
            else:
                obs_str = f"{obs_val:9.4f}%"
                if obs_kind == "mid_reset":
                    flags.append("跨周重置")
                if abs_idx in overlapping:
                    flags.append("并发重叠")
                if (
                    obs_val is not None
                    and est_val is not None
                    and est_val > 0
                    and (obs_val - est_val) > max(0.25, est_val * 1.5)
                    and "并发重叠" not in flags
                    and "跨周重置" not in flags
                ):
                    flags.append("含并发/脉冲")
                    contaminated = True
        if compactions > 0:
            flags.append("含压缩")
        st_label = "+".join(flags) if flags else "正常"
    else:
        is_3p = is_third_party_model(m_full)
        pk5 = "claude_gpt_5h" if is_3p else "gemini_5h"
        pkw = "claude_gpt_weekly" if is_3p else "gemini_weekly"
        sw_vals, ew_vals, s5_vals, e5_vals, ep5_set = [], [], [], [], set()
        for _, r in grp_rows:
            pw = (r.get("pools") or {}).get(pkw) or {}
            p5 = (r.get("pools") or {}).get(pk5) or {}
            if pw.get("start") is not None and pw.get("end") is not None and not pw.get("_false_reset"):
                sw_vals.append(float(pw["start"]))
                ew_vals.append(float(pw["end"]))
            if (
                not is_3p
                and p5.get("start") is not None
                and p5.get("end") is not None
                and not p5.get("_false_reset")
                and not p5.get("_mid_reset")
            ):
                ep5_set.add(p5.get("_win_epoch", 0))
                s5_vals.append(float(p5["start"]))
                e5_vals.append(float(p5["end"]))

        wave_gw = max(0.0, max(ew_vals) - min(sw_vals)) if (sw_vals and ew_vals) else 0.0
        if not is_3p and len(ep5_set) == 1 and len(s5_vals) == len(grp_rows):
            wave_5h_gw = max(0.0, max(e5_vals) - min(s5_vals)) * five_h_to_weekly
            if abs(wave_5h_gw - wave_gw) <= 0.002:
                wave_gw = wave_5h_gw
        obs_str = f"{wave_gw:9.4f}%"
        flags = [f"子代理波次({len(grp_rows)})"]
        if est_val is not None and est_val > 0 and (wave_gw - est_val) > max(0.25, est_val * 1.5):
            flags.append("含并发/脉冲")
            contaminated = True
        if compactions > 0:
            flags.append("含压缩")
        st_label = "+".join(flags)

    return {
        "m_disp": m_disp,
        "steps": steps,
        "tok_str": tok_str,
        "est_str": est_str,
        "obs_str": obs_str,
        "st_label": st_label,
        "contaminated": contaminated,
        "est_estimated": est_estimated,
    }


def print_recent_table(
    rows,
    overlapping,
    weekly_rates,
    recent_n,
    expand_subagents,
    five_h_to_weekly=FIVE_H_TO_WEEKLY,
    rate_preset="none",
    rate_schedules=None,
):
    display_items = build_recent_display_items(rows, expand_subagents)
    shown = display_items[-recent_n:] if recent_n > 0 else []
    if not shown:
        return

    mode_note = "逐条展开" if expand_subagents else "子代理波次自动折叠"
    print(f"\n=== 最近 {len(shown)} 组对话明细（{mode_note}）===")
    r_hdr = (
        f"{pad_r('结束时间', 19)} | {pad_r('项目', 10)} | {pad_r('模型', 18)} | "
        f"{pad_l('步', 4)} | {pad_l('Token (In/Cache/Out)', 22)} | "
        f"{pad_l('本机理论', 10)} | {pad_l('对话实测', 10)} | 状态"
    )
    print(r_hdr)
    print("-" * disp_width(r_hdr))

    for item in shown:
        end_str = (item["endIso"] or "")[:19].replace("T", " ")
        ws = item["workspace"][:10]
        met = compute_display_item_metrics(
            item,
            overlapping,
            weekly_rates,
            five_h_to_weekly=five_h_to_weekly,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )
        print(
            f"{pad_r(end_str, 19)} | {pad_r(ws, 10)} | {pad_r(met['m_disp'], 18)} | "
            f"{pad_l(met['steps'], 4)} | {pad_l(met['tok_str'], 22)} | "
            f"{pad_l(met['est_str'], 10)} | {pad_l(met['obs_str'], 10)} | {met['st_label']}"
        )


def print_step_details(rows, n_turns):
    target = rows[-n_turns:] if n_turns > 0 else []
    if not target:
        return
    print(f"\n=== 最近 {len(target)} 轮逐步骤 Token 明细 (--steps) ===")
    for r in target:
        end_str = (r.get("endIso") or "")[:19].replace("T", " ")
        ws = r.get("workspace") or "-"
        m = short_model(r.get("model"))
        tsteps = r.get("tokenSteps") or []
        print(f"[{end_str}] {ws} ({m}, conv={r.get('conversationId')}):")
        if not tsteps:
            print("  (暂无逐步骤 Token 明细，可运行 `agy-usage --backfill` 回填)")
            continue
        for s in tsteps:
            at_str = (s.get("at") or "")[11:19]
            stype = s.get("type") or "-"
            sm_str = f" [{short_model(s['model'])}]" if s.get("model") else ""
            print(
                f"  step #{s.get('step'):<4} {at_str:<8} {stype:<17} | "
                f"in={s.get('in', 0):>7,}  cache={s.get('cache', 0):>7,}  out={s.get('out', 0):>6,}{sm_str}"
            )


def detect_quota_week_start(
    rows, fallback_dt, monitor_rows=None, pool_key="gemini_weekly", clean_rows=None, live_snap=None
):
    mon_key = "gw" if pool_key == "gemini_weekly" else "cw"

    if clean_rows is None and monitor_rows:
        import agy_monitor

        clean_rows = agy_monitor.clean_monitor_timeline(monitor_rows)

    if clean_rows:
        last_win_reset_idx = -1
        last_win_reset_dt = None
        last_win_is_inplace = False
        for i, c in enumerate(clean_rows):
            if (c.get("window_resets") or {}).get(mon_key):
                last_win_reset_idx = i
                last_win_reset_dt = parse_local_naive(c.get("iso"))
                last_win_is_inplace = bool((c.get("in_place_resets") or {}).get(mon_key))

        search_slice = clean_rows[last_win_reset_idx:] if last_win_reset_idx >= 0 else clean_rows
        sched_start_dt = None
        for c in reversed(search_slice):
            res_s = (c.get("resets") or {}).get(mon_key)
            reset_dt = parse_local_naive(res_s)
            if reset_dt is not None:
                sched_start_dt = reset_dt - timedelta(days=7)
                break

        if last_win_is_inplace and last_win_reset_dt is not None:
            if sched_start_dt is not None:
                return max(sched_start_dt, last_win_reset_dt)
            return last_win_reset_dt

        if sched_start_dt is not None:
            return sched_start_dt

        if last_win_reset_dt is not None:
            return last_win_reset_dt

    best_reset_dt = None
    for r in reversed(rows or []):
        pw = (r.get("pools") or {}).get(pool_key) or {}
        reset_dt = parse_local_naive(pw.get("resetsAt"))
        if reset_dt is not None:
            best_reset_dt = reset_dt
            break

    if best_reset_dt is None and isinstance(live_snap, dict):
        lp = (live_snap.get("pools") or {}).get(pool_key) or {}
        best_reset_dt = parse_local_naive(lp.get("resetsAt"))

    if best_reset_dt is not None:
        return best_reset_dt - timedelta(days=7)
    return fallback_dt


def local_weekly_in_range(
    ledger_rows,
    weekly_rates,
    t_start,
    t_end=None,
    pool="gemini",
    rate_preset="none",
    rate_schedules=None,
):
    """
    Sum local theoretical weekly quota spend for turns overlapping `(t_start, t_end]`
    (or `(t_start, +inf)` when `t_end` is None), splitting straddling turns by step timestamps.
    """
    want_3p = pool == "claude_gpt"
    tot = 0.0
    for r in ledger_rows or []:
        if r.get("status") == "long_gap":
            continue
        e_ep = float(r.get("ts") or parse_iso_epoch(r.get("endIso")) or 0.0)
        if e_ep <= t_start:
            continue
        s_ep = float(r.get("startTs") or parse_iso_epoch(r.get("startIso")) or e_ep)
        if t_end is not None and s_ep > t_end:
            continue
        if s_ep > t_start and (t_end is None or e_ep <= t_end):
            tot += float(
                row_pool_theoretical_weekly(
                    r, pool, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
                )
                or 0.0
            )
            continue
        # Straddling turn: sum only steps inside (t_start, t_end]
        tsteps = r.get("tokenSteps") or []
        hook_m = str(r.get("model") or "auto").strip()
        step_tot = 0.0
        has_step_ts = False
        for st in tsteps:
            if not isinstance(st, dict):
                continue
            at_ep = parse_iso_epoch(st.get("at"))
            if at_ep is None:
                continue
            has_step_ts = True
            if at_ep <= t_start or (t_end is not None and at_ep > t_end):
                continue
            sm = str(st.get("model") or hook_m or "auto").strip()
            if is_third_party_model(sm) != want_3p:
                continue
            wr, _, _ = resolve_model_rate(
                sm,
                weekly_rates,
                rate_preset=rate_preset,
                at_ts=at_ep,
                rate_schedules=rate_schedules,
            )
            if wr is not None:
                step_tot += eq_input_1m(
                    {
                        "input": st.get("in", 0),
                        "cacheRead": st.get("cache", 0),
                        "output": st.get("out", 0),
                    }
                ) * float(wr)
        if has_step_ts:
            tot += step_tot
        else:
            full_v = float(
                row_pool_theoretical_weekly(
                    r, pool, weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
                )
                or 0.0
            )
            if full_v > 0.0:
                ov_s = max(s_ep, t_start)
                ov_e = e_ep if t_end is None else min(e_ep, t_end)
                if ov_e > ov_s:
                    frac = max(0.0, min(1.0, (ov_e - ov_s) / max(1.0, e_ep - s_ep)))
                    tot += full_v * frac
    return tot


def apply_local_token_correction(
    clean_rows,
    ledger_rows,
    weekly_rates,
    five_h_to_weekly=FIVE_H_TO_WEEKLY,
    rate_preset="none",
    rate_schedules=None,
):
    """
    Post-usage local-token correction over a denoised monitor timeline (`clean_rows`):
      - Rule B: Strips un-settled Gemini pre-reservations at the live tail using
        `inv = gw - ratio * g5` bounded below by `gw_before + local_tokens_since`
        (skipped automatically on weekly-only accounts without a 5h pool).
      - Rule A: When completed local turns show `localEst > monActive`, re-attributes
        preceding/interleaved `idle_on` pre-reservation spikes (`<= 600s` or inside the same
        un-settled `inv` plateau) back to `dgw_active`.
    Returns `(corrected_rows, {"tokenCorrectedGw": ..., "pendingPreReservationGw": ...})`.
    """
    if not clean_rows:
        return [], {"tokenCorrectedGw": 0.0, "pendingPreReservationGw": 0.0}

    import agy_monitor

    ratio = float(five_h_to_weekly or FIVE_H_TO_WEEKLY)
    pre_unit = max(0.05, 1.0 - ratio)

    def _assign_dgw_split(ck, dg):
        ck["dgw"] = dg
        if dg <= 0.0:
            ck["dgw_offline"] = 0.0
            ck["dgw_idle_on"] = 0.0
            ck["dgw_active"] = 0.0
            return
        if agy_monitor.is_offline_gap_tick(ck, pool_key="gw"):
            gap_gw = float((ck.get("pool_gaps") or {}).get("gw") or 0.0)
            cur_ts = float(ck.get("ts") or 0.0)
            local_in_gap = (
                local_weekly_in_range(
                    ledger_rows,
                    weekly_rates,
                    cur_ts - gap_gw,
                    cur_ts,
                    pool="gemini",
                    rate_preset=rate_preset,
                    rate_schedules=rate_schedules,
                )
                if gap_gw > 0.0
                else 0.0
            )
            act_part = min(dg, max(0.0, local_in_gap))
            if act_part > 0.0:
                act_part = round(act_part, 6)
                off_part = round(max(0.0, dg - act_part), 6)
            else:
                act_part = 0.0
                off_part = dg
            ck["dgw_active"] = act_part
            ck["dgw_idle_on"] = 0.0
            ck["dgw_offline"] = off_part
        elif ck.get("idle"):
            ck["dgw_offline"] = 0.0
            ck["dgw_idle_on"] = dg
            ck["dgw_active"] = 0.0
        else:
            ck["dgw_offline"] = 0.0
            ck["dgw_idle_on"] = 0.0
            ck["dgw_active"] = dg

    out = []
    for c in clean_rows:
        nc = dict(c)
        nc["pool_gaps"] = dict(c.get("pool_gaps") or {})
        nc["window_resets"] = dict(c.get("window_resets") or {})
        nc["in_place_resets"] = dict(c.get("in_place_resets") or {})
        nc["reset_flags"] = dict(c.get("reset_flags") or {})
        dgw = float(nc.get("dgw") or 0.0)
        _assign_dgw_split(nc, dgw)
        nc["token_corrected_gw"] = 0.0
        nc["pending_preres_gw"] = 0.0
        out.append(nc)

    def _recompute_dgw_from(start_idx):
        for k in range(start_idx, len(out)):
            ck = out[k]
            if k == 0:
                dg = 0.0
            elif ck["window_resets"].get("gw"):
                dg = round(max(0.0, float(ck.get("gw") or 0.0)), 6)
            else:
                dg = round(max(0.0, float(ck.get("gw") or 0.0) - float(out[k - 1].get("gw") or 0.0)), 6)
            _assign_dgw_split(ck, dg)

    def _local_gemini_weekly_after(t_pre_val):
        return local_weekly_in_range(
            ledger_rows,
            weekly_rates,
            t_pre_val,
            t_end=None,
            pool="gemini",
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )

    # --- Rule B: Live tail un-settled Gemini pre-reservation correction ---
    tail_ts = float(out[-1]["ts"])
    seg_start = len(out) - 1
    while seg_start > 0:
        wr = out[seg_start]["window_resets"]
        if wr.get("gw"):
            break
        if wr.get("g5"):
            gap = float(out[seg_start]["ts"]) - float(out[seg_start - 1]["ts"])
            if gap > 300.0 or (tail_ts - float(out[seg_start]["ts"])) > 6.0 * 3600.0:
                break
        if "account_switch" in (out[seg_start].get("events") or ()):
            break
        seg_start -= 1
    seg = out[seg_start:]
    has_5h_pool = any(
        float(c.get("raw_g5") or 0.0) > 1e-6 or bool((c.get("resets") or {}).get("g5"))
        for c in seg
    )
    if len(seg) >= 2 and has_5h_pool and ratio < 0.90:
        invs = [float(seg[0]["raw_gw"]) - ratio * float(seg[0]["raw_g5"])]
        for k in range(1, len(seg)):
            dgw_k = float(seg[k]["raw_gw"]) - float(seg[k - 1]["raw_gw"])
            if seg[k]["window_resets"].get("g5"):
                dg5_post = float(seg[k]["raw_g5"])
                dinv_raw = dgw_k - ratio * dg5_post
                if dinv_raw < 0.0:
                    dinv_k = dinv_raw
                elif dg5_post >= 0.90 and dgw_k >= 0.70 and dinv_raw <= 2.5:
                    dinv_k = dinv_raw
                else:
                    dinv_k = 0.0
            else:
                dg5_k = float(seg[k]["raw_g5"]) - float(seg[k - 1]["raw_g5"])
                dinv_k = dgw_k - ratio * dg5_k
            invs.append(invs[-1] + dinv_k)
        inv_base = min(invs[:-1])
        ex_tail = invs[-1] - inv_base
        last_base = max(
            (k for k in range(len(seg) - 1) if (invs[k] - inv_base) <= 0.05),
            default=0,
        )
        def _build_effective_preres_profile(p_idx):
            """
            Build per-tick effective pre-reservation strip profile over `seg[p_idx:]`.
            Preserves active (`idle=False`) multi-layer pre-reservations and brief unburned
            idle spikes, while recognizing contiguous pure-idle runs where `g5` stepped
            consumption burned down opened `+1%` `gw` blocks so external spend is preserved.
            """
            n_seg = len(seg)
            stepped_idle_runs = []  # (run_a, run_b, open_run, end_excess)
            m = p_idx
            while m < n_seg:
                cm = seg[m]
                is_pure_idle = (
                    bool(cm.get("idle"))
                    and int(cm.get("localActive") or 0) == 0
                    and not agy_monitor.is_offline_gap_tick(cm, pool_key="gw")
                    and not cm["window_resets"].get("g5")
                )
                if not is_pure_idle:
                    m += 1
                    continue
                run_a = m
                while m + 1 < n_seg:
                    cn = seg[m + 1]
                    if (
                        bool(cn.get("idle"))
                        and int(cn.get("localActive") or 0) == 0
                        and not agy_monitor.is_offline_gap_tick(cn, pool_key="gw")
                        and not cn["window_resets"].get("g5")
                    ):
                        m += 1
                    else:
                        break
                run_b = m
                open_run = sum(
                    float(seg[j].get("unmatched_preres_open_gw") or 0.0)
                    for j in range(run_a, run_b + 1)
                )
                ref_run = sum(
                    float(seg[j].get("unmatched_preres_refund_gw") or 0.0)
                    for j in range(run_a, run_b + 1)
                )
                net_open_run = max(0.0, open_run - ref_run)
                if net_open_run > 0.05:
                    dg5_run = float(seg[run_b]["raw_g5"]) - float(seg[run_a - 1]["raw_g5"])
                    dgw_run = float(seg[run_b]["raw_gw"]) - float(seg[run_a - 1]["raw_gw"])
                    dinv_run = invs[run_b] - invs[run_a - 1]
                    burn_dinv_run = sum(
                        -(invs[j] - invs[j - 1])
                        for j in range(run_a, run_b + 1)
                        if (invs[j] - invs[j - 1]) < -0.05
                        and (float(seg[j]["raw_g5"]) - float(seg[j - 1]["raw_g5"])) > 0.20
                        and (float(seg[j]["raw_gw"]) - float(seg[j - 1]["raw_gw"])) >= -0.005
                    )
                    local_run = local_weekly_in_range(
                        ledger_rows,
                        weekly_rates,
                        float(seg[run_a - 1]["ts"]),
                        float(seg[run_b]["ts"]),
                        pool="gemini",
                        rate_preset=rate_preset,
                        rate_schedules=rate_schedules,
                    )
                    if (
                        local_run <= 0.005
                        and dgw_run > 0.05
                        and dg5_run > net_open_run + 0.50
                        and (burn_dinv_run >= 0.15 or dinv_run < net_open_run * pre_unit - 0.15)
                    ):
                        clamped_b = max(0.0, float(seg[run_b]["raw_gw"]) - float(seg[run_b]["gw"]))
                        end_excess = max(0.0, min(net_open_run, dinv_run) - clamped_b)
                        stepped_idle_runs.append((run_a, run_b, open_run, end_excess))
                m += 1

            raw_open_sum = sum(
                float(c.get("unmatched_preres_open_gw") or 0.0)
                for c in seg[p_idx:]
            )
            raw_ref_sum = sum(
                float(c.get("unmatched_preres_refund_gw") or 0.0)
                for c in seg[p_idx:]
            )
            if not stepped_idle_runs:
                return {
                    "has_idle_stepped": False,
                    "open_sum": raw_open_sum,
                    "ref_sum": raw_ref_sum,
                    "net_open_pre_w": max(0.0, raw_open_sum - raw_ref_sum),
                    "eff_open_sum": raw_open_sum,
                    "strip_by_k": None,
                    "in_stepped_run": None,
                }

            run_by_start = {a: (a, b, open_r, end_ex) for (a, b, open_r, end_ex) in stepped_idle_runs}
            in_stepped_run = set()
            strip_by_k = {}
            cum_idle = 0.0
            cum_active = 0.0
            eff_open_sum = 0.0
            k = p_idx
            while k < n_seg:
                if k in run_by_start:
                    run_a, run_b, open_r, end_ex = run_by_start[k]
                    base_idle = cum_idle
                    eff_open_sum += end_ex
                    for j in range(run_a, run_b + 1):
                        in_stepped_run.add(j)
                        raw_ex_j = max(0.0, min(open_r, invs[j] - invs[run_a - 1]))
                        clamped_j = max(0.0, float(seg[j]["raw_gw"]) - float(seg[j]["gw"]))
                        eff_ex_j = max(0.0, raw_ex_j - clamped_j)
                        strip_by_k[j] = base_idle + eff_ex_j + cum_active
                    cum_idle = base_idle + end_ex
                    k = run_b + 1
                    continue
                open_k = float(seg[k].get("unmatched_preres_open_gw") or 0.0)
                ref_k = float(seg[k].get("unmatched_preres_refund_gw") or 0.0)
                if open_k > 0.0:
                    cum_active += open_k
                    eff_open_sum += open_k
                if ref_k > 0.0:
                    if cum_idle > 0.0:
                        ex_k = invs[k] - inv_base
                        if cum_active > 0.0 and ex_k >= (cum_active * pre_unit - 0.05):
                            cum_idle = min(cum_idle, max(0.0, ex_k - cum_active * pre_unit))
                        else:
                            used_idle = min(cum_idle, ref_k)
                            cum_idle = max(0.0, cum_idle - used_idle)
                            rem_ref = max(0.0, ref_k - used_idle)
                            if rem_ref > 0.0:
                                cum_active = max(0.0, cum_active - rem_ref)
                    else:
                        cum_active = max(0.0, cum_active - ref_k)
                strip_by_k[k] = cum_idle + cum_active
                k += 1

            return {
                "has_idle_stepped": True,
                "open_sum": raw_open_sum,
                "ref_sum": raw_ref_sum,
                "net_open_pre_w": max(0.0, cum_idle + cum_active),
                "eff_open_sum": eff_open_sum,
                "strip_by_k": strip_by_k,
                "in_stepped_run": in_stepped_run,
            }

        if ex_tail >= 0.45:
            p_start_inv = None
            for k in range(1, len(seg)):
                if all((invs[m] - inv_base) >= 0.45 for m in range(k, len(seg))):
                    p_start_inv = k
                    break
            p_start_open = next(
                (k for k in range(last_base + 1, len(seg)) if float(seg[k].get("unmatched_preres_open_gw") or 0.0) > 0.05),
                None,
            )
            cands_p = [k for k in (p_start_inv, p_start_open) if k is not None]
            p_start = min(cands_p) if cands_p else None
            if p_start is not None:
                prof = _build_effective_preres_profile(p_start)
                open_sum = prof["open_sum"]
                net_open_pre_w = prof["net_open_pre_w"]
                if abs((ex_tail / ratio) - round(ex_tail / ratio)) <= 0.14:
                    ex_max = max(invs[p_start:]) - inv_base
                    q_cap = max(1, int(round(ex_tail + 0.50)))
                    q_legacy = float(max(1, min(q_cap, int(round(ex_max / pre_unit)))))
                else:
                    q_legacy = 0.0
                if prof["has_idle_stepped"] and q_legacy > 0.0:
                    q_legacy = min(q_legacy, prof["eff_open_sum"])
                pre_strip = (
                    max(q_legacy, net_open_pre_w)
                    if (q_legacy > 0.0 or net_open_pre_w > 0.45)
                    else 0.0
                )
                gw_before = float(seg[p_start - 1]["gw"])
                t_pre = float(seg[p_start - 1]["ts"])
                if (
                    q_legacy > 0.0
                    and net_open_pre_w > 0.45
                    and float(seg[-1]["gw"]) - q_legacy < gw_before - 0.05
                    and float(seg[-1]["gw"]) - net_open_pre_w >= gw_before - 0.05
                ):
                    pre_strip = net_open_pre_w
                    q_legacy = 0.0
                if (
                    pre_strip > 0.05
                    and float(seg[-1]["gw"]) > gw_before + 0.05
                    and (
                        q_legacy <= 0.0
                        or (
                            float(seg[-1]["raw_gw"]) >= q_legacy - 0.02
                            and float(seg[-1]["gw"]) - q_legacy >= gw_before - 0.05
                        )
                    )
                ):
                    local_since = _local_gemini_weekly_after(t_pre)
                    stripped_tail = max(gw_before, float(seg[-1]["gw"]) - pre_strip)
                    tail_corrected = min(
                        float(seg[-1]["gw"]),
                        max(gw_before + local_since, stripped_tail),
                    )
                    prev_c = gw_before
                    cum_open = 0.0
                    cum_ref = 0.0
                    for k in range(p_start, len(seg)):
                        if prof["has_idle_stepped"]:
                            raw_strip_k = prof["strip_by_k"].get(k, pre_strip)
                            strip_k = (
                                raw_strip_k
                                if k in prof["in_stepped_run"]
                                else min(pre_strip, max(0.0, raw_strip_k))
                            )
                            if k == len(seg) - 1 and strip_k == 0.0:
                                strip_k = pre_strip
                        elif open_sum > 0.05:
                            cum_open += float(seg[k].get("unmatched_preres_open_gw") or 0.0)
                            cum_ref += float(seg[k].get("unmatched_preres_refund_gw") or 0.0)
                            strip_k = min(pre_strip, max(0.0, cum_open - cum_ref))
                            if k == len(seg) - 1 and strip_k == 0.0:
                                strip_k = pre_strip
                        else:
                            strip_k = pre_strip
                        stripped_k = max(gw_before, float(seg[k]["gw"]) - strip_k)
                        if k == len(seg) - 1:
                            cv = tail_corrected
                        else:
                            cv = max(prev_c, min(stripped_k, tail_corrected))
                        pending = max(0.0, float(seg[k]["gw"]) - cv)
                        seg[k]["pending_preres_gw"] = round(pending, 4)
                        seg[k]["gw"] = round(cv, 6)
                        prev_c = cv
                    _recompute_dgw_from(seg_start + p_start)
        elif 0.08 <= ex_tail < 0.45:
            p_start = None
            for k in range(1, len(seg)):
                if all((invs[m] - inv_base) >= 0.08 for m in range(k, len(seg))):
                    p_start = k
                    break
            if p_start is not None:
                prof = _build_effective_preres_profile(p_start)
                open_sum = prof["open_sum"]
                net_open_pre_w = prof["net_open_pre_w"]
                gw_before = float(seg[p_start - 1]["gw"])
                t_pre = float(seg[p_start - 1]["ts"])
                local_since = _local_gemini_weekly_after(t_pre)
                if (
                    local_since > 0.005
                    and (int(seg[-1].get("localActive") or 0) == 0 or local_since > 0.01)
                    and float(seg[-1]["gw"]) > gw_before + local_since + 0.05
                ):
                    max_pre = (
                        net_open_pre_w
                        if prof["has_idle_stepped"]
                        else max(min(0.95, ex_tail / pre_unit), net_open_pre_w)
                    )
                    stripped_tail = max(gw_before, float(seg[-1]["gw"]) - max_pre)
                    tail_corrected = min(
                        float(seg[-1]["gw"]),
                        max(gw_before + local_since, stripped_tail),
                    )
                    if tail_corrected < float(seg[-1]["gw"]) - 0.01:
                        prev_c = gw_before
                        cum_open = 0.0
                        cum_ref = 0.0
                        for k in range(p_start, len(seg)):
                            if prof["has_idle_stepped"]:
                                raw_strip_k = prof["strip_by_k"].get(k, max_pre)
                                strip_k = (
                                    raw_strip_k
                                    if k in prof["in_stepped_run"]
                                    else min(max_pre, max(0.0, raw_strip_k))
                                )
                                if k == len(seg) - 1 and strip_k == 0.0:
                                    strip_k = max_pre
                                target_k = min(
                                    tail_corrected,
                                    max(gw_before, float(seg[k]["gw"]) - strip_k),
                                )
                            elif open_sum > 0.05:
                                cum_open += float(seg[k].get("unmatched_preres_open_gw") or 0.0)
                                cum_ref += float(seg[k].get("unmatched_preres_refund_gw") or 0.0)
                                strip_k = min(max_pre, max(0.0, cum_open - cum_ref))
                                if k == len(seg) - 1 and strip_k == 0.0:
                                    strip_k = max_pre
                                target_k = min(
                                    tail_corrected,
                                    max(gw_before, float(seg[k]["gw"]) - strip_k),
                                )
                            else:
                                target_k = min(float(seg[k]["gw"]), tail_corrected)
                            if k == len(seg) - 1:
                                cv = tail_corrected
                            else:
                                cv = max(prev_c, target_k)
                            seg[k]["pending_preres_gw"] = round(max(0.0, float(seg[k]["gw"]) - cv), 4)
                            seg[k]["gw"] = round(cv, 6)
                            prev_c = cv
                        _recompute_dgw_from(seg_start + p_start)

    # --- Rule A: Post-session local-token deficit attribution correction ---
    preres_spans = []
    segs_bounds = []
    s0 = 0
    for i in range(1, len(out)):
        wr = out[i]["window_resets"]
        if wr.get("g5") or wr.get("gw"):
            segs_bounds.append((s0, i))
            s0 = i
    segs_bounds.append((s0, len(out)))

    for a, b in segs_bounds:
        if (b - a) < 3:
            continue
        invs = [float(out[k]["raw_gw"]) - ratio * float(out[k]["raw_g5"]) for k in range(a, b)]
        inv_smin = [0.0] * len(invs)
        m_val = invs[-1]
        for k in range(len(invs) - 1, -1, -1):
            if invs[k] < m_val:
                m_val = invs[k]
            inv_smin[k] = m_val
        span_start = None
        for k, ex in enumerate(invs[m] - inv_smin[m] for m in range(len(invs))):
            if ex > 0.20:
                if span_start is None:
                    span_start = float(out[a + k]["ts"])
            else:
                if span_start is not None:
                    preres_spans.append((span_start, float(out[a + k]["ts"])))
                    span_start = None
        if span_start is not None:
            preres_spans.append((span_start, float(out[b - 1]["ts"])))

    def _span_of(ts_val):
        for si, (sa, sb) in enumerate(preres_spans):
            if sa <= ts_val <= sb:
                return si
        return None

    gem_turns = []
    for r in ledger_rows or []:
        if r.get("status") == "long_gap":
            continue
        s_ep = float(r.get("startTs") or parse_iso_epoch(r.get("startIso")) or 0.0)
        e_ep = float(r.get("ts") or parse_iso_epoch(r.get("endIso")) or s_ep)
        est = row_pool_theoretical_weekly(
            r, "gemini", weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
        )
        if e_ep > 0.0 and est is not None and est > 0.0:
            gem_turns.append((s_ep, e_ep, float(est)))
    gem_turns.sort()

    sessions = []
    for s_ep, e_ep, est in gem_turns:
        if not sessions:
            sessions.append({"start": s_ep, "end": e_ep, "local": est})
            continue
        sp_prev = _span_of(sessions[-1]["end"])
        sp_cur = _span_of(s_ep)
        same_span = (sp_prev is not None and sp_prev == sp_cur)
        if (s_ep - sessions[-1]["end"]) <= 1200.0 or same_span:
            sessions[-1]["end"] = max(sessions[-1]["end"], e_ep)
            sessions[-1]["local"] += est
        else:
            sessions.append({"start": s_ep, "end": e_ep, "local": est})

    out_ts = [c["ts"] for c in out]
    out_ts_sorted = all(out_ts[k] <= out_ts[k + 1] for k in range(len(out_ts) - 1))

    for sess in sessions:
        s_start = sess["start"]
        s_end = sess["end"]
        if out_ts_sorted:
            lo_act = bisect.bisect_left(out_ts, s_start - 60.0)
            hi_act = bisect.bisect_right(out_ts, s_end + 180.0)
            mon_act = sum(out[k]["dgw_active"] for k in range(lo_act, hi_act))
        else:
            mon_act = sum(
                c["dgw_active"]
                for c in out
                if (s_start - 60.0) <= c["ts"] <= (s_end + 180.0)
            )
        deficit = sess["local"] - mon_act
        if deficit <= 0.005:
            continue
        sp_sess = _span_of(s_start)
        span_a = preres_spans[sp_sess][0] if sp_sess is not None else None

        cands = []
        if out_ts_sorted:
            min_cand_ts = min(s_start - 1800.0, span_a) if span_a is not None else (s_start - 1800.0)
            max_cand_ts = max(s_start, s_end + 60.0)
            lo_c = bisect.bisect_left(out_ts, min_cand_ts)
            hi_c = bisect.bisect_right(out_ts, max_cand_ts)
            cand_indices = range(lo_c, hi_c)
        else:
            cand_indices = range(len(out))

        for idx in cand_indices:
            c = out[idx]
            if c["dgw_idle_on"] <= 1e-4 or agy_monitor.is_offline_gap_tick(c, pool_key="gw"):
                continue
            dt_before = s_start - c["ts"]
            in_pre = 0.0 <= dt_before <= 600.0
            in_mid = s_start < c["ts"] <= (s_end + 60.0)
            is_1to1 = (
                0.95 <= c["dgw_idle_on"] <= 1.08
                and 0.95 <= float(c.get("dg5") or 0.0) <= 1.08
            )
            is_partial_preres = (
                float(c.get("dg5") or 0.0) >= 0.90
                and c["dgw_idle_on"] >= 0.10
                and (c["dgw_idle_on"] - ratio * float(c.get("dg5") or 0.0)) > 0.01
            )
            in_span_open = bool(
                span_a is not None
                and span_a <= c["ts"] <= s_start
                and (is_1to1 or is_partial_preres)
            )
            in_paired_pre = bool(
                0.0 <= dt_before <= 1800.0
                and (
                    c.get("preres_paired")
                    or abs(float(c["raw_gw"]) - float(c["gw"])) > 0.02
                )
            )
            if not (in_pre or in_mid or in_span_open or in_paired_pre):
                continue
            is_preres_or_clamped = (
                is_1to1
                or is_partial_preres
                or bool(c.get("preres_paired"))
                or abs(float(c["raw_gw"]) - float(c["gw"])) > 0.02
            )
            cands.append((0 if is_preres_or_clamped else 1, abs(dt_before), idx))

        cands.sort()
        for _, _, idx in cands:
            if deficit <= 1e-4:
                break
            c = out[idx]
            shift = min(deficit, c["dgw_idle_on"])
            c["dgw_idle_on"] = round(max(0.0, c["dgw_idle_on"] - shift), 6)
            c["dgw_active"] = round(c["dgw_active"] + shift, 6)
            c["token_corrected_gw"] = round(c["token_corrected_gw"] + shift, 6)
            deficit -= shift

    sum_corr = sum(c["token_corrected_gw"] for c in out)
    tail_pending = float(out[-1]["pending_preres_gw"]) if out else 0.0
    return out, {
        "tokenCorrectedGw": round(sum_corr, 4),
        "pendingPreReservationGw": round(tail_pending, 4),
    }


def reconcile_shared_pools(
    ledger_rows,
    monitor_rows,
    weekly_rates,
    since_dt,
    until_dt=None,
    live_snap=None,
    mon_summary=None,
    five_h_to_weekly=None,
    rate_preset="none",
    rate_schedules=None,
):
    """Compute closed-loop shared-pool reconciliation (`localEst` vs `external/groupmates`)."""
    import agy_monitor

    if five_h_to_weekly is None:
        gem_ratio, _, _ = estimate_five_h_ratio(ledger_rows or [], monitor_rows=monitor_rows, pool="gemini")
        five_h_to_weekly = 1.0 / gem_ratio

    s_ts = since_dt.timestamp()
    u_ts = until_dt.timestamp() if until_dt is not None else None
    if mon_summary is None:
        if monitor_rows:
            clean_all = agy_monitor.clean_monitor_timeline(
                monitor_rows, five_h_to_weekly=five_h_to_weekly
            )
            corrected_all, _corr_meta = apply_local_token_correction(
                clean_all,
                ledger_rows or [],
                weekly_rates or {},
                five_h_to_weekly=five_h_to_weekly,
                rate_preset=rate_preset,
                rate_schedules=rate_schedules,
            )
            mon_summary = agy_monitor.summarize_clean_rows(
                monitor_rows,
                corrected_all,
                since_ts=s_ts,
                until_ts=u_ts,
            )
        else:
            mon_summary = agy_monitor.summarize_monitor_rows(
                [],
                all_rows=[],
                since_ts=s_ts,
                until_ts=u_ts,
                five_h_to_weekly=five_h_to_weekly,
            )

    clean_list = mon_summary.get("clean_rows") or []
    has_mon = len(clean_list) > 0
    eff_since_dt = since_dt
    coverage_partial = False
    if until_dt is None and has_mon:
        ts_vals = [float(c["ts"]) for c in clean_list if c.get("ts") is not None]
        if ts_vals:
            first_mon_ts = min(ts_vals)
            if first_mon_ts > (s_ts + 300.0):
                import agy_monitor

                global_ts = [
                    float(agy_monitor._row_ts(r))
                    for r in (monitor_rows or [])
                    if isinstance(r, dict) and r.get("ok") and agy_monitor.is_valid_ok_record(r)
                ]
                global_first_mon_ts = min(global_ts) if global_ts else None
                if global_first_mon_ts is None or first_mon_ts <= (global_first_mon_ts + 1.0):
                    eff_since_dt = datetime.fromtimestamp(first_mon_ts)
                    coverage_partial = True

    period_sum = summarize_period(
        ledger_rows or [],
        eff_since_dt,
        weekly_rates,
        until_dt=until_dt,
        five_h_to_weekly=five_h_to_weekly,
        rate_preset=rate_preset,
        rate_schedules=rate_schedules,
    )
    live_pools = (live_snap or {}).get("pools") or {}

    def _build_one(mon_key, live_key, local_est, span_fallback):
        mon_total = float(mon_summary["pool_up"].get(mon_key) or 0.0)
        if has_mon:
            pool_total = mon_total
        else:
            live_used = (live_pools.get(live_key) or {}).get("usedPercent")
            if until_dt is None and live_used is not None:
                pool_total = float(live_used)
            else:
                pool_total = float(span_fallback or 0.0)

        mon_active = float(mon_summary.get(f"active_{mon_key}_up") or 0.0)
        mon_idle_on = float(mon_summary.get(f"online_idle_{mon_key}_up") or 0.0)
        mon_offline = float(mon_summary.get(f"offline_{mon_key}_up") or 0.0)

        ext_total = max(0.0, pool_total - local_est)
        ext_offline = min(ext_total, mon_offline)
        rem_ext = max(0.0, ext_total - ext_offline)
        ext_idle_on = min(rem_ext, mon_idle_on)
        ext_concurrent = max(0.0, rem_ext - ext_idle_on)

        denom = pool_total if pool_total > 1e-6 else local_est
        local_share = (100.0 * min(local_est, denom) / denom) if denom > 1e-6 else 0.0
        ext_share = (100.0 * ext_total / denom) if denom > 1e-6 else 0.0

        res = {
            "poolTotal": round(pool_total, 4),
            "localEst": round(local_est, 4),
            "monActive": round(mon_active, 4),
            "monIdleOnline": round(ext_idle_on, 4),
            "monOffline": round(ext_offline, 4),
            "externalConcurrent": round(ext_concurrent, 4),
            "externalTotal": round(ext_total, 4),
            "localSharePct": round(local_share, 1),
            "externalSharePct": round(ext_share, 1),
            "startClean": round(float((mon_summary.get("start_clean") or {}).get(mon_key) or 0.0), 4),
            "endClean": round(float((mon_summary.get("end_clean") or {}).get(mon_key) or 0.0), 4),
        }
        if mon_key == "gw":
            res["tokenCorrectedGw"] = round(float(mon_summary.get("token_corrected_gw") or 0.0), 4)
            res["pendingPreReservation"] = round(float(mon_summary.get("pending_preres_gw") or 0.0), 4)
        return res

    return {
        "sinceIso": since_dt.strftime("%Y-%m-%d %H:%M"),
        "coveragePartial": coverage_partial,
        "coverageSinceIso": eff_since_dt.strftime("%Y-%m-%d %H:%M"),
        "hasMonitor": has_mon,
        "hasFallbackEst": bool(period_sum["has_fallback_est"]),
        "period": period_sum,
        "gemini": _build_one("gw", "gemini_weekly", period_sum["local_est_gw"], period_sum["span_gw"]),
        "claude_gpt": _build_one("cw", "claude_gpt_weekly", period_sum["local_est_cw"], period_sum["span_cw"]),
    }


def print_shared_pool_reconciliation(rec_gem, rec_cg, live_info=None):
    print("\n=== 共享池周对账（已去噪: 本机 vs 外部/群友）===")
    hdr = (
        f"{pad_r('共享池 (周周期)', 18)} | {pad_l('全池总耗', 10)} | "
        f"{pad_l('本机估算', 10)} | {pad_l('外部/群友', 10)} | "
        f"{pad_l('静置 / 离线 / 并发', 26)} | {pad_l('外部占比', 8)}"
    )
    print(hdr)
    print("-" * disp_width(hdr))
    for label, d, fb in (
        ("Gemini 周", rec_gem["gemini"], rec_gem["hasFallbackEst"]),
        ("Claude/GPT 周", rec_cg["claude_gpt"], False),
    ):
        est_s = f"{d['localEst']:8.4f}%*" if fb else f"{d['localEst']:9.4f}%"
        tot_s = f"{d['poolTotal']:.4f}%"
        ext_s = f"{d['externalTotal']:.4f}%"
        share_s = f"{d['externalSharePct']:.1f}%"
        bd = f"{d['monIdleOnline']:.2f}% / {d['monOffline']:.2f}% / {d['externalConcurrent']:.2f}%"
        print(
            f"{pad_r(label, 18)} | {pad_l(tot_s, 10)} | "
            f"{pad_l(est_s, 10)} | {pad_l(ext_s, 10)} | "
            f"{pad_l(bd, 26)} | {pad_l(share_s, 8)}"
        )
    gem = rec_gem.get("gemini") or {}
    notes = []
    if float(gem.get("tokenCorrectedGw") or 0.0) > 0.01:
        notes.append(f"已按本机 Token 修正预扣错位 {gem['tokenCorrectedGw']:.2f}%")
    if float(gem.get("pendingPreReservation") or 0.0) > 0.05:
        notes.append(f"当前尾部含未结算预扣约 {gem['pendingPreReservation']:.2f}%（已按 Token 暂扣除）")
    if rec_gem.get("coveragePartial") and rec_gem.get("coverageSinceIso"):
        notes.append(f"监控覆盖自 {rec_gem['coverageSinceIso']} 起，共享池分账已按同区间对齐")
    if live_info and live_info.get("steps", 0) > 0 and float(live_info.get("estGw") or 0.0) > 0.0:
        notes.append(
            f"含进行中/待入账并发会话 -{live_info['estGw']:.4f}%（{live_info['steps']} 步，已实时归入本机）"
        )
    if notes:
        print("* 对账修正：" + "；".join(notes) + "。")


def repair_ledger_mojibake(ledger_path=LEDGER_PATH):
    """
    Losslessly repair UTF-8-as-GBK mojibake in `workspace` / `workspacePath` fields
    inside `ledger.jsonl`, creating a timestamped backup before atomic rewrite.
    """
    if not ledger_path or not os.path.isfile(ledger_path):
        return {"updatedRows": 0, "backupPath": None, "changes": {}}

    changes = {}
    new_lines = []
    updated_rows = 0

    with file_lock(ledger_path + ".lock", timeout_sec=10.0):
        with open(ledger_path, "r", encoding="utf-8", errors="replace") as f:
            raw_lines = f.readlines()

        for raw in raw_lines:
            stripped = raw.rstrip("\r\n")
            if not stripped.strip():
                new_lines.append(stripped)
                continue
            try:
                obj = json.loads(stripped)
            except Exception:
                new_lines.append(stripped)
                continue
            if not isinstance(obj, dict):
                new_lines.append(stripped)
                continue

            row_changed = False
            for field in ("workspace", "workspacePath"):
                val = obj.get(field)
                if isinstance(val, str) and val and val != "-":
                    fixed = repair_mojibake_text(val)
                    if fixed != val:
                        obj[field] = fixed
                        changes[(val, fixed)] = changes.get((val, fixed), 0) + 1
                        row_changed = True
            if row_changed:
                updated_rows += 1
                new_lines.append(json.dumps(obj, ensure_ascii=False))
            else:
                new_lines.append(stripped)

        if updated_rows == 0:
            return {"updatedRows": 0, "backupPath": None, "changes": {}}

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = f"{ledger_path}.bak.{stamp}"
        seq = 1
        while os.path.exists(backup_path):
            backup_path = f"{ledger_path}.bak.{stamp}.{seq}"
            seq += 1
        shutil.copy2(ledger_path, backup_path)
        atomic_write_text(ledger_path, "\n".join(new_lines) + "\n")

    return {"updatedRows": updated_rows, "backupPath": backup_path, "changes": changes}


def _clip_cols(text, max_cols):
    """Clip a string so its East-Asian display width does not exceed `max_cols`."""
    s = str(text or "")
    if disp_width(s) <= max_cols:
        return s
    acc = []
    cur_w = 0
    for ch in s:
        w = 2 if disp_width(ch) >= 2 else 1
        if cur_w + w > max_cols - 3:
            break
        acc.append(ch)
        cur_w += w
    return "".join(acc) + "..."


def print_accounts_list(accounts, active_account_id=""):
    safe_print("=== Antigravity 已识别账号列表 (--accounts) ===")
    if not accounts:
        safe_print("暂无已记录的账号信息。")
        return
    hdr = (
        f"  {pad_r('账号 ID', 18)} | {pad_r('标识', 20)} | {pad_r('档位', 15)} | "
        f"{pad_l('账本轮', 6)} | {pad_l('监控分', 6)} | {'最近活跃'}"
    )
    safe_print(hdr)
    safe_print("-" * disp_width(hdr))
    for a in accounts:
        aid = a["accountId"]
        mark = "*" if (a.get("isLive") or (active_account_id and aid == active_account_id)) else " "
        lbl = a.get("label") or ("历史未标记(Legacy)" if a.get("isLegacy") else "-")
        plan_disp = a.get("planName") or a.get("plan") or a.get("billingMode") or "-"
        last_iso = str(a.get("lastSeenIso") or "-")[:19].replace("T", " ")
        safe_print(
            f"{mark} {pad_r(aid, 18)} | {pad_r(_clip_cols(lbl, 20), 20)} | "
            f"{pad_r(_clip_cols(plan_disp, 15), 15)} | "
            f"{pad_l(a.get('ledgerCount', 0), 6)} | {pad_l(a.get('monitorCount', 0), 6)} | {last_iso}"
        )


def print_sessions_report(
    window="week",
    days=None,
    project="",
    top_n=20,
    group_orphans=True,
    account_id=None,
):
    import session_telemetry

    data = session_telemetry.build_sessions_overview(
        window=window,
        days=days,
        project=project,
        limit=top_n,
        group_orphans=group_orphans,
        account_id=account_id,
    )
    sum_d = data["summary"]
    cal = data["calibration"]
    rec = data["reconciliation"]

    safe_print(
        f"=== Antigravity 会话与子 Agent 精细透视 (窗口: {data['window']} | 起点: {data['windowSinceIso']}) ==="
    )
    uncal_note = (
        f" | 待校准Token: {fmt_tok(sum_d['uncalibratedTok'])}"
        if sum_d["uncalibratedTok"] > 0
        else ""
    )
    safe_print(
        f"活跃主会话: {sum_d['rootSessions']} | 子代理节点: {sum_d['subagentNodes']} | "
        f"总耗周池: -{sum_d['weeklyPct']:.4f}% (5h参考 -{sum_d['fiveHPct']:.2f}%) | "
        f"子代理占比: {sum_d['subagentSharePct']:.1f}% (-{sum_d['subagentWeeklyPct']:.4f}%){uncal_note}"
    )
    if rec.get("ledgerLocalEstGw") is not None:
        diff_val = float(rec.get("diffGw") or 0.0)
        sign = "+" if diff_val >= 0 else "-"
        safe_print(
            f"对账参考: 会话透视 Gemini -{rec['sessionsGemWeeklyPct']:.4f}% vs 主账本 localEst -{rec['ledgerLocalEstGw']:.4f}% "
            f"(差 {sign}{abs(diff_val):.4f}%, calibrated模型数={cal['calibratedModelCount']})"
        )

    projs = data.get("projects") or []
    if projs:
        safe_print("\n[按项目消耗分布]")
        p_hdr = f"{pad_r('项目', 18)} | {pad_l('会话/子', 9)} | {pad_l('步数', 6)} | {pad_l('总Token', 9)} | {pad_l('周耗额', 10)} | {pad_l('占比', 6)}"
        safe_print(p_hdr)
        safe_print("-" * disp_width(p_hdr))
        for p in projs[:12]:
            pname = "未绑定项目" if p["project"] == "outside-of-project" else p["project"]
            wk_s = f"-{p['weeklyPct']:.4f}%" if p["weeklyPct"] > 1e-6 else "-"
            sess_sub_s = f"{p['sessions']}/{p['subagents']}"
            share_s = f"{p['sharePct']:.1f}%"
            safe_print(
                f"{pad_r(_clip_cols(pname, 18), 18)} | {pad_l(sess_sub_s, 9)} | "
                f"{pad_l(p['steps'], 6)} | {pad_l(fmt_tok(p['totTok']), 9)} | "
                f"{pad_l(wk_s, 10)} | {pad_l(share_s, 6)}"
            )

    sessions = data.get("sessions") or []
    safe_print(f"\n[会话树排行 (展示 {len(sessions)} / {sum_d['matchedTrees']} 棵树)]")
    if not sessions:
        safe_print("当前筛选条件下暂无匹配的会话。")
        return

    s_hdr = (
        f"{pad_r('ID', 8)} | {pad_r('项目', 12)} | {pad_r('会话标题', 26)} | "
        f"{pad_l('子代理', 6)} | {pad_l('步数', 5)} | {pad_l('Token', 8)} | "
        f"{pad_l('树周耗', 9)} | {pad_l('子占比', 6)} | {'主模型'}"
    )
    safe_print(s_hdr)
    safe_print("-" * disp_width(s_hdr))
    for s in sessions:
        tm = s["tree"]
        pname = "未绑定" if s["projectName"] == "outside-of-project" else s["projectName"]
        wk_s = f"-{tm['weeklyPct']:.4f}%" if tm["weeklyPct"] > 1e-6 else ("待校准" if tm.get("uncalibratedTok") else "0.0000%")
        sub_c = tm.get("activeDescendantCount", tm.get("descendantCount", 0))
        sub_pct_s = f"{tm['subagentSharePct']:.1f}%" if sub_c > 0 else "-"
        safe_print(
            f"{pad_r(s['shortId'], 8)} | {pad_r(_clip_cols(pname, 12), 12)} | "
            f"{pad_r(_clip_cols(s['title'], 26), 26)} | {pad_l(sub_c, 6)} | "
            f"{pad_l(tm['steps'], 5)} | {pad_l(fmt_tok(tm['totTok']), 8)} | "
            f"{pad_l(wk_s, 9)} | {pad_l(sub_pct_s, 6)} | {short_model(s['mainModel'])}"
        )


def print_session_detail_report(target, window="all", days=None, group_orphans=True, account_id=None):
    import session_telemetry

    det = session_telemetry.build_session_detail(
        conv_id=target,
        window=window,
        days=days,
        top_steps=8,
        top_tools=10,
        group_orphans=group_orphans,
        account_id=account_id,
    )
    if not det.get("ok"):
        safe_print(f"未找到匹配会话: {target}")
        return

    meta = det["meta"]
    s = det["self"]
    t = det["tree"]
    ch = det["contextHealth"]
    pname = "未绑定项目" if meta["projectName"] == "outside-of-project" else meta["projectName"]
    safe_print(f"=== 会话精细剖析: {meta['title']} [{meta['shortId']}] ===")
    safe_print(
        f"项目: {pname} | 窗口: {det['window']} ({det['windowSinceIso']}) | "
        f"链接来源: {meta['linkSource']} | 最近活跃: {meta['lastIso']}"
    )
    safe_print(
        f"整树汇总: 周耗 -{t['weeklyPct']:.5f}% (5h参考 -{t['fiveHPct']:.3f}%) | "
        f"{t['steps']} 步 | {fmt_tok(t['totTok'])} Token | "
        f"自身 -{s['weeklyPct']:.5f}% + {t['activeDescendantCount']} 个子代理 -{t['subagentWeeklyPct']:.5f}% ({t['subagentSharePct']:.1f}%)"
    )
    hit_s = f"{ch['cacheHitPct']:.1f}%" if ch.get("cacheHitPct") is not None else "-"
    safe_print(
        f"上下文健康: 缓存命中 {hit_s} | 均Ctx {fmt_tok(ch['avgPromptTok'])} | 峰Ctx {fmt_tok(ch['maxPromptTok'])} | "
        f"压缩(CHECKPOINT) {ch['compactions']} 次 | 错误步 {ch['errorSteps']} 步"
    )

    models = det.get("models") or []
    if models:
        safe_print("\n[分模型拆解]")
        for m in models:
            m_hit = f"{m['cacheHitPct']:.1f}%" if m.get("cacheHitPct") is not None else "-"
            q_s = f"-{m['weeklyPct']:.5f}%" if m["rateQuality"] != "uncalibrated" else "待校准"
            safe_print(
                f"  - {pad_r(m['model'], 30)} | {pad_l(m['steps'], 4)}步 | "
                f"{pad_l(fmt_tok(m['totTok']), 8)} (In {fmt_tok(m['inTok'])}/C {fmt_tok(m['crTok'])}/Out {fmt_tok(m['outTok'])}) | "
                f"命中 {pad_l(m_hit, 6)} | {q_s} ({m['rateQuality']})"
            )

    tools = det.get("tools") or []
    if tools:
        safe_print("\n[Top 调用工具 (按所在推理步均摊)]")
        for tl in tools:
            safe_print(
                f"  - {pad_r(_clip_cols(tl['tool'], 28), 28)} | {pad_l(tl['calls'], 4)}次({tl['steps']}步) | "
                f"关联 {pad_l(fmt_tok(tl['attrTok']), 8)} | -{tl['attrWeeklyPct']:.5f}%"
            )

    steps = det.get("expensiveSteps") or []
    if steps:
        safe_print("\n[最烧钱单步 Top 8]")
        for sr in steps:
            flags = []
            if sr.get("isCheckpoint"):
                flags.append("CHECKPOINT")
            if sr.get("isError"):
                flags.append("ERROR")
            t_list = list(sr.get("tools") or []) + flags
            t_desc = ", ".join(t_list) if t_list else "-"
            q_s = f"-{sr['weeklyPct']:.5f}%" if sr["rateQuality"] != "uncalibrated" else "待校准"
            safe_print(
                f"  - #{sr['step']:<4} ({sr['nodeLabel']}, {sr['iso']}) | {short_model(sr['model'])} | "
                f"In {fmt_tok(sr['inTok'])}/C {fmt_tok(sr['crTok'])}/Out {fmt_tok(sr['outTok'])} | "
                f"{q_s} | [{t_desc}]"
            )

    children = det.get("children") or []
    if children:
        safe_print(f"\n[下属子代理 ({len(children)} 个直属节点)]")
        parent_wk = float(t["weeklyPct"] or 0.0)
        for ch_n in children[:25]:
            ct = ch_n["tree"]
            share = (100.0 * ct["weeklyPct"] / parent_wk) if parent_wk > 1e-9 else 0.0
            role = ch_n.get("agentName") or "child"
            tag = "[链]" if ch_n.get("linkSource") == "transcript" else ""
            safe_print(
                f"  ├─ [{ch_n['shortId']}] ({role}{tag}) {_clip_cols(ch_n['title'], 34)} | "
                f"{ct['steps']}步 | {fmt_tok(ct['totTok'])} | -{ct['weeklyPct']:.5f}% ({share:.1f}%)"
            )
        if len(children) > 25:
            safe_print(f"  └─ ... 还有 {len(children) - 25} 个子代理")


def print_footer_hint():
    print(
        "\nMore commands: `agy-usage --help`  "
        "(--live | --models | --sessions | --session ID | --steps N | --monitor)"
    )


def build_arg_parser():
    epilog_text = (
        "Examples:\n"
        "  agy-usage                     Show offline summary & calibrated model rates\n"
        "  agy-usage --live              Query live pool quota via LS RPC / Sidecar\n"
        "  agy-usage -n 25               Show recent 25 conversation groups\n"
        "  agy-usage --expand-subagents  Expand subagent waves instead of collapsing\n"
        "  agy-usage --steps 3           Show per-step tokens for the latest 3 turns\n"
        "  agy-usage --monitor           Show 1-minute monitor status & recent samples\n"
        "  agy-usage --monitor-changes   Show only monitor ticks with quota changes\n"
        "  agy-usage --monitor-watch     Follow monitor.jsonl live in terminal\n"
        "  agy-usage --on / --off        Toggle conversation hook tracking\n"
        "  agy-usage --preset ultra_5x   Set cold-start model rate preset (Ultra 5x/20x only)\n"
        "  agy-usage --backfill          Backfill missing tokens/step models from transcripts\n"
        "  agy-usage --repair-mojibake   Fix Windows GBK-decoded Chinese workspace names safely\n"
        "  agy-usage --accounts          List discovered accounts and active tier\n"
        "  agy-usage --account legacy    View historical untagged account metrics\n"
        "  agy-usage --sessions          Inspect per-session & subagent tree quota telemetry\n"
        "  agy-usage --session 0059ed5e  Inspect model/tool/step breakdown for one session\n"
    )
    parser = argparse.ArgumentParser(
        prog="agy-usage",
        description="Antigravity local quota reconciliation & token ledger analyzer",
        epilog=epilog_text,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    g_view = parser.add_argument_group("View Options")
    g_view.add_argument("-n", "--recent", type=int, default=12, metavar="N", help="Recent conversation groups (default 12)")
    g_view.add_argument("--expand-subagents", action="store_true", help="Expand consecutive subagent rows")
    g_view.add_argument("--live", action="store_true", help="Query live pool quota via LS RPC / Sidecar")
    g_view.add_argument("--models", action="store_true", help="Show summary and calibrated models only")
    g_view.add_argument("--steps", type=int, default=0, metavar="N", help="Show per-step tokens for latest N turns")
    g_view.add_argument("--account", type=str, default="auto", metavar="ID", help="Select account by ID, label/plan substring, legacy, or auto")
    g_view.add_argument("--accounts", action="store_true", help="List discovered accounts")

    g_mon = parser.add_argument_group("1-Minute Monitor (monitor.jsonl)")
    g_mon.add_argument("--monitor", action="store_true", help="Show monitor status and recent samples")
    g_mon.add_argument("--monitor-changes", action="store_true", help="Show only ticks with quota changes")
    g_mon.add_argument("--monitor-watch", action="store_true", help="Stream new monitor ticks in terminal")

    g_maint = parser.add_argument_group("Hook & Ledger Maintenance")
    g_maint.add_argument("--on", action="store_true", help="Enable conversation hook tracking")
    g_maint.add_argument("--off", action="store_true", help="Pause conversation hook tracking")
    g_maint.add_argument(
        "--preset",
        choices=VALID_RATE_PRESETS,
        default=None,
        help="Set cold-start model rate preset (Ultra 5x/20x only; not for Pro/Free)",
    )
    g_maint.add_argument(
        "--claim-legacy",
        nargs="?",
        const="auto",
        default=None,
        metavar="ACCOUNT",
        help="Non-destructively bind untagged pre-multi-account history to ACCOUNT (or current live account)",
    )
    g_maint.add_argument(
        "--unclaim-legacy",
        action="store_true",
        help="Unbind legacy history from any account and restore standalone 'legacy' archive",
    )
    g_maint.add_argument("--status", action="store_true", help="Show hook status and storage paths")
    g_maint.add_argument("--backfill", action="store_true", help="Backfill missing tokens from local transcripts")
    g_maint.add_argument(
        "--repair-mojibake",
        action="store_true",
        help="Repair Windows GBK-decoded Chinese workspace names in ledger.jsonl (creates backup)",
    )

    g_sess = parser.add_argument_group("Session & Subagent Telemetry (Read-Only)")
    g_sess.add_argument("--sessions", action="store_true", help="Show fine-grained session & subagent tree overview")
    g_sess.add_argument("--session", type=str, default=None, metavar="ID_OR_TITLE", help="Inspect one session/subagent tree in detail")
    g_sess.add_argument("--window", choices=("today", "24h", "week", "7d", "all"), default=None, help="Session telemetry time window")
    g_sess.add_argument("--days", type=int, default=None, metavar="N", help="Look back N days for session telemetry (0 = all)")
    g_sess.add_argument("--project", type=str, default="", help="Filter sessions by project name")
    g_sess.add_argument("--top", type=int, default=20, metavar="N", help="Max sessions to display (default 20)")
    g_sess.add_argument("--show-orphans", action="store_true", help="List unparented background agents separately instead of grouping")
    return parser


def main():
    ensure_utf8_stdio()
    parser = build_arg_parser()
    args = parser.parse_args()

    if args.repair_mojibake:
        res = repair_ledger_mojibake()
        if res["updatedRows"] == 0:
            safe_print("账本中未检测到需要修复的中文乱码项目名。")
        else:
            safe_print(
                f"已无损修复 {res['updatedRows']} 条记录中的中文项目名乱码（原文件已备份至: {res['backupPath']}）。"
            )
            for (bad, good), cnt in sorted(res["changes"].items(), key=lambda kv: kv[1], reverse=True):
                safe_print(f"  - {bad} -> {good} ({cnt} 处)")
        return

    import agy_monitor

    if args.unclaim_legacy:
        if not set_legacy_account_alias("", path=ACCOUNTS_PATH, disable_auto_claim=True):
            safe_print("解除历史未标记数据绑定失败：无法写入 accounts.json。")
            sys.exit(1)
        clear_shared_runtime_caches()
        safe_print("已解除历史未标记数据绑定，旧数据已恢复独立显示为 `legacy`。")
        return

    if args.claim_legacy is not None:
        live_snap_cl, _ = fetch_quota_best(timeout_sec=3.0)
        if live_snap_cl and live_snap_cl.get("accountId"):
            record_account_seen(
                live_snap_cl["accountId"],
                account_label=live_snap_cl.get("accountLabel") or "",
                plan=live_snap_cl.get("plan") or "",
                plan_name=live_snap_cl.get("planName") or "",
                billing_mode=live_snap_cl.get("billingMode") or "",
            )
        all_mon_cl = agy_monitor.load_monitor_rows()
        all_led_cl = load_entries()
        target_req = None if str(args.claim_legacy).strip().lower() == "auto" else str(args.claim_legacy).strip()
        target_aid, err_cl = resolve_existing_real_account(
            target_req, mon_rows=all_mon_cl, ledger_rows=all_led_cl, live_snap=live_snap_cl
        )
        if err_cl or not target_aid:
            safe_print(f"认领历史数据失败 ({err_cl or 'invalid_account'})：请通过 `--claim-legacy <accountId>` 指定已存在的真实账号。")
            sys.exit(1)
        if not set_legacy_account_alias(target_aid, path=ACCOUNTS_PATH, disable_auto_claim=False):
            safe_print("认领历史数据失败：无法写入 accounts.json。")
            sys.exit(1)
        clear_shared_runtime_caches()
        safe_print(f"已将历史未标记数据非破坏性归入账号: {target_aid}（随时可通过 `--unclaim-legacy` 撤销）。")
        return

    if args.accounts:
        live_snap_acc, _ = fetch_quota_best(timeout_sec=3.0)
        all_mon_acc = agy_monitor.load_monitor_rows()
        all_led_acc = load_entries()
        if live_snap_acc and live_snap_acc.get("accountId"):
            record_account_seen(
                live_snap_acc["accountId"],
                account_label=live_snap_acc.get("accountLabel") or "",
                plan=live_snap_acc.get("plan") or "",
                plan_name=live_snap_acc.get("planName") or "",
                billing_mode=live_snap_acc.get("billingMode") or "",
            )
            maybe_auto_claim_legacy_account(
                live_snap_acc["accountId"],
                live_snap_acc.get("pools") or {},
                plan=live_snap_acc.get("plan") or "",
                plan_name=live_snap_acc.get("planName") or "",
                mon_rows=all_mon_acc,
                ledger_rows=all_led_acc,
                accounts_path=ACCOUNTS_PATH,
            )
        accts = discover_accounts(mon_rows=all_mon_acc, ledger_rows=all_led_acc, live_snap=live_snap_acc)
        sel_aid = resolve_active_account_id(
            args.account, mon_rows=all_mon_acc, ledger_rows=all_led_acc, live_snap=live_snap_acc
        )
        print_accounts_list(accts, active_account_id=sel_aid)
        leg_bound = get_legacy_account_alias(path=ACCOUNTS_PATH)
        if leg_bound:
            safe_print(f"* 注：历史未标记记录已关联至账号 {leg_bound}（可用 `--unclaim-legacy` 解除）。")
        return

    req_acct = None if str(args.account or "auto").strip().lower() == "auto" else str(args.account).strip()

    if args.session:
        eff_win = args.window if args.window is not None else ("all" if args.days is None else "7d")
        print_session_detail_report(
            args.session,
            window=eff_win,
            days=args.days,
            group_orphans=(not args.show_orphans),
            account_id=req_acct,
        )
        return

    if args.sessions:
        eff_win = args.window or "week"
        print_sessions_report(
            window=eff_win,
            days=args.days,
            project=args.project,
            top_n=args.top,
            group_orphans=(not args.show_orphans),
            account_id=req_acct,
        )
        return

    if args.monitor_watch or args.monitor or args.monitor_changes:
        if args.monitor_watch:
            agy_monitor.watch_live()
            return
        mon_all_raw = agy_monitor.load_monitor_rows()
        led_all_raw = load_entries()
        live_snap_m = None
        if req_acct is None:
            live_snap_m, _ = fetch_quota_best(timeout_sec=2.0)
        sel_aid_m = resolve_active_account_id(
            args.account, mon_rows=mon_all_raw, ledger_rows=led_all_raw, live_snap=live_snap_m
        )
        rec_n = args.recent if ("-n" in sys.argv or "--recent" in sys.argv) else 20
        agy_monitor.print_status_and_log(
            recent_n=rec_n,
            changes_only=args.monitor_changes,
            account_id=(None if str(args.account or "").strip().lower() == "all" else sel_aid_m),
        )
        print_footer_hint()
        return

    if args.on:
        set_hook_enabled(True)
        return
    if args.off:
        set_hook_enabled(False)
        return
    if args.preset is not None:
        mon_all_raw = agy_monitor.load_monitor_rows()
        led_all_raw = load_entries()
        live_snap_p, _ = fetch_quota_best(timeout_sec=2.0)
        sel_aid_p = (
            None
            if req_acct is None and not (live_snap_p or {}).get("accountId")
            else resolve_active_account_id(
                args.account, mon_rows=mon_all_raw, ledger_rows=led_all_raw, live_snap=live_snap_p
            )
        )
        chosen = set_rate_preset(args.preset, account_id=sel_aid_p)
        scope_note = f" [账号: {sel_aid_p}]" if sel_aid_p else ""
        print(f"冷启动模型单价预设已更新: {chosen}{scope_note} ({CONFIG_PATH})")
        return
    if args.status:
        mon_all_raw = agy_monitor.load_monitor_rows()
        led_all_raw = load_entries()
        live_snap_s, _ = fetch_quota_best(timeout_sec=2.0)
        sel_aid_s = resolve_active_account_id(
            args.account, mon_rows=mon_all_raw, ledger_rows=led_all_raw, live_snap=live_snap_s
        )
        accts_s = discover_accounts(mon_rows=mon_all_raw, ledger_rows=led_all_raw, live_snap=live_snap_s)
        sel_info = next((a for a in accts_s if a["accountId"] == sel_aid_s), {})
        print(f"插件 Hook 当前状态: {'已启用 (ON)' if get_hook_enabled() else '已暂停 (OFF)'}")
        print(f"当前解析账号      : {sel_info.get('label') or sel_aid_s or '-'} ({sel_info.get('planName') or sel_info.get('plan') or '-'})")
        print(
            f"冷启动单价预设    : {get_rate_preset(account_id=sel_aid_s, plan=sel_info.get('plan') or '', plan_name=sel_info.get('planName') or '')}"
        )
        print(f"Hook 配置文件位置 : {HOOKS_JSON_PATH}")
        print(f"偏好配置文件位置  : {CONFIG_PATH}")
        print(f"账号注册表位置    : {ACCOUNTS_PATH}")
        print(f"账本文件位置      : {LEDGER_PATH}")
        return
    if args.backfill:
        run_backfill()
        print()

    live_snap = None
    if args.live:
        print_live_quota()
        live_snap, _ = fetch_quota_best(timeout_sec=2.5)
    elif req_acct is None:
        live_snap, _ = fetch_quota_best(timeout_sec=2.0)

    all_rows = load_entries()
    all_monitor_rows = agy_monitor.load_monitor_rows()
    if live_snap and live_snap.get("accountId"):
        record_account_seen(
            live_snap["accountId"],
            account_label=live_snap.get("accountLabel") or "",
            plan=live_snap.get("plan") or "",
            plan_name=live_snap.get("planName") or "",
            billing_mode=live_snap.get("billingMode") or "",
        )
        maybe_auto_claim_legacy_account(
            live_snap["accountId"],
            live_snap.get("pools") or {},
            plan=live_snap.get("plan") or "",
            plan_name=live_snap.get("planName") or "",
            mon_rows=all_monitor_rows,
            ledger_rows=all_rows,
            accounts_path=ACCOUNTS_PATH,
        )

    accts = discover_accounts(mon_rows=all_monitor_rows, ledger_rows=all_rows, live_snap=live_snap)
    selected_aid = resolve_active_account_id(
        args.account, mon_rows=all_monitor_rows, ledger_rows=all_rows, live_snap=live_snap
    )
    sel_acct = next((a for a in accts if a["accountId"] == selected_aid), {})
    sel_plan = str(sel_acct.get("plan") or "")
    sel_plan_name = str(sel_acct.get("planName") or "")
    sel_label = str(sel_acct.get("label") or ("历史未标记(Legacy)" if selected_aid == LEGACY_ACCOUNT_ID else selected_aid or "-"))
    live_aid = str((live_snap or {}).get("accountId") or "").strip()
    viewing_live_acct = (not live_aid) or (selected_aid == live_aid)

    hook_on = get_hook_enabled()
    rate_preset = get_rate_preset(account_id=selected_aid, plan=sel_plan, plan_name=sel_plan_name)
    plan_disp = sel_plan_name or sel_plan
    acct_hdr = f" | 账号: {sel_label}" + (f" ({plan_disp})" if plan_disp else "")
    print(f"=== Antigravity 用量与 Token 账本 (默认口径: 周额度% | Hook: {'ON' if hook_on else 'OFF'}{acct_hdr}) ===")

    rows = [
        _copy_ledger_row_for_account(r)
        for r in all_rows
        if (not selected_aid or selected_aid == "all" or row_account_id(r) == selected_aid)
    ]
    monitor_rows = agy_monitor.filter_monitor_rows_by_account(
        all_monitor_rows, account_id=(selected_aid if (selected_aid and selected_aid != "all") else None)
    )

    if not rows and not monitor_rows:
        print("当前账号暂无已记录的完整对话轮次（发送下一条消息并等待回复结束后即会自动入账）。")
        print(f"账本路径: {LEDGER_PATH}")
        if len(accts) > 1:
            print("提示：检测到多个历史账号，可执行 `agy-usage --accounts` 查看并使用 `--account ID` 切换。")
        print_footer_hint()
        return

    base_clean = (
        agy_monitor.clean_monitor_timeline(
            all_monitor_rows, account_id=(selected_aid if (selected_aid and selected_aid != "all") else None)
        )
        if monitor_rows
        else None
    )
    if rows:
        annotate_pool_anomalies(rows)
        overlapping, all_clusters = build_overlap_clusters(rows)
    else:
        overlapping, all_clusters = set(), []
    gem_ratio, gem_n, gem_cal = estimate_five_h_ratio(
        rows, monitor_rows=monitor_rows, pool="gemini", clean_rows=base_clean
    )
    five_h_to_w = 1.0 / gem_ratio
    weekly_rates, model_samples, rate_schedules = calibrate_weekly_model_rates(
        rows,
        overlapping,
        all_clusters,
        monitor_rows=monitor_rows,
        clean_rows=base_clean,
        gem_ratio=gem_ratio,
        return_schedules=True,
    )

    if not args.live:
        print_last_snapshot_banner(rows)

    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    days7_start = now - timedelta(days=7)
    eff_live_snap = live_snap if viewing_live_acct else None
    quota_wk_start = detect_quota_week_start(
        rows,
        days7_start,
        monitor_rows=monitor_rows,
        pool_key="gemini_weekly",
        clean_rows=base_clean,
        live_snap=eff_live_snap,
    )
    cg_wk_start = detect_quota_week_start(
        rows,
        days7_start,
        monitor_rows=monitor_rows,
        pool_key="claude_gpt_weekly",
        clean_rows=base_clean,
        live_snap=eff_live_snap,
    )

    periods = [
        ("今日 (Today)", today_start),
        ("当前周 (Current Wk)", quota_wk_start),
    ]

    hdr = (
        f"{pad_r('统计周期', 20)} | {pad_l('轮/步', 7)} | "
        f"{pad_l('本机 Token (In/Cache/Out)', 25)} | "
        f"{pad_l('本机理论', 10)} | {pad_l('对话实测', 10)} | {pad_l('全池总增', 10)}"
    )
    print("\n" + hdr)
    print("-" * disp_width(hdr))

    total_long_gaps = 0
    total_false_resets = 0
    has_fb_any = False
    for label, dt_start in periods:
        s = summarize_period(
            rows,
            dt_start,
            weekly_rates,
            five_h_to_weekly=five_h_to_w,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )
        if label == "当前周 (Current Wk)":
            total_long_gaps = s["long_gap_count"]
            total_false_resets = s["false_reset_count"]
        if s.get("has_fallback_est"):
            has_fb_any = True

        has_tok = (s["in_tok"] + s["cr_tok"] + s["out_tok"]) > 0
        tok_str = f"{fmt_tok(s['in_tok'])}/{fmt_tok(s['cr_tok'])}/{fmt_tok(s['out_tok'])}" if has_tok else "-"
        if has_tok:
            est_str = f"{s['local_est_gw']:8.4f}%*" if s.get("has_fallback_est") else f"{s['local_est_gw']:9.4f}%"
        else:
            est_str = "-"
        ts_str = f"{s['turns']}/{s['steps']}"
        act_str = f"{s['active_gw']:9.4f}%"
        spn_str = f"{s['span_gw']:9.4f}%"
        print(
            f"{pad_r(label, 20)} | {pad_l(ts_str, 7)} | "
            f"{pad_l(tok_str, 25)} | "
            f"{pad_l(est_str, 10)} | {pad_l(act_str, 10)} | {pad_l(spn_str, 10)}"
        )

    notes = []
    if rate_preset != "none":
        notes.append(f"冷启动单价预设: {rate_preset}（有本地实测时自动覆盖）")
    if gem_cal:
        notes.append(f"Gemini 5h:周 动态比例 {gem_ratio:.2f}:1 (n={gem_n})")
    if total_false_resets > 0:
        notes.append(f"{total_false_resets} 条服务端瞬时水位回退（假重置）已自动纠偏")
    if total_long_gaps > 0:
        notes.append(f"{total_long_gaps} 条跨休眠记录已自动剔除")
    if has_fb_any:
        notes.append("标 * 为同系列兜底或冷启动预设估算（待洁净样本校准）")
    if rate_schedules:
        shifted_notes = [
            f"{short_model(m)} {s['prevRate']:.2f}%->{s['newRate']:.2f}% ({s['shiftIso']})"
            for m, s in sorted(rate_schedules.items())
        ]
        notes.append("自动单价变点: " + ", ".join(shifted_notes))
    if notes:
        print("* 注：" + "；".join(notes) + "。")

    if monitor_rows:
        live_cutoff = min(quota_wk_start, cg_wk_start).timestamp()
        if viewing_live_acct:
            anchors_cli = build_account_time_anchors(mon_rows=all_monitor_rows, ledger_rows=all_rows)
            live_rows = collect_live_unrecorded_turns(
                all_rows,
                live_cutoff,
                account_id=(selected_aid if (selected_aid and selected_aid != "all") else None),
                anchors=anchors_cli,
                fallback_account_id=live_aid or selected_aid,
            )
        else:
            live_rows = []
        attr_rows = rows + live_rows
        live_est_gw = 0.0
        live_steps = 0
        for lr in live_rows:
            live_steps += int((lr.get("tokens") or {}).get("billedSteps") or 0)
            est_v = row_pool_theoretical_weekly(
                lr, "gemini", weekly_rates, rate_preset=rate_preset, rate_schedules=rate_schedules
            )
            if est_v:
                live_est_gw += float(est_v)

        raw_clean = (
            base_clean
            if (base_clean is not None and abs(five_h_to_w - 0.25) < 1e-4)
            else agy_monitor.clean_monitor_timeline(
                all_monitor_rows,
                five_h_to_weekly=five_h_to_w,
                account_id=(selected_aid if (selected_aid and selected_aid != "all") else None),
            )
        )
        corrected_all, _ = apply_local_token_correction(
            raw_clean,
            attr_rows,
            weekly_rates,
            five_h_to_weekly=five_h_to_w,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )
        mon_sum_gem = agy_monitor.summarize_clean_rows(
            monitor_rows, corrected_all, since_ts=quota_wk_start.timestamp()
        )
        rec_gem = reconcile_shared_pools(
            attr_rows,
            monitor_rows,
            weekly_rates,
            quota_wk_start,
            mon_summary=mon_sum_gem,
            five_h_to_weekly=five_h_to_w,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )
        if cg_wk_start == quota_wk_start:
            rec_cg = rec_gem
        else:
            mon_sum_cg = agy_monitor.summarize_clean_rows(
                monitor_rows, corrected_all, since_ts=cg_wk_start.timestamp()
            )
            rec_cg = reconcile_shared_pools(
                attr_rows,
                monitor_rows,
                weekly_rates,
                cg_wk_start,
                mon_summary=mon_sum_cg,
                five_h_to_weekly=five_h_to_w,
                rate_preset=rate_preset,
                rate_schedules=rate_schedules,
            )
        print_shared_pool_reconciliation(
            rec_gem,
            rec_cg,
            live_info={"steps": live_steps, "estGw": live_est_gw},
        )

    print_model_table(
        rows, weekly_rates, model_samples, rate_preset=rate_preset, rate_schedules=rate_schedules
    )

    if args.models and args.recent == 12 and "--recent" not in sys.argv and "-n" not in sys.argv:
        pass
    elif args.recent > 0:
        print_recent_table(
            rows,
            overlapping,
            weekly_rates,
            args.recent,
            args.expand_subagents,
            five_h_to_weekly=five_h_to_w,
            rate_preset=rate_preset,
            rate_schedules=rate_schedules,
        )

    if args.steps > 0:
        print_step_details(rows, args.steps)

    missing_tok = sum(1 for r in rows if not (r.get("tokens") or {}).get("billedSteps"))
    if missing_tok > 0:
        print(f"\n提示：账本中有 {missing_tok} 条旧记录尚未绑定本地 Token，可执行 `agy-usage --backfill` 回填。")

    print_footer_hint()


if __name__ == "__main__":
    main()
