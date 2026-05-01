#!/usr/bin/env python3
"""CLI: 03a — Rank analogs by composite score."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m03_analysis.analog_ranking import AnalogRanking
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import load_dataframe, save_results


def main() -> int:
    parser = argparse.ArgumentParser(description="03a — Rank analogs")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    analogs_df = load_dataframe(
        results_dir(campaign_cfg["campaign_id"], "01d_analogs_discovered")
        / "all_analogs.csv"
    )
    vendors_df = load_dataframe(
        results_dir(campaign_cfg["campaign_id"], "02e_vendor_assessment")
        / "vendor_availability.csv"
    )

    ranker = AnalogRanking(module_cfg)
    ranked = ranker.rank(analogs_df, vendors_df, campaign_cfg)

    out_dir = results_dir(campaign_cfg["campaign_id"], "03a_ranking")
    save_results(ranked, out_dir, basename="ranked_analogs", formats=["csv", "xlsx"])
    print(f"[03a] Ranked {len(ranked)} analogs → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())