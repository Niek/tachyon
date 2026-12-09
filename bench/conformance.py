#!/usr/bin/env python3
"""Photon's API, parameter by parameter, asked of both engines: what Ortolan does not do yet.

  python3 -I bench/conformance.py --photon http://127.0.0.1:2322 --ortolan http://127.0.0.1:8789 [--json out.json]

Every case is one request in Photon 1.3.0's documented API (`/api`, `/reverse`, `/structured`, `/status`) asked of
both engines with the same parameters. A case passes for Ortolan when its status is Photon's and, for a 200:

- a filter holds for every answer (`osm_tag`, `layer`, `bbox`), and the answer is not empty where Photon's is not;
- the answer's property names include Photon's (a name Photon sends and Ortolan never does is listed);
- `limit` is kept; `lang` gives names in that language where Photon's do.

The cases are Austrian (the shard every server here holds). The output is the to-do list of workstream K.
"""
import argparse, json, sys, urllib.parse, urllib.request

C = "lat=48.2082&lon=16.3738"
CASES = [
    ("api", "plain", {"q": "Stephansplatz"}, None),
    ("api", "limit", {"q": "Hauptstraße", "limit": "3"}, ("limit", 3)),
    ("api", "lat lon", {"q": "Hauptstraße", "lat": "48.2082", "lon": "16.3738"}, None),
    ("api", "zoom", {"q": "Hauptplatz", "lat": "47.07", "lon": "15.44", "zoom": "12"}, None),
    ("api", "location_bias_scale", {"q": "Hauptplatz", "lat": "47.07", "lon": "15.44", "location_bias_scale": "0.1"}, None),
    ("api", "bbox", {"q": "Hauptstraße", "bbox": "16.2,48.1,16.5,48.3"}, ("bbox", [16.2, 48.1, 16.5, 48.3])),
    ("api", "lang de", {"q": "Wien", "lang": "de"}, None),
    ("api", "lang en", {"q": "Wien", "lang": "en"}, ("name", "Vienna")),
    ("api", "lang fr", {"q": "Wien", "lang": "fr"}, ("name", "Vienne")),
    ("api", "lang it", {"q": "Wien", "lang": "it"}, ("name", "Vienna")),
    ("api", "lang default", {"q": "Wien", "lang": "default"}, None),
    ("api", "osm_tag key:value", {"q": "Apotheke", "osm_tag": "amenity:pharmacy", **dict(urllib.parse.parse_qsl(C))}, ("tag", ("amenity", "pharmacy", False))),
    ("api", "osm_tag key", {"q": "Mariahilf", "osm_tag": "highway"}, ("tag", ("highway", None, False))),
    ("api", "osm_tag !key", {"q": "Mariahilf", "osm_tag": "!highway"}, ("tag", ("highway", None, True))),
    ("api", "osm_tag :value", {"q": "Schule", "osm_tag": ":school"}, ("tag", (None, "school", False))),
    ("api", "osm_tag !key:value", {"q": "Mariahilfer", "osm_tag": "!highway:pedestrian"}, ("tag", ("highway", "pedestrian", True))),
    ("api", "layer city", {"q": "Linz", "layer": "city"}, ("layer", ["city"])),
    ("api", "layer street", {"q": "Linz", "layer": "street"}, ("layer", ["street"])),
    ("api", "layer house", {"q": "Mariahilfer Straße 120", "layer": "house"}, ("layer", ["house"])),
    ("api", "two layers", {"q": "Graz", "layer": ["city", "street"]}, ("layer", ["city", "street"])),
    ("api", "dedupe 0", {"q": "Hauptstraße Wien", "dedupe": "0"}, None),
    ("api", "debug", {"q": "Wien", "debug": "1"}, None),
    ("api", "geometry", {"q": "Wien", "geometry": "1"}, None),
    ("api", "empty q", {"q": ""}, None),
    ("api", "no q", {}, None),
    ("api", "bad lat", {"q": "Wien", "lat": "abc", "lon": "16"}, None),
    ("api", "lat without lon", {"q": "Wien", "lat": "48"}, None),
    ("api", "limit 0", {"q": "Wien", "limit": "0"}, None),
    ("api", "limit 100", {"q": "Wien", "limit": "100"}, None),
    ("api", "bad bbox", {"q": "Wien", "bbox": "1,2,3"}, None),
    ("api", "unknown lang", {"q": "Wien", "lang": "xx"}, None),
    ("reverse", "plain", {"lat": "48.2085", "lon": "16.3721"}, None),
    ("reverse", "limit 3", {"lat": "48.2085", "lon": "16.3721", "limit": "3"}, ("limit", 3)),
    ("reverse", "radius", {"lat": "48.2085", "lon": "16.3721", "radius": "0.05"}, None),
    ("reverse", "layer street", {"lat": "48.2085", "lon": "16.3721", "layer": "street"}, ("layer", ["street"])),
    ("reverse", "osm_tag", {"lat": "48.2085", "lon": "16.3721", "osm_tag": "amenity", "limit": "3"}, ("tag", ("amenity", None, False))),
    ("reverse", "distance_sort 0", {"lat": "48.2085", "lon": "16.3721", "distance_sort": "false", "limit": "3"}, None),
    ("reverse", "query_string_filter", {"lat": "48.2085", "lon": "16.3721", "query_string_filter": "osm_key:amenity"}, None),
    ("reverse", "lang en", {"lat": "48.2085", "lon": "16.3721", "lang": "en"}, None),
    ("reverse", "no lat", {"lon": "16.3721"}, None),
    ("structured", "street and number", {"street": "Mariahilfer Straße", "housenumber": "120", "city": "Wien"}, None),
    ("structured", "city", {"city": "Graz"}, ("layer", ["city"])),
    ("structured", "postcode", {"postcode": "1060", "countrycode": "AT"}, None),
    ("structured", "state", {"state": "Tirol"}, None),
    ("structured", "district", {"district": "Mariahilf", "city": "Wien"}, None),
    ("status", "status", {}, None),
]


