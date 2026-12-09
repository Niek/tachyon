#!/bin/sh
# A profile-guided release build (plan step P7): an instrumented binary serves the planet while the keystrokes of
# the dev view sets are asked (training never sees a report set), then the release is built with that profile.
#   DATA=${LOAD_ROOT:-./bench-data}/idx-world2 OUT=/path/ortolan-pgo sh bench/pgo.sh
# Needs llvm-profdata of the same LLVM version as rustc (rustc -vV).
set -eu
DATA=${DATA:-${LOAD_ROOT:-./bench-data}/idx-world2}
OUT=${OUT:-${TMPDIR:-/tmp}/ortolan-pgo}
W=${PGO_WORK:-${TMPDIR:-/tmp}/pgo}
SECONDS_=${PGO_SECONDS:-60}
mkdir -p "$W"
rm -f "$W"/data/*.profraw 2>/dev/null || true
RUSTFLAGS="-Cprofile-generate=$W/data" cargo build --release -q --target-dir "$W/gen"
python3 -I - "$W/paths.txt" <<'EOF'
import json, sys, urllib.parse
sets = ["at-view-7", "de-view-7", "gr-view-7", "jp-view-7", "mixed-view-7"]
with open(sys.argv[1], "w") as f:
    for name in sets:
        for q in json.load(open(f"bench/queries/{name}.json"))["queries"]:
            view = {"lat": f"{q['at'][1]:.4f}", "lon": f"{q['at'][0]:.4f}", "zoom": str(q.get("zoom", 10))} if q.get("at") else {}
            for k in range(3, len(q["q"]) + 1):
                f.write("/api?" + urllib.parse.urlencode({"q": q["q"][:k], **view, "limit": "10"}) + "\n")
EOF
"$W/gen/release/ortolan" serve --data "$DATA" --listen 127.0.0.1:8899 --workers 8 --exit-after $((SECONDS_ + 15)) 2>/dev/null &
pid=$!
for i in $(seq 1 200); do curl -s -m 1 'http://127.0.0.1:8899/api?q=wien' > /dev/null && break; sleep 0.1; done
"$W/gen/release/ortolan" load --at 127.0.0.1:8899 --paths "$W/paths.txt" --clients 8 --seconds "$SECONDS_"
wait $pid || true
llvm-profdata merge -o "$W/merged.profdata" "$W"/data
RUSTFLAGS="-Cprofile-use=$W/merged.profdata" cargo build --release -q --target-dir "$W/use"
cp "$W/use/release/ortolan" "$OUT"
echo "pgo build: $OUT"
