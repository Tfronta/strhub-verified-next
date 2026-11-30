#!/usr/bin/env python3
"""Dispatch and verify the live parallel regression suite on GitHub Actions.

Unlike static snapshot unit tests, this script dispatches real `verify.yml`
trial runs from scratch using only each tool's public GitHub URL (resolving the
latest commit at `HEAD` unless an explicit branch/tag is listed), waits for all
parallel containers to finish, inspects the resulting `report.json` artifacts,
and checks that every control archetype preserves its expected outcome.
"""
from __future__ import annotations

import argparse
import glob
import json
import pathlib
import random
import shutil
import string
import subprocess
import sys
import tempfile
import time

ENGINE_REPO = "Tfronta/strhub-verified-next"
DEFAULT_BRANCH = "audit/strict-reproducibility"

# Archetype matrix: only public URL (+ optional explicit branch), zero stored recipes.
CONTROL_SUITE = [
    {
        "label": "HipSTR (HEAD)",
        "slug": "trial-hipstr-head",
        "repo": "https://github.com/tfwillems/HipSTR",
        "ref": "",
        "expect": "passes_step1_or_step2",
    },
    {
        "label": "straglr (HEAD)",
        "slug": "trial-straglr-head",
        "repo": "https://github.com/bcgsc/straglr",
        "ref": "",
        "expect": "passes_step2",
    },
    {
        "label": "LongTR (HEAD)",
        "slug": "trial-longtr-head",
        "repo": "https://github.com/gymrek-lab/LongTR",
        "ref": "",
        "expect": "passes_step2",
    },
    {
        "label": "STRetch (HEAD)",
        "slug": "trial-stretch-head",
        "repo": "https://github.com/Oshlack/STRetch",
        "ref": "",
        "expect": "attempted_step2",
    },
    {
        "label": "RepeatHMM (HEAD)",
        "slug": "trial-repeathmm-head",
        "repo": "https://github.com/WGLab/RepeatHMM",
        "ref": "",
        "expect": "stops_step2_install",
    },
    {
        "label": "STRspy (main HEAD)",
        "slug": "trial-strspy-head",
        "repo": "https://github.com/unique379r/strspy",
        "ref": "",
        "expect": "stops_step2_run",
    },
    {
        "label": "STRspy (STRspy2.0 branch)",
        "slug": "trial-strspy-v2",
        "repo": "https://github.com/unique379r/strspy",
        "ref": "STRspy2.0",
        "expect": "stops_step2_run",
    },
]


def _base36(n: int) -> str:
    chars = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    while n > 0:
        n, rem = divmod(n, 36)
        out.append(chars[rem])
    return "".join(reversed(out)) or "0"


def new_trial_id() -> str:
    ts = _base36(int(time.time() * 1000))
    rnd = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
    return f"tr_{ts}_{rnd}"


