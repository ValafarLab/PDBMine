# Changelog

## Unreleased

- `exclude_identity` without `exclude_ids` or `exclude_targets` is now an error. It widens an exclusion, so alone it did
  nothing, without saying so.
- Answers list the ids in `include_ids` and `exclude_ids` that are not in the release, as `unknown_ids`.
- `/density` with a `region` also returns the distribution inside it, as `selected.counts`. `counts` is still over all
  matches; the README said otherwise.
- Uploaded sequences also exclude the chains that hold them whole. Peptides below about 18 residues excluded nothing before,
  not even exact copies. (Below 5 residues, only a chain that is the same as a whole.)
- Chains without a sequence cluster, mostly short peptides, are grouped by identical sequence in `exclude_identity`,
  `nonredundant` and `clusters_90`. Before, each counted as different.
- The organism filter finds the 164 entries that have blanks around their taxonomy id.
- `/protein` with `chain` returns only the chain with that author's name, not also another chain whose PDB name is the same.
  `label_chain` is new.
- Residue names of five letters are no longer cut to three, and selenocysteine and pyrrolysine are named.
- A `region` narrower than 0.01 degrees is an error. It returned all matches.
- Fusion proteins keep all their organisms and UniProt accessions, and the filters find them by each. Only the first of
  each was kept before.
- A UniProt accession in the filter also finds its isoforms: `P01116` finds chains deposited as `P01116-2`.

## 2.0 (2026-12-28)

Version 2 is a new builder, a new service and a new website. Searches still work the same way: a sequence is cut into
windows, and each window is looked up in the whole PDB.

### New

- **Website** for searching without writing code.
- **Filters:** release or deposition date, resolution, R-free, method, organism, redundancy, B-factor, occupancy, single
  entries, and chains similar to sequences you upload.
- **More for each residue:** secondary structure, omega, chi 1 to 4, accessibility, B-factor, occupancy and backbone
  coordinates, besides phi and psi.
- **Alternate conformations** are stored. The first one is used unless you ask for another. As in version 1, every NMR
  model counts; there is now a filter for the first only.
- **More for each entry and chain:** dates, resolution, R-free, organism, UniProt accession and sequence clusters.
- **Downloads** as CSV or Parquet, besides version 1's folder layout.
- **Weekly updates** that process only new and changed entries.

### Changed

- The database is built from the PDB's mmCIF files, so entries too large for the old PDB format are included.
- Secondary structure comes from DSSP 4.
- Modified residues get the letter of their parent residue, as in the PDB (selenomethionine is `M`). In version 1 they
  were `X`, so windows containing them did not match.
- The service is written in Python and reads its index from disk. Version 1 loaded the whole database into memory.

### Removed

- The `/v1/api` addresses, including those that listed the database's internal tables.
- Support for version 1 database files (`Database.dat`, `db3_0_1.dat`).

### Moving from version 1

**If you use the API**

| Version 1 | Version 2 |
|---|---|
| `POST /v1/api/query` | `POST /v2/api/search` for counts, `POST /v2/api/matches` for the matches |
| `GET /v1/api/query/{id}` | none; the answer comes with the request |
| `GET /v1/api/query/{id}/tarball` | `POST /v2/api/export` with `"format": "v1"` |
| `GET /v1/api/protein/{id}?chain=A` | `GET /v2/api/protein/{id}?chain=A` |
| `GET /v1/api/protein/{id}/tarball` | none |
| `GET /v1/api/protein` | none |
| `GET /v1/api/database/header` | `GET /v2/api/info` |
| other `/v1/api/database/…` | none |

The fields of a query have new names:

| Version 1 | Version 2 |
|---|---|
| `residueChain` | `sequence` |
| `windowSize` | `window` (5 if left out) |
| `codeLength` | `code_length` (1 if left out) |

**If your scripts read version 1's result files,** `"format": "v1"` returns the same folders and files:

```bash
curl https://ifestos.cse.sc.edu/PDBMine/v2/api/export -o results.tar \
  -H 'content-type: application/json' \
  -d '{"sequence": "TTCCPSIVARSNFNVCRLPGT", "window": 7, "format": "v1"}'
```

**If you run your own copy,** build a new database. See [Run your own copy](README.md#run-your-own-copy).

**If you need version 1 itself,** use the [`v1.0` release](https://github.com/ValafarLab/PDBMine/releases/tag/v1.0).

**Counts will differ from version 1.** The PDB has grown, modified residues now match, and more entries can be read. State
the version and database release when you report results.

## 1.0

The Python database builder (`pdbmine_db`) and the Go service (`pdbmine_service`).
