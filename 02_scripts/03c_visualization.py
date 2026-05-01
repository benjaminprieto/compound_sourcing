#!/usr/bin/env python3
"""CLI: 03c — Generate structure visualizations."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m03_analysis.visualization import Visualization
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import load_dataframe


def main() -> int:
    parser = argparse.ArgumentParser(description="03c — Structure visualization")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    ranked_df = load_dataframe(
        results_dir(campaign_cfg["campaign_id"], "03a_ranking") / "ranked_analogs.csv"
    )

    out_dir = results_dir(campaign_cfg["campaign_id"], "03c_visualization")
    viz = Visualization(module_cfg)
    images = viz.render(ranked_df, out_dir, campaign_cfg)
    print(f"[03c] Rendered {len(images)} images → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())