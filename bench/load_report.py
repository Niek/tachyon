#!/usr/bin/env python3
"""The tables of docs/benchmark.md's "Under realistic load" from bench/results/load/*.json.

  python3 -I bench/load_report.py [bench/results/load]
"""
import json, os, sys

D = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "load")
ENGINES = [("ortolan", "Ortolan"), ("photon", "Photon 1.3.0")]
CAPS = [("8G", "8 GB"), ("12G", "12 GB"), ("nocap", "no cap")]


def load(name):
    p = os.path.join(D, name + ".json")
    return json.load(open(p)) if os.path.exists(p) else None


def ms(w):
    m = w["ms"]
    f = lambda v: "-" if v is None else (f"{v:.1f}" if v < 100 else f"{v:,.0f}")
    return f"{f(m['p50'])} / {f(m['p95'])} / {f(m['p99'])} / {f(m['p999'])} / {f(m['max'])}"


def errs(w):
    bad = w["requests"] - w["answered"]
    return f"{bad} ({100 * bad / max(1, w['requests']):.2f} %)" if bad else "0"


def steps():
    print("| Engine | Memory | Rate a second | ms from the scheduled time (p50 / p95 / p99 / p99.9 / max) | Failed | CPU (cores of 8) | Resident, MB | Page faults a second | Disk read, MB/s |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for e, en in ENGINES:
        for c, cn in CAPS:
            r = load(f"{e}-{c}-steps")
            if not r:
                continue
            for s in r["steps"]:
                res = s["resources"]
                mark = " (broken)" if s["ms"]["p99"] is None or s["ms"]["p99"] > 1000 or (s["error_share"] or 0) > 0.001 else ""
                print(f"| {en} | {cn} | {s['rate']} ({s['per_second']:.0f}){mark} | {ms(s)} | {errs(s)} | {res.get('cpu_cores')} | {res.get('rss_mb_end')} "
                      f"({res.get('rss_anon_mb_end')} own) | {res.get('major_faults_per_s'):,.0f} | {res.get('disk_read_mb_s')} |")


def under(name, limit=100.0, hold=30):
    """The first second from which the p99 of every second stays under `limit` ms for `hold` seconds."""
    p = os.path.join(D, name + ".csv")
    keys = open(p).readline().strip().split(",")
    rows = [dict(zip(keys, l.strip().split(","))) for l in open(p).readlines()[1:]]
    ok = [x["p99"] != "" and float(x["p99"]) < limit and x["failed"] == "0" for x in rows]
    return next((f"{i} s" for i in range(len(ok) - hold) if all(ok[i:i + hold])), "never")


def cold():
    print("| Engine | Memory | Start to first answer | First 10 s | First 60 s | 60 to 120 s | Last 60 s (180 to 240 s) | p99 under 100 ms from | Failed in the first 60 s |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for e, en in ENGINES:
        for c, cn in CAPS:
          for suffix in ("", "-1", "-2", "-3"):
            r = load(f"{e}-{c}-cold{suffix}")
            if not r:
                continue
            short = lambda w: f"{w['ms']['p50']} / {w['ms']['p95']} / {w['ms']['p99']}"
            print(f"| {en} | {cn}{' run ' + suffix[1:] if suffix else ''} | {r['setup']['seconds_to_first_answer']} s | {short(r['first_10s'])} | {short(r['first_60s'])} | {short(r['60_to_120s'])} | "
                  f"{short(r['last_60s'])} | {under(f'{e}-{c}-cold{suffix}')} | {errs(r['first_60s'])} |")


def burst():
    print("| Engine | Memory | Before, 200/s | During the burst, 2000/s | 0 to 10 s after | 10 to 30 s after | Failed in the burst | Recovered after |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for e, en in ENGINES:
        for c, cn in CAPS:
            r = load(f"{e}-{c}-burst")
            if not r:
                continue
            short = lambda w: f"{w['ms']['p50']} / {w['ms']['p99']} / {w['ms']['max']}"
            print(f"| {en} | {cn} | {short(r['before'])} | {short(r['burst'])} | {short(r['first_10s_after'])} | {short(r['10_to_30s_after'])} | "
                  f"{errs(r['burst'])} | {r['recovered_s_after_burst']} s |")


def soak():
    for e, en in ENGINES:
        for c, cn in CAPS:
            r = load(f"{e}-{c}-soak")
            if not r:
                continue
            print(f"\n{en}, {cn}, {r['setup']['rate']} a second for {r['setup']['minutes']} minutes: all {ms(r['all'])}, failed {errs(r['all'])}")
            p = os.path.join(D, f"{e}-{c}-soak.csv")
            print("| Minute | p50 / p95 / p99 / max | Failed | CPU | Resident, MB (own) | Scope, MB (own) | Faults a second |")
            print("| --- | --- | --- | --- | --- | --- | --- |")
            keys = open(p).readline().strip().split(",")
            rows = [dict(zip(keys, l.strip().split(","))) for l in open(p).readlines()[1:]]
            for x in rows:
                if int(x["minute"]) in (1, 2, 5, 10, 20, 30, 40, 50, 60):
                    print(f"| {x['minute']} | {x['p50']} / {x['p95']} / {x['p99']} / {x['max']} | {x['errors']} | {x['cpu_cores']} | {x['rss_mb']} ({x['rss_anon_mb']}) | "
                          f"{x['cgroup_mb']} ({x['cgroup_anon_mb']}) | {x['major_faults_per_s']} |")


def update():
    print("| Engine | What | Failed after the change | ms after the change (p50 / p95 / p99 / p99.9 / max) | Around the swap |")
    print("| --- | --- | --- | --- | --- |")
    for e, en in ENGINES:
        for c, cn in CAPS:
            for kind in ("update", "restart"):
                r = load(f"{e}-{c}-{kind}")
                if not r:
                    continue
                around = r.get("10s_around_swap")
                print(f"| {en}, {cn} | {kind} {r['marks']} | {errs(r['change_to_end'])} | {ms(r['change_to_end'])} | "
                      f"{ms(around) if around else '-'} |")


if __name__ == "__main__":
    for title, f in (("Steps", steps), ("Cold start", cold), ("Burst", burst), ("Update", update), ("Soak", soak)):
        print(f"\n### {title}\n")
        f()
