#!/usr/bin/env python3
"""CLI: 01d — Consolidated analog discovery (merges 01a/01b/01c)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m01_similarity.analog_discovery import AnalogDiscovery
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import load_dataframe, save_results


def main() -> int:
    parser = argparse.ArgumentParser(description="01d — Consolidated analog discovery")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    refs_dir = results_dir(campaign_cfg["campaign_id"], "00c_references")
    refs_df = load_dataframe(refs_dir / "references.csv")

    discovery = AnalogDiscovery(module_cfg)
    analogs_df = discovery.discover_analogs(refs_df, campaign_cfg)

    out_dir = results_dir(campaign_cfg["campaign_id"], "01d_analogs_discovered")
    save_results(analogs_df, out_dir, basename="all_analogs", formats=["csv", "xlsx"])
    print(f"[01d] Consolidated {len(analogs_df)} analogs → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())