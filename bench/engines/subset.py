#!/usr/bin/env python3
"""The questions of a set whose expected point lies inside a region, written to a new set (every field kept).

  python3 -I bench/engines/subset.py --poly ./bench-data/engines/osm/dl/bayern.poly \
      --name by bench/queries/de-view-8.json > bench/queries/by-view-8.json

The region is an Osmosis polygon file (`.poly`), here Geofabrik's `europe/germany/bayern.poly`: the boundary their
Bavaria extract is cut with (Bavaria's border with a small buffer), so a point inside it is a point the extract
holds. Holes (rings starting with `!`) are honoured.

A question is kept when its expected point (`near`, longitude and latitude) is inside. Questions without `near`
(the "kind in town" group: a kind of object and a town's name, no point) cannot be placed and are left out; the
counts on stderr say how many. The set's own fields are kept, with `name` and `subset` changed to say what was
taken.
"""
import argparse, json, sys


def read_poly(path):
    rings, ring, hole = [], None, False
    lines = [l.strip() for l in open(path)][1:]
    for l in lines:
        if not l:
            continue
        if ring is None:
            if l == "END":
                break
            hole = l.startswith("!")
            ring = []
        elif l == "END":
            rings.append((hole, ring))
            ring = None
        else:
            x, y = l.split()[:2]
            ring.append((float(x), float(y)))
    return rings


def inside_ring(x, y, ring):
    hit = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def inside(x, y, rings):
    return any(inside_ring(x, y, r) for h, r in rings if not h) and not any(inside_ring(x, y, r) for h, r in rings if h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("set")
    ap.add_argument("--poly", required=True)
    ap.add_argument("--name", default="by", help="the region's short name, put into the set's name")
    a = ap.parse_args()
    rings = read_poly(a.poly)
    s = json.load(open(a.set))
    qs = s["queries"]
    kept = [q for q in qs if "near" in q and inside(q["near"][0], q["near"][1], rings)]
    out = dict(s)
    out["name"] = f"{s.get('name', 'set')}-{a.name}"
    out["subset"] = {"of": s.get("name"), "region": a.name, "poly": a.poly.rsplit("/", 1)[-1], "kept": len(kept), "of_questions": len(qs),
                     "without_point_left_out": sum(1 for q in qs if "near" not in q)}
    out["queries"] = kept
    json.dump(out, sys.stdout, ensure_ascii=False, indent=None)
    sys.stdout.write("\n")
    print(json.dumps(out["subset"]), file=sys.stderr)


if __name__ == "__main__":
    main()
