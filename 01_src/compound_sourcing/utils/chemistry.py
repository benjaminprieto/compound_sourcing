"""Chemistry helpers (RDKit wrappers).

RDKit is imported lazily inside each function so this module can be imported
in environments where RDKit isn't installed (e.g. minimal CI for non-chem tests).
"""

from __future__ import annotations

import logging
from typing import Iterable, List, Optional

logger = logging.getLogger(__name__)


def smiles_to_mol(smiles: str):
    from rdkit import Chem

    if not isinstance(smiles, str) or not smiles:
        return None
    return Chem.MolFromSmiles(smiles)


def mol_to_canonical_smiles(mol) -> Optional[str]:
    from rdkit import Chem

    if mol is None:
        return None
    return Chem.MolToSmiles(mol, canonical=True)


def standardize_smiles(smiles: str) -> Optional[str]:
    """Parse + canonicalize. Returns None for invalid input."""
    mol = smiles_to_mol(smiles)
    return mol_to_canonical_smiles(mol)


def is_valid_smiles(smiles: str) -> bool:
    return smiles_to_mol(smiles) is not None


def morgan_fingerprint(mol, radius: int = 2, n_bits: int = 2048):
    from rdkit.Chem import AllChem

    return AllChem.GetMorganFingerprintAsBitVect(mol, radius=radius, nBits=n_bits)


def tanimoto_similarity(fp_a, fp_b) -> float:
    from rdkit import DataStructs

    return float(DataStructs.TanimotoSimilarity(fp_a, fp_b))


def compute_lipinski_props(mol) -> dict:
    """Returns MW, LogP, HBD, HBA, RotB, TPSA, plus a Lipinski pass flag."""
    from rdkit.Chem import Crippen, Descriptors, Lipinski, rdMolDescriptors

    if mol is None:
        return {}
    mw = Descriptors.MolWt(mol)
    logp = Crippen.MolLogP(mol)
    hbd = Lipinski.NumHDonors(mol)
    hba = Lipinski.NumHAcceptors(mol)
    rotb = Lipinski.NumRotatableBonds(mol)
    tpsa = rdMolDescriptors.CalcTPSA(mol)
    lipinski_pass = (mw <= 500) and (logp <= 5) and (hbd <= 5) and (hba <= 10)
    return {
        "molecular_weight": mw,
        "logp": logp,
        "hbd": hbd,
        "hba": hba,
        "rotatable_bonds": rotb,
        "tpsa": tpsa,
        "lipinski_pass": lipinski_pass,
    }


def deduplicate_smiles(smiles_iter: Iterable[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for s in smiles_iter:
        canon = standardize_smiles(s)
        if canon is None or canon in seen:
            continue
        seen.add(canon)
        out.append(canon)
    return out