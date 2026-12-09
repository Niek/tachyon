#!/usr/bin/env python3
"""The tables of a final measurement, from bench/results/<dir>/ and bench/results/load/ (markdown on stdout).

  python3 -I bench/final_report.py                    the measurement of 2026-12-08 (results/final)
  python3 -I bench/final_report.py final2 final2      the one after the fixes: results/final2, load runs tagged final2
"""
import glob, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
import sys
F = f"{HERE}/results/{sys.argv[1] if len(sys.argv) > 1 else 'final'}"
LO = f"{HERE}/results/load"
TAG = sys.argv[2] if len(sys.argv) > 2 else ""


def load(p):
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return None


def pct(g):
    return f"{g['top1']} ({100 * g['top1'] / g['n']:.1f})" if g and g.get("n") else "-"


def quality():
    print("## Sealed sets: found first (%), every engine\n")
    for cc in ("at", "de", "gr", "jp"):
        r = load(f"{F}/sealed-{cc}.json")
        syn = load(f"{F}/sealed-{cc}-synonyms.json")
        if not r:
            continue
        names = [n for n in r if n != "paired"]
        if syn:
            names.append("photon-synonyms")
            r["photon-synonyms"] = syn["photon-synonyms"]
        groups = sorted({g for n in names for g in r[n]["quality"]["groups"] if "/" not in g})
        print(f"### {cc.upper()} ({r[names[0]]['quality']['all']['n']} questions)\n")
        print("| Group | " + " | ".join(names) + " |")
        print("| --- |" + " --- |" * len(names))
        print("| all | " + " | ".join(pct(r[n]["quality"]["all"]) for n in names) + " |")
        for g in groups:
            print(f"| {g} | " + " | ".join(pct(r[n]["quality"]["groups"].get(g)) for n in names) + " |")
        print()
        for key, pr in list(r.get("paired", {}).items()) + list((syn or {}).get("paired", {}).items()):
            if not key.startswith("ortolan vs") and not key.startswith("ortolan-planet vs photon"):
                continue
            ahead = [g for g, x in pr.items() if x["verdict"] == "ahead"]
            behind = [g for g, x in pr.items() if x["verdict"] == "behind"]
            level = [g for g, x in pr.items() if x["verdict"] == "level"]
            a = pr.get("all", {})
            print(f"- {key}: all {a.get('diff', 0):+.3f} [{a.get('lo', 0):+.3f}, {a.get('hi', 0):+.3f}] {a.get('verdict')}; "
                  f"ahead in {', '.join(sorted(ahead)) or 'none'}; behind in {', '.join(sorted(behind)) or 'none'}; level in {', '.join(sorted(level)) or 'none'}")
        print()
    r = load(f"{F}/sealed-neighbours.json")
    if r:
        print("### Austria and Germany, nine countries in one server\n")
        for n in [n for n in r if n != "paired"]:
            print(f"- {n}: {pct(r[n]['quality']['all'])} of {r[n]['quality']['all']['n']}")
        for key, pr in r.get("paired", {}).items():
            a = pr["all"]
            print(f"- {key}: {a['diff']:+.3f} [{a['lo']:+.3f}, {a['hi']:+.3f}] {a['verdict']}")
        print()


