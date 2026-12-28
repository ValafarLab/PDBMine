"""Reference tables and versions shared by the PDBMine v2 builder."""

SCHEMA_VERSION = "2.0.0"

# IUPAC side-chain dihedral definitions (chi1..chi4)
CHI_ATOMS = {
    "ARG": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "CD"), ("CB", "CG", "CD", "NE"), ("CG", "CD", "NE", "CZ")],
    "ASN": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "OD1")],
    "ASP": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "OD1")],
    "CYS": [("N", "CA", "CB", "SG")],
    "GLN": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "CD"), ("CB", "CG", "CD", "OE1")],
    "GLU": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "CD"), ("CB", "CG", "CD", "OE1")],
    "HIS": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "ND1")],
    "ILE": [("N", "CA", "CB", "CG1"), ("CA", "CB", "CG1", "CD1")],
    "LEU": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "CD1")],
    "LYS": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "CD"), ("CB", "CG", "CD", "CE"), ("CG", "CD", "CE", "NZ")],
    "MET": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "SD"), ("CB", "CG", "SD", "CE")],
    "PHE": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "CD1")],
    "PRO": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "CD")],
    "SER": [("N", "CA", "CB", "OG")],
    "THR": [("N", "CA", "CB", "OG1")],
    "TRP": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "CD1")],
    "TYR": [("N", "CA", "CB", "CG"), ("CA", "CB", "CG", "CD1")],
    "VAL": [("N", "CA", "CB", "CG1")],
}

# (residue, chi number) whose terminal group is symmetric; folded into [-90, 90)
SYMMETRIC_CHI = {("ASP", 2), ("GLU", 3), ("PHE", 2), ("TYR", 2)}

# Theoretical maximum accessible surface area, Tien et al. 2013, PLoS ONE 8:e80635 (A^2)
MAX_ASA = {
    "A": 129.0, "R": 274.0, "N": 195.0, "D": 193.0, "C": 167.0, "Q": 225.0,
    "E": 223.0, "G": 104.0, "H": 224.0, "I": 197.0, "L": 201.0, "K": 236.0,
    "M": 224.0, "F": 240.0, "P": 159.0, "S": 155.0, "T": 172.0, "W": 285.0,
    "Y": 263.0, "V": 174.0,
}

PEPTIDE_BOND_MAX = 2.0  # A, maximum C(i)-N(i+1) distance treated as a peptide bond

PDB_FILES = "https://files.wwpdb.org/pub/pdb"
MMCIF_PATH = "data/structures/divided/mmCIF"
HOLDINGS_LAST_MODIFIED = f"{PDB_FILES}/holdings/released_structures_last_modified_dates.json.gz"
RCSB_CLUSTERS = "https://cdn.rcsb.org/resources/sequence/clusters/clusters-by-entity-{pct}.txt"
CLUSTER_LEVELS = (30, 50, 70, 90, 95, 100)
