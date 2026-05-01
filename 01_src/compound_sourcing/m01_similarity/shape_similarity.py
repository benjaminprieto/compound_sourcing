"""01b — 3D shape-based analog search.

Generates a single embedded conformer per molecule (fast ETKDG) and scores
shape similarity via RDKit's ``ShapeTanimotoDist`` (returned as ``1 - dist``).
Skipped silently for molecules where conformer generation fails.

Note: full 3D shape comparison with alignment is expensive. We trade some
quality for speed by aligning via ``rdMolAlign.GetO3A`` only when configured.
"""

from __future__ import annotations

import heapq
import logging
from typing import Any, Dict, List, Tuple

import pandas as pd

from compound_sourcing.m01_similarity._db_loader import load_database_paths
from compound_sourcing.utils.io_handlers import iter_database_mols
from compound_sourcing.utils.validators import require_columns

logger = logging.getLogger(__name__)


class ShapeSimilarity:
    """Find analogs by 3D shape Tanimoto."""

    METHOD = "shape"

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def search(
        self, references: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        require_columns(references, ["compound_id", "smiles"])

        search_cfg = self.config.get("search", {})
        threshold = float(search_cfg.get("threshold", 0.5))
        top_n = int(search_cfg.get("max_analogs_per_reference", 100))
        align = bool(self.config.get("scoring", {}).get("align_conformers", True))

        try:
            from rdkit import Chem
            from rdkit.Chem import AllChem, rdShapeHelpers
        except ImportError:
            logger.error("RDKit not installed; shape search cannot run")
            return _empty_results()

        ref_records: List[Tuple[str, str, Any]] = []
        ref_canon = set()
        for _, row in references.iterrows():
            mol3d = self._embed(row["smiles"])
            if mol3d is None:
                continue
            canon = Chem.MolToSmiles(Chem.MolFromSmiles(row["smiles"]), canonical=True)
            ref_records.append((str(row["compound_id"]), canon, mol3d))
            ref_canon.add(canon)

        if not ref_records:
            return _empty_results()

        db_paths = load_database_paths(campaign_config)
        if not db_paths:
            logger.warning("No databases enabled; shape search returning empty")
            return _empty_results()

        heaps: Dict[str, List[Tuple[float, str, str]]] = {rid: [] for rid, _, _ in ref_records}

        for db_path in db_paths:
            logger.info("Scanning DB %s", db_path)
            for cid, smi, mol in iter_database_mols(db_path):
                if smi in ref_canon:
                    continue
                # Embed the database mol if it didn't come with coords.
                if mol.GetNumConformers() == 0:
                    mol_3d = self._embed_from_mol(mol)
                    if mol_3d is None:
                        continue
                else:
                    mol_3d = mol
                for ref_id, _ref_smi, ref_mol in ref_records:
                    try:
                        if align:
                            o3a = AllChem.GetO3A(mol_3d, ref_mol)
                            o3a.Align()
                        dist = rdShapeHelpers.ShapeTanimotoDist(mol_3d, ref_mol)
                        sim = 1.0 - float(dist)
                    except Exception:
                        continue
                    if sim < threshold:
                        continue
                    heap = heaps[ref_id]
                    if len(heap) < top_n:
                        heapq.heappush(heap, (sim, cid, smi))
                    elif sim > heap[0][0]:
                        heapq.heapreplace(heap, (sim, cid, smi))

        rows = []
        for ref_id, heap in heaps.items():
            for sim, analog_id, smi in sorted(heap, key=lambda t: -t[0]):
                rows.append(
                    {
                        "reference_id": ref_id,
                        "analog_id": analog_id,
                        "smiles": smi,
                        "similarity": sim,
                        "method": self.METHOD,
                    }
                )
        return pd.DataFrame(rows, columns=_RESULT_COLUMNS)

    @staticmethod
    def _embed(smiles: str):
        from rdkit import Chem

        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            return None
        return ShapeSimilarity._embed_from_mol(mol)

    @staticmethod
    def _embed_from_mol(mol):
        from rdkit.Chem import AllChem
        from rdkit import Chem

        try:
            mol_h = Chem.AddHs(mol)
            params = AllChem.ETKDGv3()
            params.randomSeed = 0xC0FFEE
            cid = AllChem.EmbedMolecule(mol_h, params)
            if cid < 0:
                return None
            try:
                AllChem.MMFFOptimizeMolecule(mol_h, maxIters=100)
            except Exception:
                pass
            return mol_h
        except Exception:
            return None


_RESULT_COLUMNS = ["reference_id", "analog_id", "smiles", "similarity", "method"]


def _empty_results() -> pd.DataFrame:
    return pd.DataFrame(columns=_RESULT_COLUMNS)
