"""Photon's requests (`/api?q=&lat=&lon=&zoom=&limit=`, `/reverse?lat=&lon=`) as each other engine's own request.

Used by load.py (a schedule's paths rewritten, nothing in between the generator and the engine) and by adapter.py
(the quality adapters), so that both send an engine the same requests.

How the map's view (centre and zoom, as Photon takes them) is sent:
  nominatim  /search?q=&format=jsonv2&limit=&addressdetails=1, and with a view `viewbox=` the map window at that zoom
             (1280 x 800 pixels around the centre, as add_views.py draws views) without `bounded`: a preference for
             results inside it, as Photon's bias is a preference. No view: no viewbox. addressdetails=1 because a
             map shows the address of an answer (and the adapter needs it).
             /reverse -> /reverse?lat=&lon=&format=jsonv2&addressdetails=1 (zoom 18, Nominatim's default)
  pelias     /v1/autocomplete?text=&size=&lang=de, and with a view `focus.point.lat/lon` = the centre (Pelias has no
             zoom; the focus is used at every zoom). Every request of a schedule is a keystroke, so autocomplete,
             Pelias's endpoint for typing. lang=de: without it Pelias names places in English ("Munich", "Nuremberg"),
             where Photon and Nominatim give the local names; a German map asks in German.
             /reverse -> /v1/reverse?point.lat=&point.lon=&size=&lang=de
  typesense  /collections/<c>/documents/search?q=&query_by=names,addr&per_page=&x-typesense-api-key=, and with a
             view sort_by=_text_match(buckets: 10):desc,location(lat, lon):asc,importance:desc: text match first, in
             ten buckets, then distance from the centre, then importance. No view: the collection's default
             (text match, then importance). Typesense has no reverse: /reverse -> q=* filtered to 1 km around the
             point and sorted by distance, per_page = limit.
"""
import math, os, urllib.parse

TYPESENSE_KEY = "bench-typesense"
TYPESENSE_COLLECTION = "de"


def window(lat, lon, zoom, w=1280, h=800):
    """The map window (west, south, east, north) of a w x h pixel map at this zoom around the centre."""
    z = 10 if zoom is None else float(zoom)
    dx = w * 360 / (256 * 2 ** z) / 2
    dy = h * 360 / (256 * 2 ** z) / 2 * math.cos(math.radians(max(-80, min(80, lat))))
    return lon - dx, max(-90, lat - dy), lon + dx, min(90, lat + dy)


def search(engine, q, lat=None, lon=None, zoom=None, limit=10):
    view = lat is not None and lon is not None
    if engine == "nominatim":
        p = {"q": q, "format": "jsonv2", "limit": str(limit), "addressdetails": "1"}
        if view:
            w, s, e, n = window(lat, lon, zoom)
            p["viewbox"] = f"{w:.5f},{n:.5f},{e:.5f},{s:.5f}"
        return "/search?" + urllib.parse.urlencode(p)
    if engine == "pelias":
        p = {"text": q, "size": str(limit), "lang": "de"}
        if view:
            p["focus.point.lat"], p["focus.point.lon"] = f"{lat:.4f}", f"{lon:.4f}"
        # (PELIAS_SEARCH=1: /v1/search, which parses a whole question with libpostal; a map asks autocomplete while
        # one types, and search once the question is complete)
        return ("/v1/search?" if os.environ.get("PELIAS_SEARCH") == "1" else "/v1/autocomplete?") + urllib.parse.urlencode(p)
    if engine == "typesense":
        p = {"q": q, "query_by": "names,addr", "per_page": str(limit), "x-typesense-api-key": TYPESENSE_KEY}
        if view:
            p["sort_by"] = f"_text_match(buckets: 10):desc,location({lat:.4f}, {lon:.4f}):asc,importance:desc"
        return f"/collections/{TYPESENSE_COLLECTION}/documents/search?" + urllib.parse.urlencode(p)
    raise ValueError(engine)


def reverse(engine, lat, lon, limit=1):
    if engine == "nominatim":
        return "/reverse?" + urllib.parse.urlencode({"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "format": "jsonv2", "addressdetails": "1"})
    if engine == "pelias":
        return "/v1/reverse?" + urllib.parse.urlencode({"point.lat": f"{lat:.5f}", "point.lon": f"{lon:.5f}", "size": str(limit), "lang": "de"})
    if engine == "typesense":
        p = {"q": "*", "filter_by": f"location:({lat:.5f}, {lon:.5f}, 1 km)", "sort_by": f"location({lat:.5f}, {lon:.5f}):asc",
             "per_page": str(limit), "x-typesense-api-key": TYPESENSE_KEY}
        return f"/collections/{TYPESENSE_COLLECTION}/documents/search?" + urllib.parse.urlencode(p)
    raise ValueError(engine)


def rewrite(engine, path):
    """A Photon path of a schedule (/api?... or /reverse?...) as the engine's own path."""
    base, _, query = path.partition("?")
    p = dict(urllib.parse.parse_qsl(query))
    f = lambda k: float(p[k]) if k in p else None
    if base == "/reverse":
        return reverse(engine, f("lat"), f("lon"), int(p.get("limit", 1)))
    if base == "/api":
        return search(engine, p.get("q", ""), f("lat"), f("lon"), p.get("zoom"), int(p.get("limit", 10)))
    raise ValueError(path)
