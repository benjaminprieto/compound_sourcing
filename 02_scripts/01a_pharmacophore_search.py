#!/usr/bin/env python3
"""CLI: 01a — Pharmacophore-based analog search."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m01_similarity.pharmacophore_search import PharmacophoreSearch
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import load_dataframe, save_results


def main() -> int:
    parser = argparse.ArgumentParser(description="01a — Pharmacophore similarity search")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    refs_dir = results_dir(campaign_cfg["campaign_id"], "00c_references")
    refs_df = load_dataframe(refs_dir / "references.csv")

    searcher = PharmacophoreSearch(module_cfg)
    analogs_df = searcher.search(refs_df, campaign_cfg)

    out_dir = results_dir(campaign_cfg["campaign_id"], "01a_pharmacophore")
    save_results(analogs_df, out_dir, basename="analogs_pharmacophore", formats=["csv"])
    print(f"[01a] Found {len(analogs_df)} pharmacophore analogs → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())