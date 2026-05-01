#!/usr/bin/env python3
"""CLI: 00c — Prepare reference compounds (3D conformers, pharmacophore features)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m00_preparation.reference_prep import ReferencePrep
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import load_dataframe, save_results


def main() -> int:
    parser = argparse.ArgumentParser(description="00c — Prepare reference compounds")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    parsed_dir = results_dir(campaign_cfg["campaign_id"], "00a_parsed_hits")
    hits_df = load_dataframe(parsed_dir / "unique_compounds.csv")

    prep = ReferencePrep(module_cfg)
    refs_df = prep.prepare_references(hits_df, campaign_cfg)

    out_dir = results_dir(campaign_cfg["campaign_id"], "00c_references")
    save_results(refs_df, out_dir, basename="references", formats=["csv"])
    print(f"[00c] Prepared {len(refs_df)} references → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())