def speed():
    print("## Dev sets of seed 8: keystrokes, memory, answer size, typing until found\n")
    print("| Set | Engine | Found first | Keystroke ms (p50 / p95 / p99) | Memory MB (RSS / anon) | Bytes an answer | Typed until found |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for p in sorted(glob.glob(f"{F}/dev8-*.json")):
        r = load(p)
        for n, e in r.items():
            if n == "paired":
                continue
            k = e["latency_ms"].get("keystrokes", {})
            m = e.get("memory_mb", {})
            t = e["latency_ms"].get("typed_until_found", {})
            print(f"| {os.path.basename(p)[5:-5]} | {n} | {pct(e['quality']['all'])} | {k.get('p50', 0):.1f} / {k.get('p95', 0):.1f} / {k.get('p99', 0):.1f} | "
                  f"{m.get('VmRSS', '-')} / {m.get('RssAnon', '-')} | {e.get('answer_bytes')} | {t.get('median_share')} |")
    print()
    for cc in ("at", "gr"):
        r = load(f"{F}/reverse-{cc}.json")
        if not r:
            continue
        print(f"Reverse, {cc.upper()} (first / first three):\n")
        for n in [n for n in r if n != "paired"]:
            g = r[n]["quality"]["groups"]
            print(f"- {n}: " + ", ".join(f"{k} {v['top1']}/{v['top3']} of {v['n']}" for k, v in sorted(g.items())))
        print()
    c = load(f"{F}/conformance.json")
    if c:
        print(f"Conformance: {c['passed']} of {c['of']} cases pass. Failing: " +
              ", ".join(f"/{x['endpoint']} {x['case']}" for x in c["cases"] if not x["pass"]) + "\n")


def capacity(steps):
    ok = [x["rate"] for x in steps if x["ms"]["p99"] is not None and x["ms"]["p99"] <= 50 and x["answered"] == x["requests"]]
    return max(ok) if ok else None


def loadtables():
    print("## Load (open loop, 8 GB cap, server on CPUs 0-7)\n")
    print("| Run | Rate | p50 / p95 / p99 ms | Failed or refused | CPU ms a request | Cores | Own MB |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for p in sorted(glob.glob(f"{LO}/*-steps-*{TAG}*.json")):
        r = load(p)
        name = os.path.basename(p)[:-5]
        for x in r["steps"]:
            res = x["resources"]
            st = res.get("stages", {})
            print(f"| {name} | {x['rate']} | {x['ms']['p50']} / {x['ms']['p95']} / {x['ms']['p99']} | {x['requests'] - x['answered']} | "
                  f"{st.get('cpu_ms_per_request', '-')} | {res.get('cpu_cores')} | {res.get('rss_anon_mb_end')} |")
        print(f"| {name} | capacity (p99 <= 50 ms, none failed) | {capacity(r['steps'])} | | | | |")
    print()
    for p in sorted(glob.glob(f"{LO}/*-steps-*{TAG}*.json")):
        r = load(p)
        at = next((x for x in r["steps"] if x["rate"] == 1000), None)
        if at and at["resources"].get("stages"):
            st = at["resources"]["stages"]
            keys = [k for k in st if k.endswith("_ms_per_request")]
            print(f"- {os.path.basename(p)[:-5]} at 1,000/s, ms a request by stage: " + ", ".join(f"{k[:-15]} {st[k]}" for k in keys))
    print()
    for kind in ("cold", "burst", "update-one"):
        for p in sorted(glob.glob(f"{LO}/*-{kind}-*{TAG}*.json")):
            r = load(p)
            n = os.path.basename(p)[:-5]
            if kind == "cold":
                print(f"- {n}: first answer {r['setup'].get('seconds_to_first_answer')} s, ready {r.get('seconds_to_ready')} s, steady {r.get('seconds_to_steady')} s; "
                      f"first 10 s {r['first_10s']['ms']}, first 60 s {r['first_60s']['ms']}, last 60 s {r['last_60s']['ms']}")
            elif kind == "burst":
                b = r["burst"]
                print(f"- {n}: rate {r['setup'].get('options', {}).get('burst_rate')}, during {b['ms']}, answered {b['answered']} of {b['requests']}, "
                      f"codes {b['status_codes']}, last keystroke {b.get('last_keystroke')}, recovered {r.get('recovered_s_after_burst')} s")
            else:
                w = r.get("10s_around_swap") or {}
                print(f"- {n}: swap seen at {r.get('reload_seen_at_s')} s, 10 s around it {w.get('ms')}, failed {w.get('requests', 0) - w.get('answered', 0)}")
    print()


def engines():
    """The sealed questions of Germany and Bavaria asked of every engine (compare.sh)."""
    rows = []
    for p in sorted(x for x in glob.glob(f"{F}/sealed-de-*.json") + glob.glob(f"{F}/sealed-by-*.json") if "synonyms" not in x):
        r = load(p)
        for n, e in r.items():
            if n == "paired":
                continue
            q = e["quality"]
            rows.append((n, q["all"], {g: v for g, v in q["groups"].items() if "/" not in g}))
    if not rows:
        return
    print("## Every engine, the same sealed questions\n")
    groups = sorted({g for _, _, gs in rows for g in gs})
    print("| Engine | all | " + " | ".join(groups) + " |")
    print("| --- | --- |" + " --- |" * len(groups))
    for n, a, gs in rows:
        print(f"| {n} | {pct(a)} | " + " | ".join(pct(gs.get(g)) for g in groups) + " |")
    print()


if __name__ == "__main__":
    engines()
    quality()
    speed()
    loadtables()
