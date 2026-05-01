"""01d — Main analog discovery engine.

Loads the per-method analog tables produced by 01a/01b/01c, merges them by
canonical SMILES, computes a weighted consensus score, and applies optional
drug-likeness / threshold filters. Output columns:

- reference_id: hit the analog was found for
- analog_id: id reported by the search (first-seen wins on ties)
- smiles: canonical SMILES
- similarity: max similarity across methods (for traceability)
- method: comma-joined list of methods that matched
- consensus_score: weighted sum across methods
- n_methods: count of methods that matched
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from compound_sourcing.utils.chemistry import compute_lipinski_props, smiles_to_mol
from compound_sourcing.utils.config import results_dir

logger = logging.getLogger(__name__)

METHOD_FILES = {
    "pharmacophore": ("01a_pharmacophore", "analogs_pharmacophore.csv"),
    "shape": ("01b_shape", "analogs_shape.csv"),
    "fingerprint": ("01c_fingerprint", "analogs_fingerprint.csv"),
    "pubchem": ("01e_pubchem", "analogs_pubchem.csv"),
    "chemspace": ("01e_chemspace", "analogs_chemspace.csv"),
}


class AnalogDiscovery:
    """Consolidate analog hits from all similarity methods."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def discover_analogs(
        self, reference_hits: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        weights = self.config.get("consensus", {}).get("weights", {}) or {}
        min_methods = int(self.config.get("consensus", {}).get("min_methods_agree", 1))

        out_cfg = self.config.get("output", {})
        sim_threshold = float(out_cfg.get("similarity_threshold", 0.0))
        max_per_hit = int(out_cfg.get("max_analogs_per_hit", 100))

        per_method = self._load_method_tables(campaign_config)
        if not per_method:
            logger.warning("No per-method analog tables found; returning empty")
            return pd.DataFrame(columns=_RESULT_COLUMNS)

        merged = self._merge(per_method, weights)

        if min_methods > 1:
            merged = merged[merged["n_methods"] >= min_methods].reset_index(drop=True)

        if sim_threshold > 0:
            merged = merged[merged["similarity"] >= sim_threshold].reset_index(drop=True)

        if self.config.get("filtering", {}).get("drug_likeness", {}).get("enabled", False):
            merged = self._apply_druglikeness(merged)

        merged = (
            merged.sort_values(["reference_id", "consensus_score"], ascending=[True, False])
            .groupby("reference_id", as_index=False, group_keys=False)
            .head(max_per_hit)
            .reset_index(drop=True)
        )
        return merged

    def find_analogs_by_method(self, method: str, hits: pd.DataFrame) -> List[Dict[str, Any]]:
        """Convenience: stub kept for API compatibility — not used by the CLI."""
        logger.warning("find_analogs_by_method is informational; use discover_analogs")
        return []

    def _load_method_tables(self, campaign_config: Dict[str, Any]) -> Dict[str, pd.DataFrame]:
        out: Dict[str, pd.DataFrame] = {}
        cid = campaign_config["campaign_id"]
        for method, (subdir, fname) in METHOD_FILES.items():
            path = results_dir(cid, subdir) / fname
            if not path.exists():
                logger.info("Method %s table not found at %s; skipping", method, path)
                continue
            df = pd.read_csv(path)
            if df.empty:
                continue
            out[method] = df
        return out

    @staticmethod
    def _merge(
        per_method: Dict[str, pd.DataFrame],
        weights: Dict[str, float],
    ) -> pd.DataFrame:
        # Concatenate all method results and aggregate per (reference_id, smiles).
        frames = []
        for method, df in per_method.items():
            df = df.copy()
            df["method"] = method
            df["weight"] = float(weights.get(method, 1.0 / max(len(per_method), 1)))
            df["weighted_sim"] = df["similarity"].astype(float) * df["weight"]
            frames.append(df)
        combined = pd.concat(frames, ignore_index=True)

        # First-seen analog_id per (reference_id, smiles) for stable ids.
        first = (
            combined.sort_values(["reference_id", "smiles"])
            .drop_duplicates(["reference_id", "smiles"], keep="first")[
                ["reference_id", "smiles", "analog_id"]
            ]
        )

        agg = combined.groupby(["reference_id", "smiles"], as_index=False).agg(
            similarity=("similarity", "max"),
            method=("method", lambda s: ",".join(sorted(set(s)))),
            n_methods=("method", "nunique"),
            _wsum=("weighted_sim", "sum"),
            _wnorm=("weight", "sum"),
        )
        agg["consensus_score"] = agg["_wsum"] / agg["_wnorm"].replace(0, 1)
        agg = agg.drop(columns=["_wsum", "_wnorm"])
        merged = agg.merge(first, on=["reference_id", "smiles"], how="left")
        return merged[_RESULT_COLUMNS]

    def _apply_druglikeness(self, df: pd.DataFrame) -> pd.DataFrame:
        cfg = self.config["filtering"]["drug_likeness"]
        min_mw = cfg.get("min_molecular_weight", 0)
        max_mw = cfg.get("max_molecular_weight", 1e9)
        require_lipinski = cfg.get("lipinski_rule", False)

        keep_idx = []
        for i, row in df.iterrows():
            mol = smiles_to_mol(row["smiles"])
            if mol is None:
                continue
            props = compute_lipinski_props(mol)
            if not props:
                continue
            if not (min_mw <= props["molecular_weight"] <= max_mw):
                continue
            if require_lipinski and not props["lipinski_pass"]:
                continue
            keep_idx.append(i)
        return df.loc[keep_idx].reset_index(drop=True)


_RESULT_COLUMNS = [
    "reference_id",
    "analog_id",
    "smiles",
    "similarity",
    "method",
    "consensus_score",
    "n_methods",
]