def get(base, path, params):
    url = f"{base}/{path}?{urllib.parse.urlencode(params, doseq=True)}"
    try:
        r = urllib.request.urlopen(url, timeout=30)
        body = r.read()
        return r.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except OSError as e:
        return None, str(e).encode()


def feats(body):
    try:
        return json.loads(body).get("features", [])
    except (ValueError, AttributeError):
        return []


def check(rule, fs):
    """Whether every answer keeps the rule; None when there is no rule."""
    if not rule:
        return None
    kind, v = rule
    pr = [f.get("properties", {}) for f in fs]
    if kind == "limit":
        return len(fs) <= v
    if kind == "bbox":
        return all(v[0] <= f["geometry"]["coordinates"][0] <= v[2] and v[1] <= f["geometry"]["coordinates"][1] <= v[3] for f in fs)
    if kind == "layer":
        return all(p.get("type") in v for p in pr)
    if kind == "name":
        return bool(pr) and pr[0].get("name") == v
    if kind == "tag":
        k, val, neg = v
        ok = lambda p: (k is None or p.get("osm_key") == k) and (val is None or p.get("osm_value") == val)
        return all((not ok(p)) if neg else ok(p) for p in pr)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--photon", required=True)
    ap.add_argument("--ortolan", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    rows = []
    for path, name, params, rule in CASES:
        sp, bp = get(a.photon, path, params)
        so, bo = get(a.ortolan, path, params)
        fp, fo = feats(bp), feats(bo)
        keys_p = sorted({k for f in fp for k in f.get("properties", {})})
        keys_o = sorted({k for f in fo for k in f.get("properties", {})})
        row = {"endpoint": path, "case": name, "photon_status": sp, "ortolan_status": so, "photon_answers": len(fp), "ortolan_answers": len(fo),
               "photon_rule": check(rule, fp), "ortolan_rule": check(rule, fo), "missing_fields": [k for k in keys_p if k not in keys_o],
               "photon_bytes_per_feature": round(len(bp) / len(fp)) if fp else None, "ortolan_bytes_per_feature": round(len(bo) / len(fo)) if fo else None}
        row["pass"] = (so == sp and (sp != 200 or ((row["ortolan_rule"] is not False) and not (fp and not fo) and not row["missing_fields"])))
        rows.append(row)
        print(f"{'pass' if row['pass'] else 'FAIL'}  /{path:10} {name:22} status {sp}/{so} answers {len(fp)}/{len(fo)} rule {row['photon_rule']}/{row['ortolan_rule']}"
              + (f" missing {row['missing_fields']}" if row["missing_fields"] else ""))
    n = sum(r["pass"] for r in rows)
    print(f"\n{n} of {len(rows)} cases pass")
    if a.json:
        json.dump({"cases": rows, "passed": n, "of": len(rows)}, open(a.json, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
