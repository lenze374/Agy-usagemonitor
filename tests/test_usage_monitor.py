#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Comprehensive cross-platform unit tests for Antigravity Usage Monitor (v0.2.1)."""

import hashlib
import importlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
for _p in (SRC_DIR, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)


class AgyUsageMonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = os.path.join(self.tmp.name, "data_runtime")
        self.plugin_dir = os.path.join(self.tmp.name, "plugin")
        self.hooks_path = os.path.join(self.plugin_dir, "hooks.json")
        self.brain_dir = os.path.join(self.tmp.name, "brain")
        self.conv_db_path = os.path.join(self.tmp.name, "conversation_summaries.db")
        self.annotations_dir = os.path.join(self.tmp.name, "annotations")
        self.projects_dir = os.path.join(self.tmp.name, "projects")
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.plugin_dir, exist_ok=True)
        os.makedirs(self.brain_dir, exist_ok=True)

        self._old_env = {
            k: os.environ.get(k)
            for k in (
                "AGY_USAGE_DATA_DIR",
                "AGY_USAGE_PLUGIN_DIR",
                "AGY_HOOKS_JSON_PATH",
                "AGY_BRAIN_DIR",
                "AGY_CONV_DB_PATH",
                "AGY_ANNOTATIONS_DIR",
                "AGY_PROJECTS_DIR",
                "AGY_USAGE_PROJECT_ROOT",
            )
        }
        os.environ["AGY_USAGE_DATA_DIR"] = self.data_dir
        os.environ["AGY_USAGE_PLUGIN_DIR"] = self.plugin_dir
        os.environ["AGY_HOOKS_JSON_PATH"] = self.hooks_path
        os.environ["AGY_BRAIN_DIR"] = self.brain_dir
        os.environ["AGY_CONV_DB_PATH"] = self.conv_db_path
        os.environ["AGY_ANNOTATIONS_DIR"] = self.annotations_dir
        os.environ["AGY_PROJECTS_DIR"] = self.projects_dir
        os.environ["AGY_USAGE_PROJECT_ROOT"] = REPO_ROOT

        for mod_name in (
            "paths",
            "common",
            "agy_monitor",
            "agy_usage",
            "hook",
            "session_telemetry",
            "dashboard_data",
            "dashboard_ui",
            "sidecar_daemon",
        ):
            if mod_name in sys.modules:
                importlib.reload(sys.modules[mod_name])
            else:
                importlib.import_module(mod_name)

        self.paths = sys.modules["paths"]
        self.common = sys.modules["common"]
        self.agy_monitor = sys.modules["agy_monitor"]
        self.agy_usage = sys.modules["agy_usage"]
        self.session_telemetry = sys.modules["session_telemetry"]
        self.dashboard_data = sys.modules["dashboard_data"]
        self.dashboard_ui = sys.modules["dashboard_ui"]
        self.sidecar_daemon = sys.modules["sidecar_daemon"]

    def tearDown(self):
        for k, v in self._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def _seed_sample_logs(self):
        now_ts = time.time()
        t1_s = now_ts - 7200.0
        t1_e = now_ts - 7180.0
        t2_s = now_ts - 1800.0
        t2_e = now_ts - 1780.0
        ledger_rows = [
            {
                "ts": t1_e,
                "startTs": t1_s,
                "startIso": datetime.fromtimestamp(t1_s).astimezone().isoformat(timespec="seconds"),
                "endIso": datetime.fromtimestamp(t1_e).astimezone().isoformat(timespec="seconds"),
                "durationSec": 20.0,
                "conversationId": "conv1111",
                "workspace": "ProjA",
                "model": "gemini-4-hydrogen-high",
                "invocations": 2,
                "terminationReason": "NO_TOOL_CALL",
                "status": "ok",
                "tokens": {
                    "input": 10000,
                    "cacheRead": 50000,
                    "output": 1000,
                    "total": 61000,
                    "billedSteps": 2,
                    "compactions": 0,
                },
                "tokenSteps": [],
                "pools": {
                    "gemini_5h": {"start": 10.0, "end": 10.2, "delta": 0.2, "reset": False, "resetsAt": "2099-01-01T18:00:00Z"},
                    "gemini_weekly": {"start": 5.0, "end": 5.05, "delta": 0.05, "reset": False, "resetsAt": "2099-01-07T07:01:45Z"},
                    "claude_gpt_5h": {"start": 0.0, "end": 0.0, "delta": 0.0, "reset": False, "resetsAt": ""},
                    "claude_gpt_weekly": {"start": 1.0, "end": 1.0, "delta": 0.0, "reset": False, "resetsAt": ""},
                },
            },
            {
                "ts": t2_e,
                "startTs": t2_s,
                "startIso": datetime.fromtimestamp(t2_s).astimezone().isoformat(timespec="seconds"),
                "endIso": datetime.fromtimestamp(t2_e).astimezone().isoformat(timespec="seconds"),
                "durationSec": 20.0,
                "conversationId": "conv2222",
                "workspace": "ProjB",
                "model": "gemini-4-hydrogen-high",
                "invocations": 1,
                "terminationReason": "NO_TOOL_CALL",
                "status": "ok",
                "tokens": {
                    "input": 5000,
                    "cacheRead": 20000,
                    "output": 500,
                    "total": 25500,
                    "billedSteps": 1,
                    "compactions": 0,
                },
                "tokenSteps": [],
                "pools": {
                    "gemini_5h": {"start": 10.2, "end": 10.3, "delta": 0.1, "reset": False, "resetsAt": "2099-01-01T18:00:00Z"},
                    "gemini_weekly": {"start": 5.05, "end": 5.075, "delta": 0.025, "reset": False, "resetsAt": "2099-01-07T07:01:45Z"},
                    "claude_gpt_5h": {"start": 0.0, "end": 0.0, "delta": 0.0, "reset": False, "resetsAt": ""},
                    "claude_gpt_weekly": {"start": 1.0, "end": 1.0, "delta": 0.0, "reset": False, "resetsAt": ""},
                },
            },
        ]
        with open(self.paths.LEDGER_PATH, "w", encoding="utf-8") as f:
            for r in ledger_rows:
                f.write(json.dumps(r) + "\n")

        monitor_rows = [
            {
                "ts": t1_e - 10.0,
                "iso": datetime.fromtimestamp(t1_e - 10.0).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 5.0,
                "localActive": 1,
                "changed": True,
                "g5": 10.2, "gw": 5.05, "c5": 0.0, "cw": 1.0,
                "dg5": 0.2, "dgw": 0.05, "dc5": 0.0, "dcw": 0.0,
                "events": [],
                "resets": {"g5": "2099-01-01T18:00:00Z", "gw": "2099-01-07T07:01:45Z", "c5": "", "cw": ""},
            },
            {
                "ts": t2_e - 10.0,
                "iso": datetime.fromtimestamp(t2_e - 10.0).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 300.0,
                "localActive": 0,
                "changed": True,
                "g5": 10.3, "gw": 5.10, "c5": 0.0, "cw": 1.25,
                "dg5": 0.1, "dgw": 0.05, "dc5": 0.0, "dcw": 0.25,
                "events": [],
                "resets": {"g5": "2099-01-01T18:00:00Z", "gw": "2099-01-07T07:01:45Z", "c5": "", "cw": ""},
            },
        ]
        with open(self.paths.MONITOR_LOG, "w", encoding="utf-8") as f:
            for r in monitor_rows:
                f.write(json.dumps(r) + "\n")

    def test_atomic_write_cleans_tmp_on_replace_failure(self):
        orig_replace = os.replace

        def fail_replace(_src, _dst):
            raise PermissionError("simulated EPERM")

        os.replace = fail_replace
        try:
            target = os.path.join(self.data_dir, "fail.json")
            with self.assertRaises(PermissionError):
                self.common.atomic_write_text(target, "hello")
        finally:
            os.replace = orig_replace
        leftover = [n for n in os.listdir(self.data_dir) if ".tmp." in n]
        self.assertEqual(leftover, [])

    def test_dynamic_multi_pool_and_argon_and_paygo_parsing(self):
        import urllib.request

        sample = {
            "response": {
                "groups": [
                    {
                        "displayName": "Gemini",
                        "buckets": [
                            {"bucketId": "gemini-5h", "remainingFraction": 0.875, "resetTime": "2026-11-20T12:51:16Z"},
                            {"bucketId": "gemini-weekly", "remaining": {"remainingFraction": "0.9125"}, "resetTime": "2026-11-25T00:35:06Z"},
                        ],
                    },
                    {
                        "displayName": "Argon",
                        "buckets": [
                            {"bucketId": "gemini-argon-wtu-weekly", "remainingFraction": 0.6, "resetTime": "2026-11-25T00:35:06Z"},
                        ],
                    },
                    {
                        "displayName": "Claude / GPT",
                        "buckets": [
                            {"bucketId": "3p-weekly", "remainingFraction": 0.95, "resetTime": "2026-11-26T09:38:27Z"},
                            {"bucketId": "custom-bonus-daily", "window": "weekly", "remainingFraction": 0.5, "resetTime": ""},
                        ],
                    },
                ]
            }
        }
        parsed = self.common._parse_ls_quota_response(sample)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["billingMode"], "subscription")
        self.assertIn("gemini_argon_weekly", parsed["pools"])
        self.assertAlmostEqual(parsed["pools"]["gemini_argon_weekly"]["usedPercent"], 40.0, places=4)
        self.assertAlmostEqual(parsed["pools"]["gemini_weekly"]["usedPercent"], 8.75, places=4)
        self.assertIn("custom_bonus_daily", parsed["pools"])
        self.assertEqual(parsed["pools"]["custom_bonus_daily"]["cadence"], "weekly")
        self.assertNotIn("claude_gpt_5h", parsed["pools"])

        # Pay-As-You-Go detection via GetUserStatus fallback when groups == []
        calls = []

        class _Resp:
            def __init__(self, obj):
                self._b = json.dumps(obj).encode("utf-8")
                self.status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self._b

        def fake_urlopen(req, timeout=0):
            calls.append(req.full_url)
            if "GetUserStatus" in req.full_url:
                return _Resp({"userStatus": {"userTier": {"id": "agy-business-paygo-tier"}}})
            return _Resp({"response": {"groups": []}})

        with mock.patch.object(urllib.request, "urlopen", side_effect=fake_urlopen):
            snap = self.common.fetch_ls_quota(ls_addr="127.0.0.1:9999", csrf_token="tok", timeout_sec=2.0)

        self.assertIsNotNone(snap)
        self.assertEqual(snap["billingMode"], "paygo")
        self.assertEqual(snap["pools"], {})
        self.assertTrue(any("GetUserStatus" in u for u in calls))

    def test_fetch_ls_quota_sends_force_refresh_and_fallbacks(self):
        import urllib.request

        seen_bodies = []
        sample_resp = {
            "response": {
                "groups": [
                    {"buckets": [{"bucketId": "gemini-weekly", "remainingFraction": 0.9, "resetTime": ""}]}
                ]
            }
        }

        class _FakeResp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(sample_resp).encode("utf-8")

        def fake_urlopen(req, timeout=0):
            if "GetUserStatus" in req.full_url:
                raise RuntimeError("simulated GetUserStatus unavailable")
            seen_bodies.append(req.data)
            if len(seen_bodies) == 1:
                raise RuntimeError("simulated forceRefresh error")
            return _FakeResp()

        with mock.patch.object(urllib.request, "urlopen", side_effect=fake_urlopen):
            snap = self.common.fetch_ls_quota(ls_addr="127.0.0.1:9999", csrf_token="tok", timeout_sec=2.0)

        self.assertIsNotNone(snap)
        self.assertEqual(seen_bodies, [b'{"forceRefresh":true}', b"{}"])
        self.assertAlmostEqual(snap["pools"]["gemini_weekly"]["usedPercent"], 10.0, places=5)
        self.assertEqual(snap["accountId"], "")

    def test_monitor_ignores_stale_backward_resets_at_flaps(self):
        rows = [
            {
                "iso": "2026-11-18T07:27:00+08:00",
                "ok": True,
                "idleSec": 1000.0,
                "localActive": 0,
                "g5": 0.0, "gw": 18.49, "c5": 0.0, "cw": 28.38,
                "events": [],
                "resets": {"g5": "2026-11-18T04:27:00Z", "gw": "2026-11-22T07:01:45Z", "c5": "2026-11-18T04:27:00Z", "cw": "2026-11-22T14:42:02Z"},
            },
            {
                "iso": "2026-11-18T07:28:00+08:00",
                "ok": True,
                "idleSec": 1060.0,
                "localActive": 0,
                "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0,
                "events": ["reset:gw", "reset:cw"],
                "resets": {"g5": "2026-11-18T04:28:00Z", "gw": "2026-11-24T23:28:00Z", "c5": "2026-11-18T04:28:00Z", "cw": "2026-11-24T23:28:00Z"},
            },
            {
                "iso": "2026-11-18T07:29:00+08:00",
                "ok": True,
                "idleSec": 1120.0,
                "localActive": 0,
                "g5": 0.0, "gw": 18.49, "c5": 0.0, "cw": 28.38,
                "events": ["reset:gw", "reset:cw"],
                "resets": {"g5": "2026-11-18T04:29:00Z", "gw": "2026-11-22T07:01:45Z", "c5": "2026-11-18T04:29:00Z", "cw": "2026-11-22T14:42:02Z"},
            },
            {
                "iso": "2026-11-18T08:35:00+08:00",
                "ok": True,
                "idleSec": 5000.0,
                "localActive": 0,
                "g5": 1.0, "gw": 1.0, "c5": 0.0, "cw": 0.0,
                "events": ["reset:g5", "reset:gw"],
                "resets": {"g5": "2026-11-18T05:35:00Z", "gw": "2026-11-25T00:35:00Z", "c5": "2026-11-18T05:35:00Z", "cw": "2026-11-25T00:35:00Z"},
            },
        ]
        s = self.agy_monitor.summarize_monitor_rows(rows)
        self.assertAlmostEqual(s["idle_gw_up"], 1.0, places=5)
        self.assertAlmostEqual(s["idle_cw_up"], 0.0, places=5)
        self.assertEqual(s["reset_counts"]["gw"], 1)
        self.assertEqual(s["reset_counts"]["cw"], 1)

    def test_denoiser_erases_phantom_pulse_and_rollback_without_stealing_local(self):
        rows = [
            {
                "ts": 1794958000.0, "iso": "2026-11-18T08:34:00+08:00", "ok": True, "idleSec": 40000.0, "localActive": 0,
                "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "events": [],
                "resets": {"g5": "2026-11-18T05:34:00Z", "gw": "2026-11-25T00:34:00Z", "c5": "", "cw": ""},
            },
            {
                "ts": 1794958060.0, "iso": "2026-11-18T08:35:00+08:00", "ok": True, "idleSec": 40060.0, "localActive": 0,
                "g5": 1.001334, "gw": 1.00033, "c5": 0.0, "cw": 0.0, "events": ["reset:g5", "reset:gw"],
                "resets": {"g5": "2026-11-18T05:35:06Z", "gw": "2026-11-25T00:35:06Z", "c5": "", "cw": ""},
            },
            {
                "ts": 1794958900.0, "iso": "2026-11-18T08:49:00+08:00", "ok": True, "idleSec": 40900.0, "localActive": 0,
                "g5": 2.00267, "gw": 2.00066, "c5": 0.0, "cw": 0.0, "events": [],
                "resets": {"g5": "2026-11-18T05:35:06Z", "gw": "2026-11-25T00:35:06Z", "c5": "", "cw": ""},
            },
            {
                "ts": 1794963120.0, "iso": "2026-11-18T09:59:00+08:00", "ok": True, "idleSec": 45120.0, "localActive": 0,
                "g5": 0.86611, "gw": 0.21653, "c5": 0.0, "cw": 0.0, "events": ["rollback:g5(-0.5081%)", "rollback:gw(-0.8770%)"],
                "resets": {"g5": "2026-11-18T05:35:06Z", "gw": "2026-11-25T00:35:06Z", "c5": "", "cw": ""},
            },
            {
                "ts": 1794972000.0, "iso": "2026-11-18T12:27:00+08:00", "ok": True, "idleSec": 5.0, "localActive": 1,
                "g5": 2.0, "gw": 0.50, "c5": 0.0, "cw": 0.0, "events": [],
                "resets": {"g5": "2026-11-18T05:35:06Z", "gw": "2026-11-25T00:35:06Z", "c5": "", "cw": ""},
            },
        ]
        s = self.agy_monitor.summarize_monitor_rows(rows)
        self.assertAlmostEqual(s["idle_gw_up"], 0.21653, places=5)
        self.assertAlmostEqual(s["active_gw_up"], 0.50 - 0.21653, places=5)
        self.assertAlmostEqual(s["pool_up"]["gw"], 0.50, places=5)

    def test_denoiser_repairs_isolated_downward_dip(self):
        base_ts = 1794900000.0
        vals = [10.0, 10.2, 9.5, 10.2, 10.3]
        rows = [
            {
                "ts": base_ts + i * 60.0,
                "iso": f"2026-11-18T01:0{i}:00+08:00",
                "ok": True,
                "idleSec": 5.0,
                "localActive": 1,
                "g5": v * 4.0, "gw": v, "c5": 0.0, "cw": 0.0,
                "events": [],
                "resets": {"g5": "2026-11-18T00:00:00Z", "gw": "2026-11-25T00:00:00Z", "c5": "", "cw": ""},
            }
            for i, v in enumerate(vals)
        ]
        s = self.agy_monitor.summarize_monitor_rows(rows)
        self.assertAlmostEqual(s["pool_up"]["gw"], 0.3, places=5)

    def test_cross_day_continuous_attribution_captures_sleep_offline(self):
        ts_21 = datetime(2026, 11, 21, 23, 1, 0).timestamp()
        ts_22 = datetime(2026, 11, 22, 16, 48, 0).timestamp()
        rows = [
            {
                "ts": ts_21, "iso": "2026-11-21T23:01:00+08:00", "ok": True, "idleSec": 15000.0, "localActive": 0,
                "g5": 28.53, "gw": 7.88, "c5": 0.0, "cw": 100.0, "events": [],
                "resets": {"g5": "2026-11-21T15:38:38Z", "gw": "2026-11-28T10:38:38Z", "c5": "", "cw": "2026-11-26T09:38:27Z"},
            },
            {
                "ts": ts_22, "iso": "2026-11-22T16:48:00+08:00", "ok": True, "idleSec": 79560.0, "localActive": 0,
                "g5": 15.87, "gw": 26.53, "c5": 0.0, "cw": 100.0, "events": [],
                "resets": {"g5": "2026-11-22T13:15:57Z", "gw": "2026-11-28T10:38:38Z", "c5": "", "cw": "2026-11-26T09:38:27Z"},
            },
        ]
        day22_start = datetime(2026, 11, 22, 0, 0, 0).timestamp()
        day22_end = datetime(2026, 11, 23, 0, 0, 0).timestamp()
        s22 = self.agy_monitor.summarize_monitor_rows(
            [rows[1]], all_rows=rows, since_ts=day22_start, until_ts=day22_end
        )
        self.assertAlmostEqual(s22["offline_gw_up"], 18.65, places=4)
        self.assertAlmostEqual(s22["idle_gw_up"], 18.65, places=4)

    def test_external_bursts_bridges_clamped_plateau_clusters(self):
        def _mk(ts, iso, g5, gw, raw_gw, dg5, dgw, idle=False):
            return {
                "ts": ts, "iso": iso, "g5": g5, "gw": gw, "raw_gw": raw_gw,
                "c5": 0.0, "cw": 0.0, "dg5": dg5, "dgw": dgw, "dc5": 0.0, "dcw": 0.0,
                "pool_gaps": {"gw": 60.0, "cw": 60.0},
                "window_resets": {"g5": False, "gw": False, "c5": False, "cw": False},
                "idle": idle, "gap_sec": 60.0,
            }

        clean_rows = [
            _mk(1000.0, "2026-11-23T12:54:00+08:00", 0.60, 34.19, 34.19, 0.60, 0.15, idle=False),
            _mk(1120.0, "2026-11-23T12:56:00+08:00", 1.00, 34.56, 35.04, 0.40, 0.37, idle=False),
            _mk(1240.0, "2026-11-23T12:58:00+08:00", 1.80, 34.56, 34.65, 0.00, 0.00, idle=True),
            _mk(1360.0, "2026-11-23T13:08:00+08:00", 1.96, 34.56, 34.65, 0.16, 0.00, idle=False),
            _mk(1420.0, "2026-11-23T13:09:00+08:00", 2.06, 34.56, 35.43, 0.10, 0.00, idle=False),
            _mk(1480.0, "2026-11-23T13:10:00+08:00", 2.06, 34.56, 34.56, 0.00, 0.00, idle=True),
        ]
        ledger_rows = [
            {
                "ts": 1110.0, "startTs": 1000.0, "model": "gemini-4-hydrogen-high", "status": "ok",
                "tokens": {"input": 112000, "cacheRead": 0, "output": 0, "billedSteps": 1},
            },
            {
                "ts": 1410.0, "startTs": 1360.0, "model": "gemini-4-hydrogen-high", "status": "ok",
                "tokens": {"input": 96000, "cacheRead": 0, "output": 0, "billedSteps": 1},
            },
        ]
        rates = {"gemini-4-hydrogen-high": 2.5}
        self.assertEqual(
            self.dashboard_data._build_external_bursts(clean_rows, ledger_rows, weekly_rates=rates),
            [],
        )

        unclamped = [dict(r) for r in clean_rows]
        unclamped[1]["raw_gw"] = unclamped[1]["gw"]
        bursts_unclamped = self.dashboard_data._build_external_bursts(unclamped, ledger_rows, weekly_rates=rates)
        self.assertEqual(len(bursts_unclamped), 1)
        self.assertTrue(bursts_unclamped[0]["hasConcurrent"])
        self.assertAlmostEqual(bursts_unclamped[0]["concurrentGwDelta"], 0.24, places=2)

    def test_dynamic_five_h_to_weekly_ratio_calibration(self):
        # Simulate a non-Ultra 5:1 subscription tier (5h delta = 5x weekly delta) + weekly-only pool
        rows_5to1 = []
        base_ts = 1795400000.0
        for i in range(4):
            s = base_ts + i * 300.0
            e = s + 20.0
            rows_5to1.append(
                {
                    "ts": e,
                    "startTs": s,
                    "startIso": datetime.fromtimestamp(s).astimezone().isoformat(timespec="seconds"),
                    "endIso": datetime.fromtimestamp(e).astimezone().isoformat(timespec="seconds"),
                    "model": "gemini-4-hydrogen-high",
                    "status": "ok",
                    "invocations": 1,
                    "tokens": {"input": 100000, "cacheRead": 0, "output": 0, "billedSteps": 1},
                    "pools": {
                        "gemini_5h": {"start": i * 0.5, "end": (i + 1) * 0.5, "delta": 0.5, "reset": False, "resetsAt": "2099-01-01T12:00:00Z"},
                        "gemini_weekly": {"start": i * 0.1, "end": (i + 1) * 0.1, "delta": 0.1, "reset": False, "resetsAt": "2099-01-07T00:00:00Z"},
                    },
                }
            )
        self.agy_usage.annotate_pool_anomalies(rows_5to1)
        ratio, n_s, cal_ok = self.agy_usage.estimate_five_h_ratio(rows_5to1, pool="gemini")
        self.assertTrue(cal_ok)
        self.assertEqual(n_s, 4)
        self.assertAlmostEqual(ratio, 5.0, places=3)

        ov, cl = self.agy_usage.build_overlap_clusters(rows_5to1)
        rates, _ = self.agy_usage.calibrate_weekly_model_rates(rows_5to1, ov, cl)
        # 0.5% 5h * (1/5) = 0.10% weekly per 0.1M eqIn -> 1.00% / 1M EqIn!
        self.assertAlmostEqual(rates["gemini-4-hydrogen-high"], 1.0, places=4)

        # Weekly-only turn (missing gemini_5h pool) calibrates directly from weekly delta
        weekly_only_row = {
            "ts": base_ts + 2000.0,
            "startTs": base_ts + 1980.0,
            "model": "gemini-4-neon-high",
            "status": "ok",
            "invocations": 1,
            "tokens": {"input": 200000, "cacheRead": 0, "output": 0, "billedSteps": 1},
            "pools": {
                "gemini_weekly": {"start": 1.0, "end": 1.4, "delta": 0.4, "reset": False, "resetsAt": "2099-01-07T00:00:00Z"},
            },
        }
        self.agy_usage.annotate_pool_anomalies([weekly_only_row])
        ov2, cl2 = self.agy_usage.build_overlap_clusters([weekly_only_row])
        rates2, _ = self.agy_usage.calibrate_weekly_model_rates([weekly_only_row], ov2, cl2)
        self.assertAlmostEqual(rates2["gemini-4-neon-high"], 2.0, places=4)

    def test_per_step_model_and_quiet_window_golden_calibration(self):
        tp = os.path.join(self.tmp.name, "transcript_hybrid.jsonl")
        entries = [
            {"step_index": 10, "type": "PLANNER_RESPONSE", "created_at": "2026-11-22T10:00:05Z", "model": "gemini-4-neon-xhigh", "input_tokens": 100000, "cache_read_tokens": 0, "output_tokens": 0},
            {"step_index": 11, "type": "PLANNER_RESPONSE", "created_at": "2026-11-22T10:00:15Z", "model": "gemini-4-hydrogen-high", "input_tokens": 200000, "cache_read_tokens": 0, "output_tokens": 0},
        ]
        with open(tp, "w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")

        hook_mod = sys.modules["hook"]
        summary, steps = hook_mod.collect_turn_tokens(tp, start_step_index=9)
        self.assertEqual(summary["models"], ["gemini-4-hydrogen-high", "gemini-4-neon-xhigh"])
        self.assertEqual(steps[0]["model"], "gemini-4-neon-xhigh")

        t0 = datetime(2026, 11, 22, 11, 0, 0).timestamp()
        t_mix_s = t0 + 900.0
        t_mix_e = t_mix_s + 20.0
        mon_rows = [
            {"ts": t0 - 120.0, "ok": True, "g5": 4.0, "gw": 1.0, "c5": 0.0, "cw": 0.0, "resets": {"g5": "r1", "gw": "w1"}},
            {"ts": t0 - 60.0, "ok": True, "g5": 4.0, "gw": 1.0, "c5": 0.0, "cw": 0.0, "resets": {"g5": "r1", "gw": "w1"}},
            {"ts": t0 + 60.0, "ok": True, "g5": 4.2, "gw": 1.05, "c5": 0.0, "cw": 0.0, "resets": {"g5": "r1", "gw": "w1"}},
            {"ts": t0 + 120.0, "ok": True, "g5": 4.2, "gw": 1.05, "c5": 0.0, "cw": 0.0, "resets": {"g5": "r1", "gw": "w1"}},
            {"ts": t_mix_s - 120.0, "ok": True, "g5": 4.2, "gw": 1.05, "c5": 0.0, "cw": 0.0, "resets": {"g5": "r1", "gw": "w1"}},
            {"ts": t_mix_s - 60.0, "ok": True, "g5": 4.2, "gw": 1.05, "c5": 0.0, "cw": 0.0, "resets": {"g5": "r1", "gw": "w1"}},
            {"ts": t_mix_e + 60.0, "ok": True, "g5": 4.8, "gw": 1.20, "c5": 0.0, "cw": 0.0, "resets": {"g5": "r1", "gw": "w1"}},
            {"ts": t_mix_e + 120.0, "ok": True, "g5": 4.8, "gw": 1.20, "c5": 0.0, "cw": 0.0, "resets": {"g5": "r1", "gw": "w1"}},
        ]
        solo_golden = {
            "ts": t0 + 20.0, "startTs": t0, "model": "gemini-4-hydrogen-high", "status": "ok",
            "tokens": {"input": 200000, "cacheRead": 0, "output": 0, "billedSteps": 1, "searchWebCalls": 0, "errorSteps": 0},
            "tokenSteps": [{"step": 1, "model": "gemini-4-hydrogen-high", "in": 200000, "cache": 0, "out": 0}],
            "pools": {
                "gemini_5h": {"start": 4.0, "end": 4.2, "delta": 0.2, "reset": False, "resetsAt": "r1"},
                "gemini_weekly": {"start": 1.0, "end": 1.05, "delta": 0.05, "reset": False, "resetsAt": "w1"},
            },
        }
        mixed_golden = {
            "ts": t_mix_e, "startTs": t_mix_s, "model": "gemini-4-hydrogen-high", "status": "ok",
            "tokens": {"input": 300000, "cacheRead": 0, "output": 0, "billedSteps": 2, "searchWebCalls": 0, "errorSteps": 0},
            "tokenSteps": [
                {"step": 10, "model": "gemini-4-neon-xhigh", "in": 200000, "cache": 0, "out": 0},
                {"step": 11, "model": "gemini-4-hydrogen-high", "in": 200000, "cache": 0, "out": 0},
            ],
            "pools": {
                "gemini_5h": {"start": 4.2, "end": 4.8, "delta": 0.6, "reset": False, "resetsAt": "r1"},
                "gemini_weekly": {"start": 1.05, "end": 1.20, "delta": 0.15, "reset": False, "resetsAt": "w1"},
            },
        }
        rows = [solo_golden, mixed_golden]
        self.agy_usage.annotate_pool_anomalies(rows)
        ov, cl = self.agy_usage.build_overlap_clusters(rows)
        rates, _ = self.agy_usage.calibrate_weekly_model_rates(rows, ov, cl, monitor_rows=mon_rows)
        self.assertAlmostEqual(rates["gemini-4-hydrogen-high"], 0.25, places=4)
        self.assertAlmostEqual(rates["gemini-4-neon-xhigh"], 0.50, places=4)

    def test_backfill_enriches_existing_steps_losslessly(self):
        brain_tmp = os.path.join(self.tmp.name, "brain")
        conv_dir = os.path.join(brain_tmp, "abcd1234-9999-0000-1111-222233334444", ".system_generated", "logs")
        os.makedirs(conv_dir, exist_ok=True)
        with open(os.path.join(conv_dir, "transcript.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"step_index": 10, "type": "PLANNER_RESPONSE", "status": "DONE", "model": "gemini-4-neon-xhigh", "tool_calls": [{"name": "search_web"}]}) + "\n")
            f.write(json.dumps({"step_index": 11, "type": "PLANNER_RESPONSE", "status": "DONE", "model": "gemini-4-hydrogen-high", "tool_calls": []}) + "\n")

        legacy_row = {
            "ts": 1795300000.0, "startTs": 1795299980.0, "conversationId": "abcd1234",
            "model": "gemini-4-hydrogen-high", "status": "ok",
            "tokens": {"input": 12345, "cacheRead": 67890, "output": 1111, "total": 81346, "billedSteps": 2, "stepStart": 10, "stepEnd": 12},
            "tokenSteps": [
                {"step": 10, "in": 10000, "cache": 50000, "out": 500},
                {"step": 11, "in": 2345, "cache": 17890, "out": 611},
            ],
            "pools": {},
        }
        with open(self.paths.LEDGER_PATH, "w", encoding="utf-8") as f:
            f.write(json.dumps(legacy_row) + "\n")

        old_brain = self.agy_usage.BRAIN_DIR
        self.agy_usage.BRAIN_DIR = brain_tmp
        try:
            self.agy_usage.run_backfill()
        finally:
            self.agy_usage.BRAIN_DIR = old_brain

        loaded = self.agy_usage.load_entries()
        self.assertEqual(loaded[0]["tokens"]["input"], 12345)
        self.assertEqual(loaded[0]["tokens"]["models"], ["gemini-4-hydrogen-high", "gemini-4-neon-xhigh"])
        self.assertEqual(loaded[0]["tokens"]["searchWebCalls"], 1)
        self.assertEqual(loaded[0]["tokenSteps"][0]["model"], "gemini-4-neon-xhigh")

    def test_recent_changes_excludes_denoised_zero_noise_and_bilingual_ui(self):
        self._seed_sample_logs()
        now_ts = time.time()
        base_ts = now_ts - 600.0
        recs = [
            {
                "ts": base_ts, "iso": datetime.fromtimestamp(base_ts).astimezone().isoformat(timespec="seconds"),
                "ok": True, "idleSec": 10.0, "localActive": 1, "g5": 1.0, "gw": 10.0, "c5": 0.0, "cw": 5.0,
                "dg5": 0.0, "dgw": 0.0, "dc5": 0.0, "dcw": 0.0, "events": [],
                "resets": {"g5": "2099-01-01T00:00:00Z", "gw": "2099-01-07T00:00:00Z", "c5": "", "cw": ""},
            },
            {
                "ts": base_ts + 60.0, "iso": datetime.fromtimestamp(base_ts + 60.0).astimezone().isoformat(timespec="seconds"),
                "ok": True, "idleSec": 300.0, "localActive": 0, "g5": 1.75, "gw": 10.75, "c5": 0.0, "cw": 5.0,
                "dg5": 0.75, "dgw": 0.75, "dc5": 0.0, "dcw": 0.0, "events": [],
                "resets": {"g5": "2099-01-01T00:00:00Z", "gw": "2099-01-07T00:00:00Z", "c5": "", "cw": ""},
            },
            {
                "ts": base_ts + 120.0, "iso": datetime.fromtimestamp(base_ts + 120.0).astimezone().isoformat(timespec="seconds"),
                "ok": True, "idleSec": 360.0, "localActive": 0, "g5": 1.0, "gw": 10.0, "c5": 0.0, "cw": 5.0,
                "dg5": -0.75, "dgw": -0.75, "dc5": 0.0, "dcw": 0.0, "events": ["rollback:g5", "rollback:gw"],
                "resets": {"g5": "2099-01-01T00:00:00Z", "gw": "2099-01-07T00:00:00Z", "c5": "", "cw": ""},
            },
            {
                "ts": base_ts + 180.0, "iso": datetime.fromtimestamp(base_ts + 180.0).astimezone().isoformat(timespec="seconds"),
                "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 1.40, "gw": 10.10, "c5": 0.0, "cw": 5.0,
                "dg5": 0.40, "dgw": 0.10, "dc5": 0.0, "dcw": 0.0, "events": [],
                "resets": {"g5": "2099-01-01T00:00:00Z", "gw": "2099-01-07T00:00:00Z", "c5": "", "cw": ""},
            },
        ]
        with open(self.paths.MONITOR_LOG, "w", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps(r) + "\n")

        payload = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
        chgs = payload["monitor"]["recentChanges"]
        self.assertEqual(len(chgs), 1)
        self.assertAlmostEqual(chgs[0]["dgw"], 0.10, places=4)
        self.assertIn("diagnostics", payload)
        self.assertEqual(payload["diagnostics"]["version"], "0.4.2")

        # Verify in-memory summary generation writes zero files
        before_files = set(os.listdir(self.data_dir))
        for lang in ("zh-CN", "en"):
            res = self.dashboard_data.perform_action("export_summary", {"lang": lang})
            self.assertTrue(res["ok"])
            self.assertIn("0.4.2", res["content"])
        self.assertEqual(set(os.listdir(self.data_dir)), before_files)

        # Verify bilingual UI markers & zero host CSS regressions
        html = self.dashboard_ui.DASHBOARD_HTML
        self.assertNotIn("var(--muted)", html)
        self.assertNotIn('preserveAspectRatio="none"', html)
        for token in ("rem.toFixed(3)", "fmtNegDelta(r.dgw)", "Remaining Quota", "当前剩余额度", "paygoNotice"):
            self.assertIn(token, html)

    def test_sidecar_hot_reload_cascades_upstream_to_downstream(self):
        sidecar_daemon = sys.modules["sidecar_daemon"]
        sidecar_daemon._maybe_reload_web_modules(force=True)
        sidecar_daemon._WEB_MTIMES["agy_usage"] -= 10.0

        reloaded_names = []

        def _fake_reload(mod):
            reloaded_names.append(mod.__name__)
            return mod

        with mock.patch("sidecar_daemon.importlib.reload", side_effect=_fake_reload):
            sidecar_daemon._maybe_reload_web_modules(force=True)

        self.assertEqual(reloaded_names, ["agy_usage", "session_telemetry", "dashboard_data"])
        self.assertNotIn("dashboard_ui", reloaded_names)

    def test_manage_install_uninstall_and_package_roundtrip(self):
        import manage

        p_dir = os.path.join(self.tmp.name, "installed_plugin")
        cli_dst = os.path.join(self.tmp.name, "bin", "agy-usage")
        info = manage.install_plugin(plugin_dir=p_dir, with_cli=True, cli_path=cli_dst)

        self.assertTrue(os.path.isfile(os.path.join(p_dir, "plugin.json")))
        self.assertTrue(os.path.isfile(os.path.join(p_dir, "logo.svg")))
        self.assertTrue(os.path.isfile(os.path.join(p_dir, "hooks.json")))
        self.assertTrue(os.path.isfile(os.path.join(p_dir, "skills", "agy-usage", "SKILL.md")))
        self.assertTrue(os.path.isfile(os.path.join(p_dir, "sidecars", "usage_monitor_daemon", "sidecar.json")))
        self.assertTrue(os.path.isfile(os.path.join(p_dir, "sidecars", "usage_monitor_daemon", "sidecar_daemon.py")))
        self.assertTrue(os.path.isfile(info["cliPath"]))

        # Preserve hook disabled state across upgrade/reinstall
        with open(os.path.join(p_dir, "hooks.json"), "r", encoding="utf-8") as f:
            hcfg = json.load(f)
        hcfg["antigravity-quota-tracker"]["enabled"] = False
        with open(os.path.join(p_dir, "hooks.json"), "w", encoding="utf-8") as f:
            json.dump(hcfg, f)

        reinstall = manage.install_plugin(plugin_dir=p_dir, with_cli=False)
        self.assertFalse(reinstall["hookEnabled"])
        with open(os.path.join(p_dir, "hooks.json"), "r", encoding="utf-8") as f:
            self.assertFalse(json.load(f)["antigravity-quota-tracker"]["enabled"])

        # Test release packaging + sha256 verification
        pkg_dir = os.path.join(self.tmp.name, "dist_out")
        pkg = manage.package_release(out_dir=pkg_dir)
        self.assertTrue(os.path.isfile(pkg["zipPath"]))
        self.assertTrue(os.path.isfile(pkg["sha256Path"]))
        with zipfile.ZipFile(pkg["zipPath"], "r") as zf:
            names = set(zf.namelist())
            self.assertIn("agy-usagemonitor-0.4.2/src/sidecar_daemon.py", names)
            self.assertIn("agy-usagemonitor-0.4.2/scripts/manage.py", names)
            self.assertIn("agy-usagemonitor-0.4.2/plugin/plugin.json", names)

        h = hashlib.sha256()
        with open(pkg["zipPath"], "rb") as f:
            h.update(f.read())
        self.assertEqual(h.hexdigest(), pkg["sha256"])

        # Test uninstall removes plugin while preserving DATA_DIR
        self._seed_sample_logs()
        un = manage.uninstall_plugin(plugin_dir=p_dir, purge_data=False, cli_path=cli_dst)
        self.assertTrue(un["removedPlugin"])
        self.assertTrue(un["removedCli"])
        self.assertFalse(un["removedData"])
        self.assertFalse(os.path.exists(p_dir))
        self.assertTrue(os.path.isfile(self.paths.LEDGER_PATH))

    def test_cold_start_rate_presets_and_local_override(self):
        # 1. Default preset is 'none' (no hardcoded rates injected, read-only)
        self.assertEqual(self.agy_usage.get_rate_preset(), "none")
        self.assertFalse(os.path.exists(self.paths.CONFIG_PATH))
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-4-carbon-medium", {}, "none"), (None, False, ""))

        # 2. Ultra 5x priors: carbon/neon/hydrogen/orchestrator only; argon & 3p remain None
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-4-carbon-medium", {}, "ultra_5x"), (2.0, True, "preset:ultra_5x"))
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-pro-orchestrator", {}, "ultra_5x"), (1.0, True, "preset:ultra_5x"))
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-4-neon-high", {}, "ultra_5x"), (0.5, True, "preset:ultra_5x"))
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-4-hydrogen-high", {}, "ultra_5x"), (0.25, True, "preset:ultra_5x"))
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-flash-worker-agy", {}, "ultra_5x"), (0.25, True, "preset:ultra_5x"))
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-4-argon-high", {}, "ultra_5x"), (None, False, ""))
        self.assertEqual(self.agy_usage.resolve_model_rate("claude-4-sonnet", {}, "ultra_5x"), (None, False, ""))

        # 3. Ultra 20x scales weekly % per 1M EqIn by 0.25 (4x pool capacity)
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-4-carbon-medium", {}, "ultra_20x"), (0.5, True, "preset:ultra_20x"))
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-4-neon-medium", {}, "ultra_20x"), (0.125, True, "preset:ultra_20x"))
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-4-hydrogen-xhigh", {}, "ultra_20x"), (0.0625, True, "preset:ultra_20x"))
        self.assertEqual(self.agy_usage.resolve_model_rate("gemini-4-argon-medium", {}, "ultra_20x"), (None, False, ""))

        # 4. Local exact & same-family calibrated rates always override preset priors
        local_rates = {"gemini-4-hydrogen-high": 0.30, "gemini-4-neon-high": 0.55}
        self.assertEqual(
            self.agy_usage.resolve_model_rate("gemini-4-hydrogen-high", local_rates, "ultra_5x"),
            (0.30, False, "gemini-4-hydrogen-high"),
        )
        self.assertEqual(
            self.agy_usage.resolve_model_rate("gemini-4-neon-xhigh", local_rates, "ultra_5x"),
            (0.55, True, "gemini-4-neon-high"),
        )
        self.assertEqual(
            self.agy_usage.resolve_model_rate("gemini-4-carbon-medium", local_rates, "ultra_5x"),
            (2.0, True, "preset:ultra_5x"),
        )

        # 5. Dashboard action persists preset & reflects in payload + HTML
        bad_res = self.dashboard_data.perform_action("set_preset", {"preset": "pro_tier"})
        self.assertFalse(bad_res["ok"])

        self._seed_sample_logs()
        with open(self.paths.LEDGER_PATH, "a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "ts": time.time() - 600.0,
                        "startTs": time.time() - 620.0,
                        "startIso": datetime.fromtimestamp(time.time() - 620.0).astimezone().isoformat(timespec="seconds"),
                        "endIso": datetime.fromtimestamp(time.time() - 600.0).astimezone().isoformat(timespec="seconds"),
                        "model": "gemini-4-carbon-medium",
                        "status": "ok",
                        "invocations": 1,
                        "tokens": {"input": 100000, "cacheRead": 0, "output": 0, "billedSteps": 1},
                        "pools": {},
                    }
                )
                + "\n"
            )

        ok_res = self.dashboard_data.perform_action("set_preset", {"preset": "ultra_20x"})
        self.assertTrue(ok_res["ok"])
        self.assertEqual(self.agy_usage.get_rate_preset(), "ultra_20x")

        payload = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
        self.assertEqual(payload["ratePreset"], "ultra_20x")
        self.assertEqual(payload["diagnostics"]["ratePreset"], "ultra_20x")
        carbon_row = next(m for m in payload["models"] if m["model"] == "gemini-4-carbon-medium")
        self.assertEqual(carbon_row["rateKind"], "preset")
        self.assertAlmostEqual(carbon_row["rateWeekly"], 0.5, places=4)
        self.assertAlmostEqual(carbon_row["estGw"], 0.05, places=4)

        html = self.dashboard_ui.DASHBOARD_HTML
        self.assertIn("presetSelect", html)
        self.assertIn("set_preset", html)

    def test_pass15_gemini_prereservation_pairing_and_weekly_only_guard(self):
        # Delayed >2h rollback should restore settled real spend back to its active origin ticks,
        # erase 1-tick exact bounces, and skip weekly-only segments without a 5h pool.
        base_ts = 1795500000.0
        resets_ok = {"g5": "2099-01-01T14:00:00Z", "gw": "2099-01-07T07:00:00Z", "c5": "", "cw": ""}
        rows = [
            {"ts": base_ts + 0.0, "iso": "2026-11-26T09:20:00+08:00", "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 0.0, "gw": 1.0000, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            # 1-tick exact replica bounce
            {"ts": base_ts + 60.0, "iso": "2026-11-26T09:21:00+08:00", "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 0.4, "gw": 1.8000, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            {"ts": base_ts + 120.0, "iso": "2026-11-26T09:22:00+08:00", "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 0.0, "gw": 1.0000, "c5": 0.0, "cw": 0.0, "events": ["rollback:gw(-0.8000%)"], "resets": resets_ok},
            # Pre-reservation #1 (+1.0000%) + real active spend (+0.2211% gw, +0.8844% g5)
            {"ts": base_ts + 180.0, "iso": "2026-11-26T09:23:00+08:00", "ok": True, "idleSec": 10.0, "localActive": 1, "g5": 0.8844, "gw": 2.2211, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            # Pre-reservation #2 + real active spend (+0.1544% gw, +0.6176% g5)
            {"ts": base_ts + 2580.0, "iso": "2026-11-26T10:03:00+08:00", "ok": True, "idleSec": 10.0, "localActive": 1, "g5": 1.5020, "gw": 2.3755, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            # Delayed TTL refund of 1.0000%
            {"ts": base_ts + 9000.0, "iso": "2026-11-26T11:50:00+08:00", "ok": True, "idleSec": 300.0, "localActive": 0, "g5": 1.5020, "gw": 1.3755, "c5": 0.0, "cw": 0.0, "events": ["rollback:gw(-1.0000%)"], "resets": resets_ok},
        ]
        tl = self.agy_monitor.clean_monitor_timeline(rows, five_h_to_weekly=0.25)
        self.assertEqual(tl[1]["dgw"], 0.0)
        self.assertAlmostEqual(tl[3]["dgw"], 0.2211, places=4)
        self.assertTrue(tl[3]["preres_paired"])
        self.assertAlmostEqual(tl[4]["dgw"], 0.1544, places=4)
        self.assertAlmostEqual(tl[-1]["gw"], 1.3755, places=4)

        # Weekly-only guard: when g5 is empty/absent, Pass 1.5b must not mis-classify weekly ticks
        wk_resets = {"g5": "", "gw": "2099-01-07T07:00:00Z", "c5": "", "cw": ""}
        wk_rows = [
            {"ts": base_ts + 0.0, "iso": "2026-11-26T09:00:00+08:00", "ok": True, "idleSec": 10.0, "localActive": 1, "g5": 0.0, "gw": 1.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": wk_resets},
            {"ts": base_ts + 60.0, "iso": "2026-11-26T09:01:00+08:00", "ok": True, "idleSec": 10.0, "localActive": 1, "g5": 0.0, "gw": 2.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": wk_resets},
            {"ts": base_ts + 120.0, "iso": "2026-11-26T09:02:00+08:00", "ok": True, "idleSec": 10.0, "localActive": 1, "g5": 0.0, "gw": 2.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": wk_resets},
        ]
        wk_tl = self.agy_monitor.clean_monitor_timeline(wk_rows, five_h_to_weekly=0.25)
        self.assertEqual(wk_tl[1]["unmatched_preres_open_gw"], 0.0)
        self.assertFalse(wk_tl[1]["preres_paired"])

    def test_pass3_active_aware_anchor_alignment_prevents_idle_teleport(self):
        base_ts = 1795600000.0
        resets_ok = {"g5": "2099-01-01T14:00:00Z", "gw": "2099-01-07T07:00:00Z", "c5": "", "cw": ""}
        rows = [
            {"ts": base_ts + 0.0, "iso": "2026-11-25T22:20:00+08:00", "ok": True, "idleSec": 400.0, "localActive": 0, "g5": 0.0, "gw": 5.00, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            # Idle pre-reservation spike before local active turn
            {"ts": base_ts + 60.0, "iso": "2026-11-25T22:21:00+08:00", "ok": True, "idleSec": 460.0, "localActive": 0, "g5": 1.0, "gw": 6.00, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            # Local active turn starts while raw_gw still elevated, later settles at 5.20
            {"ts": base_ts + 120.0, "iso": "2026-11-25T22:22:00+08:00", "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 1.8, "gw": 6.20, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            {"ts": base_ts + 180.0, "iso": "2026-11-25T22:23:00+08:00", "ok": True, "idleSec": 10.0, "localActive": 1, "g5": 0.8, "gw": 5.20, "c5": 0.0, "cw": 0.0, "events": ["rollback:gw(-1.0000%)"], "resets": resets_ok},
        ]
        tl = self.agy_monitor.clean_monitor_timeline(rows, five_h_to_weekly=0.25)
        self.assertAlmostEqual(tl[1]["dgw"], 0.0, places=5)
        self.assertAlmostEqual(tl[2]["dgw"], 0.20, places=5)

    def test_empty_resets_at_stale_replica_and_week_start_detection(self):
        base_ts = 1795700000.0
        rows = [
            {"ts": base_ts, "iso": "2026-11-25T00:34:00+08:00", "ok": True, "idleSec": 500.0, "localActive": 0, "g5": 0.0, "gw": 40.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": {"g5": "", "gw": "2026-11-25T00:35:00Z", "c5": "", "cw": ""}},
            # Genuine reset where backend temporarily returns empty resetsAt
            {"ts": base_ts + 60.0, "iso": "2026-11-25T00:35:00+08:00", "ok": True, "idleSec": 560.0, "localActive": 0, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "events": ["reset:gw"], "resets": {"g5": "", "gw": "", "c5": "", "cw": ""}},
            # Stale replica flaps back with old value and old resetsAt within 15m
            {"ts": base_ts + 120.0, "iso": "2026-11-25T00:36:00+08:00", "ok": True, "idleSec": 620.0, "localActive": 0, "g5": 0.0, "gw": 40.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": {"g5": "", "gw": "2026-11-25T00:35:00Z", "c5": "", "cw": ""}},
            # Settled new cycle
            {"ts": base_ts + 240.0, "iso": "2026-11-25T00:38:00+08:00", "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 0.8, "gw": 0.2, "c5": 0.0, "cw": 0.0, "events": [], "resets": {"g5": "", "gw": "2026-12-02T00:38:00Z", "c5": "", "cw": ""}},
        ]
        s = self.agy_monitor.summarize_monitor_rows(rows)
        self.assertAlmostEqual(s["pool_up"]["gw"], 0.2, places=4)
        wk_start = self.agy_usage.detect_quota_week_start([], datetime(2026, 11, 20), monitor_rows=rows, pool_key="gemini_weekly")
        # 2026-12-02T00:38:00Z minus 7 days -> local naive November 25 UTC equivalent
        self.assertEqual(wk_start.day, 25)

    def test_local_token_correction_rule_a_and_multi_stacked_rule_b(self):
        base_ts = 1795800000.0
        resets_ok = {"g5": "2099-01-01T14:00:00Z", "gw": "2099-01-07T07:00:00Z", "c5": "", "cw": ""}
        rows = [
            {"ts": base_ts + 0.0, "iso": datetime.fromtimestamp(base_ts).astimezone().isoformat(timespec="seconds"), "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            # Two stacked +1.0% pre-reservations interleaved with -0.25 g5-only offsets, plus 0.15% real local turn
            {"ts": base_ts + 60.0, "iso": datetime.fromtimestamp(base_ts + 60.0).astimezone().isoformat(timespec="seconds"), "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 1.0, "gw": 1.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            {"ts": base_ts + 120.0, "iso": datetime.fromtimestamp(base_ts + 120.0).astimezone().isoformat(timespec="seconds"), "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 1.4, "gw": 1.15, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
            {"ts": base_ts + 180.0, "iso": datetime.fromtimestamp(base_ts + 180.0).astimezone().isoformat(timespec="seconds"), "ok": True, "idleSec": 5.0, "localActive": 1, "g5": 2.4, "gw": 2.15, "c5": 0.0, "cw": 0.0, "events": [], "resets": resets_ok},
        ]
        # Ultra 5x preset gives 0.25%/1M EqIn for hydrogen; 600k uncached input -> 0.15% theoretical local
        ledger = [
            {
                "ts": base_ts + 125.0,
                "startTs": base_ts + 65.0,
                "startIso": datetime.fromtimestamp(base_ts + 65.0).astimezone().isoformat(timespec="seconds"),
                "endIso": datetime.fromtimestamp(base_ts + 125.0).astimezone().isoformat(timespec="seconds"),
                "model": "gemini-4-hydrogen-high",
                "status": "ok",
                "invocations": 1,
                "tokens": {"input": 600000, "cacheRead": 0, "output": 0, "billedSteps": 1},
                "pools": {
                    "gemini_5h": {"start": 1.0, "end": 1.4, "delta": 0.4, "reset": False, "resetsAt": resets_ok["g5"]},
                    "gemini_weekly": {"start": 1.0, "end": 1.15, "delta": 0.15, "reset": False, "resetsAt": resets_ok["gw"]},
                },
            }
        ]
        self.agy_usage.annotate_pool_anomalies(ledger)
        rec = self.agy_usage.reconcile_shared_pools(
            ledger,
            rows,
            {},
            datetime.fromtimestamp(base_ts - 60.0),
            five_h_to_weekly=0.25,
            rate_preset="ultra_5x",
        )
        gem = rec["gemini"]
        self.assertAlmostEqual(gem["localEst"], 0.15, places=3)
        self.assertAlmostEqual(gem["poolTotal"], 0.15, places=3)
        self.assertAlmostEqual(gem["externalTotal"], 0.0, places=3)
        self.assertGreater(gem["pendingPreReservation"], 1.9)
        self.assertAlmostEqual(
            gem["externalTotal"],
            gem["monIdleOnline"] + gem["monOffline"] + gem["externalConcurrent"],
            places=3,
        )

    def test_hook_placeholder_step_and_transcript_auto_sync(self):
        brain_tmp = os.path.join(self.tmp.name, "brain_sync")
        conv_uuid = "sync1234-aaaa-bbbb-cccc-ddddeeeeffff"
        conv_dir = os.path.join(brain_tmp, conv_uuid, ".system_generated", "logs")
        os.makedirs(conv_dir, exist_ok=True)
        tp = os.path.join(conv_dir, "transcript.jsonl")
        now_ep = time.time() - 300.0
        lines = [
            # Placeholder zero-token step must be ignored by get_transcript_max_step and seen_steps
            {"step_index": 0, "type": "USER_INPUT", "created_at": datetime.fromtimestamp(now_ep - 20).astimezone().isoformat(timespec="seconds")},
            {"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": datetime.fromtimestamp(now_ep - 10).astimezone().isoformat(timespec="seconds"), "model": "gemini-4-hydrogen-high", "input_tokens": 0, "cache_read_tokens": 0, "output_tokens": 0},
        ]
        with open(tp, "w", encoding="utf-8") as f:
            for item in lines:
                f.write(json.dumps(item) + "\n")

        hook_mod = sys.modules["hook"]
        self.assertEqual(hook_mod.get_transcript_max_step(tp), -1)

        # Append billed update to step 1 plus step 2 (untracked turn)
        with open(tp, "a", encoding="utf-8") as f:
            f.write(json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": datetime.fromtimestamp(now_ep - 8).astimezone().isoformat(timespec="seconds"), "model": "gemini-4-hydrogen-high", "input_tokens": 50000, "cache_read_tokens": 0, "output_tokens": 1000}) + "\n")
            f.write(json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "created_at": datetime.fromtimestamp(now_ep).astimezone().isoformat(timespec="seconds"), "model": "gemini-4-neon-high", "input_tokens": 20000, "cache_read_tokens": 0, "output_tokens": 500}) + "\n")

        summary, steps = hook_mod.collect_turn_tokens(tp, start_step_index=-1)
        self.assertEqual(summary["billedSteps"], 2)
        self.assertEqual([s["step"] for s in steps], [1, 2])

        # Verify compute_pool_delta handles empty e_reset reset
        rst = hook_mod.compute_pool_delta(
            {"usedPercent": 42.0, "resetsAt": "2026-11-25T00:00:00Z"},
            {"usedPercent": 0.0, "resetsAt": ""},
        )
        self.assertTrue(rst["reset"])
        self.assertEqual(rst["delta"], 0.0)

        # Verify sync_untracked_transcripts adds transcript_only turn and dedups on second run
        old_mtime = time.time() - 180.0
        os.utime(tp, (old_mtime, old_mtime))
        res1 = self.agy_usage.sync_untracked_transcripts(
            ledger_path=self.paths.LEDGER_PATH,
            brain_dir=brain_tmp,
            active_dir=self.paths.ACTIVE_DIR,
            min_age_sec=90.0,
        )
        self.assertEqual(res1["addedTurns"], 1)
        self.assertEqual(res1["addedSteps"], 2)
        rows = self.agy_usage.load_entries(self.paths.LEDGER_PATH)
        self.assertEqual(rows[0]["status"], "transcript_only")
        res2 = self.agy_usage.sync_untracked_transcripts(
            ledger_path=self.paths.LEDGER_PATH,
            brain_dir=brain_tmp,
            active_dir=self.paths.ACTIVE_DIR,
            min_age_sec=90.0,
        )
        self.assertEqual(res2["addedTurns"], 0)

    def test_windows_cp1252_safe_print_backfill(self):
        import io

        buf = io.BytesIO()
        cp1252_stream = io.TextIOWrapper(buf, encoding="cp1252", errors="strict")
        old_stdout = sys.stdout
        sys.stdout = cp1252_stream
        try:
            self.agy_usage.run_backfill()
            cp1252_stream.flush()
        finally:
            sys.stdout = old_stdout
        self.assertTrue(len(buf.getvalue()) > 0)

    def test_paths_infer_agy_data_root_prefers_app_dir_with_brain(self):
        app_root = os.path.join(self.tmp.name, "agy_app_root")
        os.makedirs(os.path.join(app_root, "brain"), exist_ok=True)
        sidecar_exec_dir = os.path.join(self.tmp.name, "sidecar_data", "usage_monitor_daemon", "data")
        os.makedirs(sidecar_exec_dir, exist_ok=True)

        with mock.patch.dict(
            os.environ,
            {
                "ANTIGRAVITY_EXECUTABLE_DATA_DIR": sidecar_exec_dir,
                "ANTIGRAVITY_APP_DATA_DIR": app_root,
            },
            clear=False,
        ):
            self.assertEqual(self.paths._infer_agy_data_root(), app_root)

        env_no_app = {
            "ANTIGRAVITY_EXECUTABLE_DATA_DIR": sidecar_exec_dir,
            "ANTIGRAVITY_APP_DATA_DIR": "",
        }
        with mock.patch.dict(os.environ, env_no_app, clear=False):
            inferred = self.paths._infer_agy_data_root()
            self.assertNotEqual(inferred, sidecar_exec_dir)
            self.assertEqual(inferred, os.path.expanduser("~/.gemini/antigravity"))

    def test_dashboard_payload_deduplicates_and_caches_clean_timeline(self):
        self._seed_sample_logs()
        self.dashboard_data._clear_caches()

        with mock.patch.object(
            self.agy_monitor,
            "clean_monitor_timeline",
            wraps=self.agy_monitor.clean_monitor_timeline,
        ) as spy_clean:
            p1 = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
            self.assertEqual(spy_clean.call_count, 1)
            p2 = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
            self.assertEqual(spy_clean.call_count, 1)

        self.assertEqual(p1["reconciliation"], p2["reconciliation"])
        self.assertEqual(p1["diagnostics"], p2["diagnostics"])

    def test_regime_shift_auto_calibration_and_piecewise_history(self):
        # 5 quiet turns of carbon-high at 1.0%/1M, 2 later turns (1 ok + 1 isolated transcript_only) at 2.0%/1M,
        # plus 4 stable turns of neon-high at 0.5%/1M to verify non-shifted models remain constant.
        now_ts = time.time()
        t0 = now_ts - 6 * 3600.0
        resets_ok = {"g5": "2099-01-01T18:00:00Z", "gw": "2099-01-07T07:00:00Z", "c5": "", "cw": ""}

        mon_rows = []
        g5 = 0.0
        gw = 0.0

        def emit_tick(ts_val, local_active=0):
            mon_rows.append(
                {
                    "ts": ts_val,
                    "iso": datetime.fromtimestamp(ts_val).astimezone().isoformat(timespec="seconds"),
                    "ok": True,
                    "idleSec": 5.0 if local_active else 900.0,
                    "localActive": local_active,
                    "g5": round(g5, 6),
                    "gw": round(gw, 6),
                    "c5": 0.0,
                    "cw": 0.0,
                    "events": [],
                    "resets": dict(resets_ok),
                }
            )

        ledger = []
        cur_t = t0

        def add_quiet_turn(model, dw, status="ok"):
            nonlocal cur_t, g5, gw
            emit_tick(cur_t - 120.0)
            emit_tick(cur_t - 60.0)
            s_ep = cur_t - 20.0
            e_ep = cur_t + 20.0
            pre_5, pre_w = g5, gw
            emit_tick(cur_t, local_active=1)
            g5 += dw * 4.0
            gw += dw
            emit_tick(cur_t + 60.0)
            emit_tick(cur_t + 120.0)
            emit_tick(cur_t + 180.0)
            ledger.append(
                {
                    "ts": e_ep,
                    "startTs": s_ep,
                    "startIso": datetime.fromtimestamp(s_ep).astimezone().isoformat(timespec="seconds"),
                    "endIso": datetime.fromtimestamp(e_ep).astimezone().isoformat(timespec="seconds"),
                    "conversationId": f"conv-{len(ledger)}",
                    "workspace": "RegimeWS",
                    "model": model,
                    "invocations": 1,
                    "status": status,
                    "tokens": {"input": 1_000_000, "cacheRead": 0, "output": 0, "billedSteps": 1},
                    "tokenSteps": [{"step": len(ledger) + 1, "model": model, "input": 1_000_000, "cacheRead": 0, "output": 0}],
                    "pools": (
                        {}
                        if status == "transcript_only"
                        else {
                            "gemini_5h": {"start": round(pre_5, 6), "end": round(g5, 6), "delta": round(dw * 4.0, 6), "reset": False, "resetsAt": resets_ok["g5"]},
                            "gemini_weekly": {"start": round(pre_w, 6), "end": round(gw, 6), "delta": round(dw, 6), "reset": False, "resetsAt": resets_ok["gw"]},
                        }
                    ),
                }
            )
            cur_t += 600.0

        # Old regime: 5 carbon @ 1.0 + 4 neon @ 0.5
        for _ in range(5):
            add_quiet_turn("gemini-4-carbon-high", 1.0, status="ok")
        for _ in range(4):
            add_quiet_turn("gemini-4-neon-high", 0.5, status="ok")
        old_phase_end = cur_t

        # New regime: 2 carbon @ 2.0 (1 normal + 1 isolated transcript_only)
        cur_t += 1200.0
        add_quiet_turn("gemini-4-carbon-high", 2.0, status="ok")
        new_phase_first = ledger[-1]["ts"]
        add_quiet_turn("gemini-4-carbon-high", 2.0, status="transcript_only")

        with open(self.paths.MONITOR_LOG, "w", encoding="utf-8") as f:
            for r in mon_rows:
                f.write(json.dumps(r) + "\n")
        with open(self.paths.LEDGER_PATH, "w", encoding="utf-8") as f:
            for r in ledger:
                f.write(json.dumps(r) + "\n")

        self.agy_usage.annotate_pool_anomalies(ledger)
        overlapping, clusters = self.agy_usage.build_overlap_clusters(ledger)
        clean_rows = self.agy_monitor.clean_monitor_timeline(mon_rows, five_h_to_weekly=0.25)
        rates, _samples, schedules = self.agy_usage.calibrate_weekly_model_rates(
            ledger, overlapping, clusters, monitor_rows=mon_rows, clean_rows=clean_rows, gem_ratio=4.0, return_schedules=True
        )
        self.assertIn("gemini-4-carbon-high", schedules)
        self.assertNotIn("gemini-4-neon-high", schedules)
        self.assertAlmostEqual(schedules["gemini-4-carbon-high"]["prevRate"], 1.0, places=3)
        self.assertAlmostEqual(schedules["gemini-4-carbon-high"]["newRate"], 2.0, places=3)
        self.assertAlmostEqual(rates["gemini-4-carbon-high"], 2.0, places=3)
        self.assertAlmostEqual(rates["gemini-4-neon-high"], 0.5, places=3)

        # Piecewise resolution
        self.assertAlmostEqual(
            self.agy_usage.resolve_model_rate("gemini-4-carbon-high", rates, at_ts=old_phase_end - 10.0, rate_schedules=schedules)[0],
            1.0,
            places=3,
        )
        self.assertAlmostEqual(
            self.agy_usage.resolve_model_rate("gemini-4-carbon-high", rates, at_ts=new_phase_first + 5.0, rate_schedules=schedules)[0],
            2.0,
            places=3,
        )

        # Piecewise summary & dashboard model rows: 5*1.0 + 2*2.0 + 4*0.5 = 11.0% (NOT 7*2.0 + 2.0 = 16.0%)
        s = self.agy_usage.summarize_period(
            ledger, datetime.fromtimestamp(t0 - 60.0), rates, five_h_to_weekly=0.25, rate_schedules=schedules
        )
        self.assertAlmostEqual(s["local_est_gw"], 11.0, places=3)

        payload = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
        c_row = next(m for m in payload["models"] if m["model"] == "gemini-4-carbon-high")
        n_row = next(m for m in payload["models"] if m["model"] == "gemini-4-neon-high")
        self.assertTrue(c_row["rateShifted"])
        self.assertAlmostEqual(c_row["prevRateWeekly"], 1.0, places=3)
        self.assertAlmostEqual(c_row["rateWeekly"], 2.0, places=3)
        self.assertAlmostEqual(c_row["estGw"], 9.0, places=3)
        self.assertFalse(n_row["rateShifted"])

    def test_phantom_reset_and_unconfirmed_tail_guard(self):
        base_ts = 1795900000.0
        old_res = {"g5": "2026-12-05T10:00:00Z", "gw": "2026-12-10T07:00:00Z", "c5": "", "cw": ""}
        new_res = {"g5": "2026-12-05T15:00:00Z", "gw": "2026-12-17T07:00:00Z", "c5": "", "cw": ""}

        # Case A: Single-tick forward phantom reset reverting immediately back to old_res
        rows_phantom = [
            {"ts": base_ts + 0.0, "iso": "2026-12-05T12:00:00+08:00", "ok": True, "idleSec": 100.0, "localActive": 0, "g5": 0.0, "gw": 10.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": old_res},
            {"ts": base_ts + 60.0, "iso": "2026-12-05T12:01:00+08:00", "ok": True, "idleSec": 160.0, "localActive": 0, "g5": 0.0, "gw": 10.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": old_res},
            {"ts": base_ts + 120.0, "iso": "2026-12-05T12:02:00+08:00", "ok": True, "idleSec": 220.0, "localActive": 0, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "events": ["reset:gw"], "resets": new_res},
            {"ts": base_ts + 180.0, "iso": "2026-12-05T12:03:00+08:00", "ok": True, "idleSec": 280.0, "localActive": 0, "g5": 0.0, "gw": 10.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": old_res},
            {"ts": base_ts + 240.0, "iso": "2026-12-05T12:04:00+08:00", "ok": True, "idleSec": 340.0, "localActive": 0, "g5": 0.0, "gw": 10.5, "c5": 0.0, "cw": 0.0, "events": [], "resets": old_res},
        ]
        clean_p = self.agy_monitor.clean_monitor_timeline(rows_phantom)
        self.assertEqual(len(clean_p), 5)
        self.assertAlmostEqual(clean_p[2]["gw"], 10.0, places=4)
        self.assertAlmostEqual(clean_p[-1]["gw"], 10.5, places=4)
        self.assertFalse(any(c["window_resets"]["gw"] for c in clean_p))

        # Case B: Unconfirmed 1-tick tail reset should NOT force-overwrite live_snap; 2-tick confirmed window SHOULD
        rows_tail = [
            {"ts": base_ts + 0.0, "iso": "2026-12-05T12:00:00+08:00", "ok": True, "idleSec": 100.0, "localActive": 0, "g5": 0.0, "gw": 10.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": old_res},
            {"ts": base_ts + 60.0, "iso": "2026-12-05T12:01:00+08:00", "ok": True, "idleSec": 160.0, "localActive": 0, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "events": ["reset:gw"], "resets": new_res},
        ]
        clean_unconf = self.agy_monitor.clean_monitor_timeline(rows_tail)
        self.assertFalse(clean_unconf[-1]["window_confirmed"]["gw"])
        stale_live = {
            "source": "ls_rpc",
            "pools": {
                "gemini_weekly": {"usedPercent": 10.0, "resetsAt": old_res["gw"]},
            },
        }
        res_unconf = self.dashboard_data._sanitize_live_snap_against_clean(stale_live, clean_unconf)
        self.assertFalse(res_unconf["pools"]["gemini_weekly"].get("staleReplicaFiltered", False))
        self.assertAlmostEqual(res_unconf["pools"]["gemini_weekly"]["usedPercent"], 10.0, places=4)

        rows_tail.append(
            {"ts": base_ts + 120.0, "iso": "2026-12-05T12:02:00+08:00", "ok": True, "idleSec": 220.0, "localActive": 0, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": new_res}
        )
        clean_conf = self.agy_monitor.clean_monitor_timeline(rows_tail)
        self.assertTrue(clean_conf[-1]["window_confirmed"]["gw"])
        res_conf = self.dashboard_data._sanitize_live_snap_against_clean(stale_live, clean_conf)
        self.assertTrue(res_conf["pools"]["gemini_weekly"].get("staleReplicaFiltered", False))
        self.assertAlmostEqual(res_conf["pools"]["gemini_weekly"]["usedPercent"], 0.0, places=4)

    def test_stale_active_lock_recovery_and_backfill_exclude_steps(self):
        brain_tmp = os.path.join(self.tmp.name, "brain_stale")
        conv_stale = "stale111-aaaa-bbbb-cccc-ddddeeeeffff"
        conv_live = "live2222-aaaa-bbbb-cccc-ddddeeeeffff"
        for cuuid in (conv_stale, conv_live):
            os.makedirs(os.path.join(brain_tmp, cuuid, ".system_generated", "logs"), exist_ok=True)

        now_ts = time.time()
        old_ep = now_ts - 4200.0
        tp_stale = os.path.join(brain_tmp, conv_stale, ".system_generated", "logs", "transcript.jsonl")
        tp_live = os.path.join(brain_tmp, conv_live, ".system_generated", "logs", "transcript.jsonl")
        with open(tp_stale, "w", encoding="utf-8") as f:
            f.write(json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": datetime.fromtimestamp(old_ep).astimezone().isoformat(timespec="seconds"), "model": "gemini-4-hydrogen-high", "input_tokens": 30000, "cache_read_tokens": 0, "output_tokens": 500}) + "\n")
            f.write(json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "created_at": datetime.fromtimestamp(old_ep + 10.0).astimezone().isoformat(timespec="seconds"), "model": "gemini-4-hydrogen-high", "input_tokens": 40000, "cache_read_tokens": 0, "output_tokens": 800}) + "\n")
        os.utime(tp_stale, (old_ep, old_ep))

        live_ep = now_ts - 150.0
        with open(tp_live, "w", encoding="utf-8") as f:
            f.write(json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": datetime.fromtimestamp(live_ep).astimezone().isoformat(timespec="seconds"), "model": "gemini-4-hydrogen-high", "input_tokens": 10000, "cache_read_tokens": 0, "output_tokens": 100}) + "\n")
        os.utime(tp_live, (live_ep, live_ep))

        # Test extract_tokens_by_window exclude_steps
        summary_excl, steps_excl = self.agy_usage.extract_tokens_by_window(
            tp_stale, old_ep - 5.0, old_ep + 20.0, exclude_steps={1}
        )
        self.assertEqual(summary_excl["input"], 40000)
        self.assertEqual([s["step"] for s in steps_excl], [2])

        # Stale lock (> 3600s) vs fresh lock (150s)
        os.makedirs(self.paths.ACTIVE_DIR, exist_ok=True)
        stale_lock = os.path.join(self.paths.ACTIVE_DIR, f"{conv_stale}.json")
        live_lock = os.path.join(self.paths.ACTIVE_DIR, f"{conv_live}.json")
        with open(stale_lock, "w", encoding="utf-8") as f:
            json.dump({"conversationId": conv_stale, "workspace": "RecoveredWS", "startTs": old_ep - 30.0}, f)
        os.utime(stale_lock, (old_ep, old_ep))
        with open(live_lock, "w", encoding="utf-8") as f:
            json.dump({"conversationId": conv_live, "workspace": "LiveWS", "startTs": live_ep - 10.0}, f)
        os.utime(live_lock, (live_ep, live_ep))

        res = self.agy_usage.sync_untracked_transcripts(
            ledger_path=self.paths.LEDGER_PATH,
            brain_dir=brain_tmp,
            active_dir=self.paths.ACTIVE_DIR,
            min_age_sec=90.0,
            stale_active_sec=3600.0,
        )
        self.assertEqual(res["addedTurns"], 1)
        self.assertEqual(res["addedSteps"], 2)
        self.assertFalse(os.path.exists(stale_lock))
        self.assertTrue(os.path.exists(live_lock))
        rows = self.agy_usage.load_entries(self.paths.LEDGER_PATH)
        self.assertEqual(rows[0]["workspace"], "RecoveredWS")
        self.assertEqual(rows[0]["status"], "transcript_only")

    def test_model_sort_toggle_and_claude_bars_in_dashboard(self):
        self._seed_sample_logs()
        with open(self.paths.LEDGER_PATH, "a", encoding="utf-8") as f:
            now_ep = time.time() - 900.0
            f.write(
                json.dumps(
                    {
                        "ts": now_ep,
                        "startTs": now_ep - 25.0,
                        "startIso": datetime.fromtimestamp(now_ep - 25.0).astimezone().isoformat(timespec="seconds"),
                        "endIso": datetime.fromtimestamp(now_ep).astimezone().isoformat(timespec="seconds"),
                        "conversationId": "convclaude",
                        "workspace": "ProjClaude",
                        "model": "claude-opus-5-5-high",
                        "appVersion": "0.0.1-old",
                        "invocations": 1,
                        "status": "ok",
                        "tokens": {"input": 10000, "cacheRead": 90000, "output": 2000, "billedSteps": 1},
                        "pools": {
                            "gemini_5h": {"start": 0.0, "end": 0.0, "delta": 0.0, "reset": False, "resetsAt": ""},
                            "gemini_weekly": {"start": 0.0, "end": 0.0, "delta": 0.0, "reset": False, "resetsAt": ""},
                            "claude_gpt_5h": {"start": 0.0, "end": 1.0, "delta": 1.0, "reset": False, "resetsAt": ""},
                            "claude_gpt_weekly": {"start": 1.0, "end": 1.25, "delta": 0.25, "reset": False, "resetsAt": ""},
                        },
                    }
                )
                + "\n"
            )

        fake_app_ver = {"version": "9.9.9-test", "sinceIso": "2026-12-05T10:00:00", "sinceTs": time.time() - 3600.0}
        with mock.patch.object(self.dashboard_data, "detect_antigravity_app_version", return_value=fake_app_ver):
            payload = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
            summary_txt = self.dashboard_data._render_in_memory_summary(lang="en")

        self.assertEqual(payload["diagnostics"]["version"], "0.4.2")
        self.assertEqual(payload["cacheFilterVersion"], "9.9.9-test")
        c_row = next(m for m in payload["models"] if m["model"] == "claude-opus-5-5-high")
        self.assertEqual(c_row["pool"], "claude_gpt")
        self.assertEqual(c_row["totalTok"], 102000)
        self.assertIsNone(c_row["hitPct"])
        self.assertIn("tokSharePct", c_row)
        self.assertIn("rateShifted", c_row)
        self.assertIn("hit=-", summary_txt)

        html = self.dashboard_ui.DASHBOARD_HTML
        for token in ("modelSortGroup", "btnModelSortQuota", "btnModelSortToken", "claude-bar-0", "modelsMetaSub", "ratePrev"):
            self.assertIn(token, html)

    def test_overview_external_bursts_7d_returns_beyond_24h_cap(self):
        now_ts = time.time()
        resets_ok = {"g5": "2099-01-01T18:00:00Z", "gw": "2099-01-07T07:00:00Z", "c5": "", "cw": ""}
        mon_rows = []
        gw = 0.0
        g5 = 0.0

        # Seed 3 idle external bursts 2-5 days ago and 7 idle external bursts within the last 24h,
        # spaced well over 20 minutes apart so each forms its own distinct burst event.
        burst_offsets_sec = [
            4 * 86400.0,
            3 * 86400.0,
            2 * 86400.0,
            20 * 3600.0,
            17 * 3600.0,
            14 * 3600.0,
            11 * 3600.0,
            8 * 3600.0,
            5 * 3600.0,
            2 * 3600.0,
        ]
        # Start baseline just before oldest burst
        base_ts = now_ts - burst_offsets_sec[0] - 120.0
        mon_rows.append(
            {
                "ts": base_ts,
                "iso": datetime.fromtimestamp(base_ts).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 1000.0,
                "localActive": 0,
                "g5": 0.0,
                "gw": 0.0,
                "c5": 0.0,
                "cw": 0.0,
                "events": [],
                "resets": dict(resets_ok),
            }
        )
        for off_sec in burst_offsets_sec:
            t_pre = now_ts - off_sec - 60.0
            t_cur = now_ts - off_sec
            mon_rows.append(
                {
                    "ts": t_pre,
                    "iso": datetime.fromtimestamp(t_pre).astimezone().isoformat(timespec="seconds"),
                    "ok": True,
                    "idleSec": 1000.0,
                    "localActive": 0,
                    "g5": round(g5, 6),
                    "gw": round(gw, 6),
                    "c5": 0.0,
                    "cw": 0.0,
                    "events": [],
                    "resets": dict(resets_ok),
                }
            )
            g5 += 1.0
            gw += 0.25
            mon_rows.append(
                {
                    "ts": t_cur,
                    "iso": datetime.fromtimestamp(t_cur).astimezone().isoformat(timespec="seconds"),
                    "ok": True,
                    "idleSec": 1060.0,
                    "localActive": 0,
                    "g5": round(g5, 6),
                    "gw": round(gw, 6),
                    "c5": 0.0,
                    "cw": 0.0,
                    "events": [],
                    "resets": dict(resets_ok),
                }
            )
            # Keep 5h window from crossing next 3h/day burst without spurious g5 noise
            t_post = t_cur + 60.0
            mon_rows.append(
                {
                    "ts": t_post,
                    "iso": datetime.fromtimestamp(t_post).astimezone().isoformat(timespec="seconds"),
                    "ok": True,
                    "idleSec": 1120.0,
                    "localActive": 0,
                    "g5": round(g5, 6),
                    "gw": round(gw, 6),
                    "c5": 0.0,
                    "cw": 0.0,
                    "events": [],
                    "resets": dict(resets_ok),
                }
            )

        with open(self.paths.MONITOR_LOG, "w", encoding="utf-8") as f:
            for r in mon_rows:
                f.write(json.dumps(r) + "\n")

        self.dashboard_data._clear_caches()
        payload = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
        mon = payload["monitor"]
        self.assertEqual(len(mon["externalBursts24h"]), 7)
        self.assertEqual(len(mon["externalBursts7d"]), 10)

        html = self.dashboard_ui.DASHBOARD_HTML
        self.assertIn("burstsMetaSub", html)
        self.assertIn(".burst-list.scrollable", html)
        self.assertNotIn("bursts.slice(0, 6)", html)

    def test_downsample_clean_series_preserves_true_offline_gap_without_stride_inflation(self):
        t0 = 1796000000.0
        clean_rows = []
        ts = t0
        for i in range(1200):
            is_off = i == 600
            gap = 7200.0 if is_off else (0.0 if i == 0 else 60.0)
            if i > 0:
                ts += gap
            clean_rows.append(
                {
                    "ts": ts,
                    "iso": datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds"),
                    "g5": 0.0,
                    "gw": 0.0,
                    "c5": 0.0,
                    "cw": 0.0,
                    "raw_g5": 0.0,
                    "raw_gw": 0.0,
                    "raw_cw": 0.0,
                    "dg5": 0.0,
                    "dgw": 0.0,
                    "dc5": 0.0,
                    "dcw": 0.0,
                    "idle": False,
                    "gap_sec": gap,
                    "offline_gap": is_off,
                    "window_resets": {"g5": False, "gw": False, "c5": False, "cw": False},
                    "reset_flags": {"g5": False, "gw": False, "c5": False, "cw": False},
                    "events": [],
                }
            )

        pts = self.dashboard_data._downsample_clean_series(clean_rows, max_points=100)
        off_indices = [idx for idx, p in enumerate(pts) if p["offlineGap"]]
        self.assertEqual(len(off_indices), 1)
        off_idx = off_indices[0]
        self.assertEqual(pts[off_idx]["gapBeforeSec"], 7200.0)
        self.assertGreater(off_idx, 0)
        self.assertAlmostEqual(pts[off_idx]["ts"] - pts[off_idx - 1]["ts"], 7200.0, places=3)
        for idx, p in enumerate(pts):
            if idx != off_idx:
                self.assertLessEqual(p["gapBeforeSec"], 60.0)

        html = self.dashboard_ui.DASHBOARD_HTML
        self.assertIn("p.offlineGap", html)
        self.assertNotIn("p.gapBeforeSec > 300", html)

    def test_step_index_rollback_hook_offset_backfill_and_transcript_sync(self):
        brain_tmp = os.path.join(self.tmp.name, "brain_rollback")
        conv_uuid = "roll1234-aaaa-bbbb-cccc-ddddeeeeffff"
        conv_dir = os.path.join(brain_tmp, conv_uuid, ".system_generated", "logs")
        os.makedirs(conv_dir, exist_ok=True)
        tp = os.path.join(conv_dir, "transcript.jsonl")

        now_ep = time.time() - 600.0
        old_iso_33 = datetime.fromtimestamp(now_ep - 300.0).astimezone().isoformat(timespec="seconds")
        old_iso_37 = datetime.fromtimestamp(now_ep - 290.0).astimezone().isoformat(timespec="seconds")
        old_iso_98 = datetime.fromtimestamp(now_ep - 250.0).astimezone().isoformat(timespec="seconds")
        new_iso_33 = datetime.fromtimestamp(now_ep - 100.0).astimezone().isoformat(timespec="seconds")
        new_iso_37 = datetime.fromtimestamp(now_ep - 95.0).astimezone().isoformat(timespec="seconds")
        new_iso_50 = datetime.fromtimestamp(now_ep - 30.0).astimezone().isoformat(timespec="seconds")

        with open(tp, "w", encoding="utf-8") as f:
            for st, at_s, in_t in ((33, old_iso_33, 10000), (37, old_iso_37, 12000), (98, old_iso_98, 15000)):
                f.write(json.dumps({
                    "step_index": st, "type": "PLANNER_RESPONSE", "created_at": at_s,
                    "model": "gemini-4-neon-high", "input_tokens": in_t, "cache_read_tokens": 0, "output_tokens": 500,
                }) + "\n")

        hook_mod = sys.modules["hook"]
        offset_before_rollback = hook_mod.get_transcript_byte_offset(tp)
        max_step_before = hook_mod.get_transcript_max_step(tp)
        self.assertEqual(max_step_before, 98)

        # Append rolled-back steps (33, 37) and a later untracked rolled-back turn (50)
        with open(tp, "a", encoding="utf-8") as f:
            f.write(json.dumps({"step_index": 32, "type": "USER_INPUT", "created_at": new_iso_33}) + "\n")
            f.write(json.dumps({
                "step_index": 33, "type": "PLANNER_RESPONSE", "created_at": new_iso_33,
                "model": "gemini-4-neon-high", "input_tokens": 21000, "cache_read_tokens": 0, "output_tokens": 300,
            }) + "\n")
            f.write(json.dumps({
                "step_index": 37, "type": "PLANNER_RESPONSE", "created_at": new_iso_37,
                "model": "gemini-4-neon-high", "input_tokens": 22000, "cache_read_tokens": 0, "output_tokens": 400,
            }) + "\n")

        # 1. Hook collect_turn_tokens with start_offset captures rolled-back steps
        sum_off, steps_off = hook_mod.collect_turn_tokens(
            tp, start_step_index=max_step_before, start_ts=now_ep - 105.0, end_ts=now_ep - 90.0, start_offset=offset_before_rollback
        )
        self.assertEqual(sum_off["billedSteps"], 2)
        self.assertEqual(sum_off["input"], 43000)
        self.assertEqual([s["step"] for s in steps_off], [33, 37])

        # 2. Legacy lock fallback without start_offset also recovers rolled-back steps via time window
        sum_fb, steps_fb = hook_mod.collect_turn_tokens(
            tp, start_step_index=max_step_before, start_ts=now_ep - 105.0, end_ts=now_ep - 90.0, start_offset=None
        )
        self.assertEqual(sum_fb["billedSteps"], 2)
        self.assertEqual([s["step"] for s in steps_fb], [33, 37])

        # 3. Backfill recovers a 0-token turn whose rolled-back steps collide on step_index with earlier recorded steps
        ledger_rows = [
            {
                "ts": now_ep - 245.0,
                "startTs": now_ep - 305.0,
                "startIso": old_iso_33,
                "endIso": old_iso_98,
                "conversationId": conv_uuid[:8],
                "conversationUuid": conv_uuid,
                "workspace": "RollbackWS",
                "model": "gemini-4-neon-high",
                "invocations": 3,
                "status": "ok",
                "tokens": {"input": 37000, "cacheRead": 0, "output": 1500, "billedSteps": 3, "stepStart": 33, "stepEnd": 98, "models": ["gemini-4-neon-high"], "searchWebCalls": 0, "errorSteps": 0, "subagentCalls": 0},
                "tokenSteps": [
                    {"step": 33, "at": old_iso_33, "type": "PLANNER_RESPONSE", "in": 10000, "cache": 0, "out": 500, "model": "gemini-4-neon-high"},
                    {"step": 37, "at": old_iso_37, "type": "PLANNER_RESPONSE", "in": 12000, "cache": 0, "out": 500, "model": "gemini-4-neon-high"},
                    {"step": 98, "at": old_iso_98, "type": "PLANNER_RESPONSE", "in": 15000, "cache": 0, "out": 500, "model": "gemini-4-neon-high"},
                ],
                "pools": {},
            },
            {
                "ts": now_ep - 90.0,
                "startTs": now_ep - 105.0,
                "startIso": new_iso_33,
                "endIso": new_iso_37,
                "conversationId": conv_uuid[:8],
                "conversationUuid": conv_uuid,
                "workspace": "RollbackWS",
                "model": "gemini-4-neon-high",
                "invocations": 2,
                "status": "ok",
                "tokens": {"input": 0, "cacheRead": 0, "output": 0, "billedSteps": 0},
                "tokenSteps": [],
                "pools": {},
            },
        ]
        with open(self.paths.LEDGER_PATH, "w", encoding="utf-8") as f:
            for r in ledger_rows:
                f.write(json.dumps(r) + "\n")

        # Also add an untracked rolled-back turn (step 50 < 98) in the transcript
        with open(tp, "a", encoding="utf-8") as f:
            f.write(json.dumps({"step_index": 49, "type": "USER_INPUT", "created_at": new_iso_50}) + "\n")
            f.write(json.dumps({
                "step_index": 50, "type": "PLANNER_RESPONSE", "created_at": new_iso_50,
                "model": "gemini-4-neon-high", "input_tokens": 5000, "cache_read_tokens": 0, "output_tokens": 200,
            }) + "\n")
        old_mtime = time.time() - 180.0
        os.utime(tp, (old_mtime, old_mtime))

        with mock.patch.object(self.agy_usage, "BRAIN_DIR", brain_tmp):
            self.agy_usage.run_backfill()

        updated_rows = self.agy_usage.load_entries(self.paths.LEDGER_PATH)
        self.assertEqual(len(updated_rows), 3)
        self.assertEqual(updated_rows[0]["tokens"]["billedSteps"], 3)
        self.assertEqual(updated_rows[1]["tokens"]["billedSteps"], 2)
        self.assertEqual(updated_rows[1]["tokens"]["input"], 43000)
        self.assertEqual(updated_rows[2]["status"], "transcript_only")
        self.assertEqual(updated_rows[2]["tokens"]["billedSteps"], 1)
        self.assertEqual(updated_rows[2]["tokens"]["input"], 5000)

        # Idempotent on re-run
        res_again = self.agy_usage.sync_untracked_transcripts(
            ledger_path=self.paths.LEDGER_PATH, brain_dir=brain_tmp, active_dir=self.paths.ACTIVE_DIR, min_age_sec=90.0
        )
        self.assertEqual(res_again["addedTurns"], 0)

    def test_file_lock_cross_thread_exclusion(self):
        lock_path = os.path.join(self.data_dir, "concurrent.lock")
        target_path = os.path.join(self.data_dir, "concurrent.jsonl")
        errors = []

        def worker(tid):
            try:
                for step in range(25):
                    with self.common.file_lock(lock_path, timeout_sec=5.0):
                        with open(target_path, "a", encoding="utf-8") as f:
                            f.write(json.dumps({"tid": tid, "step": step}) + "\n")
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10.0)

        self.assertEqual(errors, [])
        with open(target_path, "r", encoding="utf-8") as f:
            rows = [json.loads(ln) for ln in f if ln.strip()]
        self.assertEqual(len(rows), 150)

    def test_atomic_write_retries_transient_permission_error_and_unique_tmp(self):
        target = os.path.join(self.data_dir, "atomic.json")
        if os.name == "nt":
            orig_replace = os.replace
            calls = {"n": 0}

            def flaky_replace(src, dst):
                calls["n"] += 1
                if calls["n"] <= 2:
                    raise PermissionError("transient Win32 lock")
                return orig_replace(src, dst)

            with mock.patch("os.replace", side_effect=flaky_replace):
                self.common.atomic_write_text(target, '{"ok": true}\n')

            self.assertEqual(calls["n"], 3)
            with open(target, "r", encoding="utf-8") as f:
                self.assertEqual(f.read(), '{"ok": true}\n')

        errors = []

        def writer(tid):
            try:
                for i in range(10):
                    self.common.atomic_write_text(target, json.dumps({"tid": tid, "i": i}))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=writer, args=(t,)) for t in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10.0)

        self.assertEqual(errors, [])
        leftover = [n for n in os.listdir(self.data_dir) if ".tmp." in n]
        self.assertEqual(leftover, [])

    def test_detect_windows_registry_app_version_fallback(self):
        self.common._APP_VER_CACHE["ts"] = 0.0
        self.common._APP_VER_CACHE["info"] = None
        if os.name == "nt":
            with mock.patch.object(self.common, "_antigravity_main_log_candidates", return_value=[]):
                with mock.patch.object(self.common, "_detect_windows_registry_app_version", return_value="2.38.0"):
                    info = self.common.detect_antigravity_app_version()
            self.assertEqual(info["version"], "2.38.0")
        else:
            self.assertEqual(self.common._detect_windows_registry_app_version(), "")

    def test_print_model_table_preserves_long_tiered_model_names(self):
        now_ts = time.time()
        rows = [
            {
                "ts": now_ts,
                "startTs": now_ts - 10.0,
                "status": "ok",
                "model": "gemini-4-hydrogen-tiered-high",
                "tokens": {"input": 1000, "cacheRead": 5000, "output": 200},
                "tokenSteps": [
                    {"step": 1, "model": "gemini-4-hydrogen-tiered-high", "in": 1000, "cache": 5000, "out": 200}
                ],
            },
            {
                "ts": now_ts + 5.0,
                "startTs": now_ts,
                "status": "ok",
                "model": "gemini-4-hydrogen-tiered-xhigh",
                "tokens": {"input": 2000, "cacheRead": 8000, "output": 400},
                "tokenSteps": [
                    {"step": 2, "model": "gemini-4-hydrogen-tiered-xhigh", "in": 2000, "cache": 8000, "out": 400}
                ],
            },
        ]
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.agy_usage.print_model_table(rows, {}, {})
        out = buf.getvalue()
        self.assertIn("gemini-4-hydrogen-tiered-high", out)
        self.assertIn("gemini-4-hydrogen-tiered-xhigh", out)

    def test_repair_mojibake_and_hook_utf8_stdin(self):
        self.assertEqual(self.common.repair_mojibake_text("鎴戠殑椤圭洰"), "我的项目")
        self.assertEqual(self.common.repair_mojibake_text("绀轰緥宸ョ▼"), "示例工程")
        self.assertEqual(self.common.repair_mojibake_text("c:\\Users\\Admin\\Desktop\\鎴戠殑椤圭洰"), "c:\\Users\\Admin\\Desktop\\我的项目")
        self.assertEqual(self.common.repair_mojibake_text("我的项目"), "我的项目")
        self.assertEqual(self.common.repair_mojibake_text("normal-proj"), "normal-proj")

        hook_mod = sys.modules["hook"]
        pre_payload = {
            "hookEventName": "PreInvocation",
            "conversationId": "utf8conv-1234",
            "workspacePaths": [os.path.join(self.tmp.name, "我的项目")],
            "modelName": "gemini-4-hydrogen-high",
        }
        raw_bytes = json.dumps(pre_payload, ensure_ascii=False).encode("utf-8")
        fake_in = io.TextIOWrapper(io.BytesIO(raw_bytes), encoding="gbk", errors="replace")
        fake_out = io.StringIO()
        with mock.patch.object(sys, "stdin", fake_in), mock.patch.object(sys, "stdout", fake_out):
            with mock.patch.object(hook_mod, "fetch_quota_best", return_value=({"source": "ls_rpc", "pools": {}}, 1)):
                hook_mod.main()

        active_path = os.path.join(self.paths.ACTIVE_DIR, "utf8conv-1234.json")
        self.assertTrue(os.path.isfile(active_path))
        with open(active_path, "r", encoding="utf-8") as f:
            rec = json.load(f)
        self.assertEqual(rec["workspace"], "我的项目")

    def test_cli_repair_mojibake(self):
        self._seed_sample_logs()
        bad_row = {
            "ts": time.time(),
            "startTs": time.time() - 5,
            "startIso": datetime.now().astimezone().isoformat(timespec="seconds"),
            "endIso": datetime.now().astimezone().isoformat(timespec="seconds"),
            "conversationId": "mojibake1",
            "workspace": "鎴戠殑椤圭洰",
            "workspacePath": "c:\\Users\\Admin\\Desktop\\鎴戠殑椤圭洰",
            "model": "gemini-4-hydrogen-high",
            "status": "ok",
            "tokens": {"input": 100, "cacheRead": 0, "output": 10, "total": 110, "billedSteps": 1},
            "pools": {},
        }
        with open(self.paths.LEDGER_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(bad_row, ensure_ascii=False) + "\n")

        with mock.patch.object(sys, "argv", ["agy-usage", "--repair-mojibake"]):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.agy_usage.main()
            rep_out = buf.getvalue()
        self.assertIn("鎴戠殑椤圭洰 -> 我的项目", rep_out)
        baks = [n for n in os.listdir(self.data_dir) if n.startswith("ledger.jsonl.bak.")]
        self.assertEqual(len(baks), 1)

        with mock.patch.object(sys, "argv", ["agy-usage", "--repair-mojibake"]):
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                self.agy_usage.main()
            self.assertIn("未检测到", buf2.getvalue())

    def test_live_unrecorded_overlay_and_partial_monitor_coverage(self):
        now_dt = datetime.now()
        base_dt = now_dt.replace(minute=0, second=10, microsecond=0)
        if (now_dt - base_dt).total_seconds() < 300.0:
            base_dt = base_dt - timedelta(hours=1)
        base_ts = base_dt.timestamp()
        t_early = base_ts - 7200.0
        gw_reset_iso = (now_dt + timedelta(days=5)).astimezone().isoformat(timespec="seconds")
        g5_reset_iso = (now_dt + timedelta(hours=3)).astimezone().isoformat(timespec="seconds")

        mon_rows = [
            {
                "ts": base_ts,
                "iso": datetime.fromtimestamp(base_ts).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 1.0,
                "localActive": 1,
                "changed": False,
                "g5": 4.0, "gw": 10.0, "c5": 0.0, "cw": 0.0,
                "events": [],
                "resets": {"g5": g5_reset_iso, "gw": gw_reset_iso, "c5": "", "cw": ""},
            },
            {
                "ts": base_ts + 120.0,
                "iso": datetime.fromtimestamp(base_ts + 120.0).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 0.0,
                "localActive": 3,
                "changed": True,
                "g5": 6.0, "gw": 10.5, "c5": 0.0, "cw": 0.0,
                "dg5": 2.0, "dgw": 0.5, "dc5": 0.0, "dcw": 0.0,
                "events": [],
                "resets": {"g5": g5_reset_iso, "gw": gw_reset_iso, "c5": "", "cw": ""},
            },
        ]
        with open(self.paths.MONITOR_LOG, "w", encoding="utf-8") as f:
            for mr in mon_rows:
                f.write(json.dumps(mr) + "\n")

        pre_turn = {
            "ts": t_early + 20.0,
            "startTs": t_early,
            "startIso": datetime.fromtimestamp(t_early).astimezone().isoformat(timespec="seconds"),
            "endIso": datetime.fromtimestamp(t_early + 20.0).astimezone().isoformat(timespec="seconds"),
            "conversationId": "pre00001",
            "workspace": "TestProj",
            "model": "gemini-4-neon-xhigh",
            "status": "ok",
            "invocations": 1,
            "tokens": {"input": 400000, "cacheRead": 0, "output": 0, "total": 400000, "billedSteps": 1},
            "tokenSteps": [{"step": 0, "model": "gemini-4-neon-xhigh", "in": 400000, "cache": 0, "out": 0}],
            "pools": {
                "gemini_5h": {"start": 0.0, "end": 0.8, "delta": 0.8, "reset": False, "resetsAt": g5_reset_iso},
                "gemini_weekly": {"start": 1.0, "end": 1.2, "delta": 0.2, "reset": False, "resetsAt": gw_reset_iso},
            },
        }
        with open(self.paths.LEDGER_PATH, "w", encoding="utf-8") as f:
            f.write(json.dumps(pre_turn) + "\n")

        live_cid = "live9999-aaaa-4bbb-8ccc-ddddeeeeffff"
        brain_tmp = os.path.join(self.tmp.name, "brain")
        live_dir = os.path.join(brain_tmp, live_cid, ".system_generated", "logs")
        os.makedirs(live_dir, exist_ok=True)
        tp = os.path.join(live_dir, "transcript.jsonl")
        live_step_ts = base_ts + 90.0
        step_at = datetime.fromtimestamp(live_step_ts).astimezone().isoformat(timespec="seconds")
        with open(tp, "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "step_index": 5,
                "type": "PLANNER_RESPONSE",
                "created_at": step_at,
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 1000000,
                "cache_read_tokens": 0,
                "output_tokens": 0,
            }) + "\n")

        with open(self.paths.LEDGER_PATH, "rb") as f:
            ledger_before = f.read()
        with mock.patch.object(self.agy_usage, "BRAIN_DIR", brain_tmp):
            self.dashboard_data._clear_caches()
            payload = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)

        with open(self.paths.LEDGER_PATH, "rb") as f:
            self.assertEqual(f.read(), ledger_before)
        neon_m = next(m for m in payload["models"] if m["model"] == "gemini-4-neon-xhigh")
        self.assertAlmostEqual(neon_m["rateWeekly"], 0.5, places=4)

        rec_wk = payload["reconciliation"]["week"]
        self.assertTrue(rec_wk["coveragePartial"])
        gem_wk = rec_wk["gemini"]
        self.assertAlmostEqual(gem_wk["poolTotal"], 0.5, places=4)
        self.assertAlmostEqual(gem_wk["localEst"], 0.5, places=4)
        self.assertAlmostEqual(gem_wk["externalTotal"], 0.0, places=4)

        hr_key = datetime.fromtimestamp(live_step_ts).strftime("%Y-%m-%d %H")
        b_match = next(b for b in payload["monitor"]["buckets"] if b["key"] == hr_key)
        self.assertAlmostEqual(b_match["gwLocal"], 0.5, places=4)
        self.assertAlmostEqual(b_match["gwExtOnline"], 0.0, places=4)
        self.assertEqual(payload["liveOverlay"]["steps"], 1)
        self.assertAlmostEqual(payload["liveOverlay"]["estGw"], 0.5, places=4)

        # Rollback scenario: same step_index=5 with distinct created_at must still show separately,
        # and settling step 5 with matching (step, at) must produce zero double-counting.
        settled_turn = {
            "ts": live_step_ts + 5.0,
            "startTs": live_step_ts - 5.0,
            "startIso": datetime.fromtimestamp(live_step_ts - 5.0).astimezone().isoformat(timespec="seconds"),
            "endIso": datetime.fromtimestamp(live_step_ts + 5.0).astimezone().isoformat(timespec="seconds"),
            "conversationId": live_cid[:8],
            "conversationUuid": live_cid,
            "workspace": "TestProj",
            "model": "gemini-4-neon-xhigh",
            "status": "ok",
            "invocations": 1,
            "tokens": {"input": 1000000, "cacheRead": 0, "output": 0, "total": 1000000, "billedSteps": 1},
            "tokenSteps": [{"step": 5, "at": step_at, "model": "gemini-4-neon-xhigh", "in": 1000000, "cache": 0, "out": 0}],
            "pools": {
                "gemini_5h": {"start": 4.0, "end": 6.0, "delta": 2.0, "reset": False, "resetsAt": g5_reset_iso},
                "gemini_weekly": {"start": 10.0, "end": 10.5, "delta": 0.5, "reset": False, "resetsAt": gw_reset_iso},
            },
        }
        with open(self.paths.LEDGER_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(settled_turn) + "\n")

        with mock.patch.object(self.agy_usage, "BRAIN_DIR", brain_tmp):
            self.dashboard_data._clear_caches()
            payload2 = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
        self.assertEqual(payload2["liveOverlay"]["steps"], 0)
        self.assertAlmostEqual(payload2["reconciliation"]["week"]["gemini"]["localEst"], 0.5, places=4)
        self.assertAlmostEqual(payload2["reconciliation"]["week"]["gemini"]["externalTotal"], 0.0, places=4)
        self.assertIn("recWk.coveragePartial", self.dashboard_ui.DASHBOARD_HTML)
        self.assertIn("useMonSpan", self.dashboard_ui.DASHBOARD_HTML)

    def test_prereservation_continuity_across_5h_reset_and_offline_guard(self):
        base_ts = 1795850000.0
        r5_old = "2099-01-01T10:00:00Z"
        r5_new = "2099-01-01T15:00:00Z"
        rw = "2099-01-07T07:00:00Z"

        def _iso(ts_val):
            return datetime.fromtimestamp(ts_val).astimezone().isoformat(timespec="seconds")

        def _row(dt_sec, g5, gw, r5, ev=None, act=1, idle=5.0):
            return {
                "ts": base_ts + dt_sec,
                "iso": _iso(base_ts + dt_sec),
                "ok": True,
                "idleSec": idle,
                "localActive": act,
                "g5": g5,
                "gw": gw,
                "c5": 0.0,
                "cw": 0.0,
                "events": list(ev or []),
                "resets": {"g5": r5, "gw": rw, "c5": "", "cw": ""},
            }

        since_dt = datetime.fromtimestamp(base_ts - 60.0)

        # 1. Unsettled pre-reservation + partial rollback crossing an online reset:g5 must NOT leak to external
        rows_pending = [
            _row(0.0, 2.0, 10.00, r5_old),
            _row(60.0, 3.0, 11.00, r5_old),
            _row(120.0, 3.0, 10.75, r5_old, ev=["rollback:gw(-0.2500%)"]),
            _row(180.0, 0.0, 10.75, r5_new, ev=["reset:g5"]),
            _row(240.0, 0.0, 10.75, r5_new),
        ]
        rec_p = self.agy_usage.reconcile_shared_pools(
            [], rows_pending, {}, since_dt, five_h_to_weekly=0.25, rate_preset="ultra_5x"
        )["gemini"]
        self.assertGreater(rec_p["pendingPreReservation"], 0.7)
        self.assertAlmostEqual(rec_p["externalTotal"], 0.0, places=3)

        # 2. Genuine external 4:1 spend after online reset:g5 alongside pending pre-reservation is preserved
        rows_with_ext = [
            _row(0.0, 2.0, 10.00, r5_old),
            _row(60.0, 3.0, 11.00, r5_old),
            _row(120.0, 0.0, 11.00, r5_new, ev=["reset:g5"]),
            _row(180.0, 2.0, 11.50, r5_new, act=0, idle=300.0),
            _row(240.0, 2.0, 11.50, r5_new, act=0, idle=360.0),
        ]
        rec_e = self.agy_usage.reconcile_shared_pools(
            [], rows_with_ext, {}, since_dt, five_h_to_weekly=0.25, rate_preset="ultra_5x"
        )["gemini"]
        self.assertAlmostEqual(rec_e["pendingPreReservation"], 1.0, places=3)
        self.assertAlmostEqual(rec_e["externalTotal"], 0.50, delta=0.05)

        # 3. Offline sleep gap (>300s) across reset:g5 must break continuity and keep external spend intact
        rows_offline = [
            _row(0.0, 2.0, 10.00, r5_old, act=0, idle=200.0),
            _row(60.0, 2.0, 10.00, r5_old, act=0, idle=260.0),
            _row(1860.0, 0.0, 11.20, r5_new, ev=["reset:g5"], act=0, idle=1800.0),
            _row(1920.0, 0.0, 11.20, r5_new, act=0, idle=1860.0),
        ]
        rec_off = self.agy_usage.reconcile_shared_pools(
            [], rows_offline, {}, since_dt, five_h_to_weekly=0.25, rate_preset="ultra_5x"
        )["gemini"]
        self.assertAlmostEqual(rec_off["pendingPreReservation"], 0.0, places=4)
        self.assertAlmostEqual(rec_off["externalTotal"], 1.20, places=3)

        # 4. Pass 1.5 pairs +1.0% open before online reset:g5 with exact -1.0% TTL refund after reset:g5
        rows_pair = [
            _row(0.0, 0.0, 10.00, r5_old),
            _row(60.0, 1.80, 11.20, r5_old),
            _row(120.0, 0.0, 11.20, r5_new, ev=["reset:g5"]),
            _row(180.0, 0.40, 11.30, r5_new),
            _row(240.0, 0.40, 10.30, r5_new, ev=["rollback:gw(-1.0000%)"]),
        ]
        tl = self.agy_monitor.clean_monitor_timeline(rows_pair, five_h_to_weekly=0.25)
        self.assertTrue(tl[1]["preres_paired"])
        self.assertAlmostEqual(tl[1]["dgw"], 0.20, places=4)
        self.assertAlmostEqual(tl[1]["g5"], 1.80, places=4)
        self.assertAlmostEqual(tl[3]["dgw"], 0.10, places=4)
        self.assertAlmostEqual(tl[4]["gw"], 10.30, places=4)
        self.assertAlmostEqual(tl[4]["dgw"], 0.0, places=4)

    def _seed_session_telemetry_fixture(self):
        self._seed_sample_logs()
        now_ts = time.time()
        iso_recent = datetime.fromtimestamp(now_ts - 600).astimezone().isoformat(timespec="seconds")
        iso_recent2 = datetime.fromtimestamp(now_ts - 500).astimezone().isoformat(timespec="seconds")
        iso_old = datetime.fromtimestamp(now_ts - 15 * 86400).astimezone().isoformat(timespec="seconds")

        os.makedirs(self.projects_dir, exist_ok=True)
        os.makedirs(self.annotations_dir, exist_ok=True)

        proj_demo_id = "ae3ba346-d261-4c06-a06c-f9a68a5ad8a9"
        with open(os.path.join(self.projects_dir, f"{proj_demo_id}.json"), "w", encoding="utf-8") as f:
            json.dump(
                {
                    "id": proj_demo_id,
                    "name": "我的项目",
                    "projectResources": {
                        "resources": [
                            {
                                "gitFolder": {
                                    "folderUri": "file:///c%3A/Users/Demo/Projects/%E6%88%91%E7%9A%84%E9%A1%B9%E7%9B%AE",
                                    "defaultBranch": "master",
                                }
                            }
                        ]
                    },
                },
                f,
                ensure_ascii=False,
            )

        root_id = "11111111-1111-4111-8111-111111111111"
        sub_db_id = "22222222-2222-4222-8222-222222222222"
        sub_chain_id = "33333333-3333-4333-8333-333333333333"
        sub_l2_id = "44444444-4444-4444-8444-444444444444"
        bg_orphan_id = "55555555-5555-4555-8555-555555555555"

        with open(os.path.join(self.annotations_dir, f"{root_id}.pbtxt"), "w", encoding="utf-8") as f:
            f.write('title:"示例核心任务"  pinned:true\n')

        conn = sqlite3.connect(self.conv_db_path)
        conn.execute(
            """CREATE TABLE conversation_summaries (
                conversation_id text PRIMARY KEY,
                title text NOT NULL DEFAULT "",
                preview text NOT NULL DEFAULT "",
                step_count integer NOT NULL DEFAULT 0,
                last_modified_time datetime NOT NULL,
                workspace_uris text NOT NULL,
                status text NOT NULL DEFAULT "",
                project_id text NOT NULL DEFAULT "",
                agent_name text NOT NULL DEFAULT "",
                parent_conversation_id text NOT NULL DEFAULT "",
                nesting_depth integer NOT NULL DEFAULT 0,
                last_user_input_time datetime NOT NULL
            )"""
        )
        conn.execute(
            "CREATE TABLE conversation_parents (conversation_id TEXT PRIMARY KEY, parent_id TEXT NOT NULL) WITHOUT ROWID"
        )
        rows_db = [
            (root_id, "示例旧标题", "", 5, iso_recent, "", "", proj_demo_id, "", "", 0, iso_recent),
            (sub_db_id, "Sub Research", "", 3, iso_recent2, "", "", proj_demo_id, "research", root_id, 1, iso_recent2),
            (sub_chain_id, "", "", 2, iso_recent2, "", "", proj_demo_id, "browser", "", 0, iso_recent2),
            (sub_l2_id, "Depth2 Worker", "", 1, iso_recent2, "", "", proj_demo_id, "translator", "", 2, iso_recent2),
            (bg_orphan_id, "", "", 2, iso_recent, "", "", proj_demo_id, "self", "", 0, iso_recent),
        ]
        conn.executemany("INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows_db)
        conn.execute("INSERT INTO conversation_parents VALUES (?,?)", (sub_l2_id, sub_db_id))
        conn.commit()
        conn.close()

        def _write_tr(cid, steps_list):
            tdir = os.path.join(self.brain_dir, cid, ".system_generated", "logs")
            os.makedirs(tdir, exist_ok=True)
            tp = os.path.join(tdir, "transcript.jsonl")
            with open(tp, "w", encoding="utf-8") as f:
                for st in steps_list:
                    f.write(json.dumps(st, ensure_ascii=False) + "\n")
            return tp

        _write_tr(
            root_id,
            [
                {"step_index": 0, "type": "USER_INPUT", "created_at": iso_old, "content": "<USER_REQUEST>\n老对话\n</USER_REQUEST>"},
                {"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": iso_old, "model": "gemini-4-hydrogen-high", "input_tokens": 90000, "cache_read_tokens": 0, "output_tokens": 1000},
                {"step_index": 2, "type": "PLANNER_RESPONSE", "created_at": iso_recent, "model": "gemini-4-hydrogen-high", "input_tokens": 100000, "cache_read_tokens": 200000, "output_tokens": 2000, "tool_calls": [{"name": "read_file"}, {"name": "call_mcp_tool", "args": {"ServerName": '"local-html-opener"', "ToolName": '"open_local_html"'}}]},
                {"step_index": 3, "type": "CHECKPOINT", "created_at": iso_recent2, "input_tokens": 5000, "cache_read_tokens": 50000, "output_tokens": 500},
                {"step_index": 4, "type": "GENERIC", "created_at": iso_recent2, "content": f'Created the following subagent:\n{{"conversationId": "{sub_chain_id}"}}'},
            ],
        )
        _write_tr(
            sub_db_id,
            [
                {"step_index": 0, "type": "PLANNER_RESPONSE", "created_at": iso_recent2, "model": "gemini-4-hydrogen-high", "input_tokens": 80000, "cache_read_tokens": 100000, "output_tokens": 3000, "tool_calls": [{"name": "run_command"}, {"name": "search_web"}]},
                {"step_index": 1, "type": "ERROR_MESSAGE", "created_at": iso_recent2, "error": "EOF"},
            ],
        )
        _write_tr(
            sub_chain_id,
            [
                {"step_index": 0, "type": "PLANNER_RESPONSE", "created_at": iso_recent2, "model": "gemini-4-neon-xhigh", "input_tokens": 50000, "cache_read_tokens": 40000, "output_tokens": 1000, "tool_calls": [{"name": "read_file"}]},
            ],
        )
        _write_tr(
            sub_l2_id,
            [
                {"step_index": 0, "type": "PLANNER_RESPONSE", "created_at": iso_recent2, "model": "gemini-4-hydrogen-high", "input_tokens": 20000, "cache_read_tokens": 0, "output_tokens": 500, "tool_calls": [{"name": "write_file"}]},
            ],
        )
        tr_bg = _write_tr(
            bg_orphan_id,
            [
                {"step_index": 0, "type": "USER_INPUT", "created_at": iso_recent, "content": "<USER_REQUEST>\n执行后台切片任务\n</USER_REQUEST>"},
                {"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": iso_recent, "model": "gemini-4-hydrogen-high", "input_tokens": 30000, "cache_read_tokens": 10000, "output_tokens": 500, "tool_calls": [{"name": "run_command"}]},
            ],
        )
        return {
            "root_id": root_id,
            "sub_db_id": sub_db_id,
            "sub_chain_id": sub_chain_id,
            "sub_l2_id": sub_l2_id,
            "bg_orphan_id": bg_orphan_id,
            "tr_bg": tr_bg,
            "iso_recent": iso_recent,
        }

    def test_session_telemetry_tree_cache_and_non_interference(self):
        ids = self._seed_session_telemetry_fixture()
        self.dashboard_data._clear_caches()

        def _sha(p):
            with open(p, "rb") as f:
                return hashlib.sha256(f.read()).hexdigest()

        mon_hash_before = _sha(self.paths.MONITOR_LOG)
        led_hash_before = _sha(self.paths.LEDGER_PATH)
        dash_before = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)

        ov1 = self.session_telemetry.build_sessions_overview(window="7d", group_orphans=True)
        self.assertEqual(ov1["cacheStats"]["reparsed"], 5)
        self.assertTrue(os.path.isfile(self.paths.SESSION_CACHE_PATH))

        # Second call hits cache with zero reparsing
        ov2 = self.session_telemetry.build_sessions_overview(window="7d", group_orphans=True)
        self.assertEqual(ov2["cacheStats"]["reparsed"], 0)
        self.assertEqual(ov2["summary"]["rootSessions"], 1)
        self.assertEqual(ov2["summary"]["subagentNodes"], 4)

        root_item = next(s for s in ov2["sessions"] if s["id"] == ids["root_id"])
        self.assertEqual(root_item["projectName"], "我的项目")
        self.assertEqual(root_item["title"], "示例旧标题")
        # 7d window excludes step 0/1 (`iso_old`); root has steps 2+3=2, sub_db=2(step0+error), sub_chain=1, sub_l2=1 -> tree steps=6
        self.assertEqual(root_item["tree"]["steps"], 6)
        self.assertGreater(root_item["tree"]["subagentSharePct"], 0.0)
        child_ids = {c["id"]: c for c in root_item["children"]}
        self.assertIn(ids["sub_db_id"], child_ids)
        self.assertIn(ids["sub_chain_id"], child_ids)
        self.assertEqual(child_ids[ids["sub_chain_id"]]["linkSource"], "transcript")
        l2_children = [c["id"] for c in child_ids[ids["sub_db_id"]]["children"]]
        self.assertIn(ids["sub_l2_id"], l2_children)

        # Synthetic background group holds unparented self agent
        bg_groups = [s for s in ov2["sessions"] if s["isSyntheticGroup"]]
        self.assertEqual(len(bg_groups), 1)
        self.assertEqual(bg_groups[0]["children"][0]["id"], ids["bg_orphan_id"])

        # Read-only session_telemetry calls must not alter dashboard payloads
        dash_before_tr_append = self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
        self.assertEqual(dash_before["periods"], dash_before_tr_append["periods"])
        self.assertEqual(dash_before["reconciliation"], dash_before_tr_append["reconciliation"])
        self.assertEqual(dash_before["models"], dash_before_tr_append["models"])

        # Cache invalidation when transcript file changes
        time.sleep(0.02)
        with open(ids["tr_bg"], "a", encoding="utf-8") as f:
            f.write(json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "created_at": ids["iso_recent"], "model": "gemini-4-hydrogen-high", "input_tokens": 5000, "cache_read_tokens": 0, "output_tokens": 200}) + "\n")
        ov3 = self.session_telemetry.build_sessions_overview(window="7d", group_orphans=True)
        self.assertEqual(ov3["cacheStats"]["reparsed"], 1)

        # Detail view validates model breakdown, context health, MCP tool extraction & expensive steps
        det = self.session_telemetry.build_session_detail(ids["root_id"][:8], window="7d", top_steps=5, top_tools=10)
        self.assertTrue(det["ok"])
        self.assertEqual(det["contextHealth"]["compactions"], 1)
        self.assertEqual(det["contextHealth"]["errorSteps"], 1)
        tool_names = {t["tool"] for t in det["tools"]}
        self.assertIn("mcp:local-html-opener.open_local_html", tool_names)
        self.assertIn("read_file", tool_names)
        self.assertEqual(det["models"][0]["model"], "gemini-4-hydrogen-high")

        # Strict non-interference checks on disk files
        self.assertEqual(_sha(self.paths.MONITOR_LOG), mon_hash_before)
        self.assertEqual(_sha(self.paths.LEDGER_PATH), led_hash_before)

    def test_sidecar_sessions_endpoints_and_action_fallback(self):
        ids = self._seed_session_telemetry_fixture()
        self.sidecar_daemon.STATE.ui_token = "test-ui-tok-123"
        server = self.sidecar_daemon.ReusableThreadingHTTPServer(("127.0.0.1", 0), self.sidecar_daemon.SidecarRequestHandler)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        th.start()
        try:
            def _post(path, body, tok="test-ui-tok-123"):
                headers = {"Content-Type": "application/json"}
                if tok:
                    headers["x-sidecar-token"] = tok
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}{path}",
                    data=json.dumps(body).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8"))

            with self.assertRaises(urllib.error.HTTPError) as ctx:
                _post("/api/sessions", {"window": "7d"}, tok="wrong")
            self.assertEqual(ctx.exception.code, 401)
            ctx.exception.close()

            code, ov = _post("/api/sessions", {"window": "7d"})
            self.assertEqual(code, 200)
            self.assertTrue(ov["ok"])
            self.assertGreaterEqual(len(ov["sessions"]), 1)

            code_d, det = _post("/api/session_detail", {"id": ids["root_id"], "window": "all"})
            self.assertEqual(code_d, 200)
            self.assertTrue(det["ok"])

            # Hot-reload action fallback routes
            code_a, ov_a = _post("/api/action", {"action": "sessions_overview", "window": "7d"})
            self.assertEqual(code_a, 200)
            self.assertTrue(ov_a["ok"])
        finally:
            server.shutdown()
            server.server_close()
            self.sidecar_daemon.STATE.ui_token = ""

    def test_cli_sessions(self):
        ids = self._seed_session_telemetry_fixture()
        with mock.patch.object(sys, "argv", ["agy-usage", "--sessions", "--days", "7"]):
            buf3 = io.StringIO()
            with redirect_stdout(buf3):
                self.agy_usage.main()
            s_out = buf3.getvalue()
        self.assertIn("精细透视", s_out)
        self.assertIn("我的项目", s_out)

        with mock.patch.object(sys, "argv", ["agy-usage", "--session", ids["root_id"][:8]]):
            buf4 = io.StringIO()
            with redirect_stdout(buf4):
                self.agy_usage.main()
            d_out = buf4.getvalue()
        self.assertIn("会话精细剖析", d_out)
        self.assertIn("Sub Research", d_out)

    def test_coverage_partial_ignores_overnight_sleep_with_prior_baseline(self):
        now_dt = datetime.now()
        today_dt = now_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        if (now_dt - today_dt).total_seconds() < 900.0:
            # Skip sleep-boundary check right at midnight; test using a synthetic since_dt
            since_dt = now_dt - timedelta(hours=2)
        else:
            since_dt = today_dt

        since_ts = since_dt.timestamp()
        t_prior = since_ts - 3600.0
        t_wake = since_ts + 600.0
        gw_reset_iso = (now_dt + timedelta(days=5)).astimezone().isoformat(timespec="seconds")
        g5_reset_iso = (now_dt + timedelta(hours=3)).astimezone().isoformat(timespec="seconds")

        mon_rows = [
            {
                "ts": t_prior,
                "iso": datetime.fromtimestamp(t_prior).astimezone().isoformat(timespec="seconds"),
                "ok": True, "idleSec": 10.0, "localActive": 0, "changed": False,
                "g5": 0.0, "gw": 10.0, "c5": 0.0, "cw": 0.0, "events": [],
                "resets": {"g5": g5_reset_iso, "gw": gw_reset_iso, "c5": "", "cw": ""},
            },
            {
                "ts": t_wake,
                "iso": datetime.fromtimestamp(t_wake).astimezone().isoformat(timespec="seconds"),
                "ok": True, "idleSec": 0.0, "localActive": 1, "changed": True,
                "g5": 2.0, "gw": 10.5, "c5": 0.0, "cw": 0.0, "events": [],
                "resets": {"g5": g5_reset_iso, "gw": gw_reset_iso, "c5": "", "cw": ""},
            },
        ]
        # Turn finished after since_dt but BEFORE t_wake
        turn_ts = since_ts + 300.0
        ledger_rows = [
            {
                "ts": turn_ts,
                "startTs": turn_ts - 20.0,
                "startIso": datetime.fromtimestamp(turn_ts - 20.0).astimezone().isoformat(timespec="seconds"),
                "endIso": datetime.fromtimestamp(turn_ts).astimezone().isoformat(timespec="seconds"),
                "conversationId": "wake0001",
                "workspace": "ProjSleep",
                "model": "gemini-4-neon-xhigh",
                "status": "ok",
                "invocations": 1,
                "tokens": {"input": 1000000, "cacheRead": 0, "output": 0, "total": 1000000, "billedSteps": 1},
                "tokenSteps": [{"step": 0, "model": "gemini-4-neon-xhigh", "in": 1000000, "cache": 0, "out": 0}],
                "pools": {
                    "gemini_5h": {"start": 0.0, "end": 2.0, "delta": 2.0, "reset": False, "resetsAt": g5_reset_iso},
                    "gemini_weekly": {"start": 10.0, "end": 10.5, "delta": 0.5, "reset": False, "resetsAt": gw_reset_iso},
                },
            }
        ]
        rec = self.agy_usage.reconcile_shared_pools(
            ledger_rows, mon_rows, {"gemini-4-neon-xhigh": 0.5}, since_dt, five_h_to_weekly=0.25
        )
        self.assertFalse(rec["coveragePartial"])
        self.assertAlmostEqual(rec["gemini"]["poolTotal"], 0.5, places=4)
        self.assertAlmostEqual(rec["gemini"]["localEst"], 0.5, places=4)
        self.assertAlmostEqual(rec["gemini"]["externalTotal"], 0.0, places=4)

    def test_session_telemetry_step_index_rollback_and_corrupt_cache_rebuild(self):
        self._seed_sample_logs()
        now_ts = time.time()
        at1 = datetime.fromtimestamp(now_ts - 120).astimezone().isoformat(timespec="seconds")
        at2 = datetime.fromtimestamp(now_ts - 60).astimezone().isoformat(timespec="seconds")

        root_cid = "aaaa1111-1111-4111-8111-111111111111"
        child_cid = "bbbb2222-2222-4222-8222-222222222222"
        for cid, steps in (
            (
                root_cid,
                [
                    {"step_index": 0, "type": "USER_INPUT", "created_at": at1, "content": "<USER_REQUEST>\nRollback root\n</USER_REQUEST>"},
                    {"step_index": 1, "type": "GENERIC", "created_at": at1, "content": f'Created the following subagent:\n{{"conversationId": "{child_cid}"}}'},
                ],
            ),
            (
                child_cid,
                [
                    {"step_index": 5, "type": "PLANNER_RESPONSE", "created_at": at1, "model": "gemini-4-carbon-high", "input_tokens": 100000, "cache_read_tokens": 0, "output_tokens": 0},
                    {"step_index": 5, "type": "PLANNER_RESPONSE", "created_at": at2, "model": "gemini-4-carbon-high", "input_tokens": 200000, "cache_read_tokens": 0, "output_tokens": 0},
                ],
            ),
        ):
            tdir = os.path.join(self.brain_dir, cid, ".system_generated", "logs")
            os.makedirs(tdir, exist_ok=True)
            with open(os.path.join(tdir, "transcript.jsonl"), "w", encoding="utf-8") as f:
                for st in steps:
                    f.write(json.dumps(st) + "\n")

        # Write a corrupted cache missing "" at models[0]
        with open(self.paths.SESSION_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump({"version": self.session_telemetry.CACHE_VERSION, "models": ["wrong-model"], "tools": [], "entries": {}}, f)

        self.agy_usage.set_rate_preset("ultra_5x")
        self.dashboard_data._clear_caches()
        ov = self.session_telemetry.build_sessions_overview(window="7d", group_orphans=True)
        root_item = next(s for s in ov["sessions"] if s["id"] == root_cid)
        # Child had two rolled-back step_index=5 entries (100k + 200k = 300k), not overwritten
        self.assertEqual(root_item["tree"]["steps"], 2)
        self.assertEqual(root_item["tree"]["totTok"], 300000)
        self.assertEqual(root_item["mainModel"], "gemini-4-carbon-high")
        # Root has 0 self steps; child uses preset -> tree rateQuality must be 'preset'
        self.assertEqual(root_item["tree"]["rateQuality"], "preset")

    def test_shared_l1_calibration_cache_reuse_between_dashboard_and_sessions(self):
        self._seed_session_telemetry_fixture()
        self.dashboard_data._clear_caches()

        orig_clean = self.agy_monitor.clean_monitor_timeline
        orig_cal = self.agy_usage.calibrate_weekly_model_rates
        with mock.patch.object(self.agy_monitor, "clean_monitor_timeline", wraps=orig_clean) as spy_clean, \
             mock.patch.object(self.agy_usage, "calibrate_weekly_model_rates", wraps=orig_cal) as spy_cal:
            self.dashboard_data.build_dashboard_payload(window="24h", recent_n=10, live=False)
            self.session_telemetry.build_sessions_overview(window="week")
            self.session_telemetry.build_session_detail("11111111", window="all")
            self.assertEqual(spy_clean.call_count, 1)
            self.assertEqual(spy_cal.call_count, 1)

            # Explicit cache clear invalidates shared L1 cache
            self.dashboard_data._clear_caches()
            self.session_telemetry.build_sessions_overview(window="week")
            self.assertEqual(spy_clean.call_count, 2)
            self.assertEqual(spy_cal.call_count, 2)

    def test_dashboard_ui_sessions_i18n_and_opt_proj_all_safety(self):
        import re
        import dashboard_ui

        html = dashboard_ui.DASHBOARD_HTML
        m_i18n = re.search(
            r"'zh-CN':\s*\{(.*?)\n      \},\s*\n      'en':\s*\{(.*?)\n      \},",
            html,
            re.S,
        )
        self.assertIsNotNone(m_i18n)
        zh_block, en_block = m_i18n.group(1), m_i18n.group(2)
        zh_keys = set(re.findall(r"^\s+([a-zA-Z0-9_]+):", zh_block, re.M))
        en_keys = set(re.findall(r"^\s+([a-zA-Z0-9_]+):", en_block, re.M))
        self.assertEqual(zh_keys, en_keys)
        self.assertIn("sessBgGroupTitle", en_keys)
        self.assertFalse(re.search(r"[\u4e00-\u9fff]", en_block))

        self.assertIn('id="optProjAll"', html)
        self.assertIn('<option value="" id="optProjAll">${esc(t.optProjAll)}', html)
        self.assertIn("const optProjAll = document.getElementById('optProjAll');", html)
        self.assertIn("if (optProjAll) optProjAll.textContent = t.optProjAll;", html)
        self.assertIn("s.isSyntheticGroup ? t.sessBgGroupTitle(fmtProjName(s.projectName)) : s.title", html)

        # Orange Claude/GPT trend palette, weekly-only statistics, unified ranges & model rates table
        self.assertIn("--um-cg: #ea580c;", html)
        self.assertIn("--um-cg: #fb923c;", html)
        self.assertNotIn('id="thChgG5"', html)
        self.assertNotIn('id="dotG5"', html)
        self.assertNotIn('id="btnWinToday"', html)
        self.assertNotIn('id="btnSwinToday"', html)
        self.assertNotIn('id="btnWin30d"', html)
        self.assertNotIn('id="btnMonPrev"', html)
        for token in (
            'id="btnWin24h"', 'id="btnWin7d"', 'id="btnWinCustom"', 'id="monDateStart"', 'id="monDateEnd"',
            'id="ledgerWinGroup"', 'id="btnLwin24h"', 'id="btnLwin7d"', 'id="btnLwinCustom"', 'id="ledDateStart"', 'id="ledDateEnd"',
            'id="btnSwin24h"', 'id="btnSwin7d"', 'id="btnSwinCustom"', 'id="sessDateStart"', 'id="sessDateEnd"',
            'id="secRatesTitle"', 'id="thRateIn"', 'id="thRateCache"', 'id="thRateOut"', 'id="ratesBody"', 'buildGroupedModelRates', 'splitModelTier',
        ):
            self.assertIn(token, html)

        html_ids = set(re.findall(r"""id=["']([^"']+)["']""", html))
        m_apply = re.search(r"function applyStaticI18n\(\)\s*\{(.*?)\n    \}", html, re.S)
        self.assertIsNotNone(m_apply)
        called_ids = re.findall(r"""getElementById\(["']([^"']+)["']\)""", m_apply.group(1))
        self.assertTrue(len(called_ids) > 0)
        for cid in called_ids:
            self.assertIn(cid, html_ids)

    def test_unified_ranges_historical_stepping_ledger_slicing_and_model_rates(self):
        now_dt = datetime.now().replace(microsecond=0)
        old_dt = now_dt - timedelta(days=12)
        recent_dt = now_dt - timedelta(hours=3)
        resets_ok = {"g5": "2099-01-01T18:00:00Z", "gw": "2099-01-07T07:00:00Z", "c5": "", "cw": ""}

        mon_rows = [
            {
                "ts": old_dt.timestamp(),
                "iso": old_dt.astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 10.0,
                "localActive": 1,
                "g5": 0.0,
                "gw": 1.0,
                "c5": 0.0,
                "cw": 0.0,
                "events": [],
                "resets": resets_ok,
            },
            {
                "ts": old_dt.timestamp() + 120.0,
                "iso": (old_dt + timedelta(seconds=120)).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 10.0,
                "localActive": 1,
                "g5": 2.0,
                "gw": 1.5,
                "c5": 0.0,
                "cw": 0.0,
                "events": [],
                "resets": resets_ok,
            },
            {
                "ts": recent_dt.timestamp(),
                "iso": recent_dt.astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 10.0,
                "localActive": 1,
                "g5": 0.0,
                "gw": 2.0,
                "c5": 0.0,
                "cw": 0.0,
                "events": [],
                "resets": resets_ok,
            },
            {
                "ts": recent_dt.timestamp() + 120.0,
                "iso": (recent_dt + timedelta(seconds=120)).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 10.0,
                "localActive": 1,
                "g5": 1.0,
                "gw": 2.25,
                "c5": 0.0,
                "cw": 0.0,
                "events": [],
                "resets": resets_ok,
            },
        ]
        with open(self.paths.MONITOR_LOG, "w", encoding="utf-8") as f:
            for row in mon_rows:
                f.write(json.dumps(row) + "\n")

        ledger_rows = [
            {
                "ts": old_dt.timestamp() + 120.0,
                "startTs": old_dt.timestamp(),
                "startIso": old_dt.astimezone().isoformat(timespec="seconds"),
                "endIso": (old_dt + timedelta(seconds=120)).astimezone().isoformat(timespec="seconds"),
                "durationSec": 120.0,
                "conversationId": "conv_old_1",
                "workspace": "OldProj",
                "model": "gemini-4-neon-medium",
                "invocations": 1,
                "status": "ok",
                "pools": {
                    "gemini_5h": {"start": 0.0, "end": 2.0, "delta": 2.0, "reset": False, "resetsAt": resets_ok["g5"]},
                    "gemini_weekly": {"start": 1.0, "end": 1.5, "delta": 0.5, "reset": False, "resetsAt": resets_ok["gw"]},
                },
                "tokens": {"input": 1000000, "cacheRead": 0, "output": 0, "total": 1000000, "billedSteps": 1},
                "tokenSteps": [{"step": 1, "in": 1000000, "cache": 0, "out": 0, "model": "gemini-4-neon-medium"}],
            },
            {
                "ts": recent_dt.timestamp() + 120.0,
                "startTs": recent_dt.timestamp(),
                "startIso": recent_dt.astimezone().isoformat(timespec="seconds"),
                "endIso": (recent_dt + timedelta(seconds=120)).astimezone().isoformat(timespec="seconds"),
                "durationSec": 120.0,
                "conversationId": "conv_new_1",
                "workspace": "NewProj",
                "model": "gemini-4-hydrogen-medium",
                "invocations": 1,
                "status": "ok",
                "pools": {
                    "gemini_5h": {"start": 0.0, "end": 1.0, "delta": 1.0, "reset": False, "resetsAt": resets_ok["g5"]},
                    "gemini_weekly": {"start": 2.0, "end": 2.25, "delta": 0.25, "reset": False, "resetsAt": resets_ok["gw"]},
                },
                "tokens": {"input": 1000000, "cacheRead": 0, "output": 0, "total": 1000000, "billedSteps": 1},
                "tokenSteps": [{"step": 1, "in": 1000000, "cache": 0, "out": 0, "model": "gemini-4-hydrogen-medium"}],
            },
        ]
        with open(self.paths.LEDGER_PATH, "w", encoding="utf-8") as f:
            for row in ledger_rows:
                f.write(json.dumps(row) + "\n")
        self.dashboard_data._clear_caches()

        # 30d & all expose old monitor data; 24h ledger slice keeps only recent model while diagnostics.modelRates keeps all
        p_30d = self.dashboard_data.build_dashboard_payload(
            window="30d", recent_n=10, live=False, ledger_window="24h"
        )
        self.assertEqual(p_30d["monitor"]["window"], "30d")
        self.assertEqual(len(p_30d["monitor"]["series"]), 4)
        self.assertEqual(p_30d["ledgerWindow"], "24h")
        self.assertTrue(p_30d["ledgerRange"]["hasOlder"])
        self.assertEqual([m["model"] for m in p_30d["models"]], ["gemini-4-hydrogen-medium"])
        self.assertEqual(len(p_30d["recentTurns"]), 1)
        rate_models = {r["model"]: r for r in p_30d["diagnostics"]["modelRates"]}
        self.assertIn("gemini-4-neon-medium", rate_models)
        self.assertIn("gemini-4-hydrogen-medium", rate_models)
        self.assertAlmostEqual(rate_models["gemini-4-neon-medium"]["rateWeekly"], 0.5, places=3)
        self.assertAlmostEqual(rate_models["gemini-4-neon-medium"]["rateIn"], 0.5, places=3)
        self.assertAlmostEqual(rate_models["gemini-4-neon-medium"]["rateCache"], 0.025, places=4)
        self.assertAlmostEqual(rate_models["gemini-4-neon-medium"]["rateOut"], 2.5, places=3)
        self.assertAlmostEqual(rate_models["gemini-4-hydrogen-medium"]["rateWeekly"], 0.25, places=3)

        # Custom [since_ts, until_ts] selects only OldProj
        custom_start = (old_dt - timedelta(days=1)).timestamp()
        custom_end = (old_dt + timedelta(days=2)).timestamp()
        p_old = self.dashboard_data.build_dashboard_payload(
            window="custom",
            recent_n=10,
            live=False,
            since_ts=custom_start,
            until_ts=custom_end,
            ledger_window="custom",
            ledger_since_ts=custom_start,
            ledger_until_ts=custom_end,
        )
        self.assertEqual(p_old["monitor"]["window"], "custom")
        self.assertTrue(p_old["monitor"]["windowRange"]["shifted"])
        self.assertEqual(len(p_old["monitor"]["series"]), 2)
        self.assertEqual(p_old["ledgerWindow"], "custom")
        self.assertEqual([m["model"] for m in p_old["models"]], ["gemini-4-neon-medium"])

        # Session telemetry supports custom [since_ts, until_ts]
        self._seed_session_telemetry_fixture()
        self.dashboard_data._clear_caches()
        ov_custom = self.session_telemetry.build_sessions_overview(
            window="custom", since_ts=(now_dt - timedelta(days=30)).timestamp()
        )
        self.assertEqual(ov_custom["window"], "custom")
        self.assertGreaterEqual(ov_custom["summary"]["rootSessions"], 1)
        ov_past = self.session_telemetry.build_sessions_overview(
            window="custom",
            since_ts=(now_dt - timedelta(days=20)).timestamp(),
            until_ts=(now_dt - timedelta(days=5)).timestamp(),
        )
        self.assertTrue(ov_past["shifted"])
        # Only the 15-day-old fixture root falls inside [now-20d, now-5d]
        self.assertEqual(ov_past["summary"]["rootSessions"], 1)
        ov_empty = self.session_telemetry.build_sessions_overview(
            window="custom",
            since_ts=(now_dt - timedelta(days=4)).timestamp(),
            until_ts=(now_dt - timedelta(days=2)).timestamp(),
        )
        self.assertEqual(ov_empty["summary"]["rootSessions"], 0)

    def test_account_identity_derivation_and_email_masking(self):
        import urllib.request

        self.assertEqual(self.common.mask_email("alice.smith@example.com"), "al***h@example.com")
        self.assertEqual(self.common.mask_email("bob@example.com"), "b***@example.com")
        self.assertEqual(self.common.mask_email("a@example.com"), "*@example.com")
        self.assertEqual(self.common.mask_email("Jane Doe"), "Ja***")

        us_payload = {
            "userStatus": {
                "email": "Alice.Smith@example.com",
                "name": "Alice Smith",
                "userTier": {"id": "g1-pro-tier", "name": "Google AI Pro"},
                "planStatus": {"planInfo": {"teamsTier": "TEAMS_TIER_PRO", "planName": "Pro"}},
            }
        }
        ident = self.common.derive_account_identity(us_payload)
        self.assertTrue(ident["accountId"].startswith("acct_"))
        self.assertEqual(ident["accountLabel"], "Al***h@example.com")
        self.assertEqual(ident["plan"], "g1-pro-tier")
        self.assertEqual(ident["planName"], "Google AI Pro")
        self.assertNotIn("alice.smith@example.com", json.dumps(ident).lower())

        class _Resp:
            status = 200

            def __init__(self, obj):
                self._b = json.dumps(obj).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self._b

        def fake_urlopen(req, timeout=0):
            if "GetUserStatus" in req.full_url:
                return _Resp(us_payload)
            return _Resp(
                {
                    "response": {
                        "groups": [
                            {
                                "buckets": [
                                    {"bucketId": "gemini-weekly", "remainingFraction": 0.98, "resetTime": "2026-12-26T04:58:55Z"},
                                    {"bucketId": "gemini-5h", "remainingFraction": 0.92, "resetTime": "2026-12-19T09:58:55Z"},
                                ]
                            }
                        ]
                    }
                }
            )

        self.common.clear_user_status_cache()
        with mock.patch.object(urllib.request, "urlopen", side_effect=fake_urlopen):
            snap = self.common.fetch_ls_quota(ls_addr="127.0.0.1:9999", csrf_token="tok", timeout_sec=2.0)

        self.assertEqual(snap["accountId"], ident["accountId"])
        self.assertEqual(snap["accountLabel"], "Al***h@example.com")
        self.assertEqual(snap["plan"], "g1-pro-tier")
        self.assertEqual(snap["planName"], "Google AI Pro")

        reg_path = os.path.join(self.tmp.name, "accounts.json")
        self.common.record_account_seen(
            snap["accountId"],
            account_label=snap["accountLabel"],
            plan=snap["plan"],
            plan_name=snap["planName"],
            billing_mode="subscription",
            path=reg_path,
        )
        with open(reg_path, "r", encoding="utf-8") as rf:
            raw_reg = rf.read()
        self.assertNotIn("alice.smith@example.com", raw_reg.lower())
        self.assertNotIn("Alice Smith", raw_reg)
        reg = self.common.load_accounts_registry(path=reg_path)
        self.assertEqual(reg["lastActiveAccountId"], ident["accountId"])

    def test_multi_account_monitor_isolation_and_earlier_reset_no_stale_drop(self):
        aid_a = "acct_aaaaaaaaaaaa"
        aid_b = "acct_bbbbbbbbbbbb"
        base_ts = datetime(2026, 12, 19, 12, 0, 0).timestamp()

        snaps = [
            {
                "accountId": aid_a, "accountLabel": "aa***a@ex.com", "plan": "g1-ultra-tier", "planName": "Google AI Ultra",
                "billingMode": "subscription",
                "pools": {
                    "gemini_5h": {"usedPercent": 10.0, "resetsAt": "2026-12-19T10:00:00Z"},
                    "gemini_weekly": {"usedPercent": 86.0, "resetsAt": "2026-12-26T04:00:00Z"},
                    "claude_gpt_5h": {"usedPercent": 0.0, "resetsAt": ""},
                    "claude_gpt_weekly": {"usedPercent": 1.86, "resetsAt": "2026-12-25T10:00:00Z"},
                },
            },
            {
                # Account B has an EARLIER reset than Account A (12-19 vs 12-26) and cw=0
                "accountId": aid_b, "accountLabel": "bb***b@ex.com", "plan": "g1-pro-tier", "planName": "Google AI Pro",
                "billingMode": "subscription",
                "pools": {
                    "gemini_5h": {"usedPercent": 1.0, "resetsAt": "2026-12-19T08:00:00Z"},
                    "gemini_weekly": {"usedPercent": 0.5, "resetsAt": "2026-12-19T22:00:00Z"},
                    "claude_gpt_5h": {"usedPercent": 0.0, "resetsAt": ""},
                    "claude_gpt_weekly": {"usedPercent": 0.0, "resetsAt": ""},
                },
            },
            {
                "accountId": aid_b, "accountLabel": "bb***b@ex.com", "plan": "g1-pro-tier", "planName": "Google AI Pro",
                "billingMode": "subscription",
                "pools": {
                    "gemini_5h": {"usedPercent": 3.0, "resetsAt": "2026-12-19T08:00:00Z"},
                    "gemini_weekly": {"usedPercent": 1.0, "resetsAt": "2026-12-19T22:00:00Z"},
                    "claude_gpt_5h": {"usedPercent": 0.0, "resetsAt": ""},
                    "claude_gpt_weekly": {"usedPercent": 0.0, "resetsAt": ""},
                },
            },
            {
                # Switch back to Account A
                "accountId": aid_a, "accountLabel": "aa***a@ex.com", "plan": "g1-ultra-tier", "planName": "Google AI Ultra",
                "billingMode": "subscription",
                "pools": {
                    "gemini_5h": {"usedPercent": 12.0, "resetsAt": "2026-12-19T10:00:00Z"},
                    "gemini_weekly": {"usedPercent": 86.5, "resetsAt": "2026-12-26T04:00:00Z"},
                    "claude_gpt_5h": {"usedPercent": 0.0, "resetsAt": ""},
                    "claude_gpt_weekly": {"usedPercent": 1.86, "resetsAt": "2026-12-25T10:00:00Z"},
                },
            },
        ]
        recs = []
        for idx, sn in enumerate(snaps):
            with mock.patch.object(self.agy_monitor, "fetch_quota_best", return_value=(sn, 10)), mock.patch.object(
                time, "time", return_value=base_ts + idx * 60.0
            ):
                recs.append(self.agy_monitor.run_tick())

        self.assertEqual(recs[0]["accountId"], aid_a)
        self.assertNotIn("account_switch", recs[0]["events"])
        # Switch A -> B must emit account_switch, NOT stale_replica or rollback:cw
        self.assertIn("account_switch", recs[1]["events"])
        self.assertFalse(any("stale_replica" in e for e in recs[1]["events"]))
        self.assertFalse(any("rollback:cw" in e for e in recs[1]["events"]))
        self.assertAlmostEqual(recs[1]["dgw"], 0.0, places=5)
        # B tick 2 diffs strictly against B tick 1
        self.assertAlmostEqual(recs[2]["dgw"], 0.5, places=5)
        self.assertAlmostEqual(recs[2]["dg5"], 2.0, places=5)
        # Switch back B -> A diffs strictly against A tick 1
        self.assertIn("account_switch", recs[3]["events"])
        self.assertAlmostEqual(recs[3]["dgw"], 0.5, places=5)
        self.assertAlmostEqual(recs[3]["dg5"], 2.0, places=5)
        self.assertAlmostEqual(recs[3]["dcw"], 0.0, places=5)

        all_rows = self.agy_monitor.load_monitor_rows(self.paths.MONITOR_LOG)
        tl_all = self.agy_monitor.clean_monitor_timeline(all_rows)
        self.assertEqual(len(tl_all), 4)
        tl_b = self.agy_monitor.clean_monitor_timeline(all_rows, account_id=aid_b)
        self.assertEqual(len(tl_b), 2)
        self.assertAlmostEqual(tl_b[-1]["gw"], 1.0, places=4)
        tl_a = self.agy_monitor.clean_monitor_timeline(all_rows, account_id=aid_a)
        self.assertEqual(len(tl_a), 2)
        self.assertAlmostEqual(tl_a[-1]["gw"], 86.5, places=4)

        # Also verify legacy untagged empty-resetsAt cw drop (1.86 -> 0.0) splits window cleanly
        legacy_rows = [
            {"ts": base_ts, "iso": "2026-12-19T12:00:00+08:00", "ok": True, "g5": 1.0, "gw": 87.0, "c5": 0.0, "cw": 1.86,
             "resets": {"g5": "2026-12-19T09:00:00Z", "gw": "2026-12-19T22:00:00Z", "c5": "", "cw": "2026-12-25T10:00:00Z"}, "events": []},
            {"ts": base_ts + 60, "iso": "2026-12-19T12:01:00+08:00", "ok": True, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0,
             "resets": {"g5": "2026-12-19T09:56:00Z", "gw": "2026-12-26T04:56:00Z", "c5": "", "cw": ""}, "events": ["reset:g5", "reset:gw", "rollback:cw(-1.86%)"]},
            {"ts": base_ts + 120, "iso": "2026-12-19T12:02:00+08:00", "ok": True, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0,
             "resets": {"g5": "2026-12-19T09:57:00Z", "gw": "2026-12-26T04:57:00Z", "c5": "", "cw": ""}, "events": []},
        ]
        tl_leg = self.agy_monitor.clean_monitor_timeline(legacy_rows)
        self.assertTrue(tl_leg[1]["window_resets"]["cw"])
        self.assertAlmostEqual(tl_leg[1]["cw"], 0.0, places=5)

    def test_multi_account_rate_calibration_and_preset_scoping(self):
        aid_ultra = "acct_ultra0000001"
        aid_pro = "acct_pro000000002"
        now_dt = datetime.now().replace(microsecond=0)
        t_u = now_dt - timedelta(hours=3)
        t_p = now_dt - timedelta(minutes=20)

        # Seed global legacy ultra_5x preset
        self.agy_usage.set_rate_preset("ultra_5x")
        self.assertEqual(
            self.agy_usage.get_rate_preset(account_id=aid_ultra, plan="g1-ultra-tier", plan_name="Google AI Ultra"),
            "ultra_5x",
        )
        # Pro MUST NOT inherit global ultra_5x preset
        self.assertEqual(
            self.agy_usage.get_rate_preset(account_id=aid_pro, plan="g1-pro-tier", plan_name="Google AI Pro"),
            "none",
        )
        # Per-account override works independently
        self.agy_usage.set_rate_preset("ultra_20x", account_id=aid_ultra)
        self.assertEqual(
            self.agy_usage.get_rate_preset(account_id=aid_ultra, plan="g1-ultra-tier", plan_name="Google AI Ultra"),
            "ultra_20x",
        )
        self.assertEqual(
            self.agy_usage.get_rate_preset(account_id=aid_pro, plan="g1-pro-tier", plan_name="Google AI Pro"),
            "none",
        )

        # Ultra: 1M EqIn -> 0.50% weekly (4:1 -> 2.00% 5h)
        # Pro:   1M EqIn -> 2.50% weekly (4:1 -> 10.00% 5h)
        ledger = [
            {
                "ts": t_u.timestamp() + 30, "startTs": t_u.timestamp(),
                "startIso": t_u.isoformat(), "endIso": (t_u + timedelta(seconds=30)).isoformat(),
                "accountId": aid_ultra, "plan": "g1-ultra-tier", "model": "gemini-4-neon-xhigh",
                "status": "ok", "invocations": 1, "conversationId": "u1", "conversationUuid": "u1-uuid",
                "tokens": {"input": 200_000, "cacheRead": 0, "output": 0, "total": 200_000, "billedSteps": 1},
                "pools": {
                    "gemini_5h": {"start": 0.0, "end": 0.4, "delta": 0.4, "reset": False, "resetsAt": "2026-12-19T12:00:00Z"},
                    "gemini_weekly": {"start": 10.0, "end": 10.1, "delta": 0.1, "reset": False, "resetsAt": "2026-12-26T12:00:00Z"},
                },
            },
            {
                "ts": t_p.timestamp() + 30, "startTs": t_p.timestamp(),
                "startIso": t_p.isoformat(), "endIso": (t_p + timedelta(seconds=30)).isoformat(),
                "accountId": aid_pro, "plan": "g1-pro-tier", "model": "gemini-4-neon-xhigh",
                "status": "ok", "invocations": 1, "conversationId": "p1", "conversationUuid": "p1-uuid",
                "tokens": {"input": 200_000, "cacheRead": 0, "output": 0, "total": 200_000, "billedSteps": 1},
                "pools": {
                    "gemini_5h": {"start": 0.0, "end": 2.0, "delta": 2.0, "reset": False, "resetsAt": "2026-12-19T14:00:00Z"},
                    "gemini_weekly": {"start": 0.0, "end": 0.5, "delta": 0.5, "reset": False, "resetsAt": "2026-12-26T14:00:00Z"},
                },
            },
        ]
        mon = [
            {"ts": t_p.timestamp() - 60, "iso": (t_p - timedelta(seconds=60)).isoformat(), "ok": True,
             "accountId": aid_pro, "plan": "g1-pro-tier", "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "dg5": 0.0, "dgw": 0.0, "idleSec": 10.0, "localActive": 1, "events": [],
             "resets": {"g5": "2026-12-19T14:00:00Z", "gw": "2026-12-26T14:00:00Z", "c5": "", "cw": ""}},
            {"ts": t_p.timestamp() + 60, "iso": (t_p + timedelta(seconds=60)).isoformat(), "ok": True,
             "accountId": aid_pro, "plan": "g1-pro-tier", "g5": 2.0, "gw": 0.5, "c5": 0.0, "cw": 0.0, "dg5": 2.0, "dgw": 0.5, "idleSec": 10.0, "localActive": 1, "events": [],
             "resets": {"g5": "2026-12-19T14:00:00Z", "gw": "2026-12-26T14:00:00Z", "c5": "", "cw": ""}},
        ]
        self._write_jsonl_rows(self.paths.LEDGER_PATH, ledger)
        self._write_jsonl_rows(self.paths.MONITOR_LOG, mon)
        self.dashboard_data._clear_caches()

        snap_u = self.agy_usage.get_calibration_snapshot_cached(self.paths.MONITOR_LOG, self.paths.LEDGER_PATH, account_id=aid_ultra)
        snap_p = self.agy_usage.get_calibration_snapshot_cached(self.paths.MONITOR_LOG, self.paths.LEDGER_PATH, account_id=aid_pro)
        self.assertAlmostEqual(snap_u["weeklyRates"]["gemini-4-neon-xhigh"], 0.5, places=3)
        self.assertAlmostEqual(snap_p["weeklyRates"]["gemini-4-neon-xhigh"], 2.5, places=3)

        # Ensure Rule B does not falsely strip real Pro spend when Pro rate is used
        corr_p, meta_p = self.agy_usage.apply_local_token_correction(
            snap_p["baseClean"], snap_p["ledgerRows"], snap_p["weeklyRates"], five_h_to_weekly=0.25, rate_preset="none"
        )
        self.assertAlmostEqual(corr_p[-1]["gw"], 0.5, places=4)
        self.assertAlmostEqual(meta_p["pendingPreReservationGw"], 0.0, places=4)

    def _write_jsonl_rows(self, path, rows):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def test_hook_mid_turn_account_switch_and_transcript_sync_attribution(self):
        from datetime import timezone
        import hook as hook_mod

        aid_a = "acct_switchaaaaaa"
        aid_b = "acct_switchbbbbbb"
        conv_uuid = "11111111-2222-3333-4444-555555555555"
        tr_dir = os.path.join(self.paths.BRAIN_DIR, conv_uuid, ".system_generated", "logs")
        os.makedirs(tr_dir, exist_ok=True)
        tp = os.path.join(tr_dir, "transcript.jsonl")
        now_ep = time.time() - 300.0
        at_iso = datetime.fromtimestamp(now_ep, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._write_jsonl_rows(
            tp,
            [
                {"step_index": 1, "created_at": at_iso, "type": "PLANNER_RESPONSE", "model": "gemini-4-neon-xhigh", "input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 100},
            ],
        )

        snap_start = {
            "source": "ls_rpc", "billingMode": "subscription", "plan": "g1-ultra-tier", "planName": "Google AI Ultra",
            "accountId": aid_a, "accountLabel": "aa***a@ex.com",
            "pools": {"gemini_weekly": {"usedPercent": 80.0, "resetsAt": "2026-12-26T00:00:00Z"}},
        }
        snap_end = {
            "source": "ls_rpc", "billingMode": "subscription", "plan": "g1-pro-tier", "planName": "Google AI Pro",
            "accountId": aid_b, "accountLabel": "bb***b@ex.com",
            "pools": {"gemini_weekly": {"usedPercent": 1.0, "resetsAt": "2026-12-26T04:00:00Z"}},
        }
        with mock.patch.object(hook_mod, "fetch_antigravity_quota", return_value=snap_start):
            hook_mod.handle_pre_invocation({"conversationId": conv_uuid, "modelName": "gemini-4-neon-xhigh", "transcriptPath": tp})
        with mock.patch.object(hook_mod, "fetch_antigravity_quota", return_value=snap_end), mock.patch.object(time, "sleep"):
            hook_mod.handle_stop({"conversationId": conv_uuid, "modelName": "gemini-4-neon-xhigh", "transcriptPath": tp})

        entries = self.agy_usage.load_entries(self.paths.LEDGER_PATH)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["status"], "account_switch")
        self.assertEqual(entries[0]["pools"], {})
        self.assertEqual(entries[0]["accountId"], aid_b)
        self.assertEqual(entries[0]["startAccountId"], aid_a)
        self.assertTrue(entries[0]["accountSwitched"])

        # Transcript sync uses monitor time anchors: historical step before tagged anchors stays legacy
        old_conv = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        old_dir = os.path.join(self.paths.BRAIN_DIR, old_conv, ".system_generated", "logs")
        os.makedirs(old_dir, exist_ok=True)
        old_ts = now_ep - 86400.0
        old_iso = datetime.fromtimestamp(old_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        old_tp = os.path.join(old_dir, "transcript.jsonl")
        self._write_jsonl_rows(
            old_tp,
            [{"step_index": 1, "created_at": old_iso, "type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-high", "input_tokens": 5000, "cache_read_tokens": 0, "output_tokens": 200}],
        )
        os.utime(old_tp, (old_ts, old_ts))
        self.agy_usage.sync_untracked_transcripts(
            ledger_path=self.paths.LEDGER_PATH, brain_dir=self.paths.BRAIN_DIR, active_dir=self.paths.ACTIVE_DIR, min_age_sec=10.0
        )
        synced = [r for r in self.agy_usage.load_entries(self.paths.LEDGER_PATH) if r["conversationUuid"] == old_conv]
        self.assertEqual(len(synced), 1)
        # Pre-switch historical turn must NOT be assigned to aid_b
        self.assertNotIn("accountId", synced[0])

    def test_dashboard_sessions_and_cli_multi_account_switching(self):
        from datetime import timezone

        aid_pro = "acct_prolive00001"
        aid_empty = "acct_empty0000002"
        now_dt = datetime.now().replace(microsecond=0)
        leg_dt = now_dt - timedelta(hours=5)
        pro_dt = now_dt - timedelta(minutes=15)

        self.common.record_account_seen(aid_pro, "pr***o@ex.com", "g1-pro-tier", "Google AI Pro", "subscription", path=self.paths.ACCOUNTS_PATH)
        self.common.record_account_seen(aid_empty, "em***y@ex.com", "g1-free-tier", "Free", "subscription", path=self.paths.ACCOUNTS_PATH)

        # Untagged legacy row (Ultra) + tagged Pro row
        conv_leg = "22222222-0000-0000-0000-000000000001"
        conv_pro = "33333333-0000-0000-0000-000000000002"
        for cid, dt_obj, mod in ((conv_leg, leg_dt, "gemini-4-neon-xhigh"), (conv_pro, pro_dt, "gemini-4-neon-xhigh")):
            d = os.path.join(self.paths.BRAIN_DIR, cid, ".system_generated", "logs")
            os.makedirs(d, exist_ok=True)
            self._write_jsonl_rows(
                os.path.join(d, "transcript.jsonl"),
                [{"step_index": 1, "created_at": dt_obj.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "type": "PLANNER_RESPONSE", "model": mod, "input_tokens": 100_000, "cache_read_tokens": 0, "output_tokens": 0}],
            )

        self._write_jsonl_rows(
            self.paths.LEDGER_PATH,
            [
                {
                    "ts": leg_dt.timestamp() + 10, "startTs": leg_dt.timestamp(),
                    "startIso": leg_dt.isoformat(), "endIso": (leg_dt + timedelta(seconds=10)).isoformat(),
                    "model": "gemini-4-neon-xhigh", "status": "ok", "invocations": 1,
                    "conversationId": conv_leg[:8], "conversationUuid": conv_leg,
                    "tokens": {"input": 100_000, "cacheRead": 0, "output": 0, "total": 100_000, "billedSteps": 1},
                    "tokenSteps": [{"step": 1, "at": leg_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "in": 100_000, "cache": 0, "out": 0, "model": "gemini-4-neon-xhigh"}],
                    "pools": {"gemini_5h": {"start": 0.0, "end": 0.2, "delta": 0.2, "reset": False, "resetsAt": ""},
                              "gemini_weekly": {"start": 80.0, "end": 80.05, "delta": 0.05, "reset": False, "resetsAt": ""}},
                },
                {
                    "ts": pro_dt.timestamp() + 10, "startTs": pro_dt.timestamp(),
                    "startIso": pro_dt.isoformat(), "endIso": (pro_dt + timedelta(seconds=10)).isoformat(),
                    "accountId": aid_pro, "plan": "g1-pro-tier",
                    "model": "gemini-4-neon-xhigh", "status": "ok", "invocations": 1,
                    "conversationId": conv_pro[:8], "conversationUuid": conv_pro,
                    "tokens": {"input": 100_000, "cacheRead": 0, "output": 0, "total": 100_000, "billedSteps": 1},
                    "tokenSteps": [{"step": 1, "at": pro_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "in": 100_000, "cache": 0, "out": 0, "model": "gemini-4-neon-xhigh"}],
                    "pools": {"gemini_5h": {"start": 0.0, "end": 1.0, "delta": 1.0, "reset": False, "resetsAt": ""},
                              "gemini_weekly": {"start": 0.0, "end": 0.25, "delta": 0.25, "reset": False, "resetsAt": ""}},
                },
            ],
        )
        self._write_jsonl_rows(
            self.paths.MONITOR_LOG,
            [
                {"ts": leg_dt.timestamp(), "iso": leg_dt.isoformat(), "ok": True, "g5": 0.2, "gw": 80.05, "c5": 0.0, "cw": 1.86,
                 "resets": {"g5": "", "gw": "", "c5": "", "cw": ""}, "events": []},
                {"ts": pro_dt.timestamp(), "iso": pro_dt.isoformat(), "ok": True, "accountId": aid_pro, "plan": "g1-pro-tier",
                 "g5": 1.0, "gw": 0.25, "c5": 0.0, "cw": 0.0, "resets": {"g5": "", "gw": "", "c5": "", "cw": ""}, "events": []},
            ],
        )
        live_pro = {
            "source": "ls_rpc", "billingMode": "subscription", "plan": "g1-pro-tier", "planName": "Google AI Pro",
            "accountId": aid_pro, "accountLabel": "pr***o@ex.com",
            "pools": {"gemini_weekly": {"bucketId": "gemini-weekly", "family": "gemini", "cadence": "weekly", "usedPercent": 0.5, "remainingPercent": 99.5, "resetsAt": "2026-12-26T04:00:00Z"}},
            "poolOrder": ["gemini_weekly"],
        }
        self.dashboard_data._clear_caches()

        with mock.patch.object(self.dashboard_data, "fetch_quota_best", return_value=(live_pro, 5)):
            p_auto = self.dashboard_data.build_dashboard_payload(window="24h", live=True)
            p_leg = self.dashboard_data.build_dashboard_payload(window="24h", live=True, account_id="legacy")
            p_empty = self.dashboard_data.build_dashboard_payload(window="24h", live=True, account_id=aid_empty)

        self.assertEqual(p_auto["account"]["selectedId"], aid_pro)
        self.assertTrue(p_auto["account"]["isViewingActive"])
        self.assertAlmostEqual(p_auto["live"]["pools"]["gemini_weekly"]["used"], 0.5, places=3)
        self.assertEqual(len(p_auto["account"]["accounts"]), 3)

        # Historical legacy view MUST NOT display Pro's live 0.5% pool; must show legacy's 80.05%
        self.assertEqual(p_leg["account"]["selectedId"], "legacy")
        self.assertFalse(p_leg["account"]["isViewingActive"])
        self.assertEqual(p_leg["live"]["source"], "historical_account")
        self.assertAlmostEqual(p_leg["live"]["pools"]["gemini_weekly"]["used"], 80.05, places=2)

        # Empty brand-new account view shows empty pools cleanly without crashing
        self.assertEqual(p_empty["account"]["selectedId"], aid_empty)
        self.assertFalse(p_empty["account"]["isViewingActive"])
        self.assertEqual(p_empty["live"]["pools"], {})
        self.assertEqual(p_empty["models"], [])

        # Session telemetry isolates steps and rates strictly per account
        ov_pro = self.session_telemetry.build_sessions_overview(window="24h", account_id=aid_pro)
        ov_leg = self.session_telemetry.build_sessions_overview(window="24h", account_id="legacy")
        self.assertEqual(ov_pro["accountId"], aid_pro)
        self.assertAlmostEqual(ov_pro["summary"]["gemWeeklyPct"], 0.25, places=3)
        self.assertEqual(ov_leg["accountId"], "legacy")
        self.assertAlmostEqual(ov_leg["summary"]["gemWeeklyPct"], 0.05, places=3)

        # CLI --accounts and --account legacy run cleanly
        buf = io.StringIO()
        with mock.patch.object(self.agy_usage, "fetch_quota_best", return_value=(live_pro, 5)), mock.patch.object(
            sys, "argv", ["agy-usage", "--accounts"]
        ), redirect_stdout(buf):
            self.agy_usage.main()
        out_accts = buf.getvalue()
        self.assertIn(aid_pro, out_accts)
        self.assertIn("legacy", out_accts)

        buf2 = io.StringIO()
        with mock.patch.object(sys, "argv", ["agy-usage", "--account", "legacy"]), redirect_stdout(buf2):
            self.agy_usage.main()
        out_leg = buf2.getvalue()
        self.assertIn("80.0500%", out_leg)

    def test_resolve_model_rate_three_part_and_tiered_sibling_matching(self):
        rates = {
            "gemini-helium-xhigh": 1.25,
            "gemini-3.8-flash-tiered": 0.125,
            "claude-opus-5-5-high": 19.0,
            "gemini-4-hydrogen-high": 0.25,
        }
        # 3-part name strips trailing effort tier to match sibling
        self.assertEqual(
            self.agy_usage.resolve_model_rate("gemini-helium-high", rates),
            (1.25, True, "gemini-helium-xhigh"),
        )
        self.assertEqual(
            self.agy_usage.resolve_model_rate("gemini-helium-low", rates),
            (1.25, True, "gemini-helium-xhigh"),
        )
        # Unrelated versions / families must NOT cross-match
        self.assertEqual(
            self.agy_usage.resolve_model_rate("gemini-3.5-flash-lite", rates),
            (None, False, ""),
        )
        self.assertEqual(
            self.agy_usage.resolve_model_rate("claude-sonnet-5-5-high", rates),
            (None, False, ""),
        )
        # Tiered variant falls back to base family when no tiered sibling exists
        self.assertEqual(
            self.agy_usage.resolve_model_rate("gemini-4-hydrogen-tiered-high", rates),
            (0.25, True, "gemini-4-hydrogen-high"),
        )

    def test_pass2_prereservation_fallback_and_clean_precedence(self):
        t0 = 1797656300.0
        solo_neon = {
            "ts": t0 + 30.0, "startTs": t0, "model": "gemini-4-neon-xhigh", "status": "ok",
            "tokens": {"input": 200000, "cacheRead": 0, "output": 0, "billedSteps": 1, "searchWebCalls": 0, "errorSteps": 0},
            "tokenSteps": [{"step": 1, "model": "gemini-4-neon-xhigh", "in": 200000, "cache": 0, "out": 0}],
            "pools": {
                "gemini_5h": {"start": 0.0, "end": 2.0, "delta": 2.0, "reset": False, "resetsAt": "r1"},
                "gemini_weekly": {"start": 0.0, "end": 0.50, "delta": 0.50, "reset": False, "resetsAt": "w1"},
            },
        }
        mixed_preres = {
            "ts": t0 + 200.0, "startTs": t0 + 100.0, "model": "gemini-helium-high", "status": "ok",
            "preReservationSuspected": True,
            "tokens": {"input": 600000, "cacheRead": 0, "output": 0, "billedSteps": 2, "searchWebCalls": 0, "errorSteps": 0},
            "tokenSteps": [
                {"step": 2, "model": "gemini-4-neon-xhigh", "in": 200000, "cache": 0, "out": 0},
                {"step": 3, "model": "gemini-helium-high", "in": 400000, "cache": 0, "out": 0},
            ],
            "pools": {
                # d5/4 = 1.00; dw = 1.6875 -> excess = 0.6875 (pre-reservation)
                "gemini_5h": {"start": 2.0, "end": 6.0, "delta": 4.0, "reset": False, "resetsAt": "r1"},
                "gemini_weekly": {"start": 0.50, "end": 2.1875, "delta": 1.6875, "reset": False, "resetsAt": "w1"},
            },
        }
        rows_fb = [solo_neon, mixed_preres]
        self.agy_usage.annotate_pool_anomalies(rows_fb)
        ov, cl = self.agy_usage.build_overlap_clusters(rows_fb)
        rates_fb, _ = self.agy_usage.calibrate_weekly_model_rates(rows_fb, ov, cl)
        self.assertAlmostEqual(rates_fb["gemini-4-neon-xhigh"], 2.50, places=4)
        self.assertAlmostEqual(rates_fb["gemini-helium-high"], 1.25, places=4)

        # Clean Pass-2 mixed turn must supersede the pre-reservation fallback
        mixed_clean = {
            "ts": t0 + 400.0, "startTs": t0 + 300.0, "model": "gemini-helium-high", "status": "ok",
            "tokens": {"input": 600000, "cacheRead": 0, "output": 0, "billedSteps": 2, "searchWebCalls": 0, "errorSteps": 0},
            "tokenSteps": [
                {"step": 4, "model": "gemini-4-neon-xhigh", "in": 200000, "cache": 0, "out": 0},
                {"step": 5, "model": "gemini-helium-high", "in": 400000, "cache": 0, "out": 0},
            ],
            "pools": {
                # d5 = 4.4 -> 1.10w; known neon = 0.50 -> helium = 0.60 / 0.40 = 1.50
                "gemini_5h": {"start": 6.0, "end": 10.4, "delta": 4.4, "reset": False, "resetsAt": "r1"},
                "gemini_weekly": {"start": 2.1875, "end": 3.2875, "delta": 1.10, "reset": False, "resetsAt": "w1"},
            },
        }
        rows_both = [dict(solo_neon), dict(mixed_preres), mixed_clean]
        self.agy_usage.annotate_pool_anomalies(rows_both)
        ov2, cl2 = self.agy_usage.build_overlap_clusters(rows_both)
        rates_both, _ = self.agy_usage.calibrate_weekly_model_rates(rows_both, ov2, cl2)
        self.assertAlmostEqual(rates_both["gemini-helium-high"], 1.50, places=4)

    def test_rule_b_straddling_turn_counts_only_post_tpre_steps(self):
        t0 = 1797657400.0
        # t_pre = t0 + 60.0 (gw_before = 4.0, g5 = 16.0, inv = 0.0)
        # At t0 + 120.0, a +1.0 pre-res opens on gw: g5 = 16.8, gw = 5.2 (raw_d5 = 0.8 -> 0.2w, raw_dw = 1.2 -> excess 1.0)
        # At t0 + 240.0, turn finishes after 0.5w more real work: g5 = 18.8, gw = 5.7 (still carries +1.0 pre-res)
        mon = [
            {"ts": t0, "iso": datetime.fromtimestamp(t0, timezone.utc).isoformat(), "ok": True,
             "g5": 16.0, "gw": 4.0, "c5": 0.0, "cw": 0.0, "localActive": 1, "idleSec": 0.0,
             "resets": {"g5": "2026-12-19T09:58:55Z", "gw": "2026-12-26T04:58:55Z", "c5": "", "cw": ""}, "events": []},
            {"ts": t0 + 60.0, "iso": datetime.fromtimestamp(t0 + 60.0, timezone.utc).isoformat(), "ok": True,
             "g5": 16.0, "gw": 4.0, "c5": 0.0, "cw": 0.0, "localActive": 1, "idleSec": 0.0,
             "resets": {"g5": "2026-12-19T09:58:55Z", "gw": "2026-12-26T04:58:55Z", "c5": "", "cw": ""}, "events": []},
            {"ts": t0 + 120.0, "iso": datetime.fromtimestamp(t0 + 120.0, timezone.utc).isoformat(), "ok": True,
             "g5": 16.8, "gw": 5.2, "c5": 0.0, "cw": 0.0, "localActive": 1, "idleSec": 0.0,
             "resets": {"g5": "2026-12-19T09:58:55Z", "gw": "2026-12-26T04:58:55Z", "c5": "", "cw": ""}, "events": []},
            {"ts": t0 + 240.0, "iso": datetime.fromtimestamp(t0 + 240.0, timezone.utc).isoformat(), "ok": True,
             "g5": 18.8, "gw": 5.7, "c5": 0.0, "cw": 0.0, "localActive": 0, "idleSec": 30.0,
             "resets": {"g5": "2026-12-19T09:58:55Z", "gw": "2026-12-26T04:58:55Z", "c5": "", "cw": ""}, "events": []},
        ]
        clean = self.agy_monitor.clean_monitor_timeline(mon, five_h_to_weekly=0.25)
        # Straddling turn: 1.0M eqIn BEFORE t_pre (2.5w already in gw_before) + 0.2M eqIn AFTER t_pre (0.5w)
        straddle_turn = {
            "ts": t0 + 210.0,
            "startTs": t0 - 600.0,
            "model": "gemini-4-neon-xhigh",
            "status": "ok",
            "tokens": {"input": 1200000, "cacheRead": 0, "output": 0, "billedSteps": 2},
            "tokenSteps": [
                {"step": 1, "at": datetime.fromtimestamp(t0 - 300.0, timezone.utc).isoformat().replace("+00:00", "Z"),
                 "model": "gemini-4-neon-xhigh", "in": 1000000, "cache": 0, "out": 0},
                {"step": 2, "at": datetime.fromtimestamp(t0 + 180.0, timezone.utc).isoformat().replace("+00:00", "Z"),
                 "model": "gemini-4-neon-xhigh", "in": 200000, "cache": 0, "out": 0},
            ],
        }
        corr, meta = self.agy_usage.apply_local_token_correction(
            clean, [straddle_turn], {"gemini-4-neon-xhigh": 2.50}, five_h_to_weekly=0.25
        )
        # Without the fix, local_since = 3.0w -> tail stays unstripped at 5.7 (pending = 0.0).
        # With the fix, local_since = 0.5w -> tail stripped to 4.7 (pending = 1.0).
        self.assertAlmostEqual(corr[-1]["gw"], 4.7, places=3)
        self.assertAlmostEqual(meta["pendingPreReservationGw"], 1.0, places=3)

    def test_session_telemetry_step_model_map_prices_checkpoint_steps(self):
        now_dt = datetime.now(timezone.utc)
        conv_uuid = "cccc1111-2222-3333-4444-555566667777"
        logs_dir = os.path.join(self.paths.BRAIN_DIR, conv_uuid, ".system_generated", "logs")
        os.makedirs(logs_dir, exist_ok=True)
        with open(os.path.join(logs_dir, "transcript.jsonl"), "w", encoding="utf-8") as f:
            # Preceding step uses an uncalibrated neighbor model; cache will backfill it onto step 10
            f.write(json.dumps({
                "step_index": 9, "type": "PLANNER_RESPONSE", "status": "DONE",
                "created_at": (now_dt - timedelta(seconds=30)).isoformat().replace("+00:00", "Z"),
                "model": "gemini-4-uncalibrated-old", "input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 0,
            }) + "\n")
            f.write(json.dumps({
                "step_index": 10, "type": "CHECKPOINT", "status": "DONE",
                "created_at": now_dt.isoformat().replace("+00:00", "Z"),
                "model": None, "input_tokens": 200000, "cache_read_tokens": 0, "output_tokens": 0,
            }) + "\n")
        led_rows = [
            {
                "ts": now_dt.timestamp(), "startTs": now_dt.timestamp() - 20.0,
                "startIso": now_dt.isoformat(), "endIso": now_dt.isoformat(),
                "conversationId": "cccc1111", "conversationUuid": conv_uuid,
                "workspace": "TestProj", "model": "gemini-4-neon-xhigh", "status": "ok",
                "tokens": {"input": 200000, "cacheRead": 0, "output": 0, "billedSteps": 1, "searchWebCalls": 0, "errorSteps": 0},
                "tokenSteps": [{"step": 10, "at": now_dt.isoformat().replace("+00:00", "Z"), "type": "CHECKPOINT", "in": 200000, "cache": 0, "out": 0}],
                "pools": {
                    "gemini_5h": {"start": 0.0, "end": 2.0, "delta": 2.0, "reset": False, "resetsAt": "r1"},
                    "gemini_weekly": {"start": 0.0, "end": 0.5, "delta": 0.5, "reset": False, "resetsAt": "w1"},
                },
            }
        ]
        self._write_jsonl_rows(self.paths.LEDGER_PATH, led_rows)
        self.agy_usage.clear_shared_runtime_caches()
        self.session_telemetry.clear_caches()
        ov = self.session_telemetry.build_sessions_overview(window="24h")
        # Step 9 (1000 tok) stays uncalibrated; step 10 CHECKPOINT (200000 tok) MUST be overridden by ledger stepModelMap
        self.assertEqual(ov["summary"]["uncalibratedTok"], 1000)
        self.assertAlmostEqual(ov["summary"]["gemWeeklyPct"], 0.5, places=3)

    def test_legacy_history_auto_claim_safety_and_manual_rebind(self):
        now_dt = datetime.now(timezone.utc)
        leg_dt = now_dt - timedelta(hours=3)
        pro_dt = now_dt - timedelta(hours=1)
        ult_dt = now_dt - timedelta(minutes=2)
        wk_ult_rst = (now_dt + timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
        wk_pro_rst = (now_dt + timedelta(days=6, hours=22)).strftime("%Y-%m-%dT%H:%M:%SZ")
        aid_pro = "acct_pro_222222"
        aid_ult = "acct_ult_111111"

        self._write_jsonl_rows(
            self.paths.MONITOR_LOG,
            [
                {
                    "ts": leg_dt.timestamp(), "iso": leg_dt.isoformat(), "ok": True,
                    "g5": 1.0, "gw": 87.15, "c5": 0.0, "cw": 1.86,
                    "resets": {"g5": "", "gw": wk_ult_rst, "c5": "", "cw": ""}, "events": [],
                },
                {
                    "ts": pro_dt.timestamp(), "iso": pro_dt.isoformat(), "ok": True,
                    "accountId": aid_pro, "plan": "g1-pro-tier",
                    "g5": 2.0, "gw": 0.50, "c5": 0.0, "cw": 0.0,
                    "resets": {"g5": "", "gw": wk_pro_rst, "c5": "", "cw": ""}, "events": ["account_switch"],
                },
                {
                    "ts": ult_dt.timestamp(), "iso": ult_dt.isoformat(), "ok": True,
                    "accountId": aid_ult, "plan": "g1-ultra-lite-tier",
                    "g5": 1.0, "gw": 87.15, "c5": 0.0, "cw": 1.86,
                    "resets": {"g5": "", "gw": wk_ult_rst, "c5": "", "cw": ""}, "events": ["account_switch"],
                },
            ],
        )
        self._write_jsonl_rows(
            self.paths.LEDGER_PATH,
            [
                {
                    "ts": leg_dt.timestamp(), "startTs": leg_dt.timestamp() - 30.0,
                    "startIso": leg_dt.isoformat(), "endIso": leg_dt.isoformat(),
                    "conversationId": "leg00001", "conversationUuid": "leg00001-0000-0000-0000-000000000001",
                    "workspace": "LegacyProj", "model": "gemini-4-neon-high", "plan": "Google AI Ultra", "status": "ok",
                    "tokens": {"input": 200000, "cacheRead": 0, "output": 0, "billedSteps": 1, "searchWebCalls": 0, "errorSteps": 0},
                    "pools": {
                        "gemini_5h": {"start": 0.6, "end": 1.0, "delta": 0.4, "reset": False, "resetsAt": ""},
                        "gemini_weekly": {"start": 87.05, "end": 87.15, "delta": 0.10, "reset": False, "resetsAt": wk_ult_rst},
                    },
                },
                {
                    "ts": pro_dt.timestamp(), "startTs": pro_dt.timestamp() - 30.0,
                    "startIso": pro_dt.isoformat(), "endIso": pro_dt.isoformat(),
                    "conversationId": "pro00001", "conversationUuid": "pro00001-0000-0000-0000-000000000001",
                    "workspace": "ProProj", "model": "gemini-4-neon-high", "plan": "g1-pro-tier", "planName": "Google AI Pro", "status": "ok",
                    "accountId": aid_pro,
                    "tokens": {"input": 200000, "cacheRead": 0, "output": 0, "billedSteps": 1, "searchWebCalls": 0, "errorSteps": 0},
                    "pools": {
                        "gemini_5h": {"start": 0.0, "end": 2.0, "delta": 2.0, "reset": False, "resetsAt": ""},
                        "gemini_weekly": {"start": 0.0, "end": 0.50, "delta": 0.50, "reset": False, "resetsAt": wk_pro_rst},
                    },
                },
            ],
        )
        self.common.record_account_seen(aid_pro, "pr***o@ex.com", "g1-pro-tier", "Google AI Pro", "subscription", path=self.paths.ACCOUNTS_PATH)
        self.common.record_account_seen(aid_ult, "ul***t@ex.com", "g1-ultra-lite-tier", "Google AI Ultra", "subscription", path=self.paths.ACCOUNTS_PATH)

        # 1. Pro account MUST NOT auto-claim Ultra legacy history
        live_pro = {
            "source": "ls_rpc", "billingMode": "subscription", "plan": "g1-pro-tier", "planName": "Google AI Pro",
            "accountId": aid_pro, "accountLabel": "pr***o@ex.com",
            "pools": {"gemini_weekly": {"usedPercent": 0.50, "remainingPercent": 99.50, "resetsAt": wk_pro_rst}},
            "poolOrder": ["gemini_weekly"],
        }
        claimed_pro = self.common.maybe_auto_claim_legacy_account(
            aid_pro, live_pro["pools"], plan="g1-pro-tier", plan_name="Google AI Pro",
            monitor_log=self.paths.MONITOR_LOG, ledger_path=self.paths.LEDGER_PATH, accounts_path=self.paths.ACCOUNTS_PATH,
        )
        self.assertEqual(claimed_pro, "")
        self.assertEqual(self.common.get_legacy_account_alias(path=self.paths.ACCOUNTS_PATH), "")

        # 2. Ultra account with matching resetsAt + monotonic usedPercent MUST auto-claim legacy
        live_ult = {
            "source": "ls_rpc", "billingMode": "subscription", "plan": "g1-ultra-lite-tier", "planName": "Google AI Ultra",
            "accountId": aid_ult, "accountLabel": "ul***t@ex.com",
            "pools": {"gemini_weekly": {"usedPercent": 87.25, "remainingPercent": 12.75, "resetsAt": wk_ult_rst}},
            "poolOrder": ["gemini_weekly"],
        }
        self.dashboard_data._clear_caches()
        with mock.patch.object(self.dashboard_data, "fetch_quota_best", return_value=(live_ult, 5)):
            p_ult = self.dashboard_data.build_dashboard_payload(window="24h", live=True)
            p_pro_hist = self.dashboard_data.build_dashboard_payload(window="24h", live=True, account_id=aid_pro)

        self.assertEqual(p_ult["account"]["legacyAccountId"], aid_ult)
        self.assertFalse(p_ult["account"]["hasUnclaimedLegacy"])
        self.assertEqual(len(p_ult["account"]["accounts"]), 2)
        # Historical Ultra rate (0.50%/1M) is immediately restored under aid_ult!
        m_ult = {m["model"]: m["rateWeekly"] for m in p_ult["models"]}
        self.assertAlmostEqual(m_ult["gemini-4-neon-high"], 0.50, places=3)
        # Historical Pro view stays isolated at 2.50%/1M and carries its own last refresh timestamp
        m_pro = {m["model"]: m["rateWeekly"] for m in p_pro_hist["models"]}
        self.assertAlmostEqual(m_pro["gemini-4-neon-high"], 2.50, places=3)
        self.assertFalse(p_pro_hist["account"]["isViewingActive"])
        self.assertEqual(p_pro_hist["live"]["updatedAt"], pro_dt.isoformat())

        # 3. Unclaim restores standalone legacy and prevents auto-claim from re-binding automatically
        res_un = self.dashboard_data.perform_action("unclaim_legacy", {})
        self.assertTrue(res_un["ok"])
        with mock.patch.object(self.dashboard_data, "fetch_quota_best", return_value=(live_ult, 5)):
            p_ult_un = self.dashboard_data.build_dashboard_payload(window="24h", live=True)
        self.assertEqual(p_ult_un["account"]["legacyAccountId"], "")
        self.assertTrue(p_ult_un["account"]["hasUnclaimedLegacy"])
        self.assertEqual(len(p_ult_un["account"]["accounts"]), 3)

        # 4. Manual claim_legacy re-binds cleanly
        res_cl = self.dashboard_data.perform_action("claim_legacy", {"accountId": aid_ult})
        self.assertTrue(res_cl["ok"])
        self.assertEqual(res_cl["legacyAccountId"], aid_ult)
        self.assertEqual(self.common.get_legacy_account_alias(path=self.paths.ACCOUNTS_PATH), aid_ult)

    def test_incremental_jsonl_cache_append_and_rewrite_fallback(self):
        t0 = datetime.now(timezone.utc) - timedelta(minutes=10)
        resets = {"g5": (t0 + timedelta(hours=4)).isoformat(), "gw": (t0 + timedelta(days=5)).isoformat(), "c5": "", "cw": ""}
        r1 = {
            "ts": t0.timestamp(), "iso": t0.isoformat(), "ok": True, "accountId": "acct_inc_1",
            "g5": 4.0, "gw": 1.0, "c5": 0.0, "cw": 0.0, "dg5": 0.0, "dgw": 0.0, "dc5": 0.0, "dcw": 0.0,
            "events": [], "resets": resets,
        }
        self._write_jsonl_rows(self.paths.MONITOR_LOG, [r1])
        self._write_jsonl_rows(self.paths.LEDGER_PATH, [{"ts": t0.timestamp(), "conversationId": "c1", "model": "gemini-4-neon-high", "status": "ok"}])
        self.agy_usage.clear_shared_runtime_caches()

        mon_1 = self.agy_usage.load_monitor_rows_cached(self.paths.MONITOR_LOG)
        led_1 = self.agy_usage.load_raw_ledger_cached(self.paths.LEDGER_PATH)
        self.assertEqual(len(mon_1), 1)
        self.assertEqual(len(led_1), 1)

        # Append one valid row + one invalid all-zero ok row in-place
        r2_invalid = {"ts": (t0 + timedelta(minutes=1)).timestamp(), "iso": (t0 + timedelta(minutes=1)).isoformat(), "ok": True, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "resets": {"g5": "", "gw": "", "c5": "", "cw": ""}}
        r3_valid = dict(r1, ts=(t0 + timedelta(minutes=2)).timestamp(), iso=(t0 + timedelta(minutes=2)).isoformat(), g5=6.0, gw=1.5, dg5=2.0, dgw=0.5)
        with open(self.paths.MONITOR_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(r2_invalid) + "\n")
            f.write(json.dumps(r3_valid) + "\n")
        with open(self.paths.LEDGER_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": (t0 + timedelta(minutes=2)).timestamp(), "conversationId": "c2", "model": "gemini-4-neon-high", "status": "ok"}) + "\n")

        mon_2 = self.agy_usage.load_monitor_rows_cached(self.paths.MONITOR_LOG)
        led_2 = self.agy_usage.load_raw_ledger_cached(self.paths.LEDGER_PATH)
        self.assertEqual(len(mon_1), 1)  # previous snapshot list not mutated
        self.assertEqual(len(mon_2), 2)  # invalid row filtered out, valid row appended
        self.assertAlmostEqual(mon_2[-1]["gw"], 1.5, places=4)
        self.assertEqual(len(led_1), 1)
        self.assertEqual(len(led_2), 2)
        self.assertEqual(led_2[-1]["conversationId"], "c2")

        # Rewrite/truncate file -> must fall back cleanly to full reload
        r_new = dict(r1, g5=12.0, gw=3.0)
        self._write_jsonl_rows(self.paths.MONITOR_LOG, [r_new])
        mon_3 = self.agy_usage.load_monitor_rows_cached(self.paths.MONITOR_LOG)
        self.assertEqual(len(mon_3), 1)
        self.assertAlmostEqual(mon_3[0]["gw"], 3.0, places=4)

    def test_fast_overview_cold_warm_and_non_pollution(self):
        now_dt = datetime.now(timezone.utc)
        t_hist = now_dt - timedelta(hours=2)
        t_live = now_dt - timedelta(minutes=2)
        rst_a = (now_dt + timedelta(days=4)).isoformat()
        rst_b = (now_dt + timedelta(days=5)).isoformat()

        aid_a = "acct_fast_live_a"
        aid_b = "acct_fast_hist_b"
        self.common.record_account_seen(aid_b, "hi***b@ex.com", "g1-pro-tier", "Google AI Pro", "subscription", now_ts=t_hist.timestamp(), path=self.paths.ACCOUNTS_PATH)
        self.common.record_account_seen(aid_a, "li***a@ex.com", "g1-ultra-lite-tier", "Google AI Ultra", "subscription", now_ts=t_live.timestamp(), path=self.paths.ACCOUNTS_PATH)

        self._write_jsonl_rows(
            self.paths.MONITOR_LOG,
            [
                {
                    "ts": t_hist.timestamp(), "iso": t_hist.isoformat(), "ok": True, "accountId": aid_b, "plan": "g1-pro-tier",
                    "g5": 8.0, "gw": 2.0, "c5": 0.0, "cw": 0.0, "dg5": 0.0, "dgw": 0.0, "dc5": 0.0, "dcw": 0.0,
                    "events": [], "resets": {"g5": rst_b, "gw": rst_b, "c5": "", "cw": ""},
                },
                {
                    "ts": t_live.timestamp(), "iso": t_live.isoformat(), "ok": True, "accountId": aid_a, "plan": "g1-ultra-lite-tier",
                    "g5": 20.0, "gw": 10.0, "c5": 0.0, "cw": 0.0, "dg5": 0.0, "dgw": 0.0, "dc5": 0.0, "dcw": 0.0,
                    "events": [], "resets": {"g5": rst_a, "gw": rst_a, "c5": "", "cw": ""},
                },
            ],
        )
        self._write_jsonl_rows(self.paths.LEDGER_PATH, [])
        self.dashboard_data._clear_caches()

        # 1. Cold fast overview returns partial=True immediately with tail-sought pools
        ov_cold = self.dashboard_data.build_overview_fast_payload(account_id="auto")
        self.assertTrue(ov_cold["ok"])
        self.assertTrue(ov_cold["partial"])
        self.assertTrue(ov_cold["fromCache"])
        self.assertEqual(ov_cold["account"]["selectedId"], aid_a)
        self.assertAlmostEqual(ov_cold["live"]["pools"]["gemini_weekly"]["used"], 10.0, places=3)

        # Historical cold fast overview resolves last refresh time cleanly
        ov_hist = self.dashboard_data.build_overview_fast_payload(account_id=aid_b)
        self.assertTrue(ov_hist["partial"])
        self.assertFalse(ov_hist["account"]["isViewingActive"])
        self.assertEqual(ov_hist["live"]["updatedAt"], t_hist.isoformat())
        self.assertAlmostEqual(ov_hist["live"]["pools"]["gemini_weekly"]["used"], 2.0, places=3)

        # 2. Warm cache populated by live build_dashboard_payload
        live_snap_a = {
            "source": "ls_rpc", "billingMode": "subscription", "plan": "g1-ultra-lite-tier", "planName": "Google AI Ultra",
            "accountId": aid_a, "accountLabel": "li***a@ex.com", "updatedAt": now_dt.isoformat(),
            "pools": {
                "gemini_5h": {"bucketId": "g5", "family": "gemini", "cadence": "5h", "usedPercent": 24.0, "resetsAt": rst_a},
                "gemini_weekly": {"bucketId": "gw", "family": "gemini", "cadence": "weekly", "usedPercent": 11.0, "resetsAt": rst_a},
            },
            "poolOrder": ["gemini_5h", "gemini_weekly"],
        }
        with mock.patch.object(self.dashboard_data, "fetch_quota_best", return_value=(live_snap_a, 4)):
            self.dashboard_data.build_dashboard_payload(window="24h", live=True)

        # Offline live=False build (e.g. export_summary) must NOT clobber warm live pools
        self.dashboard_data.build_dashboard_payload(window="24h", live=False)

        ov_warm = self.dashboard_data.build_overview_fast_payload(account_id="auto")
        self.assertTrue(ov_warm["ok"])
        self.assertFalse(ov_warm["partial"])
        self.assertTrue(ov_warm["fromCache"])
        self.assertIn("reconciliation", ov_warm)
        self.assertIn("periods", ov_warm)
        self.assertAlmostEqual(ov_warm["live"]["pools"]["gemini_weekly"]["used"], 11.0, places=3)

        # 3. Fresher live_snap_hint overlays water levels in warm overview
        newer_snap_a = dict(live_snap_a, pools={
            "gemini_5h": {"bucketId": "g5", "family": "gemini", "cadence": "5h", "usedPercent": 28.0, "resetsAt": rst_a},
            "gemini_weekly": {"bucketId": "gw", "family": "gemini", "cadence": "weekly", "usedPercent": 12.0, "resetsAt": rst_a},
        })
        ov_overlay = self.dashboard_data.build_overview_fast_payload(account_id="auto", live_snap_hint=newer_snap_a)
        self.assertFalse(ov_overlay["partial"])
        self.assertAlmostEqual(ov_overlay["live"]["pools"]["gemini_weekly"]["used"], 12.0, places=3)

        # 4. Account switch hint invalidates stale auto cache cleanly
        live_snap_b = dict(live_snap_a, accountId=aid_b, accountLabel="hi***b@ex.com", plan="g1-pro-tier", planName="Google AI Pro", pools={
            "gemini_weekly": {"bucketId": "gw", "family": "gemini", "cadence": "weekly", "usedPercent": 3.0, "resetsAt": rst_b},
        }, poolOrder=["gemini_weekly"])
        ov_switched = self.dashboard_data.build_overview_fast_payload(account_id="auto", live_snap_hint=live_snap_b)
        self.assertTrue(ov_switched["partial"])
        self.assertEqual(ov_switched["account"]["selectedId"], aid_b)
        self.assertAlmostEqual(ov_switched["live"]["pools"]["gemini_weekly"]["used"], 3.0, places=3)

    def test_account_switch_offline_gap_gemini_even_when_global_idle_false(self):
        # Simulate returning to acct_a after a 16.4h gap while acct_b kept global idleSec=128.1 (idle=False).
        t0 = datetime(2026, 12, 20, 18, 12, 59, tzinfo=timezone(timedelta(hours=8))).timestamp()
        gap_s = 58909.3
        t1 = t0 + gap_s
        t2 = t1 + 60.0
        rst_gw = "2026-12-27T00:00:00Z"
        rst_g5_old = "2026-12-20T15:00:00Z"
        rst_g5_new = "2026-12-21T07:34:48Z"
        mon_rows = [
            {
                "ts": t0, "iso": datetime.fromtimestamp(t0, timezone(timedelta(hours=8))).isoformat(),
                "ok": True, "accountId": "acct_a", "g5": 2.0, "gw": 5.6973, "c5": 0.0, "cw": 1.0,
                "idleSec": 1200.0, "localActive": 0, "events": [],
                "resets": {"g5": rst_g5_old, "gw": rst_gw, "c5": "", "cw": rst_gw},
            },
            {
                "ts": t1, "iso": datetime.fromtimestamp(t1, timezone(timedelta(hours=8))).isoformat(),
                "ok": True, "accountId": "acct_a", "g5": 4.0, "gw": 10.2900, "c5": 0.0, "cw": 1.0,
                "idleSec": 128.1, "localActive": 0, "events": ["account_switch", "reset:g5"],
                "resets": {"g5": rst_g5_new, "gw": rst_gw, "c5": "", "cw": rst_gw},
            },
            {
                "ts": t2, "iso": datetime.fromtimestamp(t2, timezone(timedelta(hours=8))).isoformat(),
                "ok": True, "accountId": "acct_a", "g5": 4.0, "gw": 10.2900, "c5": 0.0, "cw": 1.0,
                "idleSec": 188.1, "localActive": 0, "events": [],
                "resets": {"g5": rst_g5_new, "gw": rst_gw, "c5": "", "cw": rst_gw},
            },
        ]
        tl = self.agy_monitor.clean_monitor_timeline(mon_rows, five_h_to_weekly=0.25)
        self.assertFalse(tl[1]["idle"])
        self.assertTrue(tl[1]["offline_gap"])
        self.assertTrue(self.agy_monitor.is_offline_gap_tick(tl[1], pool_key="gw"))

        # 1. Pre-correction fallback in summarize_clean_rows classifies +4.5927% as offline.
        sum_raw = self.agy_monitor.summarize_clean_rows(mon_rows, tl)
        self.assertAlmostEqual(sum_raw["offline_gw_up"], 4.5927, places=4)
        self.assertAlmostEqual(sum_raw["active_gw_up"], 0.0, places=4)

        # 2. apply_local_token_correction keeps +4.5927% in dgw_offline (no local turns on acct_a).
        corr, _meta = self.agy_usage.apply_local_token_correction(
            tl, [], {"gemini-4-hydrogen-high": 1.0}, five_h_to_weekly=0.25
        )
        self.assertAlmostEqual(corr[1]["dgw_offline"], 4.5927, places=4)
        self.assertAlmostEqual(corr[1]["dgw_idle_on"], 0.0, places=4)
        self.assertAlmostEqual(corr[1]["dgw_active"], 0.0, places=4)

        sum_corr = self.agy_monitor.summarize_clean_rows(mon_rows, corr)
        rec = self.agy_usage.reconcile_shared_pools(
            [], mon_rows, {}, datetime.fromtimestamp(t0),
            mon_summary=sum_corr, five_h_to_weekly=0.25,
        )["gemini"]
        self.assertAlmostEqual(rec["monOffline"], 4.5927, places=4)
        self.assertAlmostEqual(rec["externalConcurrent"], 0.0, places=4)
        self.assertAlmostEqual(rec["monIdleOnline"], 0.0, places=4)
        self.assertAlmostEqual(rec["externalTotal"], 4.5927, places=4)

        # 3. _build_attribution_buckets puts +4.5927% into gwExtOffline.
        win_end = datetime.fromtimestamp(t2)
        win_start = datetime.fromtimestamp(t1 - 3600.0)
        buckets = self.dashboard_data._build_attribution_buckets(
            "24h", win_end, win_start, [], corr, {}
        )
        self.assertAlmostEqual(sum(b["gwExtOffline"] for b in buckets), 4.5927, places=4)
        self.assertAlmostEqual(sum(b["gwExtOnline"] for b in buckets), 0.0, places=4)

        # 4. _build_external_bursts emits offline burst (both corrected and fallback).
        expected_start = datetime.fromtimestamp(t1 - gap_s).strftime("%Y-%m-%d %H:%M:%S")
        for rows_in in (corr, tl):
            bursts = self.dashboard_data._build_external_bursts(rows_in, [], {}, max_bursts=10)
            self.assertEqual(len(bursts), 1)
            self.assertEqual(bursts[0]["kind"], "offline")
            self.assertEqual(bursts[0]["pool"], "gemini")
            self.assertAlmostEqual(bursts[0]["gwDelta"], 4.5927, places=4)
            self.assertEqual(bursts[0]["startIso"], expected_start)

        # 5. End-to-end build_dashboard_payload + overview cache reflect offline classification.
        self._write_jsonl_rows(self.paths.MONITOR_LOG, mon_rows)
        self._write_jsonl_rows(self.paths.LEDGER_PATH, [])
        with open(self.paths.ACCOUNTS_PATH, "w", encoding="utf-8") as f:
            json.dump({
                "accounts": {
                    "acct_a": {
                        "label": "a@ex.com", "plan": "g1-ultra-tier", "planName": "Google AI Ultra",
                        "billingMode": "subscription", "lastSeenTs": t2,
                        "lastSeenIso": datetime.fromtimestamp(t2, timezone(timedelta(hours=8))).isoformat(),
                    }
                }
            }, f)
        self.dashboard_data._clear_caches()
        now_mock = datetime.fromtimestamp(t2)
        with mock.patch.object(self.dashboard_data, "datetime") as dt_mock:
            dt_mock.now.return_value = now_mock
            dt_mock.fromtimestamp.side_effect = datetime.fromtimestamp
            dt_mock.strptime.side_effect = datetime.strptime
            dt_mock.fromisoformat.side_effect = datetime.fromisoformat
            payload = self.dashboard_data.build_dashboard_payload(window="24h", live=False, account_id="acct_a")
        wk_g = payload["reconciliation"]["week"]["gemini"]
        self.assertAlmostEqual(wk_g["monOffline"], 4.5927, places=4)
        self.assertAlmostEqual(wk_g["externalConcurrent"], 0.0, places=4)
        b24 = payload["monitor"]["externalBursts24h"]
        self.assertEqual(len(b24), 1)
        self.assertEqual(b24[0]["kind"], "offline")
        self.assertAlmostEqual(b24[0]["gwDelta"], 4.5927, places=4)
        self.assertAlmostEqual(sum(b["gwExtOffline"] for b in payload["monitor"]["buckets"]), 4.5927, places=4)

    def test_account_switch_offline_gap_claude_gpt_even_when_global_idle_false(self):
        t0 = datetime(2026, 12, 20, 18, 0, 0, tzinfo=timezone(timedelta(hours=8))).timestamp()
        gap_s = 7200.0
        t1 = t0 + gap_s
        rst_cw = "2026-12-27T00:00:00Z"
        mon_rows = [
            {
                "ts": t0, "iso": datetime.fromtimestamp(t0, timezone(timedelta(hours=8))).isoformat(),
                "ok": True, "accountId": "acct_a", "g5": 0.0, "gw": 1.0, "c5": 0.0, "cw": 3.0,
                "idleSec": 900.0, "localActive": 0, "events": [],
                "resets": {"g5": "", "gw": rst_cw, "c5": "", "cw": rst_cw},
            },
            {
                "ts": t1, "iso": datetime.fromtimestamp(t1, timezone(timedelta(hours=8))).isoformat(),
                "ok": True, "accountId": "acct_a", "g5": 0.0, "gw": 1.0, "c5": 2.0, "cw": 6.5,
                "idleSec": 90.0, "localActive": 0, "events": ["account_switch"],
                "resets": {"g5": "", "gw": rst_cw, "c5": "", "cw": rst_cw},
            },
        ]
        tl = self.agy_monitor.clean_monitor_timeline(mon_rows, five_h_to_weekly=0.25)
        self.assertFalse(tl[1]["idle"])
        self.assertTrue(self.agy_monitor.is_offline_gap_tick(tl[1], pool_key="cw"))

        summary = self.agy_monitor.summarize_clean_rows(mon_rows, tl)
        self.assertAlmostEqual(summary["offline_cw_up"], 3.5, places=4)
        self.assertAlmostEqual(summary["active_cw_up"], 0.0, places=4)

        rec_cg = self.agy_usage.reconcile_shared_pools(
            [], mon_rows, {}, datetime.fromtimestamp(t0),
            mon_summary=summary, five_h_to_weekly=0.25,
        )["claude_gpt"]
        self.assertAlmostEqual(rec_cg["monOffline"], 3.5, places=4)
        self.assertAlmostEqual(rec_cg["externalConcurrent"], 0.0, places=4)

        win_end = datetime.fromtimestamp(t1)
        win_start = datetime.fromtimestamp(t1 - 10800.0)
        buckets = self.dashboard_data._build_attribution_buckets(
            "24h", win_end, win_start, [], tl, {}
        )
        self.assertAlmostEqual(sum(b["cwExtOffline"] for b in buckets), 3.5, places=4)
        self.assertAlmostEqual(sum(b["cwExtOnline"] for b in buckets), 0.0, places=4)

        bursts = self.dashboard_data._build_external_bursts(tl, [], {}, max_bursts=10)
        self.assertEqual(len(bursts), 1)
        self.assertEqual(bursts[0]["kind"], "offline")
        self.assertEqual(bursts[0]["pool"], "claude_gpt")
        self.assertAlmostEqual(bursts[0]["cwDelta"], 3.5, places=4)
        self.assertEqual(
            bursts[0]["startIso"],
            datetime.fromtimestamp(t1 - gap_s).strftime("%Y-%m-%d %H:%M:%S"),
        )

    def test_offline_gap_splits_local_same_account_spend_and_offline_excess(self):
        t0 = datetime(2026, 12, 21, 9, 0, 0, tzinfo=timezone(timedelta(hours=8))).timestamp()
        t1 = t0 + 900.0  # 15m gap (>300s)
        rst = "2026-12-28T00:00:00Z"
        mon_rows = [
            {
                "ts": t0, "iso": datetime.fromtimestamp(t0, timezone(timedelta(hours=8))).isoformat(),
                "ok": True, "accountId": "acct_a", "g5": 0.0, "gw": 10.0, "c5": 0.0, "cw": 2.0,
                "idleSec": 10.0, "localActive": 0, "events": [],
                "resets": {"g5": "", "gw": rst, "c5": "", "cw": rst},
            },
            {
                "ts": t1, "iso": datetime.fromtimestamp(t1, timezone(timedelta(hours=8))).isoformat(),
                "ok": True, "accountId": "acct_a", "g5": 0.0, "gw": 14.0, "c5": 0.0, "cw": 5.0,
                "idleSec": 30.0, "localActive": 0, "events": [],
                "resets": {"g5": "", "gw": rst, "c5": "", "cw": rst},
            },
        ]
        # Same-account local turns inside (t0, t1]: Gemini = 1.2%, Claude/GPT = 1.0%.
        rates = {"gemini-4-neon-xhigh": 1.2, "claude-4-sonnet": 1.0}
        ledger_rows = [
            {
                "ts": t0 + 500.0, "startTs": t0 + 300.0,
                "startIso": datetime.fromtimestamp(t0 + 300.0, timezone(timedelta(hours=8))).isoformat(),
                "endIso": datetime.fromtimestamp(t0 + 500.0, timezone(timedelta(hours=8))).isoformat(),
                "model": "gemini-4-neon-xhigh",
                "status": "ok", "accountId": "acct_a",
                "tokens": {"input": 1000000, "cacheRead": 0, "output": 0, "billedSteps": 1},
            },
            {
                "ts": t0 + 600.0, "startTs": t0 + 400.0,
                "startIso": datetime.fromtimestamp(t0 + 400.0, timezone(timedelta(hours=8))).isoformat(),
                "endIso": datetime.fromtimestamp(t0 + 600.0, timezone(timedelta(hours=8))).isoformat(),
                "model": "claude-4-sonnet",
                "status": "ok", "accountId": "acct_a",
                "tokens": {"input": 1000000, "cacheRead": 0, "output": 0, "billedSteps": 1},
            },
        ]
        tl = self.agy_monitor.clean_monitor_timeline(mon_rows, five_h_to_weekly=0.25)
        corr, _meta = self.agy_usage.apply_local_token_correction(
            tl, ledger_rows, rates, five_h_to_weekly=0.25
        )
        # Gemini: dgw=4.0 -> local_in_gap=1.2 stays dgw_active, 2.8 goes to dgw_offline.
        self.assertAlmostEqual(corr[1]["dgw_active"], 1.2, places=4)
        self.assertAlmostEqual(corr[1]["dgw_idle_on"], 0.0, places=4)
        self.assertAlmostEqual(corr[1]["dgw_offline"], 2.8, places=4)
        self.assertAlmostEqual(
            corr[1]["dgw_active"] + corr[1]["dgw_idle_on"] + corr[1]["dgw_offline"],
            corr[1]["dgw"],
            places=6,
        )

        # Buckets must not double-count local spend in either pool.
        buckets = self.dashboard_data._build_attribution_buckets(
            "24h", datetime.fromtimestamp(t1), datetime.fromtimestamp(t0 - 3600.0),
            ledger_rows, corr, rates,
        )
        self.assertAlmostEqual(sum(b["gwLocal"] for b in buckets), 1.2, places=4)
        self.assertAlmostEqual(sum(b["gwExtOffline"] for b in buckets), 2.8, places=4)
        self.assertAlmostEqual(sum(b["gwTotal"] for b in buckets), 4.0, places=4)
        self.assertAlmostEqual(sum(b["cwLocal"] for b in buckets), 1.0, places=4)
        self.assertAlmostEqual(sum(b["cwExtOffline"] for b in buckets), 2.0, places=4)
        self.assertAlmostEqual(sum(b["cwTotal"] for b in buckets), 3.0, places=4)

        # External burst reports only the unexplained offline excess (2.8 gw, 2.0 cw).
        bursts = self.dashboard_data._build_external_bursts(corr, ledger_rows, rates, max_bursts=10)
        self.assertEqual(len(bursts), 1)
        self.assertEqual(bursts[0]["kind"], "offline")
        self.assertEqual(bursts[0]["pool"], "both")
        self.assertAlmostEqual(bursts[0]["gwDelta"], 2.8, places=4)
        self.assertAlmostEqual(bursts[0]["cwDelta"], 2.0, places=4)

        # When local turn fully explains the gap delta, no offline burst is emitted.
        big_ledger = [
            {
                "ts": t0 + 500.0, "startTs": t0 + 300.0, "model": "gemini-4-neon-xhigh",
                "status": "ok", "accountId": "acct_a",
                "tokens": {"input": 5000000, "cacheRead": 0, "output": 0, "billedSteps": 1},
            },
            {
                "ts": t0 + 600.0, "startTs": t0 + 400.0, "model": "claude-4-sonnet",
                "status": "ok", "accountId": "acct_a",
                "tokens": {"input": 4000000, "cacheRead": 0, "output": 0, "billedSteps": 1},
            },
        ]
        corr_full, _ = self.agy_usage.apply_local_token_correction(
            tl, big_ledger, rates, five_h_to_weekly=0.25
        )
        self.assertAlmostEqual(corr_full[1]["dgw_active"], 4.0, places=4)
        self.assertAlmostEqual(corr_full[1]["dgw_offline"], 0.0, places=4)
        self.assertEqual(
            self.dashboard_data._build_external_bursts(corr_full, big_ledger, rates, max_bursts=10),
            [],
        )

    def test_incremental_cache_cold_read_race_and_partial_line(self):
        self.agy_usage.clear_shared_runtime_caches()
        t0 = 1797800000.0
        l1 = json.dumps({"ts": t0, "endIso": "2026-12-21T10:00:00+08:00", "model": "gemini-4-hydrogen-high"}) + "\n"
        l2 = json.dumps({"ts": t0 + 60, "endIso": "2026-12-21T10:01:00+08:00", "model": "gemini-4-hydrogen-high"}) + "\n"
        l3 = json.dumps({"ts": t0 + 120, "endIso": "2026-12-21T10:02:00+08:00", "model": "gemini-4-hydrogen-high"}) + "\n"
        with open(self.paths.LEDGER_PATH, "w", encoding="utf-8") as f:
            f.write(l1 + l2)
        real_led = os.path.realpath(self.paths.LEDGER_PATH)
        st = os.stat(real_led)
        stale_key = (real_led, st.st_mtime_ns - 10, len(l1.encode("utf-8")), getattr(st, "st_ino", 0))
        with mock.patch.object(self.agy_usage, "_file_stat_key", return_value=stale_key):
            rows_cold = self.agy_usage.load_raw_ledger_cached(self.paths.LEDGER_PATH)
        self.assertEqual(len(rows_cold), 2)
        # Cached key size must match actual consumed bytes (l1 + l2), NOT stale_key's len(l1).
        self.assertEqual(self.agy_usage._LEDGER_RAW_CACHE["key"][2], len((l1 + l2).encode("utf-8")))
        rows_same = self.agy_usage.load_raw_ledger_cached(self.paths.LEDGER_PATH)
        self.assertEqual(len(rows_same), 2)
        with open(self.paths.LEDGER_PATH, "a", encoding="utf-8") as f:
            f.write(l3)
        rows_after = self.agy_usage.load_raw_ledger_cached(self.paths.LEDGER_PATH)
        self.assertEqual([r["ts"] for r in rows_after], [t0, t0 + 60, t0 + 120])

        # Same cold-read race guard for load_monitor_rows_cached.
        self.agy_usage.clear_shared_runtime_caches()
        rst = {"g5": "2026-12-21T15:00:00Z", "gw": "2026-12-28T00:00:00Z", "c5": "", "cw": ""}
        m1 = json.dumps({"ts": t0, "iso": "2026-12-21T10:00:00+08:00", "ok": True, "g5": 1.0, "gw": 1.0, "c5": 0.0, "cw": 0.0, "resets": rst}) + "\n"
        m2 = json.dumps({"ts": t0 + 60, "iso": "2026-12-21T10:01:00+08:00", "ok": True, "g5": 2.0, "gw": 1.5, "c5": 0.0, "cw": 0.0, "resets": rst}) + "\n"
        m3 = json.dumps({"ts": t0 + 120, "iso": "2026-12-21T10:02:00+08:00", "ok": True, "g5": 3.0, "gw": 2.0, "c5": 0.0, "cw": 0.0, "resets": rst}) + "\n"
        with open(self.paths.MONITOR_LOG, "w", encoding="utf-8") as f:
            f.write(m1 + m2)
        real_mon = os.path.realpath(self.paths.MONITOR_LOG)
        st_m = os.stat(real_mon)
        stale_mkey = (real_mon, st_m.st_mtime_ns - 10, len(m1.encode("utf-8")), getattr(st_m, "st_ino", 0))
        with mock.patch.object(self.agy_usage, "_file_stat_key", return_value=stale_mkey):
            m_cold = self.agy_usage.load_monitor_rows_cached(self.paths.MONITOR_LOG)
        self.assertEqual(len(m_cold), 2)
        self.assertEqual(self.agy_usage._MON_ROWS_CACHE["key"][2], len((m1 + m2).encode("utf-8")))
        with open(self.paths.MONITOR_LOG, "a", encoding="utf-8") as f:
            f.write(m3)
        m_after = self.agy_usage.load_monitor_rows_cached(self.paths.MONITOR_LOG)
        self.assertEqual([r["ts"] for r in m_after], [t0, t0 + 60, t0 + 120])

        # Unterminated trailing line must not be cached at a partial offset.
        self.agy_usage.clear_shared_runtime_caches()
        with open(self.paths.LEDGER_PATH, "w", encoding="utf-8") as f:
            f.write(l1 + l2.rstrip("\n"))
        p_rows = self.agy_usage.load_raw_ledger_cached(self.paths.LEDGER_PATH)
        self.assertEqual(len(p_rows), 2)
        self.assertIsNone(self.agy_usage._LEDGER_RAW_CACHE["key"])

    def test_run_backfill_preserves_concurrent_ledger_append(self):
        conv_uuid = "dddd1111-2222-3333-4444-555566667777"
        logs_dir = os.path.join(self.paths.BRAIN_DIR, conv_uuid, ".system_generated", "logs")
        os.makedirs(logs_dir, exist_ok=True)
        t0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone(timedelta(hours=8)))
        with open(os.path.join(logs_dir, "transcript.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "step_index": 1, "type": "PLANNER_RESPONSE",
                "created_at": (t0 + timedelta(seconds=10)).isoformat(),
                "model": "gemini-4-hydrogen-high",
                "input_tokens": 1200, "cache_read_tokens": 300, "output_tokens": 50,
            }) + "\n")
        orig_row = {
            "conversationId": conv_uuid[:8],
            "startIso": t0.isoformat(),
            "endIso": (t0 + timedelta(seconds=20)).isoformat(),
            "startTs": t0.timestamp(),
            "ts": (t0 + timedelta(seconds=20)).timestamp(),
            "model": "gemini-4-hydrogen-high",
            "status": "ok",
            "tokens": None,
        }
        concurrent_row = {
            "conversationId": "eeee9999",
            "startIso": (t0 + timedelta(seconds=60)).isoformat(),
            "endIso": (t0 + timedelta(seconds=80)).isoformat(),
            "startTs": (t0 + timedelta(seconds=60)).timestamp(),
            "ts": (t0 + timedelta(seconds=80)).timestamp(),
            "model": "gemini-4-neon-high",
            "status": "ok",
            "tokens": {"input": 500, "cacheRead": 0, "output": 20, "billedSteps": 1},
        }
        self._write_jsonl_rows(self.paths.LEDGER_PATH, [orig_row])

        real_extract = self.agy_usage.extract_tokens_by_window
        appended = {"done": False}

        def _extract_and_append(*args, **kwargs):
            res = real_extract(*args, **kwargs)
            if not appended["done"]:
                appended["done"] = True
                with open(self.paths.LEDGER_PATH, "a", encoding="utf-8") as lf:
                    lf.write(json.dumps(concurrent_row) + "\n")
            return res

        with mock.patch.object(self.agy_usage, "extract_tokens_by_window", side_effect=_extract_and_append):
            self.agy_usage.run_backfill()

        final_rows = self.agy_usage.load_entries(self.paths.LEDGER_PATH)
        by_cid = {r["conversationId"]: r for r in final_rows}
        self.assertIn(conv_uuid[:8], by_cid)
        self.assertEqual(by_cid[conv_uuid[:8]]["tokens"]["billedSteps"], 1)
        self.assertIn("eeee9999", by_cid)
        self.assertEqual(by_cid["eeee9999"]["tokens"]["input"], 500)

    def test_unknown_account_id_never_maps_to_legacy_alias(self):
        unk = self.common.UNKNOWN_ACCOUNT_ID
        self.common.set_legacy_account_alias("acct_legacy_owner", path=self.paths.ACCOUNTS_PATH, disable_auto_claim=False)
        self.assertEqual(self.common.row_account_id({}, legacy_alias="acct_legacy_owner"), "acct_legacy_owner")
        self.assertEqual(self.common.row_account_id({"accountId": unk}, legacy_alias="acct_legacy_owner"), unk)
        self.assertFalse(self.common.record_account_seen(unk, path=self.paths.ACCOUNTS_PATH))
        self.assertFalse(self.common.set_legacy_account_alias(unk, path=self.paths.ACCOUNTS_PATH))

        # probe_antigravity_quota returning empty accountId (GetUserStatus timeout) writes __unknown__
        t_now = datetime(2026, 12, 21, 11, 0, 0, tzinfo=timezone(timedelta(hours=8))).timestamp()
        rst = {"g5": "2026-12-21T16:00:00Z", "gw": "2026-12-28T00:00:00Z", "c5": "", "cw": ""}
        self._write_jsonl_rows(self.paths.MONITOR_LOG, [{
            "ts": t_now - 60.0, "iso": datetime.fromtimestamp(t_now - 60.0, timezone(timedelta(hours=8))).isoformat(),
            "ok": True, "g5": 1.0, "gw": 5.0, "c5": 0.0, "cw": 0.0, "resets": rst,
        }])
        wins_no_id = {
            "__meta__": {"accountId": "", "accountLabel": "", "plan": "", "planName": "", "billingMode": "subscription"},
            "gemini_5h": {"used": 10.0, "resetsAt": rst["g5"]},
            "gemini_weekly": {"used": 99.0, "resetsAt": rst["gw"]},
        }
        with mock.patch.object(self.agy_monitor, "probe_antigravity_quota", return_value=(True, "", wins_no_id, 5)), \
             mock.patch.object(self.agy_monitor, "get_local_idle_seconds", return_value=(100.0, 0)), \
             mock.patch("time.time", return_value=t_now):
            rec = self.agy_monitor.run_tick()
        self.assertEqual(rec["accountId"], unk)

        mon_rows = self.agy_monitor.load_monitor_rows(self.paths.MONITOR_LOG)
        accts = self.agy_usage.discover_accounts(mon_rows=mon_rows, accounts_path=self.paths.ACCOUNTS_PATH)
        self.assertNotIn(unk, [a["accountId"] for a in accts])
        tl_owner = self.agy_monitor.clean_monitor_timeline(mon_rows, account_id="acct_legacy_owner")
        self.assertEqual(len(tl_owner), 1)
        self.assertAlmostEqual(tl_owner[0]["gw"], 5.0, places=4)
        self.assertEqual(
            self.agy_usage.resolve_active_account_id(
                mon_rows=[rec], accounts_path=self.paths.ACCOUNTS_PATH
            ),
            "",
        )
        self.assertEqual(
            self.agy_usage.build_account_time_anchors(mon_rows=[rec]),
            [],
        )

    def test_maintenance_actions_validate_accounts_and_write_results(self):
        # 1. set_hook_enabled returns False when hooks.json missing or lacks HOOK_KEY
        missing_hooks = os.path.join(self.tmp.name, "missing_hooks.json")
        self.assertFalse(self.agy_usage.set_hook_enabled(False, missing_hooks))
        with mock.patch.object(self.dashboard_data, "HOOKS_JSON_PATH", missing_hooks):
            res_miss = self.dashboard_data.perform_action("toggle_hook", {"enabled": False})
        self.assertFalse(res_miss["ok"])
        self.assertEqual(res_miss["error"], "hook_toggle_failed")

        bad_hooks = os.path.join(self.tmp.name, "bad_hooks.json")
        with open(bad_hooks, "w", encoding="utf-8") as f:
            json.dump({"other_plugin": {"enabled": True}}, f)
        self.assertFalse(self.agy_usage.set_hook_enabled(False, bad_hooks))

        # 2. claim_legacy rejects unknown and ambiguous account IDs without mutating accounts.json
        with open(self.paths.ACCOUNTS_PATH, "w", encoding="utf-8") as f:
            json.dump({
                "version": 1,
                "legacyAccountId": "",
                "accounts": {
                    "acct_1111aaaa": {"label": "a@ex.com"},
                    "acct_1111bbbb": {"label": "b@ex.com"},
                },
            }, f)
        self._write_jsonl_rows(self.paths.MONITOR_LOG, [])
        self._write_jsonl_rows(self.paths.LEDGER_PATH, [])
        self.dashboard_data._clear_caches()
        with mock.patch.object(self.dashboard_data, "fetch_quota_best", return_value=(None, 0)):
            res_unk = self.dashboard_data.perform_action("claim_legacy", {"accountId": "acct_typo"})
            res_amb = self.dashboard_data.perform_action("claim_legacy", {"accountId": "acct_1111"})
        self.assertFalse(res_unk["ok"])
        self.assertEqual(res_unk["error"], "unknown_account_id:acct_typo")
        self.assertFalse(res_amb["ok"])
        self.assertEqual(res_amb["error"], "ambiguous_account_id:acct_1111")
        self.assertEqual(self.common.load_accounts_registry(self.paths.ACCOUNTS_PATH)["legacyAccountId"], "")

        # 3. set_legacy_account_alias returns False on write failure, propagated by claim/unclaim
        with mock.patch.object(self.common, "atomic_write_text", side_effect=OSError("disk full")):
            self.assertFalse(self.common.set_legacy_account_alias("acct_1111aaaa", path=self.paths.ACCOUNTS_PATH))
            with mock.patch.object(self.dashboard_data, "fetch_quota_best", return_value=(None, 0)):
                res_cl_fail = self.dashboard_data.perform_action("claim_legacy", {"accountId": "acct_1111aaaa"})
                res_un_fail = self.dashboard_data.perform_action("unclaim_legacy", {})
        self.assertFalse(res_cl_fail["ok"])
        self.assertEqual(res_cl_fail["error"], "accounts_write_failed")
        self.assertFalse(res_un_fail["ok"])
        self.assertEqual(res_un_fail["error"], "accounts_write_failed")

    def test_malformed_numeric_token_line_preserves_valid_sibling_steps(self):
        tp = os.path.join(self.tmp.name, "malformed_transcript.jsonl")
        t0 = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone(timedelta(hours=8)))
        lines = [
            json.dumps({
                "step_index": 1, "type": "PLANNER_RESPONSE", "created_at": (t0 + timedelta(seconds=5)).isoformat(),
                "input_tokens": 1000, "cache_read_tokens": 200, "output_tokens": 50,
            }),
            json.dumps({
                "step_index": "oops", "type": "PLANNER_RESPONSE", "created_at": (t0 + timedelta(seconds=10)).isoformat(),
                "input_tokens": 999, "cache_read_tokens": 0, "output_tokens": 0,
            }),
            json.dumps({
                "step_index": 2, "type": "PLANNER_RESPONSE", "created_at": (t0 + timedelta(seconds=15)).isoformat(),
                "input_tokens": "bad_num", "cache_read_tokens": 0, "output_tokens": 0,
            }),
            json.dumps({
                "step_index": 3, "type": "PLANNER_RESPONSE", "created_at": (t0 + timedelta(seconds=20)).isoformat(),
                "input_tokens": 500, "cache_read_tokens": 100, "output_tokens": 25,
            }),
        ]
        with open(tp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

        hook_mod = importlib.import_module("hook")
        s_hook, st_hook = hook_mod.collect_turn_tokens(
            tp, start_ts=t0.timestamp(), end_ts=(t0 + timedelta(seconds=30)).timestamp()
        )
        self.assertEqual(s_hook["billedSteps"], 2)
        self.assertEqual([s["step"] for s in st_hook], [1, 3])
        self.assertEqual(s_hook["input"], 1500)

        s_ext, st_ext = self.agy_usage.extract_tokens_by_window(
            tp, t0.timestamp(), (t0 + timedelta(seconds=30)).timestamp()
        )
        self.assertEqual(s_ext["billedSteps"], 2)
        self.assertEqual([s["step"] for s in st_ext], [1, 3])
        self.assertEqual(s_ext["input"], 1500)

        untracked = self.agy_usage._collect_untracked_from_transcript(
            "conv-malformed", tp, set(), [], "ws"
        )
        self.assertEqual(len(untracked), 1)
        self.assertEqual(untracked[0]["tokens"]["billedSteps"], 2)
        self.assertEqual(untracked[0]["tokens"]["input"], 1500)

    def test_cross_pool_mixed_turn_attribution_invariance_and_bursts(self):
        tz8 = timezone(timedelta(hours=8))
        base_dt = datetime(2026, 12, 22, 21, 36, 48, tzinfo=tz8)
        t_start = base_dt.timestamp()
        t_s1 = t_start              # Claude step
        t_s2 = t_start + 28.0       # Gemini step 1
        t_s3 = t_start + 62.0       # Gemini step 2
        iso = lambda ts: datetime.fromtimestamp(ts, tz8).isoformat()

        # Mixed turn matching the live Pro bug: Stop model is Gemini, step 1 is Claude.
        mixed_gem_stop = {
            "startTs": t_s1,
            "ts": t_s3,
            "startIso": iso(t_s1),
            "endIso": iso(t_s3),
            "status": "transcript_only",
            "model": "gemini-helium-medium",
            "invocations": 3,
            "tokens": {
                "input": 900000,
                "cacheRead": 0,
                "output": 0,
                "total": 900000,
                "billedSteps": 3,
            },
            "tokenSteps": [
                {"step": 1, "at": iso(t_s1), "type": "PLANNER_RESPONSE", "in": 500000, "cache": 0, "out": 0, "model": "claude-sonnet-5-5-medium"},
                {"step": 2, "at": iso(t_s2), "type": "PLANNER_RESPONSE", "in": 300000, "cache": 0, "out": 0, "model": "gemini-helium-medium"},
                {"step": 3, "at": iso(t_s3), "type": "PLANNER_RESPONSE", "in": 100000, "cache": 0, "out": 0, "model": "gemini-helium-medium"},
            ],
        }
        # Mixed turn with Stop model Claude and an earlier Gemini step.
        t2_s1 = t_start - 3600.0
        t2_s2 = t2_s1 + 20.0
        mixed_cg_stop = {
            "startTs": t2_s1,
            "ts": t2_s2,
            "startIso": iso(t2_s1),
            "endIso": iso(t2_s2),
            "status": "transcript_only",
            "model": "claude-sonnet-5-5-medium",
            "invocations": 2,
            "tokens": {
                "input": 600000,
                "cacheRead": 0,
                "output": 0,
                "total": 600000,
                "billedSteps": 2,
            },
            "tokenSteps": [
                {"step": 1, "at": iso(t2_s1), "type": "PLANNER_RESPONSE", "in": 200000, "cache": 0, "out": 0, "model": "gemini-4-neon-high"},
                {"step": 2, "at": iso(t2_s2), "type": "PLANNER_RESPONSE", "in": 400000, "cache": 0, "out": 0, "model": "claude-sonnet-5-5-medium"},
            ],
        }

        rates_both = {
            "gemini-helium-medium": 1.25,
            "gemini-4-neon-high": 2.5,
            "claude-sonnet-5-5-medium": 40.0,
        }
        # Expected for mixed_gem_stop: gem = 0.4 * 1.25 = 0.5, cg = 0.5 * 40.0 = 20.0
        # Expected for mixed_cg_stop:  gem = 0.2 * 2.5  = 0.5, cg = 0.4 * 40.0 = 16.0
        by_pool = self.agy_usage.row_theoretical_weekly_by_pool(mixed_gem_stop, rates_both)
        self.assertTrue(by_pool["hasGem"])
        self.assertTrue(by_pool["hasCg"])
        self.assertAlmostEqual(by_pool["gemini"], 0.5, places=6)
        self.assertAlmostEqual(by_pool["claude_gpt"], 20.0, places=6)

        # 1. summarize_period splits both pools and counts cg_turns/cg_steps for mixed turns.
        since_dt = datetime(2026, 12, 22, 19, 0, 0)
        summary = self.agy_usage.summarize_period([mixed_cg_stop, mixed_gem_stop], since_dt, rates_both)
        self.assertAlmostEqual(summary["local_est_gw"], 1.0, places=6)
        self.assertAlmostEqual(summary["local_est_cw"], 36.0, places=6)
        self.assertEqual(summary["cg_turns"], 2)
        self.assertEqual(summary["cg_steps"], 2)

        # 2. local_weekly_in_range invariance under arbitrary cuts (including exact step boundaries).
        full_lo, full_hi = t_s1 - 100.0, t_s3 + 100.0
        full_gem = self.agy_usage.local_weekly_in_range([mixed_gem_stop], rates_both, full_lo, full_hi, pool="gemini")
        full_cg = self.agy_usage.local_weekly_in_range([mixed_gem_stop], rates_both, full_lo, full_hi, pool="claude_gpt")
        self.assertAlmostEqual(full_gem, 0.5, places=6)
        self.assertAlmostEqual(full_cg, 20.0, places=6)
        for cut in (t_s1, t_s1 + 10.0, t_s2, t_s2 + 15.0, t_s3):
            g_left = self.agy_usage.local_weekly_in_range([mixed_gem_stop], rates_both, full_lo, cut, pool="gemini")
            g_right = self.agy_usage.local_weekly_in_range([mixed_gem_stop], rates_both, cut, full_hi, pool="gemini")
            c_left = self.agy_usage.local_weekly_in_range([mixed_gem_stop], rates_both, full_lo, cut, pool="claude_gpt")
            c_right = self.agy_usage.local_weekly_in_range([mixed_gem_stop], rates_both, cut, full_hi, pool="claude_gpt")
            self.assertAlmostEqual(g_left + g_right, full_gem, places=6, msg=f"gem cut={cut}")
            self.assertAlmostEqual(c_left + c_right, full_cg, places=6, msg=f"cg cut={cut}")

        # 3. Uncalibrated model in one pool never zeroes out calibrated steps in the other pool.
        rates_gem_only = {"gemini-helium-medium": 1.25}
        bp_partial = self.agy_usage.row_theoretical_weekly_by_pool(mixed_gem_stop, rates_gem_only)
        self.assertAlmostEqual(bp_partial["gemini"], 0.5, places=6)
        self.assertIsNone(bp_partial["claude_gpt"])
        self.assertEqual(bp_partial["uncalibratedTok"], 500000)

        rates_cg_only = {"claude-sonnet-5-5-medium": 40.0}
        bp_cg_only = self.agy_usage.row_theoretical_weekly_by_pool(mixed_gem_stop, rates_cg_only)
        self.assertIsNone(bp_cg_only["gemini"])
        self.assertAlmostEqual(bp_cg_only["claude_gpt"], 20.0, places=6)
        self.assertEqual(bp_cg_only["uncalibratedTok"], 400000)

        # 4. _build_attribution_buckets splits mixed turn into gwLocal and cwLocal.
        buckets = self.dashboard_data._build_attribution_buckets(
            "24h",
            datetime(2026, 12, 22, 22, 30, 0),
            datetime(2026, 12, 22, 19, 0, 0),
            [mixed_gem_stop],
            [],
            rates_both,
        )
        self.assertAlmostEqual(sum(b["gwLocal"] for b in buckets), 0.5, places=4)
        self.assertAlmostEqual(sum(b["cwLocal"] for b in buckets), 20.0, places=4)

        buckets_gem_only = self.dashboard_data._build_attribution_buckets(
            "24h",
            datetime(2026, 12, 22, 22, 30, 0),
            datetime(2026, 12, 22, 19, 0, 0),
            [mixed_gem_stop],
            [],
            rates_gem_only,
        )
        self.assertAlmostEqual(sum(b["gwLocal"] for b in buckets_gem_only), 0.5, places=4)
        self.assertAlmostEqual(sum(b["cwLocal"] for b in buckets_gem_only), 0.0, places=4)

        # 5. _build_external_bursts recognizes Claude step inside a Gemini-stop mixed turn
        #    so the simultaneous +19.55% cw jump is NOT flagged as an external Claude burst.
        mon_rows = [
            {"ts": t_s1 - 50.0, "iso": iso(t_s1 - 50.0), "ok": True, "idle": False, "g5": 2.0, "gw": 72.5, "c5": 60.9, "cw": 30.45},
            {"ts": t_s1 + 12.0, "iso": iso(t_s1 + 12.0), "ok": True, "idle": False, "g5": 2.0, "gw": 72.5, "c5": 100.0, "cw": 50.0},
            {"ts": t_s3 + 11.0, "iso": iso(t_s3 + 11.0), "ok": True, "idle": False, "g5": 4.0, "gw": 73.0, "c5": 100.0, "cw": 50.0},
        ]
        tl = self.agy_monitor.clean_monitor_timeline(mon_rows, five_h_to_weekly=0.25)
        corr, _ = self.agy_usage.apply_local_token_correction(tl, [mixed_gem_stop], rates_gem_only, five_h_to_weekly=0.25)
        bursts = self.dashboard_data._build_external_bursts(corr, [mixed_gem_stop], weekly_rates=rates_gem_only, max_bursts=10)
        self.assertEqual(bursts, [])

        # 6. Offline claude_gpt gap tick where local cw fully explains dcw must NOT emit a
        #    cwDelta=0 burst solely because dc5 > 0.01.
        t_off0 = t_start + 1000.0
        t_off1 = t_off0 + 900.0
        mon_off = [
            {"ts": t_off0, "iso": iso(t_off0), "ok": True, "idle": False, "g5": 4.0, "gw": 73.0, "c5": 10.0, "cw": 5.0},
            {"ts": t_off1, "iso": iso(t_off1), "ok": True, "idle": False, "g5": 4.0, "gw": 73.0, "c5": 30.0, "cw": 15.0},
        ]
        off_turn = {
            "startTs": t_off0 + 100.0,
            "ts": t_off0 + 200.0,
            "startIso": iso(t_off0 + 100.0),
            "endIso": iso(t_off0 + 200.0),
            "status": "ok",
            "model": "gemini-helium-medium",
            "invocations": 2,
            "tokens": {"input": 250000, "cacheRead": 0, "output": 0, "billedSteps": 2},
            "tokenSteps": [
                {"step": 1, "at": iso(t_off0 + 120.0), "type": "PLANNER_RESPONSE", "in": 250000, "cache": 0, "out": 0, "model": "claude-sonnet-5-5-medium"},
                {"step": 2, "at": iso(t_off0 + 180.0), "type": "PLANNER_RESPONSE", "in": 0, "cache": 0, "out": 0, "model": "gemini-helium-medium"},
            ],
        }
        tl_off = self.agy_monitor.clean_monitor_timeline(mon_off, five_h_to_weekly=0.25)
        corr_off, _ = self.agy_usage.apply_local_token_correction(tl_off, [off_turn], rates_both, five_h_to_weekly=0.25)
        bursts_off = self.dashboard_data._build_external_bursts(corr_off, [off_turn], weekly_rates=rates_both, max_bursts=10)
        self.assertEqual(bursts_off, [])

    def test_inplace_weekly_reset_preserves_history_and_reconciles_windows(self):
        tz8 = timezone(timedelta(hours=8))
        same_reset_iso = "2026-12-26T22:02:32Z"  # 2026-12-27 06:02:32 +08:00 -> sched start Dec 20 06:02
        g5_reset_iso = "2026-12-25T05:00:00Z"

        def _mk_row(dt_obj, g5, gw, idle_sec=10.0, active=1, events=None, res_gw=same_reset_iso):
            ts_v = dt_obj.timestamp()
            return {
                "ts": round(ts_v, 3),
                "iso": dt_obj.isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": idle_sec,
                "localActive": active,
                "g5": g5,
                "gw": gw,
                "c5": 0.0,
                "cw": 0.0,
                "dg5": 0.0,
                "dgw": 0.0,
                "dc5": 0.0,
                "dcw": 0.0,
                "events": list(events or []),
                "resets": {"g5": g5_reset_iso, "gw": res_gw, "c5": "", "cw": ""},
                "accountId": "acct_inplace_1",
            }

        # Pre-reset history from Dec 24 12:00..Dec 25 07:33 rising 70.0 -> 80.0 (Dec 24) -> 82.7907 (Dec 25),
        # then sustained in-place reset at Dec 25 07:34:24 with unchanged resets.gw.
        t_d1 = datetime(2026, 12, 24, 12, 0, 0, tzinfo=tz8)
        t_d1_end = datetime(2026, 12, 24, 23, 59, 0, tzinfo=tz8)
        t_pre0 = datetime(2026, 12, 25, 0, 10, 0, tzinfo=tz8)
        t_pre1 = datetime(2026, 12, 25, 7, 32, 23, tzinfo=tz8)
        t_pre2 = datetime(2026, 12, 25, 7, 33, 23, tzinfo=tz8)
        t_rst = datetime(2026, 12, 25, 7, 34, 24, tzinfo=tz8)
        t_post1 = datetime(2026, 12, 25, 7, 35, 24, tzinfo=tz8)
        t_post2 = datetime(2026, 12, 25, 8, 10, 0, tzinfo=tz8)
        t_post3 = datetime(2026, 12, 25, 8, 11, 0, tzinfo=tz8)

        mon_rows = [
            _mk_row(t_d1, 0.0, 70.0, idle_sec=600.0, active=0),
            _mk_row(t_d1_end, 0.0, 80.0, idle_sec=600.0, active=0),
            _mk_row(t_pre0, 0.0, 80.0, idle_sec=600.0, active=0),
            _mk_row(t_pre1, 0.0, 82.7907, idle_sec=600.0, active=0),
            _mk_row(t_pre2, 0.0, 82.7907, idle_sec=600.0, active=0),
            _mk_row(t_rst, 0.0, 0.0, idle_sec=600.0, active=0, events=["rollback:gw(-82.7907%)"]),
            _mk_row(t_post1, 0.0, 0.0, idle_sec=600.0, active=0),
            _mk_row(t_post2, 2.0, 0.5, idle_sec=5.0, active=1),
            _mk_row(t_post3, 2.0, 0.5, idle_sec=65.0, active=0),
        ]

        tl = self.agy_monitor.clean_monitor_timeline(mon_rows, five_h_to_weekly=0.25)
        self.assertEqual(len(tl), len(mon_rows))
        # Pre-reset history preserved (not flattened to 0 by Pass 2 smin)
        self.assertAlmostEqual(tl[0]["gw"], 70.0, places=4)
        self.assertAlmostEqual(tl[1]["gw"], 80.0, places=4)
        self.assertAlmostEqual(tl[4]["gw"], 82.7907, places=4)
        self.assertFalse(tl[4]["window_resets"]["gw"])
        self.assertFalse(tl[4]["in_place_resets"]["gw"])
        # Reset tick properly flagged and confirmed
        self.assertAlmostEqual(tl[5]["gw"], 0.0, places=4)
        self.assertTrue(tl[5]["window_resets"]["gw"])
        self.assertTrue(tl[5]["reset_flags"]["gw"])
        self.assertTrue(tl[5]["in_place_resets"]["gw"])
        self.assertTrue(tl[5]["window_confirmed"]["gw"])
        # Post-reset curve clean
        self.assertAlmostEqual(tl[7]["gw"], 0.5, places=4)
        self.assertAlmostEqual(tl[7]["dgw"], 0.5, places=4)
        self.assertFalse(tl[7]["in_place_resets"]["gw"])

        # detect_quota_week_start anchors to in-place reset timestamp (not Dec 20 06:02)
        wk_start = self.agy_usage.detect_quota_week_start(
            [], datetime(2026, 12, 18, 8, 0, 0), monitor_rows=mon_rows, pool_key="gemini_weekly", clean_rows=tl
        )
        self.assertEqual(wk_start, datetime(2026, 12, 25, 7, 34, 24))

        # Ledger turns: one before reset (Dec 24 12:30, 2.0%), one after reset (Dec 25 08:09..08:10, 0.5%)
        rates = {"gemini-4-neon-high": 0.5}
        turn_pre = {
            "startTs": (t_d1 + timedelta(minutes=25)).timestamp(),
            "ts": (t_d1 + timedelta(minutes=30)).timestamp(),
            "startIso": (t_d1 + timedelta(minutes=25)).isoformat(timespec="seconds"),
            "endIso": (t_d1 + timedelta(minutes=30)).isoformat(timespec="seconds"),
            "status": "ok",
            "model": "gemini-4-neon-high",
            "invocations": 1,
            "tokens": {"input": 4_000_000, "cacheRead": 0, "output": 0, "billedSteps": 1},
        }
        turn_post = {
            "startTs": (t_post2 - timedelta(seconds=30)).timestamp(),
            "ts": t_post2.timestamp(),
            "startIso": (t_post2 - timedelta(seconds=30)).isoformat(timespec="seconds"),
            "endIso": t_post2.isoformat(timespec="seconds"),
            "status": "ok",
            "model": "gemini-4-neon-high",
            "invocations": 1,
            "tokens": {"input": 1_000_000, "cacheRead": 0, "output": 0, "billedSteps": 1},
        }
        ledger = [turn_pre, turn_post]

        # Week reconciliation (since in-place reset): only post-reset 0.5% local / 0.5% pool
        rec_wk = self.agy_usage.reconcile_shared_pools(
            ledger, mon_rows, rates, wk_start, five_h_to_weekly=0.25
        )
        self.assertEqual(rec_wk["sinceIso"], "2026-12-25 07:34")
        self.assertAlmostEqual(rec_wk["gemini"]["poolTotal"], 0.5, places=4)
        self.assertAlmostEqual(rec_wk["gemini"]["localEst"], 0.5, places=4)
        self.assertAlmostEqual(rec_wk["gemini"]["externalTotal"], 0.0, places=4)

        # Today reconciliation (since Dec 25 00:00): 80.0->82.7907 (+2.7907) + 0.0->0.5 (+0.5) = 3.2907
        rec_today = self.agy_usage.reconcile_shared_pools(
            ledger, mon_rows, rates, datetime(2026, 12, 25, 0, 0, 0), five_h_to_weekly=0.25
        )
        self.assertAlmostEqual(rec_today["gemini"]["poolTotal"], 3.2907, places=4)
        self.assertAlmostEqual(rec_today["gemini"]["localEst"], 0.5, places=4)

        # 24h / 7d reconciliation (since Dec 24 08:11): 70.0->82.7907 (+12.7907) + 0.5 = 13.2907
        rec_24h = self.agy_usage.reconcile_shared_pools(
            ledger, mon_rows, rates, datetime(2026, 12, 24, 8, 11, 0), five_h_to_weekly=0.25
        )
        self.assertAlmostEqual(rec_24h["gemini"]["poolTotal"], 13.2907, places=4)
        self.assertAlmostEqual(rec_24h["gemini"]["localEst"], 2.5, places=4)

        rec_7d = self.agy_usage.reconcile_shared_pools(
            ledger, mon_rows, rates, datetime(2026, 12, 18, 8, 11, 0), five_h_to_weekly=0.25
        )
        self.assertAlmostEqual(rec_7d["gemini"]["poolTotal"], 13.2907, places=4)
        self.assertAlmostEqual(rec_7d["gemini"]["localEst"], 2.5, places=4)

    def test_inplace_reset_post_bounce_guard_and_live_snap_sanitization(self):
        now_ts = time.time()
        same_reset_iso = datetime.fromtimestamp(now_ts + 2 * 86400.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        def _row(offset_sec, gw):
            ts_v = now_ts + offset_sec
            return {
                "ts": round(ts_v, 3),
                "iso": datetime.fromtimestamp(ts_v).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": 600.0,
                "localActive": 0,
                "g5": 0.0,
                "gw": gw,
                "c5": 0.0,
                "cw": 0.0,
                "events": [],
                "resets": {"g5": "", "gw": same_reset_iso, "c5": "", "cw": ""},
                "accountId": "acct_bounce_1",
            }

        # Pre-reset 82.79 -> in-place reset 0.0 -> stale bounce 82.79 -> back to 0.0
        # -> grows to 2.0 -> another brief stale bounce 82.79 -> back to 2.0
        mon_rows = [
            _row(-600, 75.0),
            _row(-540, 82.79),
            _row(-480, 0.0),    # genuine in-place reset
            _row(-420, 82.79),  # post-reset stale replica bounce (<1.0 baseline)
            _row(-360, 0.0),
            _row(-300, 2.0),
            _row(-240, 2.0),
            _row(-180, 82.79),  # post-reset stale replica bounce (>=1.0 baseline)
            _row(-120, 2.0),
            _row(-60, 2.0),
        ]
        tl = self.agy_monitor.clean_monitor_timeline(mon_rows, five_h_to_weekly=0.25)
        rst_indices = [i for i, c in enumerate(tl) if c["window_resets"]["gw"]]
        # Only ONE window reset at index 2; both stale bounces stripped cleanly
        self.assertEqual(rst_indices, [2])
        self.assertTrue(tl[2]["in_place_resets"]["gw"])
        self.assertAlmostEqual(tl[1]["gw"], 82.79, places=4)
        self.assertAlmostEqual(tl[3]["gw"], 0.0, places=4)
        self.assertAlmostEqual(tl[7]["gw"], 2.0, places=4)
        self.assertAlmostEqual(tl[-1]["gw"], 2.0, places=4)

        # _sanitize_live_snap_against_clean filters stale pre-reset 82.79% reading
        live_stale = {
            "accountId": "acct_bounce_1",
            "pools": {
                "gemini_weekly": {"usedPercent": 82.79, "resetsAt": same_reset_iso},
            },
        }
        san = self.dashboard_data._sanitize_live_snap_against_clean(live_stale, tl)
        self.assertTrue(san["pools"]["gemini_weekly"].get("staleReplicaFiltered"))
        self.assertAlmostEqual(san["pools"]["gemini_weekly"]["usedPercent"], 2.0, places=4)

        # Normal live reading with small pre-reservation (4.0%) is NOT clamped
        live_normal = {
            "accountId": "acct_bounce_1",
            "pools": {
                "gemini_weekly": {"usedPercent": 4.0, "resetsAt": same_reset_iso},
            },
        }
        san_ok = self.dashboard_data._sanitize_live_snap_against_clean(live_normal, tl)
        self.assertFalse(san_ok["pools"]["gemini_weekly"].get("staleReplicaFiltered", False))
        self.assertAlmostEqual(san_ok["pools"]["gemini_weekly"]["usedPercent"], 4.0, places=4)

        # Stale timeline (>180s old) does NOT clamp live reading (protects post-sleep catch-up)
        tl_old = [dict(c, ts=c["ts"] - 600.0) for c in tl]
        san_old = self.dashboard_data._sanitize_live_snap_against_clean(live_stale, tl_old)
        self.assertFalse(san_old["pools"]["gemini_weekly"].get("staleReplicaFiltered", False))
        self.assertAlmostEqual(san_old["pools"]["gemini_weekly"]["usedPercent"], 82.79, places=4)

    def test_inplace_reset_non_regression_phantoms_refunds_sleep_and_run_tick(self):
        tz8 = timezone(timedelta(hours=8))
        same_reset_iso = "2026-12-26T22:02:32Z"
        next_reset_iso = "2027-01-02T22:02:32Z"
        stale_old_reset_iso = "2026-12-19T22:02:32Z"
        base_dt = datetime(2026, 12, 25, 7, 0, 0, tzinfo=tz8)

        def _seq(vals, resets=None):
            rows = []
            for idx, v in enumerate(vals):
                dt = base_dt + timedelta(minutes=idx)
                r_gw = resets[idx] if resets is not None else same_reset_iso
                rows.append({
                    "ts": round(dt.timestamp(), 3),
                    "iso": dt.isoformat(timespec="seconds"),
                    "ok": True,
                    "idleSec": 600.0,
                    "localActive": 0,
                    "g5": 0.0,
                    "gw": v,
                    "c5": 0.0,
                    "cw": 0.0,
                    "events": [],
                    "resets": {"g5": "", "gw": r_gw, "c5": "", "cw": ""},
                    "accountId": "acct_nr_1",
                })
            return rows

        # 1. 1-tick phantom zero rejected and repaired by Pass 1
        tl_p1 = self.agy_monitor.clean_monitor_timeline(_seq([80.0, 82.79, 0.0, 82.79, 82.79]))
        self.assertFalse(any(c["window_resets"]["gw"] for c in tl_p1))
        self.assertFalse(any(c["in_place_resets"]["gw"] for c in tl_p1))
        self.assertAlmostEqual(tl_p1[2]["gw"], 82.79, places=4)

        # 2. 2-tick phantom zero rejected and repaired by Pass 1
        tl_p2 = self.agy_monitor.clean_monitor_timeline(_seq([80.0, 82.79, 0.0, 0.0, 82.79, 82.79]))
        self.assertFalse(any(c["window_resets"]["gw"] for c in tl_p2))
        self.assertAlmostEqual(tl_p2[2]["gw"], 82.79, places=4)
        self.assertAlmostEqual(tl_p2[3]["gw"], 82.79, places=4)

        # 3. Live 1-tick tail drop protects history but stays unconfirmed (window_confirmed=False)
        tl_tail = self.agy_monitor.clean_monitor_timeline(_seq([80.0, 82.79, 0.0]))
        self.assertAlmostEqual(tl_tail[1]["gw"], 82.79, places=4)
        self.assertTrue(tl_tail[2]["window_resets"]["gw"])
        self.assertTrue(tl_tail[2]["in_place_resets"]["gw"])
        self.assertFalse(tl_tail[2]["window_confirmed"]["gw"])

        # 4. Small pre-reservation refunds (<=5%) are NOT split as in-place resets
        for vals in ([80.0, 82.79, 79.48, 79.48], [8.0, 10.0, 5.0, 5.0], [3.0, 5.0, 0.0, 0.0]):
            tl_ref = self.agy_monitor.clean_monitor_timeline(_seq(vals))
            self.assertFalse(any(c["window_resets"]["gw"] for c in tl_ref), msg=f"vals={vals}")
            self.assertFalse(any(c["in_place_resets"]["gw"] for c in tl_ref), msg=f"vals={vals}")

        # 5. Normal scheduled reset after sleep (resetsAt advances by +7d):
        #    in_place_resets=False and detect_quota_week_start returns sched_start_dt (06:02), NOT wake time (09:00)
        t_sleep0 = datetime(2026, 12, 27, 4, 59, 0, tzinfo=tz8)
        t_sleep1 = datetime(2026, 12, 27, 5, 0, 0, tzinfo=tz8)
        t_wake0 = datetime(2026, 12, 27, 9, 0, 0, tzinfo=tz8)
        t_wake1 = datetime(2026, 12, 27, 9, 1, 0, tzinfo=tz8)
        mon_sleep = [
            {"ts": t_sleep0.timestamp(), "iso": t_sleep0.isoformat(timespec="seconds"), "ok": True, "idleSec": 600.0, "localActive": 0, "g5": 0.0, "gw": 50.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": {"g5": "", "gw": same_reset_iso, "c5": "", "cw": ""}, "accountId": "acct_nr_1"},
            {"ts": t_sleep1.timestamp(), "iso": t_sleep1.isoformat(timespec="seconds"), "ok": True, "idleSec": 600.0, "localActive": 0, "g5": 0.0, "gw": 50.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": {"g5": "", "gw": same_reset_iso, "c5": "", "cw": ""}, "accountId": "acct_nr_1"},
            {"ts": t_wake0.timestamp(), "iso": t_wake0.isoformat(timespec="seconds"), "ok": True, "idleSec": 600.0, "localActive": 0, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "events": ["reset:gw"], "resets": {"g5": "", "gw": next_reset_iso, "c5": "", "cw": ""}, "accountId": "acct_nr_1"},
            {"ts": t_wake1.timestamp(), "iso": t_wake1.isoformat(timespec="seconds"), "ok": True, "idleSec": 600.0, "localActive": 0, "g5": 0.0, "gw": 0.0, "c5": 0.0, "cw": 0.0, "events": [], "resets": {"g5": "", "gw": next_reset_iso, "c5": "", "cw": ""}, "accountId": "acct_nr_1"},
        ]
        tl_sleep = self.agy_monitor.clean_monitor_timeline(mon_sleep)
        self.assertTrue(tl_sleep[2]["window_resets"]["gw"])
        self.assertFalse(tl_sleep[2]["in_place_resets"]["gw"])
        expected_sched = self.agy_usage.parse_local_naive(next_reset_iso) - timedelta(days=7)
        wk_sleep = self.agy_usage.detect_quota_week_start(
            [], datetime(2026, 12, 20, 0, 0, 0), monitor_rows=mon_sleep, pool_key="gemini_weekly", clean_rows=tl_sleep
        )
        self.assertEqual(wk_sleep, expected_sched)

        # 6. Backward resetsAt stale-replica rollback is still rejected
        tl_stale = self.agy_monitor.clean_monitor_timeline(
            _seq([10.0, 12.0, 82.0, 12.0], resets=[same_reset_iso, same_reset_iso, stale_old_reset_iso, same_reset_iso])
        )
        self.assertFalse(any(c["window_resets"]["gw"] for c in tl_stale))
        self.assertAlmostEqual(tl_stale[2]["gw"], 12.0, places=4)

        # 7. run_tick() emits BOTH reset:gw and in_place_reset:gw on same-resetsAt sharp drop
        with tempfile.TemporaryDirectory() as td:
            mon_path = os.path.join(td, "monitor.jsonl")
            acct_path = os.path.join(td, "accounts.json")
            led_path = os.path.join(td, "ledger.jsonl")
            prev_rec = {
                "ts": round(time.time() - 60.0, 3),
                "iso": datetime.fromtimestamp(time.time() - 60.0).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "g5": 10.0,
                "gw": 82.7907,
                "c5": 0.0,
                "cw": 0.0,
                "dg5": 0.0,
                "dgw": 0.0,
                "dc5": 0.0,
                "dcw": 0.0,
                "events": [],
                "resets": {"g5": "2026-12-25T05:00:00Z", "gw": same_reset_iso, "c5": "", "cw": ""},
                "accountId": "acct_tick_1",
            }
            with open(mon_path, "w", encoding="utf-8") as f:
                f.write(json.dumps(prev_rec) + "\n")

            fake_wins = {
                "gemini_5h": {"used": 10.0, "resetsAt": "2026-12-25T05:00:00Z"},
                "gemini_weekly": {"used": 0.0, "resetsAt": same_reset_iso},
                "claude_gpt_5h": {"used": 0.0, "resetsAt": ""},
                "claude_gpt_weekly": {"used": 0.0, "resetsAt": ""},
                "__meta__": {
                    "accountId": "acct_tick_1",
                    "accountLabel": "test",
                    "plan": "ultra",
                    "planName": "Ultra",
                    "billingMode": "subscription",
                },
            }
            with mock.patch.object(self.agy_monitor, "DATA_DIR", td), \
                 mock.patch.object(self.agy_monitor, "MONITOR_LOG", mon_path), \
                 mock.patch.object(self.agy_monitor, "ACCOUNTS_PATH", acct_path), \
                 mock.patch.object(self.agy_monitor, "LEDGER_PATH", led_path), \
                 mock.patch.object(self.agy_monitor, "record_account_seen", return_value=None), \
                 mock.patch.object(self.agy_monitor, "maybe_auto_claim_legacy_account", return_value=""), \
                 mock.patch.object(self.agy_monitor, "get_local_idle_seconds", return_value=(600.0, 0)), \
                 mock.patch.object(self.agy_monitor, "probe_antigravity_quota", return_value=(True, "", fake_wins, 5)):
                rec = self.agy_monitor.run_tick()

            self.assertTrue(rec["ok"])
            self.assertTrue(rec["changed"])
            self.assertIn("reset:gw", rec["events"])
            self.assertIn("in_place_reset:gw", rec["events"])
            self.assertAlmostEqual(rec["dgw"], 0.0, places=6)
            # Confirm reset:gw keeps valid split(":", 1)[1] format for summarize_clean_rows / is_monitor_change_row
            self.assertFalse(self.agy_monitor.is_monitor_change_row(rec))

    def test_rule_b_preserves_idle_external_stepped_spend_and_filters_phantom_bursts(self):
        base_ts = 1798160000.0
        resets_ok = {"g5": "2099-01-01T14:00:00Z", "gw": "2099-01-07T07:00:00Z", "c5": "", "cw": ""}

        def _row(dt_sec, g5, gw, idle_sec, la=0, ev=None):
            return {
                "ts": base_ts + dt_sec,
                "iso": datetime.fromtimestamp(base_ts + dt_sec).astimezone().isoformat(timespec="seconds"),
                "ok": True,
                "idleSec": idle_sec,
                "localActive": la,
                "g5": g5,
                "gw": gw,
                "c5": 0.0,
                "cw": 0.0,
                "events": list(ev or []),
                "resets": resets_ok,
            }

        # Replicate live 2026-12-25 pattern:
        # 1) Local turn (+0.0834% gw / +0.3336% g5)
        # 2) Pure-idle external stepped +1% blocks: g5 0.3349 -> 6.5915 (+6.2566%),
        #    gw 0.0837 -> 2.0841 (+2.0003%), leaving inv = +0.4362%
        # 3) Local active 4:1 usage (+1.2003% gw / +4.8014% g5)
        # 4) Active +1% pre-reservation open (+1.0% g5 / +1.0% gw -> inv = +1.1862%)
        rows_pre_open = [
            _row(0.0, 0.0, 0.0, 600.0, 0),
            _row(60.0, 0.3336, 0.0834, 2.0, 1),
            _row(1600.0, 0.3349, 0.0837, 1540.0, 0),
            _row(1660.0, 1.5902, 1.0837, 1600.0, 0),
            _row(1720.0, 2.5902, 1.0837, 1660.0, 0),
            _row(2020.0, 3.5915, 2.0841, 1960.0, 0),
            _row(2320.0, 4.5915, 2.0841, 2260.0, 0),
            _row(2560.0, 5.5915, 2.0841, 2500.0, 0),
            _row(2740.0, 6.5915, 2.0841, 2680.0, 0),
            _row(3540.0, 11.3929, 3.2844, 5.0, 2),
        ]
        rows_with_active_open = rows_pre_open + [
            _row(3600.0, 12.3929, 4.2844, 1.0, 2),
        ]
        # Ultra 5x neon rate = 0.50%/1M; 166,800 -> 0.0834%, 2,400,600 -> 1.2003%
        ledger = [
            {
                "ts": base_ts + 60.0,
                "startTs": base_ts + 20.0,
                "startIso": datetime.fromtimestamp(base_ts + 20.0).astimezone().isoformat(timespec="seconds"),
                "endIso": datetime.fromtimestamp(base_ts + 60.0).astimezone().isoformat(timespec="seconds"),
                "model": "gemini-4-neon-high",
                "status": "ok",
                "invocations": 1,
                "tokens": {"input": 166800, "cacheRead": 0, "output": 0, "billedSteps": 1},
            },
            {
                "ts": base_ts + 3540.0,
                "startTs": base_ts + 3000.0,
                "startIso": datetime.fromtimestamp(base_ts + 3000.0).astimezone().isoformat(timespec="seconds"),
                "endIso": datetime.fromtimestamp(base_ts + 3540.0).astimezone().isoformat(timespec="seconds"),
                "model": "gemini-4-neon-high",
                "status": "ok",
                "invocations": 4,
                "tokens": {"input": 2400600, "cacheRead": 0, "output": 0, "billedSteps": 4},
            },
        ]
        since_dt = datetime.fromtimestamp(base_ts - 60.0)

        # (a) Branch 2 (0.08 <= ex_tail < 0.45): idle stepped external spend preserved
        clean_b2 = self.agy_monitor.clean_monitor_timeline(rows_pre_open, five_h_to_weekly=0.25)
        corr_b2, _ = self.agy_usage.apply_local_token_correction(
            clean_b2, ledger, {}, five_h_to_weekly=0.25, rate_preset="ultra_5x"
        )
        rec_b2 = self.agy_usage.reconcile_shared_pools(
            ledger,
            rows_pre_open,
            {},
            since_dt,
            mon_summary=self.agy_monitor.summarize_clean_rows(rows_pre_open, corr_b2, since_ts=since_dt.timestamp()),
            five_h_to_weekly=0.25,
            rate_preset="ultra_5x",
        )["gemini"]
        self.assertAlmostEqual(rec_b2["monIdleOnline"], 1.5645, delta=0.02)
        self.assertAlmostEqual(rec_b2["externalTotal"], 1.5645, delta=0.02)
        self.assertAlmostEqual(rec_b2["pendingPreReservation"], 0.4362, delta=0.02)

        # (b) Branch 1 (ex_tail = 1.1862 after active +1% open): external ~1.56% preserved,
        # pendingPreReservation bounded to ~1.44% (not ~2.87%!), real burst emitted, zero -0.00% burst
        clean_b1 = self.agy_monitor.clean_monitor_timeline(rows_with_active_open, five_h_to_weekly=0.25)
        corr_b1, _ = self.agy_usage.apply_local_token_correction(
            clean_b1, ledger, {}, five_h_to_weekly=0.25, rate_preset="ultra_5x"
        )
        rec_b1 = self.agy_usage.reconcile_shared_pools(
            ledger,
            rows_with_active_open,
            {},
            since_dt,
            mon_summary=self.agy_monitor.summarize_clean_rows(
                rows_with_active_open, corr_b1, since_ts=since_dt.timestamp()
            ),
            five_h_to_weekly=0.25,
            rate_preset="ultra_5x",
        )["gemini"]
        self.assertAlmostEqual(rec_b1["monIdleOnline"], 1.5645, delta=0.02)
        self.assertAlmostEqual(rec_b1["externalTotal"], 1.5645, delta=0.02)
        self.assertAlmostEqual(rec_b1["pendingPreReservation"], 1.4362, delta=0.05)

        bursts_b1 = self.dashboard_data._build_external_bursts(
            corr_b1, ledger, weekly_rates={}, rate_preset="ultra_5x"
        )
        self.assertEqual(len(bursts_b1), 1)
        self.assertEqual(bursts_b1[0]["pool"], "gemini")
        self.assertAlmostEqual(bursts_b1[0]["gwDelta"], 1.5645, delta=0.02)
        self.assertTrue(all(b["gwDelta"] >= 0.005 or b["cwDelta"] >= 0.005 for b in bursts_b1))

        # (c) Partial refund settling inv down to 0.7500 leaves exactly 1.00% pending active hold
        rows_after_ref = rows_with_active_open + [
            _row(4000.0, 11.4151, 3.5997, 20.0, 1, ev=["rollback:g5(-0.9778%)", "rollback:gw(-0.6847%)"]),
            _row(4060.0, 11.7790, 3.6907, 5.0, 1),
        ]
        clean_ref = self.agy_monitor.clean_monitor_timeline(rows_after_ref, five_h_to_weekly=0.25)
        corr_ref, meta_ref = self.agy_usage.apply_local_token_correction(
            clean_ref, ledger, {}, five_h_to_weekly=0.25, rate_preset="ultra_5x"
        )
        self.assertAlmostEqual(meta_ref["pendingPreReservationGw"], 1.0, places=2)
        self.assertAlmostEqual(corr_ref[-1]["gw"], 2.6907, places=2)

        # (d) Brief 1-tick unburned idle pre-reservation (+1.0 g5 / +1.0 gw, inv=+0.75) stays stripped
        rows_brief_idle = [
            _row(0.0, 0.3336, 0.0834, 494.0, 0),
            _row(60.0, 1.3336, 1.0834, 554.0, 0),
        ]
        clean_brief = self.agy_monitor.clean_monitor_timeline(rows_brief_idle, five_h_to_weekly=0.25)
        corr_brief, meta_brief = self.agy_usage.apply_local_token_correction(
            clean_brief, [], {}, five_h_to_weekly=0.25, rate_preset="ultra_5x"
        )
        self.assertAlmostEqual(meta_brief["pendingPreReservationGw"], 1.0, places=3)
        self.assertAlmostEqual(corr_brief[-1]["dgw_idle_on"], 0.0, places=3)

        # (e) Active local multi-layer (5 x +1% opens + g5-only opens) still strips cleanly
        rows_local_multi = [
            _row(0.0, 0.0, 0.0, 5.0, 1),
            _row(60.0, 1.0, 1.0, 5.0, 1),
            _row(120.0, 2.0, 2.0, 5.0, 1),
            _row(180.0, 3.0, 2.0, 5.0, 1),  # g5-only open while local active
            _row(240.0, 4.0, 3.0, 5.0, 1),
            _row(300.0, 5.0, 4.0, 5.0, 1),
            _row(360.0, 6.0, 4.0, 5.0, 1),  # g5-only open while local active
            _row(420.0, 7.0, 5.0, 5.0, 1),
            _row(480.0, 7.8, 5.2, 5.0, 1),  # +0.20% real local turn
        ]
        led_local_multi = [
            {
                "ts": base_ts + 480.0,
                "startTs": base_ts + 425.0,
                "startIso": datetime.fromtimestamp(base_ts + 425.0).astimezone().isoformat(timespec="seconds"),
                "endIso": datetime.fromtimestamp(base_ts + 480.0).astimezone().isoformat(timespec="seconds"),
                "model": "gemini-4-neon-high",
                "status": "ok",
                "invocations": 1,
                "tokens": {"input": 400000, "cacheRead": 0, "output": 0, "billedSteps": 1},
            }
        ]
        rec_multi = self.agy_usage.reconcile_shared_pools(
            led_local_multi, rows_local_multi, {}, since_dt, five_h_to_weekly=0.25, rate_preset="ultra_5x"
        )["gemini"]
        self.assertAlmostEqual(rec_multi["localEst"], 0.20, places=3)
        self.assertAlmostEqual(rec_multi["poolTotal"], 0.20, places=3)
        self.assertAlmostEqual(rec_multi["externalTotal"], 0.0, places=3)
        self.assertAlmostEqual(rec_multi["pendingPreReservation"], 5.0, places=2)

        # (f) _build_external_bursts filters phantom -0.00% Gemini burst (gwDelta < 0.005 even if g5Delta >= 0.05)
        phantom_rows = [
            {
                "ts": base_ts + 100.0,
                "iso": datetime.fromtimestamp(base_ts + 100.0).astimezone().isoformat(timespec="seconds"),
                "g5": 1.33, "gw": 0.0841, "raw_gw": 1.0841, "c5": 0.0, "cw": 0.0,
                "dg5": 1.0027, "dgw": 0.0007, "dc5": 0.0, "dcw": 0.0,
                "dgw_active": 0.0, "dgw_idle_on": 0.0007, "dgw_offline": 0.0,
                "token_corrected_gw": 0.0, "idle": True, "offline_gap": False,
                "pool_gaps": {"gw": 60.0, "cw": 60.0}, "gap_sec": 60.0,
                "window_resets": {"g5": False, "gw": False, "c5": False, "cw": False},
            },
            {
                "ts": base_ts + 3000.0,
                "iso": datetime.fromtimestamp(base_ts + 3000.0).astimezone().isoformat(timespec="seconds"),
                "g5": 1.33, "gw": 0.0845, "raw_gw": 0.0845, "c5": 2.0, "cw": 0.50,
                "dg5": 0.20, "dgw": 0.0004, "dc5": 2.0, "dcw": 0.50,
                "dgw_active": 0.0, "dgw_idle_on": 0.0004, "dgw_offline": 0.0,
                "token_corrected_gw": 0.0, "idle": True, "offline_gap": False,
                "pool_gaps": {"gw": 60.0, "cw": 60.0}, "gap_sec": 60.0,
                "window_resets": {"g5": False, "gw": False, "c5": False, "cw": False},
            },
        ]
        f_bursts = self.dashboard_data._build_external_bursts(phantom_rows, [], weekly_rates={})
        self.assertEqual(len(f_bursts), 1)
        self.assertEqual(f_bursts[0]["pool"], "claude_gpt")
        self.assertAlmostEqual(f_bursts[0]["cwDelta"], 0.50, places=4)
        self.assertEqual(f_bursts[0]["gwDelta"], 0.0)

    def test_recent_changes_merge_no_starvation_offline_reset_and_concurrent(self):
        base_ts = time.time() - 72 * 3600.0

        def _mk_clean(
            offset_s,
            gw,
            dgw=0.0,
            cw=0.0,
            dcw=0.0,
            idle=False,
            gap_sec=60.0,
            pg_gw=None,
            pg_cw=None,
            win_resets=None,
            in_place=None,
            dgw_active=None,
            dgw_idle_on=None,
            dgw_offline=None,
            idle_sec=5.0,
            local_active=1,
        ):
            ts_v = base_ts + offset_s
            iso_v = datetime.fromtimestamp(ts_v).astimezone().isoformat(timespec="seconds")
            wr = {"g5": False, "gw": False, "c5": False, "cw": False}
            if win_resets:
                wr.update(win_resets)
            ip = {"g5": False, "gw": False, "c5": False, "cw": False}
            if in_place:
                ip.update(in_place)
            pg = {
                "g5": gap_sec,
                "gw": gap_sec if pg_gw is None else pg_gw,
                "c5": gap_sec,
                "cw": gap_sec if pg_cw is None else pg_cw,
            }
            item = {
                "ts": ts_v,
                "iso": iso_v,
                "g5": gw * 4.0,
                "gw": gw,
                "c5": cw * 4.0,
                "cw": cw,
                "dg5": dgw * 4.0,
                "dgw": dgw,
                "dc5": dcw * 4.0,
                "dcw": dcw,
                "gap_sec": gap_sec,
                "offline_gap": gap_sec > 300.0,
                "pool_gaps": pg,
                "window_resets": wr,
                "in_place_resets": ip,
                "idle": idle,
                "orig_row": {
                    "iso": iso_v,
                    "dg5": dgw * 4.0,
                    "dgw": dgw,
                    "idleSec": idle_sec,
                    "localActive": local_active,
                },
            }
            if dgw_active is not None or dgw_idle_on is not None or dgw_offline is not None:
                item["dgw_active"] = float(dgw_active or 0.0)
                item["dgw_idle_on"] = float(dgw_idle_on or 0.0)
                item["dgw_offline"] = float(dgw_offline or 0.0)
            return item

        # 1) Offline + reset coexistence, in-place weekly reset, sub-0.005 idle suppression,
        #    idle merge (<=20m), active merge (<=15m), concurrent burst attribution, and >130 active runs no-starvation.
        rows = [
            # Baseline tick before offline+reset
            _mk_clean(0.0, gw=40.0, cw=10.0),
            # Offline gap + g5 reset on the exact same tick (must emit BOTH reset and offline!)
            _mk_clean(
                7200.0,
                gw=54.5,
                dgw=14.5,
                cw=10.0,
                dcw=0.0,
                idle=True,
                gap_sec=7200.0,
                win_resets={"g5": True},
                dgw_active=0.0,
                dgw_idle_on=0.0,
                dgw_offline=14.5,
                idle_sec=7200.0,
                local_active=0,
            ),
            # Sub-display idle tick (< 0.005 alone) -> must be suppressed (no -0.00% row)
            _mk_clean(
                9000.0,
                gw=54.502,
                dgw=0.002,
                idle=True,
                dgw_active=0.0,
                dgw_idle_on=0.002,
                dgw_offline=0.0,
                idle_sec=600.0,
                local_active=0,
            ),
            # Two consecutive idle ticks 10m apart (0.30 + 0.45 = 0.75) -> merged into ONE idle run
            _mk_clean(
                11000.0,
                gw=54.802,
                dgw=0.30,
                idle=True,
                dgw_active=0.0,
                dgw_idle_on=0.30,
                dgw_offline=0.0,
                idle_sec=1200.0,
                local_active=0,
            ),
            _mk_clean(
                11600.0,
                gw=55.252,
                dgw=0.45,
                idle=True,
                dgw_active=0.0,
                dgw_idle_on=0.45,
                dgw_offline=0.0,
                idle_sec=1800.0,
                local_active=0,
            ),
            # In-place weekly Gemini reset: 55.252 -> 0.0 (17.2% -> 100% style)
            _mk_clean(
                15000.0,
                gw=0.0,
                dgw=0.0,
                cw=10.0,
                win_resets={"gw": True},
                in_place={"gw": True},
                dgw_active=0.0,
                dgw_idle_on=0.0,
                dgw_offline=0.0,
            ),
            # Active cluster (3 ticks within 10m) that overlaps a concurrent external burst
            _mk_clean(
                16000.0, gw=0.60, dgw=0.60, idle=False, dgw_active=0.60, dgw_idle_on=0.0, dgw_offline=0.0
            ),
            _mk_clean(
                16300.0, gw=1.50, dgw=0.90, idle=False, dgw_active=0.90, dgw_idle_on=0.0, dgw_offline=0.0
            ),
            _mk_clean(
                16600.0, gw=2.10, dgw=0.60, idle=False, dgw_active=0.60, dgw_idle_on=0.0, dgw_offline=0.0
            ),
        ]

        # Add 135 separate active runs (each separated by 20m > 15m merge threshold) to test starvation guard
        cur_gw = 2.10
        for i in range(135):
            off_s = 20000.0 + i * 1200.0
            cur_gw += 0.10
            rows.append(
                _mk_clean(
                    off_s,
                    gw=cur_gw,
                    dgw=0.10,
                    idle=False,
                    dgw_active=0.10,
                    dgw_idle_on=0.0,
                    dgw_offline=0.0,
                )
            )

        conc_start_iso = datetime.fromtimestamp(base_ts + 16000.0).strftime("%Y-%m-%d %H:%M:%S")
        conc_end_iso = datetime.fromtimestamp(base_ts + 16600.0).strftime("%Y-%m-%d %H:%M:%S")
        bursts_win = [
            {
                "startIso": conc_start_iso,
                "endIso": conc_end_iso,
                "durationMin": 10,
                "kind": "online",
                "pool": "gemini",
                "hasConcurrent": True,
                "hasIdleOnline": False,
                "concurrentGwDelta": 1.45,
                "gwDelta": 1.45,
                "g5Delta": 5.8,
                "cwDelta": 0.0,
                "tickCount": 3,
            }
        ]

        chgs = self.dashboard_data._build_recent_changes(rows, bursts_win, window="7d", mon_span_days=7.0)

        # No starvation: all resets & all external events must still be retained even after 135 active runs
        resets = [r for r in chgs if r["kind"] == "reset"]
        offs = [r for r in chgs if r["kind"] == "offline"]
        idles = [r for r in chgs if r["kind"] == "idle"]
        concs = [r for r in chgs if r.get("hasConcurrent")]

        self.assertEqual(len(resets), 2)
        self.assertEqual(resets[0]["resetPools"], ["gw"])
        self.assertEqual(resets[0]["inPlacePools"], ["gw"])
        self.assertAlmostEqual(resets[0]["prevGw"], 55.252, places=3)
        self.assertAlmostEqual(resets[0]["gw"], 0.0, places=3)
        self.assertIn("原地", resets[0]["tagHuman"])

        # Offline + reset coexistence on the 7200s tick
        self.assertEqual(resets[1]["resetPools"], ["g5"])
        self.assertEqual(resets[1]["inPlacePools"], [])
        self.assertEqual(len(offs), 1)
        self.assertAlmostEqual(offs[0]["dgw"], 14.5, places=3)
        self.assertAlmostEqual(offs[0]["gapSec"], 7200.0, places=1)

        # Sub-0.005 idle tick suppressed; two idle ticks merged into one 0.75% run
        self.assertEqual(len(idles), 1)
        self.assertAlmostEqual(idles[0]["dgw"], 0.75, places=4)
        self.assertEqual(idles[0]["tickCount"], 2)
        self.assertEqual(idles[0]["durationMin"], 10)

        # Active cluster merged into 1 run (2.10%) and annotated with concurrentGwDelta = 1.45%
        self.assertEqual(len(concs), 1)
        self.assertEqual(concs[0]["kind"], "active")
        self.assertEqual(concs[0]["tickCount"], 3)
        self.assertAlmostEqual(concs[0]["dgw"], 2.10, places=4)
        self.assertAlmostEqual(concs[0]["concurrentGwDelta"], 1.45, places=4)
        self.assertIn("含并发 -1.45%", concs[0]["tagHuman"])

        # Output is strictly newest-first
        end_isos = [r["endIso"] for r in chgs]
        self.assertEqual(end_isos, sorted(end_isos, reverse=True))

        # 2) Multi-run concurrent burst split proportionally without over-reporting
        split_rows = [
            _mk_clean(0.0, gw=1.0, dgw=1.0, idle=False, dgw_active=1.0, dgw_idle_on=0.0, dgw_offline=0.0),
            _mk_clean(300.0, gw=2.0, dgw=1.0, idle=True, dgw_active=0.0, dgw_idle_on=1.0, dgw_offline=0.0, idle_sec=300.0, local_active=0),
            _mk_clean(600.0, gw=5.0, dgw=3.0, idle=False, dgw_active=3.0, dgw_idle_on=0.0, dgw_offline=0.0),
        ]
        mixed_burst = [
            {
                "startIso": datetime.fromtimestamp(base_ts).strftime("%Y-%m-%d %H:%M:%S"),
                "endIso": datetime.fromtimestamp(base_ts + 600.0).strftime("%Y-%m-%d %H:%M:%S"),
                "durationMin": 10,
                "kind": "online",
                "pool": "gemini",
                "hasConcurrent": True,
                "hasIdleOnline": True,
                "concurrentGwDelta": 2.0,
                "gwDelta": 3.0,
                "g5Delta": 12.0,
                "cwDelta": 0.0,
                "tickCount": 3,
            }
        ]
        split_chgs = self.dashboard_data._build_recent_changes(split_rows, mixed_burst, window="24h", mon_span_days=1.0)
        split_concs = [r for r in split_chgs if r.get("hasConcurrent")]
        self.assertEqual(len(split_concs), 2)
        self.assertAlmostEqual(sum(r["concurrentGwDelta"] for r in split_concs), 2.0, places=4)
        self.assertAlmostEqual(split_concs[0]["concurrentGwDelta"], 1.5, places=4)
        self.assertAlmostEqual(split_concs[1]["concurrentGwDelta"], 0.5, places=4)


if __name__ == "__main__":
    unittest.main()
