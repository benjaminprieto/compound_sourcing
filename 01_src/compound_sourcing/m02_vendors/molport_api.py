"""02a — MolPort API integration.

Prefers ``chemprice`` (which already wraps MolPort's auth + rate limits) when
installed and ``MOLPORT_API_KEY`` is set. Returns an empty (schema-correct)
DataFrame when credentials are absent so downstream modules still run.
"""

from __future__ import annotations

import logging
from typing import Any, Dict

import pandas as pd

from compound_sourcing.m02_vendors._base import (
    VENDOR_RESULT_COLUMNS,
    annotate_with_analog_ids,
    empty_vendor_results,
    get_api_key,
    normalize_smiles_input,
    try_import_chemprice,
)

logger = logging.getLogger(__name__)

VENDOR = "molport"


class MolPortAPI:
    """MolPort vendor lookup via chemprice."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def check_availability(
        self, analogs: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        api_key = get_api_key(self.config)
        if not api_key:
            env_var = self.config.get("api", {}).get("api_key_env", "MOLPORT_API_KEY")
            logger.warning("%s not set; %s availability check skipped", env_var, VENDOR)
            return empty_vendor_results()

        chemprice = try_import_chemprice()
        if chemprice is None:
            logger.warning("chemprice not installed; %s lookup skipped", VENDOR)
            return empty_vendor_results()

        smiles_list = normalize_smiles_input(analogs)
        if not smiles_list:
            return empty_vendor_results()

        try:
            cp = chemprice.PriceCollector()
            cp.setMolportApiKey(api_key)
            df = cp.collect(smiles_list)
        except Exception as e:
            logger.error("%s lookup via chemprice failed: %s", VENDOR, e)
            return empty_vendor_results()

        return annotate_with_analog_ids(_normalize(df), analogs)


def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Map a chemprice-style DataFrame to our internal schema."""
    if df is None or len(df) == 0:
        return empty_vendor_results()

    df = df.copy()
    src = {c.lower(): c for c in df.columns}

    def col(*names):
        for n in names:
            if n.lower() in src:
                return df[src[n.lower()]]
        return pd.Series([None] * len(df))

    out = pd.DataFrame(
        {
            "analog_id": col("analog_id", "compound_id", "input_id"),
            "smiles": col("smiles", "input_smiles"),
            "vendor": VENDOR,
            "vendor_compound_id": col("molport_id", "vendor_id", "supplier_id"),
            "available": col("available", "in_stock").apply(_truthy),
            "price_usd": pd.to_numeric(col("price_usd", "price"), errors="coerce"),
            "quantity_mg": pd.to_numeric(col("amount_mg", "quantity_mg", "amount"), errors="coerce"),
            "delivery_days": pd.to_numeric(col("delivery_days", "lead_time_days"), errors="coerce"),
        }
    )
    # Drop rows that came back without a vendor product reference.
    out = out[out["vendor_compound_id"].notna() | out["available"].fillna(False)]
    return out[VENDOR_RESULT_COLUMNS].reset_index(drop=True)


def _truthy(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v > 0
    if isinstance(v, str):
        return v.strip().lower() in {"yes", "true", "available", "in stock", "1"}
    return False
