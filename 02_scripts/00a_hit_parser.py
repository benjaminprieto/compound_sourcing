#!/usr/bin/env python3
"""CLI: 00a — Parse and validate input hit compounds."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m00_preparation.hit_parser import HitParser
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import save_results


def main() -> int:
    parser = argparse.ArgumentParser(description="00a — Parse input hit compounds")
    parser.add_argument("--config", required=True, help="Module config YAML")
    parser.add_argument("--campaign", required=True, help="Campaign config YAML")
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    refs = campaign_cfg.get("reference_hits", {})
    input_file = refs.get("input_file")
    if not input_file:
        raise ValueError("campaign_config.reference_hits.input_file is required")
    input_path = Path(campaign_cfg["_campaign_dir"]) / input_file

    hit_parser = HitParser(module_cfg)
    hits_df, report = hit_parser.parse_hits(input_path, campaign_cfg)

    out_dir = results_dir(campaign_cfg["campaign_id"], "00a_parsed_hits")
    formats = ["csv"]
    if module_cfg.get("output", {}).get("format") == "csv":
        formats = ["csv"]
    save_results(hits_df, out_dir, basename="unique_compounds", formats=formats)
    (out_dir / "parsing_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[00a] Parsed {report.get('output_rows', len(hits_df))} hits → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())