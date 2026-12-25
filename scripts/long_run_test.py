#!/usr/bin/env python3
"""Long-run multi-round test: weird req/resp + fuzz every round,
full PoC flow (run_all: unit/server-group/e2e/marketplace incl.
timeout/resend/disconnect/decrypt-failure) every N rounds.
Failures are classified and recorded, never swallowed.
Usage: long_run_test.py [--rounds 30] [--full-every 3] [--out PATH]
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path

HOME = Path.home()
PY = HOME / "workspace/api-relay-mqtt-ssh/poc/.venv/bin/python"
CORE = HOME / "workspace/projects/relay-sdk-core"
POC = HOME / "workspace/api-relay-mqtt-ssh/poc"
SUITES = [
    ("weird-http-390", [str(PY), "tests/test_weird_http.py"], CORE, 120),
    ("weird-chain-538", [str(PY), "tests/test_weird_response_chain.py"], CORE, 120),
    ("robustness-fuzz-316", [str(PY), "tests/test_robustness_fuzz.py"], CORE, 120),
]
FULL = ("full-flow-run_all-300", ["./scripts/run_all.sh"], POC, 600)

def run_suite(name, cmd, cwd, timeout):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        ok = p.returncode == 0
        tail = (p.stdout + p.stderr).strip().splitlines()[-3:]
        return {"suite": name, "ok": ok, "rc": p.returncode,
                "secs": round(time.time() - t0, 1), "tail": tail,
                "error_class": None if ok else "suite_failure"}
    except subprocess.TimeoutExpired:
        return {"suite": name, "ok": False, "rc": None,
                "secs": round(time.time() - t0, 1), "tail": [],
                "error_class": "timeout"}
    except Exception as e:  # classified, recorded, not swallowed
        return {"suite": name, "ok": False, "rc": None,
                "secs": round(time.time() - t0, 1),
                "tail": [f"{type(e).__name__}: {e}"],
                "error_class": "runner_error"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=30)
    ap.add_argument("--full-every", type=int, default=3)
    ap.add_argument("--out", default=str(HOME / "workspace/api-relay-mqtt-ssh/long-run/results.jsonl"))
    a = ap.parse_args()
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    total = failed = 0
    with out.open("a") as f:
        for r in range(1, a.rounds + 1):
            suites = list(SUITES)
            if a.full_every and r % a.full_every == 0:
                suites.append(FULL)
            for s in suites:
                res = run_suite(*s)
                res.update(round=r, ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
                f.write(json.dumps(res, ensure_ascii=False) + "\n"); f.flush()
                total += 1; failed += 0 if res["ok"] else 1
                print(f"round {r} {res['suite']}: {'PASS' if res['ok'] else 'FAIL ' + str(res['error_class'])} {res['secs']}s", flush=True)
    print(f"long-run: {total - failed}/{total} suite-runs PASS, {failed} failed -> {out}")
    return 1 if failed else 0

if __name__ == "__main__":
    raise SystemExit(main())
