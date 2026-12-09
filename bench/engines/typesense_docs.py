#!/usr/bin/env python3
"""Typesense documents from a Photon JSON dump (the same dump Ortolan and Photon read), one JSON line each.

  zstd -dc photon-dump-germany-1.0-latest.jsonl.zst | taskset -c 16-27 python3 -I bench/engines/typesense_docs.py \
      --workers 10 | zstd -T4 -3 > docs.jsonl.zst

Which entries become documents (as Ortolan's src/dump.rs): every entry of a `Place` line with a centroid; one
without any name needs a house number and a street (or, for a house number without a street, its quarter or
neighbourhood); every other is kept. Names: `name`, `name:en`, `name:de` and alt_name, old_name, loc_name,
short_name, official_name, int_name, reg_name, split at `;`, at most 12.

Fields, and which are indexed (`schema()`; everything else is stored only, for the answer):
  names        string[]  indexed   the names above
  addr         string    indexed   street, house number, postcode, city, district (suburb or district), as one text
                                    (not stored: the parts are)
  location     geopoint  indexed   [lat, lon] from the centroid (sort by distance from the map's centre)
  importance   float     indexed   the dump's importance (0.05 when missing): the default sort
  id           "<batch>-<n>": unique, in the dump's order
  housenumber, street, postcode, city, district, county, state, osm_key, osm_value, osm_type, osm_id,
  type (the dump's address_type)                                    stored only
The country (every document is German) is not stored; the adapter adds it.
Nothing of the address is translated: the German (local) values as the dump has them.
"""
import argparse, json, multiprocessing, sys

NAME_KEYS = ("name", "name:de", "name:en", "alt_name", "old_name", "loc_name", "short_name", "official_name", "int_name", "reg_name")


def schema(name):
    return {"name": name, "default_sorting_field": "importance", "token_separators": ["-", "/"],
            "fields": [{"name": "names", "type": "string[]"}, {"name": "addr", "type": "string", "optional": True, "store": False},
                       {"name": "location", "type": "geopoint"}, {"name": "importance", "type": "float"}]}


def one(p):
    c = p.get("centroid")
    if not c:
        return None
    nm = p.get("name") or {}
    names = []
    for k in NAME_KEYS:
        v = nm.get(k)
        if not isinstance(v, str):
            continue
        for x in v.split(";"):
            x = x.strip()
            if x and x not in names and len(names) < 12:
                names.append(x)
    a = p.get("address") or {}
    g = lambda k: a.get(k) if isinstance(a.get(k), str) else ""
    hn = p.get("housenumber") or ""
    street = g("street")
    if not street and hn:
        street = g("quarter") or g("neighbourhood")
    if not names and not (hn and street):
        return None
    city = g("city")
    district = g("suburb") or g("district")
    pc = p.get("postcode") or ""
    doc = {"names": names, "addr": " ".join(x for x in (street, hn, pc, city, district) if x),
           "location": [c[1], c[0]], "importance": round(float(p.get("importance") or 0.05), 6),
           "housenumber": hn, "street": street, "postcode": pc, "city": city,
           "district": district, "county": g("county"), "state": g("state"), "osm_key": p.get("osm_key", ""), "osm_value": p.get("osm_value", ""),
           "osm_type": p.get("object_type", ""), "osm_id": p.get("object_id", 0), "type": p.get("address_type", "")}
    return {k: v for k, v in doc.items() if v not in ("", None)} | {"names": names}


def chunk(job):
    no, lines = job
    out, seen, kept = [], 0, 0
    for line in lines:
        if not line.startswith(b'{"type":"Place"') and b'"type":"Place"' not in line[:40]:
            continue
        content = json.loads(line)["content"]
        if isinstance(content, dict):
            content = [content]
        for p in content:
            seen += 1
            d = one(p)
            if d:
                kept += 1
                d["id"] = f"{no}-{kept}"
                out.append(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    return "".join(x + "\n" for x in out), seen, kept


def batches(f, n):
    buf = []
    for line in f:
        buf.append(line)
        if len(buf) == n:
            yield buf
            buf = []
    if buf:
        yield buf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--schema", help="print the collection's schema with this name and stop")
    a = ap.parse_args()
    if a.schema:
        print(json.dumps(schema(a.schema)))
        return
    out = sys.stdout
    seen = kept = 0
    with multiprocessing.get_context("fork").Pool(a.workers) as pool:
        for text, s, k in pool.imap(chunk, enumerate(batches(sys.stdin.buffer, 20000)), chunksize=1):
            seen += s
            kept += k
            out.write(text)
    print(json.dumps({"entries": seen, "documents": kept}), file=sys.stderr)


if __name__ == "__main__":
    main()
