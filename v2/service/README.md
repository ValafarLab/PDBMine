# PDBMine v2 query service

Serves a v2 release over HTTP: the website at `/` and an API with every field and filter. Python, one process, no database server. The interactive reference is at `/docs`.

## Running

```bash
docker build -t pdbmine-service v2/service

# after each new release: build its index (whole PDB: 2.5 minutes, 4.3 GB of memory, 8.7 GB of disk)
docker run --rm -v $PWD:/data --user $(id -u):$(id -g) pdbmine-service \
  index --release /data/releases/current --out /data/index

docker run -d --name pdbmine -p 127.0.0.1:8077:8077 --restart unless-stopped \
  --read-only --tmpfs /tmp:size=64m --memory 6g --memory-swap 6g --cpus 4 --pids-limit 256 \
  --cap-drop ALL --security-opt no-new-privileges --init --log-opt max-size=20m --log-opt max-file=5 \
  -v $PWD/index:/data/index:ro -v $PWD/releases:/data/releases:ro -v pdbmine-results:/data/results pdbmine-service
```

The service never needs to start a connection. To keep it from doing so, to the internet or to other services on the
same machine, give it a network of its own and drop what comes from there (`../network`, needs nftables):

```bash
sudo install -D -m 644 ../network/pdbmine-network.nft /etc/pdbmine/pdbmine-network.nft
sudo install -m 644 ../network/pdbmine-network.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now pdbmine-network
docker network create -o com.docker.network.bridge.name=br-pdbmine \
  -o com.docker.network.bridge.enable_ip_masquerade=false pdbmine
```

Then add `--network pdbmine --dns 192.0.2.1` to `docker run`. The address is a reserved one that nothing answers, so
names are not looked up either. The weekly update runs in its own container on Docker's normal network.

`index` publishes in one step (`index/current`); a running service switches to it within about a minute of the next
request, with no restart. `/data/releases` is only needed for coordinates.

| Variable | Default | |
|---|---|---|
| `PDBMINE_ROOT_PATH` | | path prefix behind a proxy, e.g. `/PDBMine` |
| `PDBMINE_WARM` | `core` | read into memory at start: `none`, `core`, or `all`. `all` suits slow disks; the memory limit must exceed the index size |
| `PDBMINE_MAX_CONCURRENT`, `PDBMINE_MAX_WAITING` | 4, 20 | heavy requests at once, and waiting up to 20 s; others get 503. One address can have all but one of the first and half of the second |
| `PDBMINE_MAX_CONNECTIONS`, `PDBMINE_MAX_PER_CLIENT` | 60, 24 | connections in all, and requests at once from one address (the last one in `X-Forwarded-For`; an IPv6 /64 counts as one) |
| `PDBMINE_MAX_SECONDS` | 60 | time for one request; exports get five times this |
| `PDBMINE_MAX_SCAN` | 30,000,000 | fragments read at once, by all requests together |
| `PDBMINE_MAX_PAGE` | 50,000 | residues in one JSON answer |
| `PDBMINE_MAX_EXPORT_ROWS`, `PDBMINE_MAX_V1_RESIDUES` | 5,000,000 | size of one export; the second is for the `v1` format |
| `PDBMINE_MAX_V1_FILES` | 1,000,000 | matches in one `v1` export, where each is a file |
| `PDBMINE_MAX_EXPORTS`, `PDBMINE_MAX_DISK` | 2, 4 GB | exports written at once (one for each address), and disk held by those not yet downloaded; an address with half of it cannot start another |
| `PDBMINE_MAX_DOWNLOAD`, `PDBMINE_MAX_STALL` | 1800, 60 | seconds one download may take, and that a visitor may take to send a request or accept 64 KB |
| `PDBMINE_MAX_ANSWER` | 300 | seconds a visitor may take to receive any other answer |
| `PDBMINE_MAX_STORED` | 1 GB | target lists kept; the oldest are removed first |
| `PDBMINE_RESULTS_DAYS` | 7 | how long target lists are kept |

The remaining limits are in `pdbmine_service/config.py`. There is no login. Publish the port on
127.0.0.1 only, behind a proxy that sets `X-Forwarded-For`.

## v2 API

