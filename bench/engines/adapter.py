#!/usr/bin/env python3
"""Photon's API in front of another engine, for bench/run.py (quality only: never in the path of a load test).

  python3 -I bench/engines/adapter.py --engine typesense --upstream http://127.0.0.1:8908 --listen 127.0.0.1:8918
  python3 -I bench/run.py --set bench/queries/de-view-8.json --engine typesense=http://127.0.0.1:8918 ...

`/api?q=&lat=&lon=&zoom=&limit=&lang=` and `/reverse?lat=&lon=&limit=` are sent to the engine as engines/native.py
writes them (the same requests load.py sends), and its answer comes back as Photon's GeoJSON: a FeatureCollection
whose features have the point as [lon, lat] and the properties name, housenumber, street, postcode, city,
district, county, state, country, countrycode, osm_key, osm_value, osm_type, osm_id, type, where the engine has
them. `lang` is not passed on. Nothing is re-ranked or filtered: the engine's answers in its order, at most `limit`.

What each engine gives:
  typesense  the stored fields of typesense_docs.py; country "Deutschland", countrycode "DE" (every document is
             German); name the first of `names`.
  nominatim  jsonv2 with addressdetails: name, address (house_number, road or the like, postcode, city or town
             or village, suburb or city_district, county, state, country), category and type as osm_key and
             osm_value, osm_type (N/W/R) and osm_id; type from addresstype (house, street, city, district, ...).
  pelias     name, housenumber, street, postalcode, locality, borough or neighbourhood, county, region, country;
             osm_type and osm_id from an OpenStreetMap source_id ("node/123"); layer as type. Pelias does not
             return OSM tags, so osm_key and osm_value stay empty (questions by kind cannot be judged right).
The upstream's own status is passed on when it is not 200.
"""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True  # (no __pycache__ in the repository)
import native  # noqa: E402

PLACE_CITY = ("city", "town", "village", "hamlet", "municipality")


def feature(lon, lat, props):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {k: v for k, v in props.items() if v not in (None, "", [])}}


def from_typesense(body):
    out = []
    for h in json.loads(body).get("hits", []):
        d = h["document"]
        lat, lon = d["location"]
        names = d.get("names") or []
        out.append(feature(lon, lat, {"name": names[0] if names else None, "housenumber": d.get("housenumber"), "street": d.get("street"),
                                      "postcode": d.get("postcode"), "city": d.get("city"), "district": d.get("district"), "county": d.get("county"),
                                      "state": d.get("state"), "country": "Deutschland", "countrycode": "DE", "osm_key": d.get("osm_key"),
                                      "osm_value": d.get("osm_value"), "osm_type": d.get("osm_type"), "osm_id": d.get("osm_id"), "type": d.get("type")}))
    return out


def nominatim_type(r):
    t = r.get("addresstype") or ""
    a = r.get("address") or {}
    if a.get("house_number") and (r.get("name") or "") == "" or t in ("building", "house"):
        return "house"
    if t in ("road", "street") or r.get("category") == "highway":
        return "street"
    if t in PLACE_CITY:
        return "city"
    if t in ("suburb", "city_district", "borough", "quarter", "neighbourhood", "district"):
        return "district"
    if t in ("county", "state", "country"):
        return t
    if t in ("locality", "isolated_dwelling", "farm"):
        return "locality"
    return "other"


def from_nominatim(body):
    rows = json.loads(body)
    if isinstance(rows, dict):  # reverse: one object, or an error
        rows = [] if "error" in rows else [rows]
    out = []
    for r in rows:
        a = r.get("address") or {}
        street = next((a[k] for k in ("road", "pedestrian", "footway", "path", "cycleway", "square", "place") if a.get(k)), None)
        city = next((a[k] for k in PLACE_CITY if a.get(k)), None)
        district = next((a[k] for k in ("suburb", "city_district", "borough", "quarter", "neighbourhood") if a.get(k)), None)
        out.append(feature(float(r["lon"]), float(r["lat"]), {
            "name": r.get("name"), "housenumber": a.get("house_number"), "street": street, "postcode": a.get("postcode"), "city": city,
            "district": district, "county": a.get("county"), "state": a.get("state"), "country": a.get("country"),
            "countrycode": (a.get("country_code") or "").upper(), "osm_key": r.get("category"), "osm_value": r.get("type"),
            "osm_type": (r.get("osm_type") or " ")[0].upper().strip(), "osm_id": r.get("osm_id"), "type": nominatim_type(r)}))
    return out


def from_pelias(body):
    out = []
    for f in json.loads(body).get("features", []):
        p = f.get("properties", {})
        lon, lat = f["geometry"]["coordinates"][:2]
        sid = p.get("source_id") or ""
        ot, _, oid = sid.partition("/") if p.get("source") == "openstreetmap" else ("", "", "")
        out.append(feature(lon, lat, {
            "name": p.get("name"), "housenumber": p.get("housenumber"), "street": p.get("street"), "postcode": p.get("postalcode"),
            "city": p.get("locality") or p.get("localadmin"), "district": p.get("borough") or p.get("neighbourhood"), "county": p.get("county"),
            "state": p.get("region"), "country": p.get("country"), "countrycode": p.get("country_code"),
            "osm_type": {"node": "N", "way": "W", "relation": "R"}.get(ot), "osm_id": int(oid) if oid.isdigit() else None, "type": p.get("layer")}))
    return out


CONVERT = {"typesense": from_typesense, "nominatim": from_nominatim, "pelias": from_pelias}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        A = self.server.args
        base, _, query = self.path.partition("?")
        p = dict(urllib.parse.parse_qsl(query))
        try:
            limit = int(p.get("limit", 10 if base == "/api" else 1))
            if base == "/api":
                f = lambda k: float(p[k]) if p.get(k) else None
                path = native.search(A.engine, p.get("q", ""), f("lat"), f("lon"), p.get("zoom"), limit)
            elif base == "/reverse":
                path = native.reverse(A.engine, float(p["lat"]), float(p["lon"]), limit)
            else:
                return self.reply(404, {"message": "not found"})
        except (KeyError, ValueError) as e:
            return self.reply(400, {"message": f"bad request: {e}"})
        try:
            with urllib.request.urlopen(A.upstream + path, timeout=60) as r:
                body = r.read()
        except urllib.error.HTTPError as e:
            return self.reply(e.code, {"message": e.read()[:300].decode("utf-8", "replace")})
        except OSError as e:
            return self.reply(502, {"message": str(e)})
        feats = CONVERT[A.engine](body)[:limit]
        self.reply(200, {"type": "FeatureCollection", "features": feats})

    def reply(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True, choices=sorted(CONVERT))
    ap.add_argument("--upstream", required=True, help="http://127.0.0.1:8908")
    ap.add_argument("--listen", default="127.0.0.1:8918")
    a = ap.parse_args()
    host, port = a.listen.rsplit(":", 1)
    srv = ThreadingHTTPServer((host, int(port)), Handler)
    srv.args = a
    a.upstream = a.upstream.rstrip("/")
    print(f"photon api for {a.engine} at http://{a.listen} -> {a.upstream}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
