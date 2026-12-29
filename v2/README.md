# PDBMine v2

PDBMine v2 rebuilds the PDBMine database from the PDB's mmCIF archive and adds to it. Everything v1
offers stays: k-mer queries by 1- or 3-letter codes with custom window sizes, per-protein lookup,
the CSV results (also in v1's file layout), a REST API and Docker images. The `/v1` endpoints are gone;
`/v2` replaces them. `../CHANGELOG.md` lists the changes; version 1 is at the `v1.0` tag.

This folder holds the database builder (`builder/`), the website and API (`service/`), the weekly update (`update/`) and
the service's network settings (`network/`).

## What v2 stores

One row per residue, per model, per conformation, for every protein chain in every PDB entry
(the deposited model, i.e. the asymmetric unit).

| Group | Fields |
|---|---|
| Position | entry, model, chain (label and author ids), entity, sequence position against the full sequence, author numbering |
| Conformation | altloc label, number of conformations, first / majority flags, conformation occupancy, microheterogeneity flag |
| Residue | name, one-letter code (modified residues map to their parent in the PDB's chemical dictionary; D and beta amino acids and unknowns to X), modified flag |
| Angles | phi, psi, omega, chi1–chi4 |
| Quality | CA B-factor and occupancy |
| Structure (DSSP 4) | 8-state secondary structure, accessibility, relative accessibility |
| Coordinates | backbone N, CA, C, O |

Per entry: method, resolution, R-free, R-work, deposition / release / last revision dates, model count,
title. Per chain: organisms, NCBI taxonomy ids and UniProt accessions (several, separated by commas, for a fusion protein), full sequence, observed residue count,
and RCSB sequence-cluster ids at 30–100% identity.

## Definitions

- **Conformations.** Every alternate conformation is stored. Downstream you pick one of:
  `first` (the default, and what v1 and DSSP use), `major` (highest occupancy; ties go to the first),
  or `all`. Atoms without an altloc label are shared by all conformations at their position.
  Alternates sharing a label (all "B" atoms) are treated as one state, the usual crystallographic
  convention, which the PDB does not guarantee.
- **Microheterogeneity** (two residue types at one position, e.g. PRO/SER) is stored the same way, one
  row per variant, flagged.
- **Missing residues** are gaps in the sequence position. phi/psi/omega are empty where the
  neighbouring residue is missing or not peptide-bonded (C–N over 2.0 Å), so fragments never span a gap.
- **Chi angles** follow IUPAC atom definitions. Symmetric terminal groups (Asp chi2, Glu chi3,
  Phe chi2, Tyr chi2) are folded into [−90°, 90°).
- **Relative accessibility** divides DSSP's accessibility by the theoretical maximum of Tien et al. 2013.
- **Secondary structure and accessibility** come from DSSP 4 run on each model and each conformation.

## Building

The builder runs in Docker (`builder/Dockerfile`, Python 3.12, gemmi 0.7.3, pyarrow 25, mkdssp 4.4).

```bash
docker build -t pdbmine-build v2/builder

# one-off full build from a local mirror of the PDB mmCIF archive
rsync -rlpt -z --delete --port=33444 rsync.wwpdb.org::ftp/data/structures/divided/mmCIF/ mirror/
docker run --rm --user $(id -u):$(id -g) --cap-drop ALL -v $PWD:/w pdbmine-build --log /w/build.log \
  build --mirror /w/mirror --cache /w/cache --releases /w/releases

# weekly incremental update straight from the PDB website (no local mirror needed)
docker run --rm --user $(id -u):$(id -g) --cap-drop ALL -v $PWD:/w pdbmine-build --log /w/update.log \
  update --cache /w/cache --releases /w/releases --staging /w/staging
```

- Results are cached per entry (`cache/`), so a rerun or update only processes entries whose file
  changed. `update` compares the cache with the PDB's list of last-modified dates, so a missed
  week catches up on its own; it refuses implausibly large changes (a PDB-wide remediation) and
  suggests a full build instead.
- `update` finishes what an interrupted run left, and stops without changing anything if more than `--max-removed`
  entries are missing from the PDB's list. `--max-memory GB` is for small servers: entries over 10 MB compressed run one
  at a time, and one that needs more memory is left out (or left without secondary structure) and named in the log.
- Parents of modified residues are listed in `builder/pdbmine_build/parents.tsv`. To pick up newly released ones, run
  `builder/tools/make_parents.py`, rebuild the image and run `relabel --cache /w/cache`: it corrects the cache without
  reading the PDB files again, and the next `update` publishes it.
- `reannotate --cache /w/cache` reads only the organisms and UniProt accessions again, from a mirror (`--mirror`) or the PDB
  website. `--save` keeps the result, and `--use` applies it to another cache without the PDB files.
- Each run publishes a dated release under `releases/` and then points `releases/current` at it in one
  step. A release that lost more than 2% of entries or rows compared with `current` is refused and
  `current` stays as it was. The newest three releases are kept.
- Tier 1 (everything but secondary structure and accessibility) takes about 15 minutes for the whole
  PDB on 20 cores; DSSP takes most of the rest of the build.

### Every week, on the web server

`update/update.sh` runs the update, builds the index, waits until the service has switched to it, and removes the old
release. It stops before changing anything if there is too little disk space, and the site keeps the previous data
if any step fails. `update/pdbmine-update.service` and `.timer` run it on Wednesdays, after the PDB's weekly release.

## Taking data out

The release always contains everything. Filters apply when you take data out:

```bash
docker run --rm --user $(id -u):$(id -g) --cap-drop ALL -v $PWD:/w pdbmine-build export --release /w/releases/current --out /w/casp15 \
  --cutoff 2022-05-01 --exclude /w/casp15_targets.txt --conformers first
```

- `--cutoff` keeps entries released strictly before the date (`--cutoff-field deposition` to use the
  deposition date instead). The release date is the stricter choice: an entry is always deposited
  before it is released, and some are held unreleased for a long time (CASP targets among them).
  Entries without a date are dropped.
- `--exclude` drops listed PDB IDs. `--conformers first|major|all` picks conformations.
- Each export writes `selection.json` recording the source release and every filter.

A date cutoff does not remove close homologs of a target released earlier; the chain table's
sequence-cluster ids support identity-based filtering.

## Tests

```bash
docker run --rm --entrypoint python pdbmine-build -m pytest -q tests
```

The tests use six small real entries in `builder/tests/data`: an NMR ensemble, an X-ray entry with
alternate conformations, crambin at 0.54 Å (three conformations and microheterogeneity), a DNA-only
entry, and an NMR entry that broke DSSP in the v1 pipeline.

## Query service

`service/` serves a release over HTTP: the website and the API. See `service/README.md`.