| | |
|---|---|
| `GET /v2/api/info` | release, counts, available filters |
| `GET /v2/api/organisms?q=` | organisms by name, common name or taxonomy id |
| `POST /v2/api/search` | matches, chains and entries per window |
| `POST /v2/api/matches` | the fragments themselves, paged, with every field per residue |
| `POST /v2/api/structure` | secondary structure at every residue of the sequence, over all windows covering it; with `angles`, two angle profiles per residue |
| `POST /v2/api/density` | 2D histogram of any two angles, and secondary structure counts. `clusters_90` counts the matching chains with everything 90% identical counted once. `fine_bins` adds a finer histogram, `points` the angle pairs themselves when there are at most that many |
| `POST /v2/api/export` | all matches as CSV, Parquet, or `v1`: the tar of small files that PDBMine 1 returned, with the filters applied |
| `POST /v2/api/targets` | upload sequences (FASTA); returns an id that excludes similar chains |
| `GET /v2/api/protein/{id}` | one entry; `?conformers=all&models=all&coordinates=true`; `?residues=false` lists its chains |

```bash
curl -s localhost:8077/v2/api/search -H 'content-type: application/json' -d '{
  "sequence": "AKYVCKICGYIYDEDAGDPDNGVSPG", "window": 7,
  "filters": {"before": "2022-05-01", "max_resolution": 2.5, "nonredundant": 90, "conformers": "first"}}'
```

- `before` is strict, and uses the release date unless `date_field` is `deposition`.
- `conformers` is `first` (v1's choice), `major` (highest occupancy) or `all`.
- `exclude_ids` drops entries; with `exclude_identity` (30–100) also every chain in the same sequence cluster.
  Chains without a cluster in the PDB, such as peptides of 10 residues or fewer, count as similar only when their
  sequences are the same. `exclude_identity` needs `exclude_ids` or `exclude_targets`; alone it is an error.
- `unknown_ids` in the answers lists the ids in `include_ids` and `exclude_ids` that are not in the release. `/export`
  returns a file, so it does not have it.
- `exclude_targets` takes the id from `/targets`: chains matching an uploaded sequence by MMseqs2 at the given identity and
  coverage are dropped, and chains that hold the uploaded sequence whole. Of peptides below about 18 residues only such
  exact copies are found. Uploaded sequences are not stored, only their names, lengths and the chains they matched.
- `/protein/{id}?chain=` takes the author's name of a chain; `label_chain=` the PDB's own.
- A window never spans residues missing from the structure.
- `max_bfactor`, `min_occupancy` and `exclude_modified` drop a match when any residue of the window fails.
- `region` is a rectangle of the angles at one residue, e.g.
  `{"residue": 9, "x": "phi", "y": "psi", "x_range": [170, -170], "y_range": [0, 60]}`; a range may cross 180.
  `/matches` and `/export` return only the matches inside it. `/density` still counts all matches in `counts`,
  `fine_counts` and `points`, and describes those inside as `selected`; `selected.counts` is their distribution.
- `/density` without `frame` adds up all windows that cover the residue, so a residue found through several of them counts
  once for each. `clusters_90` counts distinct proteins.
- `points` on `/density` is null, not cut short, when there are more pairs than asked for.

## Behind a proxy

The service works under a prefix. Set `PDBMINE_ROOT_PATH` to the prefix; the proxy keeps it, and redirects the prefix
without a slash:

```apache
# Any capitalization works
RedirectMatch "^/(?i:pdbmine)$" /PDBMine/
RedirectMatch "^/(?!PDBMine/)(?i:pdbmine)/(.*)$" /PDBMine/$1
ProxyPass        /PDBMine/ http://127.0.0.1:8077/PDBMine/ disablereuse=On timeout=400
ProxyPassReverse /PDBMine/ http://127.0.0.1:8077/PDBMine/
<Location /PDBMine/>
    LimitRequestBody 1000000
    RequestHeader unset Cookie
    RequestHeader unset Authorization
</Location>
```

Apache must be 2.4.54 or later, or patched for CVE-2022-31813: before that, a visitor could have `X-Forwarded-For` removed.

Without `disablereuse`, connections Apache keeps open would count toward `PDBMINE_MAX_CONNECTIONS`. Keep that limit well
under Apache's `MaxRequestWorkers`: it bounds the workers that slow downloads can take from other sites.

Leave about 10 GB of disk for `/data/results`: `PDBMINE_MAX_DISK` is checked when an export starts, and two can be in
progress. Give each container its own results volume, because the service clears unfinished files when it starts. When all
connections are in use the health check fails too; that alone does not restart the container.

## Tests

```bash
cd v2/service && python -m pytest tests     # numpy, pyarrow, fastapi, httpx, pytest; mmseqs2 for the target test
```

They use eight real entries in `tests/data/release`. `PDBMINE_TEST_RELEASE` points them at a larger release.
