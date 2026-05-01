"""01c — 2D fingerprint-based analog search (Morgan / Tanimoto).

For each reference SMILES, scans every enabled database and keeps analogs
whose Morgan-Tanimoto similarity is above the configured threshold, capped
at ``max_analogs_per_reference`` per reference. Reference compounds are
excluded from their own analog list (similarity == 1.0 self-match).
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


class FingerprintSearch:
    """Find analogs by 2D Morgan fingerprint Tanimoto similarity."""

    METHOD = "fingerprint"

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def search(
        self, references: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        require_columns(references, ["compound_id", "smiles"])

        fp_cfg = self.config.get("fingerprint", {})
        radius = int(fp_cfg.get("radius", 2))
        n_bits = int(fp_cfg.get("n_bits", 2048))

        search_cfg = self.config.get("search", {})
        threshold = float(search_cfg.get("threshold", 0.7))
        top_n = int(search_cfg.get("max_analogs_per_reference", 100))

        try:
            from rdkit import Chem, DataStructs
            from rdkit.Chem import AllChem
        except ImportError:
            logger.error("RDKit not installed; fingerprint search cannot run")
            return _empty_results()

        # Pre-compute reference FPs and canonical SMILES (to skip self-match).
        ref_records: List[Tuple[str, str, Any]] = []
        ref_canon = set()
        for _, row in references.iterrows():
            mol = Chem.MolFromSmiles(row["smiles"])
            if mol is None:
                continue
            fp = AllChem.GetMorganFingerprintAsBitVect(mol, radius=radius, nBits=n_bits)
            canon = Chem.MolToSmiles(mol, canonical=True)
            ref_records.append((str(row["compound_id"]), canon, fp))
            ref_canon.add(canon)

        if not ref_records:
            logger.warning("No valid reference molecules; nothing to search")
            return _empty_results()

        db_paths = load_database_paths(campaign_config)
        if not db_paths:
            logger.warning("No enabled databases found; fingerprint search returning empty")
            return _empty_results()

        # Min-heaps per reference, holding (similarity, analog_id, smiles).
        heaps: Dict[str, List[Tuple[float, str, str]]] = {rid: [] for rid, _, _ in ref_records}

        scanned = 0
        for db_path in db_paths:
            logger.info("Scanning DB %s", db_path)
            for cid, smi, mol in iter_database_mols(db_path):
                scanned += 1
                if smi in ref_canon:
                    continue
                fp = AllChem.GetMorganFingerprintAsBitVect(mol, radius=radius, nBits=n_bits)
                for ref_id, _ref_smi, ref_fp in ref_records:
                    sim = float(DataStructs.TanimotoSimilarity(ref_fp, fp))
                    if sim < threshold:
                        continue
                    heap = heaps[ref_id]
                    if len(heap) < top_n:
                        heapq.heappush(heap, (sim, cid, smi))
                    elif sim > heap[0][0]:
                        heapq.heapreplace(heap, (sim, cid, smi))
        logger.info("Scanned %d database compounds", scanned)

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


_RESULT_COLUMNS = ["reference_id", "analog_id", "smiles", "similarity", "method"]


def _empty_results() -> pd.DataFrame:
    return pd.DataFrame(columns=_RESULT_COLUMNS)
