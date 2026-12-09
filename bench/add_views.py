#!/usr/bin/env python3
"""Give every question of a set the map view someone would have while typing it, with a seed.

  python3 -I bench/add_views.py bench/queries/at-drawn-45.json > bench/queries/at-view-45.json

A map search always has a view: its centre, its zoom and the box it shows. Most people search near what they are
looking at, some search a town or an address far away (a capital, a big town in another country), some look at a
whole country. Each question gets one of these, drawn at random with the set's seed, never chosen:

| View | Questions | Centre and zoom |
| --- | --- | --- |
| `map` | a name typed with the map on it (street, object, half typed, kind on map) | zoom 12 to 16, the answer somewhere in the view (a kind on map keeps its centre: its answer is defined by it) |
| `near` | 65 % of the others (40 % of towns) | zoom 10 to 15 (towns 7 to 12), the answer somewhere in the view |
| `country` | 20 % (towns 30 %) | the whole country: the box of the set's answers in that country (5th to 95th percentile), zoomed so it fits or one step in |
| `far` | 15 % (towns 30 %) | zoom 9 to 13 over a big city of another country |

The view is a 1280 x 800 window in Web Mercator. Each question gets `at` (lon, lat: the centre), `zoom` (whole
steps, as Photon's `zoom`), `bounds` (west, south, east, north) and `view` (the kind above). Questions written by hand
keep their own centre and get zoom 12. The answers the set expects do not change.
"""
import json, math, random, sys

W, H = 1280, 800
# a big city of each of many countries: where a far view looks from
CITIES = [
    ("at", 16.372, 48.208), ("de", 13.405, 52.520), ("de", 11.576, 48.137), ("fr", 2.352, 48.857), ("gb", -0.128, 51.507),
    ("it", 12.496, 41.903), ("es", -3.704, 40.417), ("gr", 23.728, 37.984), ("pl", 21.012, 52.230), ("nl", 4.904, 52.367),
    ("se", 18.069, 59.329), ("cz", 14.438, 50.076), ("ch", 8.541, 47.377), ("us", -74.006, 40.713), ("us", -118.244, 34.052),
    ("us", -87.630, 41.878), ("ca", -79.383, 43.653), ("mx", -99.133, 19.433), ("br", -46.633, -23.551), ("ar", -58.382, -34.604),
    ("jp", 139.692, 35.690), ("jp", 135.502, 34.694), ("kr", 126.978, 37.567), ("cn", 116.407, 39.904), ("in", 72.878, 19.076),
    ("in", 77.209, 28.614), ("au", 151.209, -33.869), ("za", 28.047, -26.204), ("eg", 31.236, 30.044), ("tr", 28.978, 41.008),
    ("ae", 55.271, 25.205), ("sg", 103.820, 1.352), ("th", 100.502, 13.756), ("ng", 3.379, 6.524), ("ru", 37.618, 55.756),
]


def span(lat, zoom):
    """Degrees of longitude and latitude a window shows at this zoom."""
    lon_deg = W * 360 / (256 * 2 ** zoom)
    lat_deg = H * 360 / (256 * 2 ** zoom) * math.cos(math.radians(max(-80, min(80, lat))))
    return lon_deg, lat_deg


def bounds(lon, lat, zoom):
    dx, dy = span(lat, zoom)
    return [round(max(-180, lon - dx / 2), 4), round(max(-85, lat - dy / 2), 4), round(min(180, lon + dx / 2), 4), round(min(85, lat + dy / 2), 4)]


def around(rng, pt, zoom):
    """A centre that has the point somewhere in the inner nine tenths of the window."""
    dx, dy = span(pt[1], zoom)
    return [round(pt[0] + rng.uniform(-0.45, 0.45) * dx, 4), round(pt[1] + rng.uniform(-0.45, 0.45) * dy, 4)]


def country_views(queries, default_cc):
    """Per country, the centre and zoom of a window that shows the bulk of its answers."""
    pts = {}
    for q in queries:
        if "near" in q:
            pts.setdefault(q.get("cc", default_cc), []).append(q["near"][:2])
    out = {}
    for cc, ps in pts.items():
        xs, ys = sorted(p[0] for p in ps), sorted(p[1] for p in ps)
        k = lambda v, f: v[min(len(v) - 1, int(f * len(v)))]
        w, e, s, n = k(xs, 0.05), k(xs, 0.95), k(ys, 0.05), k(ys, 0.95)
        lat = (s + n) / 2
        z = 8
        while z > 3:
            dx, dy = span(lat, z)
            if dx >= (e - w) and dy >= (n - s):
                break
            z -= 1
        out[cc] = ([round((w + e) / 2, 4), round(lat, 4)], z)
    return out


def main():
    path = sys.argv[1]
    s = json.load(open(path))
    rng = random.Random(f"views-{s.get('seed', s.get('name', path))}")
    default_cc = s.get("country", "")
    whole = country_views(s["queries"], default_cc)
    for q in s["queries"]:
        cc = q.get("cc", default_cc)
        if "near" not in q:
            # written by hand: its own centre, the zoom of a town
            q["zoom"], q["view"] = 12, "written"
            if q.get("at"):
                q["bounds"] = bounds(q["at"][0], q["at"][1], 12)
            continue
        pt = q["near"][:2]
        if q["g"] == "kind on map":
            z = rng.randint(13, 16)
            q.update(zoom=z, view="map")
        elif q.get("at"):
            z = rng.randint(12, 16)
            q.update(at=around(rng, pt, z), zoom=z, view="map")
        else:
            town = q["g"] == "place"
            r = rng.random()
            if r < (0.4 if town else 0.65):
                z = rng.randint(7, 12) if town else rng.randint(10, 15)
                q.update(at=around(rng, pt, z), zoom=z, view="near")
            elif r < (0.7 if town else 0.85):
                centre, z = whole[cc]
                z = z + rng.randint(0, 1)
                q.update(at=centre, zoom=z, view="country")
            else:
                c = rng.choice([c for c in CITIES if c[0] != cc])
                z = rng.randint(9, 13)
                q.update(at=[c[1], c[2]], zoom=z, view="far", far_from=c[0])
        q["bounds"] = bounds(q["at"][0], q["at"][1], q["zoom"])
    s["name"] = s.get("name", path) + "-view"
    s["about"] = s.get("about", "") + " Map views added by bench/add_views.py."
    json.dump(s, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
