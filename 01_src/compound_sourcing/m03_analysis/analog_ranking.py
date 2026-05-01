"""03a — Rank and prioritize analogs by composite score.

composite_score = w_sim * similarity
                + w_vendor * vendor_score
                + w_drug * drug_likeness_score

vendor_score = min(1, n_vendors / 3) and falls to 0 when no vendor row exists.
drug_likeness_score = 1 if Lipinski passes else 0.5 if MW in range else 0.

Optional filters drop analogs missing a vendor (``require_available``) or
above a price ceiling. Final ``top_n`` is applied campaign-wide (not per hit).
"""

from __future__ import annotations

import logging
from typing import Any, Dict

import pandas as pd

from compound_sourcing.utils.chemistry import compute_lipinski_props, smiles_to_mol

logger = logging.getLogger(__name__)


class AnalogRanking:
    """Rank analogs by similarity, vendor availability, and drug-likeness."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def rank(
        self,
        analogs: pd.DataFrame,
        vendors: pd.DataFrame,
        campaign_config: Dict[str, Any],
    ) -> pd.DataFrame:
        if analogs is None or analogs.empty:
            return pd.DataFrame(columns=_OUT_COLUMNS)

        weights = self.config.get("scoring", {}).get("weights", {}) or {}
        w_sim = float(weights.get("similarity", 0.5))
        w_vendor = float(weights.get("vendor_availability", 0.3))
        w_drug = float(weights.get("drug_likeness", 0.2))

        df = analogs.copy()
        df = self._attach_vendor_info(df, vendors)
        df = self._attach_drug_likeness(df)

        sim_basis = "consensus_score" if "consensus_score" in df.columns else "similarity"
        df["composite_score"] = (
            w_sim * df[sim_basis].fillna(0.0)
            + w_vendor * df["vendor_score"].fillna(0.0)
            + w_drug * df["drug_likeness_score"].fillna(0.0)
        )

        df = self._apply_filters(df)

        df = df.sort_values("composite_score", ascending=False).reset_index(drop=True)
        df["rank"] = df.index + 1

        top_n = int(self.config.get("output", {}).get("top_n", 0) or 0)
        if top_n:
            df = df.head(top_n).reset_index(drop=True)

        return df[[c for c in _OUT_COLUMNS if c in df.columns]]

    @staticmethod
    def _attach_vendor_info(df: pd.DataFrame, vendors: pd.DataFrame) -> pd.DataFrame:
        if vendors is None or vendors.empty:
            df = df.copy()
            df["best_vendor"] = None
            df["best_price_usd"] = None
            df["n_vendors"] = 0
            df["vendor_score"] = 0.0
            return df

        keep_cols = [
            c
            for c in ["analog_id", "best_vendor", "best_price_usd", "n_vendors"]
            if c in vendors.columns
        ]
        merged = df.merge(vendors[keep_cols], on="analog_id", how="left")
        merged["n_vendors"] = merged["n_vendors"].fillna(0).astype(int)
        merged["vendor_score"] = (merged["n_vendors"] / 3.0).clip(upper=1.0)
        return merged

    @staticmethod
    def _attach_drug_likeness(df: pd.DataFrame) -> pd.DataFrame:
        scores = []
        for smi in df["smiles"]:
            mol = smiles_to_mol(smi)
            if mol is None:
                scores.append(0.0)
                continue
            props = compute_lipinski_props(mol)
            if not props:
                scores.append(0.0)
                continue
            if props["lipinski_pass"]:
                scores.append(1.0)
            elif 100 <= props["molecular_weight"] <= 600:
                scores.append(0.5)
            else:
                scores.append(0.0)
        df = df.copy()
        df["drug_likeness_score"] = scores
        return df

    def _apply_filters(self, df: pd.DataFrame) -> pd.DataFrame:
        f = self.config.get("filters", {}) or {}
        if f.get("require_available"):
            df = df[df["n_vendors"].fillna(0) > 0]
        max_price = f.get("max_price_usd")
        if max_price is not None and "best_price_usd" in df.columns:
            df = df[(df["best_price_usd"].isna()) | (df["best_price_usd"] <= max_price)]
        return df.reset_index(drop=True)


_OUT_COLUMNS = [
    "rank",
    "analog_id",
    "smiles",
    "reference_id",
    "similarity",
    "consensus_score",
    "method",
    "n_methods",
    "best_vendor",
    "best_price_usd",
    "n_vendors",
    "vendor_score",
    "drug_likeness_score",
    "composite_score",
]
