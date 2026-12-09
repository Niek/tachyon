#!/usr/bin/env python3
"""The words people use for kinds of object, from a list nobody here wrote: Nominatim's special phrases.

  python3 -I bench/kinds.py --phrases DIR > bench/kinds/kinds.json        (DIR holds the wiki pages, <LANG>.xml)
  python3 -I bench/kinds.py --synonyms bench/kinds/kinds.json > photon-synonyms.json

The special phrases are tables on the OpenStreetMap wiki ("Nominatim/Special_Phrases/<LANG>", fetched with
Special:Export), one row per phrase: the phrase, the tag key and value, an operator ("in", "near" or "-") and
whether it is a plural. Kept here: for each of the 30 kinds below and each language, the first singular phrase
without an operator, as written there. The benchmark's kind questions are drawn with these words, and Photon's
synonym file is written from the same list, so neither engine is judged by its own table.

The wiki's content is under CC BY-SA 2.0 (OpenStreetMap wiki contributors); kinds.json says so.
"""
import argparse, json, os, re, sys

KINDS = [
    ("amenity", "pharmacy"), ("amenity", "fuel"), ("amenity", "bank"), ("amenity", "atm"), ("amenity", "restaurant"),
    ("amenity", "cafe"), ("amenity", "fast_food"), ("amenity", "bar"), ("amenity", "pub"), ("amenity", "school"),
    ("amenity", "kindergarten"), ("amenity", "hospital"), ("amenity", "doctors"), ("amenity", "dentist"),
    ("amenity", "post_office"), ("amenity", "police"), ("amenity", "library"), ("amenity", "parking"),
    ("amenity", "toilets"), ("amenity", "cinema"), ("shop", "supermarket"), ("shop", "bakery"), ("shop", "butcher"),
    ("shop", "hairdresser"), ("shop", "convenience"), ("shop", "florist"), ("shop", "clothes"), ("tourism", "hotel"),
    ("tourism", "museum"), ("leisure", "playground"),
]
LANGS = ["de", "en", "fr", "it", "es", "nl", "pl", "sv", "pt", "cs", "ja"]
ROW = re.compile(r"^\|\s*(.+?)\s*\|\|\s*([a-z_:]+)\s*\|\|\s*([A-Za-z0-9_:;-]+)\s*\|\|\s*(\S+)\s*\|\|\s*([YN])\s*$")


def read(path):
    """(phrase, key, value, operator, plural) rows of one wiki page."""
    out = []
    for line in open(path, encoding="utf-8"):
        m = ROW.match(line.strip())
        if m:
            out.append(m.groups())
    return out


def build(d):
    words = {}
    for lang in LANGS:
        p = os.path.join(d, lang.upper() + ".xml")
        if not os.path.exists(p):
            continue
        rows = read(p)
        got = {}
        for phrase, key, value, op, plural in rows:
            if op != "-" or plural != "N" or (key, value) not in KINDS:
                continue
            got.setdefault(f"{key}={value}", phrase.replace("&amp;", "&"))
        if got:
            words[lang] = got
    return {"about": "Words for kinds of object, the first singular phrase without an operator per kind and language of "
                     "Nominatim's special phrases (wiki.openstreetmap.org/wiki/Nominatim/Special_Phrases), fetched "
                     "2026-12-08 by bench/kinds.py.",
            "licence": "CC BY-SA 2.0, OpenStreetMap wiki contributors",
            "kinds": [f"{k}={v}" for k, v in KINDS], "words": words}


def synonyms(kinds):
    """Photon's synonym file: classification terms from the same list (Photon takes single words only)."""
    terms = {}
    for lang, got in kinds["words"].items():
        for kv, phrase in got.items():
            for w in [phrase] if " " not in phrase else []:
                terms.setdefault(kv, [])
                if w.lower() not in [t.lower() for t in terms[kv]]:
                    terms[kv].append(w)
    return {"search_synonyms": [],
            "classification_terms": [{"key": kv.split("=")[0], "value": kv.split("=")[1], "terms": ts} for kv, ts in sorted(terms.items())]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phrases")
    ap.add_argument("--synonyms")
    a = ap.parse_args()
    if a.phrases:
        json.dump(build(a.phrases), sys.stdout, ensure_ascii=False, indent=1)
    elif a.synonyms:
        json.dump(synonyms(json.load(open(a.synonyms))), sys.stdout, ensure_ascii=False, indent=1)
    else:
        sys.exit("--phrases DIR or --synonyms kinds.json")


if __name__ == "__main__":
    main()
