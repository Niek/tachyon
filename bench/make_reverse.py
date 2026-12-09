#!/usr/bin/env python3
"""Draw a reverse set for one country from a Photon JSON dump, with a seed: points, and what is there.

  zstd -dc photon-dump-austria.jsonl.zst | python3 -I bench/make_reverse.py --cc at --seed 8 --n 110 > bench/queries/at-reverse-8.json

Groups (`g`), each judged by `run.py --reverse` on the first answer and the first three (`limit=3` for both
engines):

- `house`: a house number's point moved by 5 to 15 m: expected that house number on that street.
- `street`: a street's point (Nominatim puts it on the street) moved by up to 3 m: expected the street.
- `object`: a named object's point moved by up to 3 m: expected the object (its name, within 50 m).
- `town`: a point 300 to 800 m from the centre of a village: expected an answer in that village (its name in the
  answer's address).

Drawn at random, never chosen. Only the standard library.
"""
import argparse, json, math, random, sys


def moved(rng, pt, lo, hi):
    a = rng.uniform(0, 2 * math.pi)
    d = rng.uniform(lo, hi)
    return [round(pt[0] + d * math.cos(a) / (111320 * math.cos(math.radians(pt[1]))), 6), round(pt[1] + d * math.sin(a) / 110540, 6)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cc", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=110)
    ap.add_argument("--keep", type=float, default=0.02)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    pools = {"house": [], "street": [], "object": [], "town": []}
    date = ""
    for line in sys.stdin:
        if '"NominatimDumpFile"' in line[:60]:
            date = json.loads(line)["content"].get("data_timestamp", "")[:10]
            continue
        if rng.random() > a.keep or '"Place"' not in line[:20]:
            continue
        try:
            content = json.loads(line)["content"]
        except ValueError:
            continue
        for p in content if isinstance(content, list) else [content]:
            if p.get("country_code") != a.cc or not p.get("centroid"):
                continue
            pt = p["centroid"][:2]
            ad = p.get("address", {})
            name = p.get("name", {}).get("name", "")
            key, value = p.get("osm_key"), p.get("osm_value")
            if p.get("housenumber") and isinstance(ad.get("street"), str) and not name:
                pools["house"].append({"pt": pt, "street": ad["street"], "hn": p["housenumber"]})
            elif key == "highway" and p.get("address_type") == "street" and name:
                pools["street"].append({"pt": pt, "name": name})
            elif key in ("amenity", "shop", "tourism", "leisure", "historic") and name:
                pools["object"].append({"pt": pt, "name": name})
            elif key == "place" and value == "village" and name:
                pools["town"].append({"pt": pt, "name": name})
    out = []
    pick = lambda pool: rng.sample(pool, min(a.n, len(pool)))
    for x in pick(pools["house"]):
        out.append({"g": "house", "point": moved(rng, x["pt"], 5, 15), "want": [x["street"]], "number": x["hn"], "limit": 3})
    for x in pick(pools["street"]):
        out.append({"g": "street", "point": moved(rng, x["pt"], 0, 3), "want": [x["name"]], "limit": 3})
    for x in pick(pools["object"]):
        out.append({"g": "object", "point": moved(rng, x["pt"], 0, 3), "want": [x["name"]], "near": x["pt"] + [0.05], "limit": 3})
    for x in pick(pools["town"]):
        out.append({"g": "town", "point": moved(rng, x["pt"], 300, 800), "want": [x["name"]], "limit": 3})
    json.dump({"name": f"{a.cc}-reverse-{a.seed}", "country": a.cc, "seed": a.seed, "data": date, "reverse": True,
               "about": "Drawn at random by bench/make_reverse.py from OpenStreetMap as Photon's JSON dump exports it.",
               "licence": "ODbL (derived from OpenStreetMap, © OpenStreetMap contributors)", "queries": out}, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
