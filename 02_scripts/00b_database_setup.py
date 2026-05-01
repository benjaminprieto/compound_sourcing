#!/usr/bin/env python3
"""CLI: 00b — Set up chemical databases."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m00_preparation.database_setup import DatabaseSetup
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="00b — Set up chemical databases")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    setup = DatabaseSetup(module_cfg)
    manifest = setup.setup_databases(campaign_cfg)

    out_dir = results_dir(campaign_cfg["campaign_id"], "00b_databases")
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[00b] Database manifest written → {out_dir / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())