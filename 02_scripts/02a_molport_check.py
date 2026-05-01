#!/usr/bin/env python3
"""CLI: 02a — MolPort vendor availability check."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m02_vendors.molport_api import MolPortAPI
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import load_dataframe, save_results


def main() -> int:
    parser = argparse.ArgumentParser(description="02a — MolPort vendor check")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    analogs_dir = results_dir(campaign_cfg["campaign_id"], "01d_analogs_discovered")
    analogs_df = load_dataframe(analogs_dir / "all_analogs.csv")

    api = MolPortAPI(module_cfg)
    results = api.check_availability(analogs_df, campaign_cfg)

    out_dir = results_dir(campaign_cfg["campaign_id"], "02a_molport")
    save_results(results, out_dir, basename="molport_availability", formats=["csv"])
    print(f"[02a] MolPort: {len(results)} availability rows → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())