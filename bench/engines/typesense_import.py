#!/usr/bin/env python3
"""Loads documents made by typesense_docs.py into a running Typesense server.

  python3 -I bench/engines/typesense_import.py --url http://127.0.0.1:8908 --key KEY --collection de \
      --docs ./bench-data/engines/typesense/docs.jsonl.zst [--pid PID]

Creates the collection (schema from typesense_docs.py; fails if it exists unless --append), then posts the lines in
batches to /documents/import?action=create. Prints progress (documents, documents a second, the server's resident
memory with --pid) and at the end the failed lines' first errors. A .zst file is read through `zstd -dc`.
"""
import argparse, json, os, subprocess, sys, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True  # (no __pycache__ in the repository)
from typesense_docs import schema  # noqa: E402


def call(url, key, method="GET", body=None, timeout=3600):
    r = urllib.request.Request(url, data=body, method=method, headers={"X-TYPESENSE-API-KEY": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.read()


def rss_mb(pid):
    try:
        for line in open(f"/proc/{pid}/status"):
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) // 1024
    except OSError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8908")
    ap.add_argument("--key", required=True)
    ap.add_argument("--collection", default="de")
    ap.add_argument("--docs", required=True)
    ap.add_argument("--batch", type=int, default=20000)
    ap.add_argument("--pid", type=int)
    ap.add_argument("--append", action="store_true")
    a = ap.parse_args()
    if not a.append:
        print(call(f"{a.url}/collections", a.key, "POST", json.dumps(schema(a.collection)).encode()).decode()[:200], flush=True)
    src = subprocess.Popen(["zstd", "-dc", a.docs], stdout=subprocess.PIPE).stdout if a.docs.endswith(".zst") else open(a.docs, "rb")
    t0 = time.time()
    n = bad = 0
    errors = []
    buf = []

    def flush():
        nonlocal n, bad
        if not buf:
            return
        out = call(f"{a.url}/collections/{a.collection}/documents/import?action=create&batch_size=1000", a.key, "POST", b"".join(buf))
        for line in out.splitlines():
            r = json.loads(line)
            if not r.get("success"):
                bad += 1
                if len(errors) < 5:
                    errors.append(r)
        n += len(buf)
        buf.clear()

    last = 0
    for line in src:
        buf.append(line)
        if len(buf) >= a.batch:
            flush()
            if time.time() - last > 30:
                last = time.time()
                dt = last - t0
                print(f"{n} documents, {n / dt:.0f}/s, {bad} failed, rss {rss_mb(a.pid) if a.pid else '-'} MB, {dt:.0f} s", flush=True)
    flush()
    dt = time.time() - t0
    print(json.dumps({"documents": n, "failed": bad, "seconds": round(dt), "rss_mb": rss_mb(a.pid) if a.pid else None, "errors": errors}), flush=True)


if __name__ == "__main__":
    main()
