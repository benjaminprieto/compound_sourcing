#!/usr/bin/env python3
"""CLI: 03d — Generate final HTML / Excel reports."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m03_analysis.reporting import Reporting
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import load_dataframe


def main() -> int:
    parser = argparse.ArgumentParser(description="03d — Final reports")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    ranked = load_dataframe(
        results_dir(campaign_cfg["campaign_id"], "03a_ranking") / "ranked_analogs.csv"
    )
    clusters = load_dataframe(
        results_dir(campaign_cfg["campaign_id"], "03b_clustering") / "clusters.csv"
    )
    vendors = load_dataframe(
        results_dir(campaign_cfg["campaign_id"], "02e_vendor_assessment")
        / "vendor_availability.csv"
    )

    out_dir = results_dir(campaign_cfg["campaign_id"], "03d_final_reports")
    reporter = Reporting(module_cfg)
    written = reporter.build_reports(ranked, clusters, vendors, out_dir, campaign_cfg)
    print(f"[03d] Wrote {len(written)} report files → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())