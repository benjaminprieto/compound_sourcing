"""03b — Chemical diversity clustering (Butina) on Morgan fingerprints.

Butina works directly on a precomputed similarity matrix; we feed it the
upper triangle of (1 - Tanimoto) so the cutoff is a distance. ``threshold``
in the config is the Tanimoto similarity cutoff (clusters merge when
similarity ≥ threshold), so we pass ``1 - threshold`` to Butina internally.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

import pandas as pd

logger = logging.getLogger(__name__)


class Clustering:
    """Cluster analogs by 2D fingerprint diversity (Butina)."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def cluster(
        self, analogs: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        if analogs is None or analogs.empty:
            return pd.DataFrame(columns=["analog_id", "smiles", "cluster_id", "is_centroid"])

        try:
            from rdkit import Chem, DataStructs
            from rdkit.Chem import AllChem
            from rdkit.ML.Cluster import Butina
        except ImportError:
            logger.error("RDKit not installed; clustering returned empty")
            return pd.DataFrame(columns=["analog_id", "smiles", "cluster_id", "is_centroid"])

        fp_cfg = self.config.get("fingerprint", {})
        radius = int(fp_cfg.get("radius", 2))
        n_bits = int(fp_cfg.get("n_bits", 2048))
        threshold = float(self.config.get("threshold", 0.6))
        method = self.config.get("method", "butina").lower()

        # Build FPs in input order; track which rows are valid.
        smiles = analogs["smiles"].tolist()
        ids = analogs["analog_id"].astype(str).tolist()
        fps = []
        valid_idx = []
        for i, smi in enumerate(smiles):
            mol = Chem.MolFromSmiles(smi)
            if mol is None:
                continue
            fps.append(AllChem.GetMorganFingerprintAsBitVect(mol, radius=radius, nBits=n_bits))
            valid_idx.append(i)

        if not fps:
            return pd.DataFrame(columns=["analog_id", "smiles", "cluster_id", "is_centroid"])

        if method != "butina":
            logger.warning("Only butina is implemented; falling back to butina")

        # Lower-triangular distance list as Butina expects.
        dists: List[float] = []
        n = len(fps)
        for i in range(1, n):
            sims = DataStructs.BulkTanimotoSimilarity(fps[i], fps[:i])
            dists.extend(1.0 - s for s in sims)

        cluster_indices = Butina.ClusterData(
            dists, nPts=n, distThresh=1.0 - threshold, isDistData=True
        )

        max_clusters = int(self.config.get("output", {}).get("max_clusters", 0) or 0)
        if max_clusters and len(cluster_indices) > max_clusters:
            cluster_indices = cluster_indices[:max_clusters]

        rows = []
        seen_centroid = set()
        for cluster_id, members in enumerate(cluster_indices):
            for j, member_idx in enumerate(members):
                orig_idx = valid_idx[member_idx]
                rows.append(
                    {
                        "analog_id": ids[orig_idx],
                        "smiles": smiles[orig_idx],
                        "cluster_id": cluster_id,
                        "is_centroid": j == 0,
                    }
                )
                if j == 0:
                    seen_centroid.add(cluster_id)
        return pd.DataFrame(rows)