def check_expectation(expect: str, report: dict) -> tuple[bool, str]:
    g1 = report.get("gates") or {}
    t1_pass = bool(g1.get("runs") and g1.get("io"))
    ar = report.get("assisted_run") or {}
    t2_att = bool(ar.get("attempted"))
    t2_pass = bool(ar.get("passed"))
    g2 = ar.get("gates") or {}

    if expect == "passes_step1_or_step2":
        ok = t1_pass or t2_pass
        return ok, f"t1_pass={t1_pass}, t2_pass={t2_pass}"
    if expect == "passes_step2":
        ok = t2_att and t2_pass and bool(g2.get("runs") and g2.get("io"))
        return ok, f"t2_pass={t2_pass}, g2={g2}"
    if expect == "attempted_step2":
        ok = t2_att
        return ok, f"t2_attempted={t2_att}, t2_pass={t2_pass}, g2={g2}"
    if expect == "stops_step2_install":
        ok = t2_att and not t2_pass and not bool(g2.get("installs"))
        return ok, f"t2_att={t2_att}, installs={g2.get('installs')}, passed={t2_pass}"
    if expect == "stops_step2_run":
        ok = t2_att and not t2_pass and bool(g2.get("installs")) and not bool(g2.get("runs"))
        return ok, f"t2_att={t2_att}, installs={g2.get('installs')}, runs={g2.get('runs')}, passed={t2_pass}"
    return True, "unconstrained"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--branch", default=DEFAULT_BRANCH, help="Engine branch to dispatch on")
    ap.add_argument("--web-base", default="http://localhost:3005", help="Local web base URL for report links")
    ap.add_argument("--timeout-sec", type=int, default=900, help="Max seconds to wait for all parallel runs")
    args = ap.parse_args()

    dispatched = []
    print(f"Dispatching {len(CONTROL_SUITE)} parallel live trials on {ENGINE_REPO}@{args.branch}...", flush=True)
    for item in CONTROL_SUITE:
        tid = new_trial_id()
        cmd = [
            "gh", "workflow", "run", "verify.yml",
            "-R", ENGINE_REPO,
            "--ref", args.branch,
            "-f", f"tool={item['slug']}",
            "-f", f"repo={item['repo']}",
            "-f", f"ref={item['ref']}",
            "-f", f"dispatch_id={tid}",
            "-f", "mode=trial",
            "-f", "publish=false",
        ]
        subprocess.run(cmd, check=True)
        dispatched.append({**item, "trial_id": tid, "run_id": None, "status": "queued", "conclusion": None})
        print(f"  -> {item['label']:<26} dispatch_id={tid} ({args.web_base}/verified/trial/{tid})", flush=True)
        time.sleep(0.5)

    deadline = time.time() + args.timeout_sec
    while time.time() < deadline:
        res = subprocess.run(
            [
                "gh", "run", "list", "-R", ENGINE_REPO, "-b", args.branch, "-L", "40",
                "--json", "databaseId,displayTitle,status,conclusion",
            ],
            capture_output=True, text=True, check=True,
        )
        runs = json.loads(res.stdout)
        pending = 0
        for d in dispatched:
            match = next((r for r in runs if d["trial_id"] in (r.get("displayTitle") or "")), None)
            if match:
                d["run_id"] = match["databaseId"]
                d["status"] = match["status"]
                d["conclusion"] = match.get("conclusion")
            if d["status"] != "completed":
                pending += 1
        done_cnt = len(dispatched) - pending
        print(f"[{int(time.time())}s] {done_cnt}/{len(dispatched)} completed...", flush=True)
        if pending == 0:
            break
        time.sleep(15)

    all_ok = True
    tmp_root = pathlib.Path(tempfile.mkdtemp(prefix="strhub-reg-"))
    print("\n=== LIVE REGRESSION SUITE RESULTS ===")
    print(f"{'TOOL':<26} | {'COMMIT':<8} | {'STEP 1':<12} | {'STEP 2':<18} | {'CHECK':<6} | {'LOCAL TRIAL URL'}")
    print("-" * 125)
    try:
        for d in dispatched:
            url = f"{args.web_base}/verified/trial/{d['trial_id']}"
            if d["status"] != "completed" or not d["run_id"]:
                all_ok = False
                print(f"{d['label']:<26} | {'-':<8} | {'TIMEOUT':<12} | {d['status']:<18} | {'FAIL':<6} | {url}")
                continue
            sub = tmp_root / d["trial_id"]
            sub.mkdir(parents=True, exist_ok=True)
            dl = subprocess.run(
                ["gh", "run", "download", str(d["run_id"]), "-R", ENGINE_REPO, "-D", str(sub)],
                capture_output=True, text=True,
            )
            rfiles = [
                p for p in glob.glob(str(sub / "**" / "reports" / "*.json"), recursive=True)
                if not p.endswith((".badge.json", ".recipe.json"))
            ]
            if dl.returncode != 0 or not rfiles:
                all_ok = False
                print(f"{d['label']:<26} | {'-':<8} | {'NO_REPORT':<12} | {str(d['conclusion']):<18} | {'FAIL':<6} | {url}")
                continue
            rep = json.loads(pathlib.Path(rfiles[0]).read_text())
            sha = ((rep.get("source") or {}).get("ref") or "")[:8]
            g1 = rep.get("gates") or {}
            s1 = "PASS" if (g1.get("runs") and g1.get("io")) else f"stop:{rep.get('level')}"
            ar = rep.get("assisted_run") or {}
            if not ar.get("attempted"):
                s2 = f"skip:{ar.get('skip_reason_code') or '-'}"
            elif ar.get("passed"):
                s2 = f"PASS ({ar.get('level')})"
            else:
                s2 = f"stop:{ar.get('level')}"
            ok, detail = check_expectation(d["expect"], rep)
            if not ok:
                all_ok = False
            chk = "OK" if ok else "REGR!"
            print(f"{d['label']:<26} | {sha:<8} | {s1:<12} | {s2:<18} | {chk:<6} | {url}")
            if not ok:
                print(f"   !! Expectation '{d['expect']}' failed: {detail}")
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
