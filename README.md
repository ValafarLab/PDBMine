# PDBMine

PDBMine finds every place in the Protein Data Bank where a short piece of your sequence occurs, and shows the backbone
and side-chain angles, secondary structure and other properties it has there.

**Use it online: https://ifestos.cse.sc.edu/PDBMine/**

Search with a sequence or open a PDB entry, filter by date, resolution, organism and more, and download the matches. The
same searches are available through an API. The database covers every protein chain in the PDB and is updated weekly.

> **Coming from version 1?** The `/v1/api` addresses are gone and version 1 database files cannot be read. See
> [Moving from version 1](CHANGELOG.md#moving-from-version-1).

## API

No key or login:

```bash
curl https://ifestos.cse.sc.edu/PDBMine/v2/api/search \
  -H 'content-type: application/json' \
  -d '{"sequence": "TTCCPSIVARSNFNVCRLPGT", "window": 7, "filters": {"max_resolution": 2.5}}'
```

To download the matches of one window as CSV:

```bash
curl https://ifestos.cse.sc.edu/PDBMine/v2/api/export -o matches.csv \
  -H 'content-type: application/json' \
  -d '{"sequence": "TTCCPSIVARSNFNVCRLPGT", "window": 7, "frame": 4, "format": "csv"}'
```

The [API page](https://ifestos.cse.sc.edu/PDBMine/#/api) has all fields, filters and limits, with examples in curl,
Python and R. There is also an [interactive reference](https://ifestos.cse.sc.edu/PDBMine/docs).

## Run your own copy

You need Docker on Linux or macOS. This example builds a database from seven PDB entries that come with the repository:

```bash
git clone https://github.com/ValafarLab/PDBMine.git
cd PDBMine
docker build -t pdbmine-build v2/builder
docker build -t pdbmine-service v2/service
mkdir data

# 1. build the database
docker run --rm --user $(id -u):$(id -g) -v $PWD/v2/builder/tests/data:/mirror:ro -v $PWD/data:/data pdbmine-build \
  build --mirror /mirror --cache /data/cache --releases /data/releases --offline --no-clusters

# 2. index it
docker run --rm --user $(id -u):$(id -g) -v $PWD/data:/data pdbmine-service \
  index --release /data/releases/current --out /data/index

# 3. start the service
docker run --rm -p 127.0.0.1:8077:8077 -v $PWD/data/index:/data/index:ro -v $PWD/data/releases:/data/releases:ro \
  pdbmine-service
```

Open http://localhost:8077 and search for `TTCCPSIVARSNFNVCRLPGT`. The API is at http://localhost:8077/v2/api/.

For the whole PDB, see [Building](v2/README.md#building). Most of the time goes to DSSP: our first full build took about
three days on a 20-core machine. Our weekly updates have taken two to eight hours on a small server. Before you put a copy on the internet, read
[Running the service](v2/service/README.md), which covers the proxy, limits and network settings.

## Documentation

| | |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | what changed in each version, and how to move from version 1 |
| [v2/README.md](v2/README.md) | what the database stores, how each value is defined, building, updating and exporting |
| [v2/service/README.md](v2/service/README.md) | running the service, settings, API overview |

## Version 1

`pdbmine_db` (Python) and `pdbmine_service` (Go) are version 1. They are kept for reference and no longer developed. The
[`v1.0` release](https://github.com/ValafarLab/PDBMine/releases/tag/v1.0) has the code and its instructions.

## Citation

Cole C, Ott C, Valdes D, Valafar H. PDBMine: A Reformulation of the Protein Data Bank to Facilitate Structural Data
Mining. *2019 International Conference on Computational Science and Computational Intelligence (CSCI)*, 2019,
pp. 1458–1463. [doi:10.1109/CSCI49370.2019.00272](https://doi.org/10.1109/CSCI49370.2019.00272)

Please also state the database release you used. It is on the website's About page and in every API answer.

## Questions and problems

Open an [issue](https://github.com/ValafarLab/PDBMine/issues). For security problems, see [SECURITY.md](SECURITY.md).

## License and sources

The code has the [MIT license](LICENSE). Structures come from the [wwPDB](https://www.wwpdb.org/) (CC0 1.0) and sequence
clusters from [RCSB PDB](https://www.rcsb.org/). PDBMine uses [Gemmi](https://gemmi.readthedocs.io/),
[DSSP](https://github.com/PDB-REDO/dssp) and [MMseqs2](https://github.com/soedinglab/MMseqs2).
