"""02e — Consolidated vendor assessment.

Loads per-vendor results written by 02a/02b/02c/02d, applies the configured
pricing and delivery filters, then collapses to one row per analog_id with
the best vendor selected per the ``selection`` policy. Also renders a small
HTML purchase summary.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from compound_sourcing.utils.config import results_dir

logger = logging.getLogger(__name__)


VENDOR_FILES = {
    "molport": ("02a_molport", "molport_availability.csv"),
    "chemspace": ("02b_chemspace", "chemspace_availability.csv"),
    "mcule": ("02c_mcule", "mcule_availability.csv"),
    "enamine": ("02d_enamine", "enamine_availability.csv"),
}


class VendorAssessment:
    """Coordinate vendor API outputs and produce a single best-vendor table."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def assess_availability(
        self, analogs: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        per_vendor = self._load_vendor_tables(campaign_config)
        if not per_vendor:
            logger.warning("No per-vendor tables found; vendor assessment is empty")
            return pd.DataFrame(
                columns=[
                    "analog_id",
                    "smiles",
                    "best_vendor",
                    "best_price_usd",
                    "best_quantity_mg",
                    "best_delivery_days",
                    "vendors_available",
                    "n_vendors",
                ]
            )

        all_vendor = pd.concat(per_vendor.values(), ignore_index=True)
        filtered = self._apply_filters(all_vendor)
        ranked = self._select_best(filtered)

        # Re-attach SMILES from analogs when missing.
        if "smiles" in analogs.columns:
            id_to_smiles = (
                analogs[["analog_id", "smiles"]].drop_duplicates("analog_id").set_index("analog_id")
            )
            ranked = ranked.merge(id_to_smiles, on="analog_id", how="left", suffixes=("", "_y"))
            if "smiles_y" in ranked.columns:
                ranked["smiles"] = ranked["smiles"].fillna(ranked["smiles_y"])
                ranked = ranked.drop(columns=["smiles_y"])

        return ranked

    def generate_purchase_report(self, results: pd.DataFrame) -> str:
        """Tiny inline HTML; richer reporting belongs in 03d."""
        if results is None or results.empty:
            body = "<p><em>No vendor availability data.</em></p>"
        else:
            shown = results.head(200)
            body = shown.to_html(index=False, classes="vendor-table", border=0, na_rep="—")
        return (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<title>Purchase recommendations</title>"
            "<style>body{font-family:sans-serif;margin:24px;}"
            "table{border-collapse:collapse;}th,td{padding:4px 10px;border-bottom:1px solid #ddd;}"
            "</style></head><body>"
            f"<h1>Purchase recommendations</h1>"
            f"<p>{len(results)} analogs with at least one vendor (top 200 shown).</p>"
            f"{body}</body></html>"
        )

    def _load_vendor_tables(self, campaign_config: Dict[str, Any]) -> Dict[str, pd.DataFrame]:
        out: Dict[str, pd.DataFrame] = {}
        cid = campaign_config["campaign_id"]
        for vendor, (subdir, fname) in VENDOR_FILES.items():
            path = results_dir(cid, subdir) / fname
            if not path.exists():
                logger.info("Vendor %s table not found at %s; skipping", vendor, path)
                continue
            df = pd.read_csv(path)
            if df.empty:
                continue
            out[vendor] = df
        return out

    def _apply_filters(self, df: pd.DataFrame) -> pd.DataFrame:
        cfg = self.config.get("pricing_filters", {}) or {}
        max_price = cfg.get("max_price_usd")
        min_qty = cfg.get("min_quantity_mg")
        max_delivery = cfg.get("max_delivery_days")

        keep = df["available"].fillna(False).astype(bool)
        if max_price is not None:
            keep &= (df["price_usd"].isna()) | (df["price_usd"] <= max_price)
        if min_qty is not None:
            keep &= (df["quantity_mg"].isna()) | (df["quantity_mg"] >= min_qty)
        if max_delivery is not None:
            keep &= (df["delivery_days"].isna()) | (df["delivery_days"] <= max_delivery)
        return df[keep].reset_index(drop=True)

    def _select_best(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(
                columns=[
                    "analog_id",
                    "smiles",
                    "best_vendor",
                    "best_price_usd",
                    "best_quantity_mg",
                    "best_delivery_days",
                    "vendors_available",
                    "n_vendors",
                ]
            )

        sel = self.config.get("selection", {}) or {}
        prefer_cheapest = sel.get("prefer_cheapest", True)
        prefer_fastest = sel.get("prefer_fastest", False)

        sort_keys: List[str] = []
        ascending: List[bool] = []
        if prefer_cheapest:
            sort_keys.append("price_usd")
            ascending.append(True)
        if prefer_fastest:
            sort_keys.append("delivery_days")
            ascending.append(True)
        if not sort_keys:
            sort_keys = ["price_usd"]
            ascending = [True]

        ranked = df.sort_values(sort_keys, ascending=ascending, na_position="last")

        best = (
            ranked.drop_duplicates("analog_id", keep="first")
            .rename(
                columns={
                    "vendor": "best_vendor",
                    "price_usd": "best_price_usd",
                    "quantity_mg": "best_quantity_mg",
                    "delivery_days": "best_delivery_days",
                }
            )
        )

        per_analog_vendors = (
            df.groupby("analog_id")["vendor"]
            .agg(lambda s: ",".join(sorted(set(s))))
            .rename("vendors_available")
        )
        n_vendors = df.groupby("analog_id")["vendor"].nunique().rename("n_vendors")

        out = best.merge(per_analog_vendors, on="analog_id").merge(n_vendors, on="analog_id")
        cols = [
            "analog_id",
            "smiles",
            "best_vendor",
            "best_price_usd",
            "best_quantity_mg",
            "best_delivery_days",
            "vendors_available",
            "n_vendors",
        ]
        return out[cols].reset_index(drop=True)
