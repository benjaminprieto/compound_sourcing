#!/usr/bin/env python3
"""CLI: 02e — Consolidated vendor assessment (merges 02a-02d)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m02_vendors.vendor_assessment import VendorAssessment
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import load_dataframe, save_results


def main() -> int:
    parser = argparse.ArgumentParser(description="02e — Consolidated vendor assessment")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    analogs_dir = results_dir(campaign_cfg["campaign_id"], "01d_analogs_discovered")
    analogs_df = load_dataframe(analogs_dir / "all_analogs.csv")

    assessor = VendorAssessment(module_cfg)
    results = assessor.assess_availability(analogs_df, campaign_cfg)

    out_dir = results_dir(campaign_cfg["campaign_id"], "02e_vendor_assessment")
    save_results(results, out_dir, basename="vendor_availability", formats=["csv", "xlsx"])
    (out_dir / "purchase_recommendations.html").write_text(
        assessor.generate_purchase_report(results), encoding="utf-8"
    )
    print(f"[02e] Vendor assessment: {len(results)} rows → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())