# PDBMine v2 query service

Serves a v2 release over HTTP: the website at `/`, v1's API unchanged for existing scripts, and a v2 API with every
field and filter. Python, one process, no database server. The interactive reference is at `/docs`.

## Running

```bash
docker build -t pdbmine-service v2/service

# after each new release: build its index (whole PDB: 2.5 minutes, 4.3 GB of memory, 8.7 GB of disk)
docker run --rm -v $PWD:/data --user $(id -u):$(id -g) pdbmine-service \
  index --release /data/releases/current --out /data/index

docker run -d --name pdbmine -p 127.0.0.1:8077:8077 --read-only --tmpfs /tmp --memory 6g \
  -v $PWD/index:/data/index:ro -v $PWD/releases:/data/releases:ro -v pdbmine-results:/data/results pdbmine-service
```

`index` publishes in one step (`index/current`); a running service switches to it within about a minute of the next
request, with no restart. `/data/releases` is only needed for coordinates.

| Variable | Default | |
|---|---|---|
| `PDBMINE_ROOT_PATH` | | path prefix behind a proxy, e.g. `/PDBMine` |
| `PDBMINE_WARM` | `core` | read into memory at start: `none`, `core`, or `all`. `all` suits slow disks; the memory limit must exceed the index size |
| `PDBMINE_MAX_CONCURRENT` | 4 | heavy requests at once; others wait up to 20 s, then get 503 |
| `PDBMINE_MAX_SCAN` | 30,000,000 | fragments one request may read |
| `PDBMINE_MAX_EXPORT_ROWS`, `PDBMINE_MAX_V1_RESIDUES` | 5,000,000 | size of one export or v1 result |
| `PDBMINE_MAX_V1_MATCHES` | 100,000 | matches in one export in the v1 layout, which has a file for each |
| `PDBMINE_RESULTS_DAYS` | 7 | how long v1 results and target lists are kept |

The remaining limits are in `pdbmine_service/config.py`. There is no login or per-client rate limit: put it behind a
proxy that has one.

## v2 API

| | |
|---|---|
| `GET /v2/api/info` | release, counts, available filters |
| `GET /v2/api/organisms?q=` | organisms by name, common name or taxonomy id |
| `POST /v2/api/search` | matches, chains and entries per window |
| `POST /v2/api/matches` | the fragments themselves, paged, with every field per residue |
| `POST /v2/api/structure` | secondary structure at every residue of the sequence, over all windows covering it |
| `POST /v2/api/density` | 2D histogram of any two angles, and secondary structure counts. `fine_bins` adds a finer histogram, `points` the angle pairs themselves when there are at most that many |
| `POST /v2/api/export` | all matches as CSV, Parquet, or `v1`: the tar of small files that PDBMine 1 returned, with the filters applied |
| `POST /v2/api/targets` | upload target sequences (FASTA); returns an id that excludes similar chains |
| `GET /v2/api/protein/{id}` | one entry; `?conformers=all&models=all&coordinates=true`; `?residues=false` lists its chains |

```bash
curl -s localhost:8077/v2/api/search -H 'content-type: application/json' -d '{
  "sequence": "AKYVCKICGYIYDEDAGDPDNGVSPG", "window": 7,
  "filters": {"before": "2022-05-01", "max_resolution": 2.5, "nonredundant": 90, "conformers": "first"}}'
```

- `before` is strict, and uses the release date unless `date_field` is `deposition`.
- `conformers` is `first` (v1's choice), `major` (highest occupancy) or `all`.
- `exclude_ids` drops entries; with `exclude_identity` (30–100) also every chain in the same sequence cluster.
- `exclude_targets` takes the id from `/targets`: chains matching a target by MMseqs2 at the given identity and
  coverage are dropped. Uploaded sequences are not stored, only the list of chains they matched.
- A window never spans residues missing from the structure.
- `region` on `/matches`, `/density` and `/export` keeps the matches whose angles at one residue lie in a rectangle, e.g.
  `{"residue": 9, "x": "phi", "y": "psi", "x_range": [170, -170], "y_range": [0, 60]}`; a range may cross 180.

## Website

Plain HTML, CSS and JavaScript in `pdbmine_service/web`, with no build step and nothing loaded from other sites. The look
is specified in `../DESIGN.md`. All its links are relative, so it works under a prefix; the proxy must redirect the
prefix without a slash:

```apache
RedirectMatch ^/PDBMine$ /PDBMine/
ProxyPass        /PDBMine/ http://127.0.0.1:8077/
ProxyPassReverse /PDBMine/ http://127.0.0.1:8077/
```

## v1 API

Same paths, JSON and archives as v1. `tools/compare_with_v1.py` sends the same requests to v1's Go service and to this
one, loaded with identical data. Where they differ on purpose:

- v1 stored disulfide-bonded cysteines as `X`, so sequences containing C missed them. They are `C` here.
- Gaps follow the deposited sequence, not the author's numbering, and residues with insertion codes are kept.
- Chains with names longer than one character are included.
- v1 never found the last residue of the longest chain with a window of 1.
- Very large v1 queries are refused (`PDBMINE_MAX_V1_RESIDUES`).
- Results expire. v1 archives lacked the end-of-file blocks; these are complete.

## Tests

```bash
cd v2/service && python -m pytest tests     # numpy, pyarrow, fastapi, httpx, pytest; mmseqs2 for the target test
```

They use eight real entries in `tests/data/release`. `PDBMINE_TEST_RELEASE` points them at a larger release.
