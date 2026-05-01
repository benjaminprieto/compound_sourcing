"""01a — Pharmacophore-based analog search.

Uses RDKit's 2D pharmacophore fingerprints (``Pharm2D``) with the Gobbi feature
factory. Despite the name, these are 2D-topological pharmacophore signatures —
fast and good enough for hit-expansion scaffolding without requiring 3D
conformer generation. Same scan pattern as ``FingerprintSearch``: top-N per
reference above a Tanimoto threshold.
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


class PharmacophoreSearch:
    """Find analogs by 2D pharmacophore feature similarity (Gobbi Pharm2D)."""

    METHOD = "pharmacophore"

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def search(
        self, references: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        require_columns(references, ["compound_id", "smiles"])

        search_cfg = self.config.get("search", {})
        threshold = float(search_cfg.get("threshold", 0.6))
        top_n = int(search_cfg.get("max_analogs_per_reference", 100))

        try:
            from rdkit import Chem, DataStructs
            from rdkit.Chem.Pharm2D import Generate
            from rdkit.Chem.Pharm2D.SigFactory import SigFactory
            from rdkit.Chem import ChemicalFeatures
            from rdkit import RDConfig
            import os
        except ImportError:
            logger.error("RDKit not installed; pharmacophore search cannot run")
            return _empty_results()

        # Build factory + signature factory once.
        try:
            fdef_path = os.path.join(RDConfig.RDDataDir, "BaseFeatures.fdef")
            feat_factory = ChemicalFeatures.BuildFeatureFactory(fdef_path)
            sig_factory = SigFactory(feat_factory, minPointCount=2, maxPointCount=3)
            sig_factory.SetBins([(0, 2), (2, 5), (5, 8)])
            sig_factory.Init()
        except Exception as e:
            logger.error("Could not build pharmacophore factory: %s", e)
            return _empty_results()

        ref_records: List[Tuple[str, str, Any]] = []
        ref_canon = set()
        for _, row in references.iterrows():
            mol = Chem.MolFromSmiles(row["smiles"])
            if mol is None:
                continue
            try:
                fp = Generate.Gen2DFingerprint(mol, sig_factory)
            except Exception as e:
                logger.debug("Skipping %s: pharm fp failed (%s)", row["compound_id"], e)
                continue
            canon = Chem.MolToSmiles(mol, canonical=True)
            ref_records.append((str(row["compound_id"]), canon, fp))
            ref_canon.add(canon)

        if not ref_records:
            return _empty_results()

        db_paths = load_database_paths(campaign_config)
        if not db_paths:
            logger.warning("No databases enabled; pharmacophore search returning empty")
            return _empty_results()

        heaps: Dict[str, List[Tuple[float, str, str]]] = {rid: [] for rid, _, _ in ref_records}

        for db_path in db_paths:
            logger.info("Scanning DB %s", db_path)
            for cid, smi, mol in iter_database_mols(db_path):
                if smi in ref_canon:
                    continue
                try:
                    fp = Generate.Gen2DFingerprint(mol, sig_factory)
                except Exception:
                    continue
                for ref_id, _ref_smi, ref_fp in ref_records:
                    sim = float(DataStructs.TanimotoSimilarity(ref_fp, fp))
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


_RESULT_COLUMNS = ["reference_id", "analog_id", "smiles", "similarity", "method"]


def _empty_results() -> pd.DataFrame:
    return pd.DataFrame(columns=_RESULT_COLUMNS)
