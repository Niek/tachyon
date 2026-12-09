#!/bin/sh
# Runs inside the mediagis/nominatim:5.3 image (Ubuntu 24.04, PostgreSQL 16 with PostGIS, osm2pgsql 1.11 and the
# official PyPI packages nominatim-db and nominatim-api 5.3.3), as the calling user (podman --userns=keep-id), in
# place of the image's own init.sh/start.sh: Postgres listens on a unix socket in /data/run only (no TCP port), the
# import is made with --no-updates, and every file belongs to the host user (so load.py can evict them).
#   nominatim.sh import /osm/bayern-261206.osm.pbf     the database in /data/pg, project in /data/project
#   nominatim.sh serve                                  Postgres and gunicorn on 127.0.0.1:$API_PORT
# Postgres takes the image's tuning file as shipped (/etc/postgresql/16/main/conf.d/postgres-tuning.conf:
# shared_buffers 2GB, work_mem 50MB, effective_cache_size 24GB, ...); during the import also fsync and
# full_page_writes off (the image's postgres-import.conf) and maintenance_work_mem 4GB (10GB in the file).
set -eu
MODE=$1
D=/data
PG=$D/pg
RUN=$D/run
PROJ=$D/project
BIN=/usr/lib/postgresql/16/bin
PGPORT=${PG_PORT:-8931}
API_PORT=${API_PORT:-8930}
export PGHOST=$RUN PGPORT PGUSER=nominatim
export NOMINATIM_DATABASE_DSN="pgsql:dbname=nominatim;host=$RUN;port=$PGPORT;user=nominatim"
export NOMINATIM_IMPORT_STYLE=full
mkdir -p "$RUN" "$PROJ"

pg_start() { "$BIN/pg_ctl" -D "$PG" -l "$D/postgres.log" -w -t 600 start; }
pg_stop() { "$BIN/pg_ctl" -D "$PG" -m fast -w stop || true; }

case "$MODE" in
import)
    PBF=$2
    THREADS=${THREADS:-$(nproc)}
    # Wikipedia importance (nominatim.org/data/wikimedia-importance.csv.gz) belongs in the project folder: without
    # it Nominatim imports silently without importance, which changes its ranking (NO_WIKI=1 to import anyway)
    if [ ! -s "$PROJ/wikimedia-importance.csv.gz" ] && [ "${NO_WIKI:-}" != 1 ]; then
        echo "no $PROJ/wikimedia-importance.csv.gz (download it there, or NO_WIKI=1)"; exit 1
    fi
    if [ ! -f "$PG/PG_VERSION" ]; then
        "$BIN/initdb" -D "$PG" -U nominatim --auth=trust -E UTF8 --locale=C.UTF-8
        cat >> "$PG/postgresql.conf" <<EOF
port = $PGPORT
listen_addresses = ''
unix_socket_directories = '$RUN'
include '/etc/postgresql/16/main/conf.d/postgres-tuning.conf'
include_if_exists 'import.conf'
EOF
    fi
    cat > "$PG/import.conf" <<EOF
fsync = off
full_page_writes = off
maintenance_work_mem = 4GB
EOF
    pg_start
    trap 'pg_stop' EXIT
    psql -d postgres -tAc "SELECT 1 FROM pg_user WHERE usename='www-data'" | grep -q 1 || psql -d postgres -c 'CREATE USER "www-data"'
    cd "$PROJ"
    date -u +"import start %FT%TZ"
    nominatim import --osm-file "$PBF" --threads "$THREADS" --no-updates
    nominatim index --threads "$THREADS"
    nominatim admin --check-database
    psql -d nominatim -c "ANALYZE"
    date -u +"import end %FT%TZ"
    rm -f "$PG/import.conf"
    touch "$D/import-finished"
    ;;
serve)
    [ -f "$D/import-finished" ] || { echo "no finished import in $D"; exit 1; }
    G=
    trap '[ -n "$G" ] && kill -TERM $G 2>/dev/null; [ -n "$G" ] && wait $G 2>/dev/null; pg_stop; exit 0' TERM INT
    pg_start
    cd "$PROJ"
    gunicorn --bind "127.0.0.1:$API_PORT" --workers "${WORKERS:-$(nproc)}" --worker-class uvicorn.workers.UvicornWorker \
        nominatim_api.server.falcon.server:run_wsgi &
    G=$!
    wait $G
    pg_stop
    ;;
*)
    echo "import PBF | serve"; exit 2 ;;
esac
