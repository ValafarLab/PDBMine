"""Write pdbmine_build/parents.tsv: the standard amino acid that the PDB's chemical dictionary names as the parent of each
modified one. Needs the network; run it again now and then to pick up newly released components.

Left out, so that they stay X: D residues, components with several parents (chromophores), and those whose backbone is not
N-CA-C (beta amino acids and the like), where phi and psi mean something else.
"""
import json
import os
import urllib.request

import gemmi

SEARCH, DATA = "https://search.rcsb.org/rcsbsearch/v2/query", "https://data.rcsb.org/graphql"
OUT = os.path.join(os.path.dirname(__file__), "..", "pdbmine_build", "parents.tsv")


def post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def main():
    std = {r.name: r.one_letter_code for r in map(gemmi.find_tabulated_residue, gemmi.expand_one_letter_sequence(
        "ACDEFGHIKLMNPQRSTVWY", gemmi.ResidueKind.AA))}
    found = post(SEARCH, {"query": {"type": "terminal", "service": "text_chem", "parameters": {
        "attribute": "rcsb_chem_comp_container_identifiers.comp_id", "operator": "exists"}},
        "return_type": "mol_definition", "request_options": {"return_all_hits": True}})
    ids = sorted(x["identifier"] for x in found["result_set"] if not x["identifier"].startswith("PRD_"))
    rows = []
    for i in range(0, len(ids), 500):
        query = ("{chem_comps(comp_ids:%s){rcsb_id chem_comp{type mon_nstd_parent_comp_id} "
                 "chem_comp_bond{atom_id_1 atom_id_2}}}" % json.dumps(ids[i:i + 500]))
        for c in post(DATA, {"query": query})["data"]["chem_comps"]:
            parents = c["chem_comp"]["mon_nstd_parent_comp_id"] or []
            bonds = {frozenset((b["atom_id_1"], b["atom_id_2"])) for b in c["chem_comp_bond"] or []}
            if (c["rcsb_id"] not in std and len(parents) == 1 and parents[0] in std
                    and not (c["chem_comp"]["type"] or "").upper().startswith("D-")
                    and frozenset(("N", "CA")) in bonds and frozenset(("CA", "C")) in bonds):
                rows.append((c["rcsb_id"], std[parents[0]]))
    with open(OUT, "w") as f:
        f.writelines(f"{name}\t{code}\n" for name, code in sorted(rows))
    print(f"{len(ids)} components, {len(rows)} with a parent")


if __name__ == "__main__":
    main()
