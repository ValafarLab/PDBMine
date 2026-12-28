#!/bin/bash
# Bring a running PDBMine up to date with the PDB: update the cache and publish a release, build its index, and wait
# until the service uses it. The site keeps its current data if any step fails; the next run carries on from there.
set -euo pipefail
: "${PDBMINE_HOME:?directory with index/ and releases/}" "${PDBMINE_CACHE:?cache directory of the builder}"
BUILDER=${PDBMINE_BUILDER:-pdbmine-build}
CONTAINER=${PDBMINE_CONTAINER:-pdbmine}
HEALTH=${PDBMINE_HEALTH:-http://127.0.0.1:8077/healthz}
DOCKER=${PDBMINE_DOCKER:-docker}            # or "sudo -n docker"
WORK=$PDBMINE_CACHE/work
LIMITS="--pull never --memory 6g --memory-swap 6g --cpus 3 --cpu-shares 128 --pids-limit 256 --cap-drop ALL
        --security-opt no-new-privileges --read-only --user $(id -u):$(id -g)"

say() { echo "$(date -u +%FT%TZ) $*"; }
fail() { say "FAILED: $*"; exit 1; }
trap 'say "FAILED at line $LINENO; the site keeps its current data"' ERR
name() { basename "$(readlink "$PDBMINE_HOME/$1/current")"; }
served() { curl -sf -m 10 "$HEALTH" | sed -n 's/.*"release":"\([^"]*\)".*/\1/p'; }

exec 9>"$PDBMINE_HOME/.update.lock"
flock -n 9 || fail "another update is running"
cd "$PDBMINE_HOME"
$DOCKER rm -f pdbmine_update >/dev/null 2>&1 || true        # left by a run that was stopped
mkdir -p "$WORK/tmp"
image=$($DOCKER inspect -f '{{.Config.Image}}' "$CONTAINER")   # the index must fit the service that reads it
say "serving $(served), using $image"

# Indexes older than the one in use make room for the new one
now=$(name index)
[ -n "$now" ] && [ -d "index/$now" ] || fail "index/current leads nowhere"
for d in index/2* releases/.*.partial index/.*.partial; do      # no trailing slash: it would follow a link
    [ -d "$d" ] && [ ! -L "$d" ] && [ "$(basename "$d")" != "$now" ] && rm -rf "$d"
done
need=$(( $(du -sk "releases/$(name releases)" "index/$now" | awk '{s+=$1} END {print s}') * 11 / 10 + 5000000 ))
free=$(df -Pk . | awk 'NR==2 {print $4}')
[ "$free" -gt "$need" ] || fail "$((free / 1000000)) GB free, $((need / 1000000)) GB needed"
[ "$(df -Pk "$PDBMINE_CACHE" | awk 'NR==2 {print $4}')" -gt 10000000 ] || fail "less than 10 GB free for the cache"

# shellcheck disable=SC2086
$DOCKER run --rm --name pdbmine_update $LIMITS -e TMPDIR=/cache/work/tmp \
    -v "$PDBMINE_CACHE:/cache" -v "$PDBMINE_HOME/releases:/releases" "$BUILDER" \
    update --cache /cache --releases /releases --staging /cache/work/staging --keep 2 \
    --workers 2 --max-memory 5 --dssp-timeout 21600

new=$(name releases)
if [ "$new" != "$now" ]; then
    say "building the index of $new"
    # shellcheck disable=SC2086
    $DOCKER run --rm --name pdbmine_update $LIMITS --network none -v "$PDBMINE_HOME/releases:/releases:ro" -v "$PDBMINE_HOME/index:/index" \
        "$image" index --release /releases/current --out /index --keep 1
fi
for _ in $(seq 60); do      # the service looks for a new index once a minute, when it gets a request
    [ "$(served)" = "$new" ] && break
    sleep 5
done
[ "$(served)" = "$new" ] || fail "the service still uses $(served)"
for d in releases/2*; do
    [ -L "$d" ] || [ "$(basename "$d")" = "$new" ] || rm -rf "$d"
done
rm -rf "$WORK"
say "done: serving $new"
