#!/usr/bin/env python3
"""The guard of workstream M: a run against bench/baseline.json; exits 1 when a step exceeds its budget.

  python3 -I bench/budget.py --run bench/results/de.json [--engine ortolan] [--sizes sizes.json] [--load steps.json]

Budgets per step: shard size +3 %, keystroke p50 +5 % and p95 +10 %, resident memory +5 %; from load.py's ladder:
CPU per request at 1,000/s +5 %, capacity -5 %, memory of its own +10 %. A budget whose figure is missing on either
side is reported as not checked. `--write` stores the run as the new baseline.
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def figures(a):
    f = {}
    if a.run:
        r = json.load(open(a.run))[a.engine]
        k = r.get("latency_ms", {}).get("keystrokes", {})
        f["keystroke_p50_ms"], f["keystroke_p95_ms"] = k.get("p50"), k.get("p95")
        f["memory_mb"] = r.get("memory_mb", {}).get("VmRSS")
    if a.sizes:
        f["shard_bytes"] = json.load(open(a.sizes))
    if a.load:
        s = json.load(open(a.load))
        f["capacity"] = s.get("capacity_last_good")
        at = next((x for x in s["steps"] if x["rate"] == 1000), None)
        if at:
            f["cpu_ms_per_request_1000"] = at["resources"].get("stages", {}).get("cpu_ms_per_request")
            f["own_memory_mb_1000"] = at["resources"].get("rss_anon_mb_end")
    return f


RULES = [("keystroke_p50_ms", 1.05, "up"), ("keystroke_p95_ms", 1.10, "up"), ("memory_mb", 1.05, "up"),
         ("cpu_ms_per_request_1000", 1.05, "up"), ("capacity", 0.95, "down"), ("own_memory_mb_1000", 1.10, "up")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run")
    ap.add_argument("--engine", default="ortolan")
    ap.add_argument("--sizes", help="JSON {shard: bytes}")
    ap.add_argument("--load", help="load.py steps JSON")
    ap.add_argument("--baseline", default=f"{HERE}/baseline.json")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    now = figures(a)
    if a.write:
        json.dump(now, open(a.baseline, "w"), indent=1)
        print("baseline written")
        return
    base = json.load(open(a.baseline))
    bad = 0
    for k, factor, way in RULES:
        b, n = base.get(k), now.get(k)
        if b is None or n is None:
            print(f"   {k:26} not checked")
            continue
        ok = n <= b * factor if way == "up" else n >= b * factor
        bad += not ok
        print(f"{'ok  ' if ok else 'OVER'} {k:26} {b} -> {n} (budget x{factor})")
    for shard, size in (now.get("shard_bytes") or {}).items():
        b = (base.get("shard_bytes") or {}).get(shard)
        if b:
            ok = size <= b * 1.03
            bad += not ok
            print(f"{'ok  ' if ok else 'OVER'} size {shard:20} {b} -> {size} (budget x1.03)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
