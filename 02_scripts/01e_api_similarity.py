#!/usr/bin/env python3
"""CLI: 01e — Similarity search via external APIs (PubChem + ChemSpace).

Runs whichever backends are enabled in the module config and writes one
output file per backend so 01d picks them up via METHOD_FILES.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_src"))

from compound_sourcing.m01_similarity.api_similarity import (
    ChemSpaceSimilarity,
    PubChemSimilarity,
)
from compound_sourcing.utils.config import (
    configure_logging,
    load_campaign_config,
    load_module_config,
    results_dir,
)
from compound_sourcing.utils.io_handlers import load_dataframe, save_results

BACKENDS = {
    "pubchem": (PubChemSimilarity, "01e_pubchem", "analogs_pubchem"),
    "chemspace": (ChemSpaceSimilarity, "01e_chemspace", "analogs_chemspace"),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="01e — API-based similarity search")
    parser.add_argument("--config", required=True)
    parser.add_argument("--campaign", required=True)
    args = parser.parse_args()

    configure_logging()
    module_cfg = load_module_config(args.config)
    campaign_cfg = load_campaign_config(args.campaign)

    refs_dir = results_dir(campaign_cfg["campaign_id"], "00c_references")
    refs_df = load_dataframe(refs_dir / "references.csv")

    enabled = module_cfg.get("backends", ["pubchem"])
    if not isinstance(enabled, list):
        enabled = [enabled]

    total = 0
    for backend_name in enabled:
        if backend_name not in BACKENDS:
            print(f"[01e] Unknown backend '{backend_name}'; skipping")
            continue
        backend_cls, subdir, basename = BACKENDS[backend_name]
        backend_cfg = {**module_cfg.get("common", {}), **module_cfg.get(backend_name, {})}
        searcher = backend_cls(backend_cfg)
        df = searcher.search(refs_df, campaign_cfg)
        out_dir = results_dir(campaign_cfg["campaign_id"], subdir)
        save_results(df, out_dir, basename=basename, formats=["csv"])
        print(f"[01e:{backend_name}] {len(df)} analogs → {out_dir}")
        total += len(df)

    print(f"[01e] Total {total} analogs across {len(enabled)} backend(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
