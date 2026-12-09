# Where the data comes from

Tachyon builds one shard per country. A shard can be fed from three kinds of source, alone or together.

## OpenStreetMap through a Photon dump

[GraphHopper](https://download1.graphhopper.com/public/) publishes OpenStreetMap as Photon exports it from
Nominatim: one JSON object per line, sorted by country, for the planet (27 GB compressed) and for single
countries, refreshed weekly. Every object already has its address worked out (town, district, county, state,
postcode) and Nominatim's importance from Wikipedia.

```sh
zstd -dc photon-dump-planet-1.0-latest.jsonl.zst | tachyon build --dump - --out shards --world
```

The dump is read as a stream on several threads. Memory holds one country at a time; when the country changes,
its shard is written and its memory given back. The planet took 20 minutes and at most 5.6 GB of memory on a
desktop machine. `--only at,de,ch` builds a few countries from a larger dump,
`--world` also writes `world.idx` with every country, state, city and town and the best known objects.

This is the same data a Photon server runs on, which makes it the fair source for comparing the two.

## OpenStreetMap from the raw extract

```sh
tachyon build --pbf austria-latest.osm.pbf --cc at --out shards
```

For a build that depends on nobody's export, Tachyon reads `.osm.pbf` itself: a
[Geofabrik](https://download.geofabrik.de) extract or the planet. The file is never loaded. Four passes read only
the parts they need:

1. Relations: administrative boundaries and postcode areas, and which ways draw them.
2. Ways: which nodes are needed at all. A street or a building needs a few, a boundary every one.
3. Nodes, then the boundary ways: the coordinates of exactly those nodes, and the boundaries as line segments.
4. Nodes and ways again: every named object and every address becomes a place. Its town, district, county and
   state come from asking which boundaries its point lies in.

Memory holds the needed node ids with their coordinates (16 bytes each) and the boundary segments, nothing else.

What this lane lacks is Nominatim's judgement: importance is estimated from the tags (kind of place, population,
a Wikidata entry) and not from Wikipedia's link counts, address interpolation lines are skipped, and a place node
is not linked to its boundary. docs/benchmark.md has the measured difference on Austria.

## Address registers

OpenStreetMap does not have every house number. Where a country publishes its address register under an open
licence, Tachyon can read it and put its numbers first.

| Country | Register | Licence | State |
| --- | --- | --- | --- |
| Austria | [BEV Adressregister](https://www.bev.gv.at) | CC BY 4.0 | built in: `--register-at <dir>` |
| others | [OpenAddresses](https://openaddresses.io) collects registers source by source | differs per source | planned, one source at a time |

A register street becomes an entry with all its house numbers. OpenStreetMap then adds the street's names as
written on the map, its importance, and the numbers the register writes differently ("12-16" where the register
has "16").

OpenAddresses is a collection, and every source in it has its own licence. Some are public domain, some need
attribution, some forbid redistribution or commercial use. Tachyon will only read sources whose licence allows
a derived database to be shared, and will write each source and its attribution into the shard's metadata.

## Licences of what you build

A shard built from OpenStreetMap is a derived database under the
[ODbL](https://www.openstreetmap.org/copyright): say "(c) OpenStreetMap contributors" where you show results, and
share the shard under the ODbL if you hand it on. A shard with register data also carries that register's
attribution. `tachyon info` and `/health` list a shard's sources.

## Updates

A shard is rebuilt from a fresh export and swapped in: the server sees the new file within 30 seconds, opens it
beside the old one and switches without a restart. There are no incremental updates. docs/benchmark.md has the measured build times.
