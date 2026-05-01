"""Shared helpers for vendor API modules.

Each vendor follows the same pattern:
1. Look up an API key from the configured env var.
2. If the key is missing, log a warning and return an empty (correctly-shaped)
   DataFrame so the pipeline can keep running. This lets users iterate on
   similarity / analysis modules without procuring credentials for every vendor.
3. If the key is present, prefer the ``chemprice`` library when installed
   (it normalises the very different vendor APIs into one schema). When
   ``chemprice`` is not available, the per-vendor subclass falls back to a
   minimal direct request — but with no real test environment, that path is
   best-effort and will simply return an empty frame on failure.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

import pandas as pd

logger = logging.getLogger(__name__)

VENDOR_RESULT_COLUMNS = [
    "analog_id",
    "smiles",
    "vendor",
    "vendor_compound_id",
    "available",
    "price_usd",
    "quantity_mg",
    "delivery_days",
]


def empty_vendor_results() -> pd.DataFrame:
    return pd.DataFrame(columns=VENDOR_RESULT_COLUMNS)


def get_api_key(config: Dict[str, Any]) -> Optional[str]:
    api_cfg = config.get("api", {}) or {}
    env_var = api_cfg.get("api_key_env")
    if not env_var:
        return None
    key = os.environ.get(env_var)
    if not key:
        return None
    return key


def try_import_chemprice():
    """Lazy import of chemprice — returns the module or None."""
    try:
        import chemprice  # type: ignore

        return chemprice
    except ImportError:
        return None


def normalize_smiles_input(analogs: pd.DataFrame, smiles_col: str = "smiles") -> List[str]:
    if smiles_col not in analogs.columns:
        raise ValueError(f"analogs DataFrame missing '{smiles_col}' column")
    return [s for s in analogs[smiles_col].dropna().unique().tolist() if isinstance(s, str)]


def annotate_with_analog_ids(
    vendor_df: pd.DataFrame, analogs: pd.DataFrame, smiles_col: str = "smiles"
) -> pd.DataFrame:
    """Map vendor results back to analog_id by SMILES join."""
    if vendor_df.empty:
        return vendor_df
    if "analog_id" in vendor_df.columns and vendor_df["analog_id"].notna().any():
        return vendor_df
    id_map = (
        analogs[["analog_id", smiles_col]]
        .drop_duplicates(smiles_col)
        .rename(columns={smiles_col: "smiles"})
    )
    merged = vendor_df.merge(id_map, on="smiles", how="left", suffixes=("", "_from_analogs"))
    if "analog_id_from_analogs" in merged.columns:
        merged["analog_id"] = merged["analog_id"].fillna(merged["analog_id_from_analogs"])
        merged = merged.drop(columns=["analog_id_from_analogs"])
    return merged
