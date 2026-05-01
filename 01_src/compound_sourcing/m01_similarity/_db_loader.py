"""Shared helper for similarity search modules: load DB paths from 00b manifest."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

from compound_sourcing.utils.config import results_dir

logger = logging.getLogger(__name__)


def load_database_paths(campaign_config: Dict[str, Any]) -> List[Path]:
    """Read 00b manifest, return resolved paths of all ``ok`` databases.

    Falls back to scanning ``campaign_config.databases`` directly if the
    manifest does not exist (so 01a/b/c can run without 00b having been
    executed first — useful for ad-hoc testing).
    """
    manifest_path = results_dir(campaign_config["campaign_id"], "00b_databases") / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        paths = [
            Path(e["resolved_path"])
            for e in manifest.get("databases", [])
            if e.get("status") == "ok"
        ]
        if paths:
            return paths
        logger.warning("Manifest at %s has no ok databases", manifest_path)

    # Fallback: scan campaign_config.databases
    paths = []
    campaign_dir = Path(campaign_config["_campaign_dir"])
    for name, spec in (campaign_config.get("databases") or {}).items():
        if not isinstance(spec, dict) or not spec.get("enabled"):
            continue
        path_str = spec.get("path")
        if not path_str:
            continue
        p = Path(path_str)
        if not p.is_absolute():
            p = campaign_dir / p
        if p.exists():
            paths.append(p)
        else:
            logger.warning("Skipping missing DB %s: %s", name, p)
    return paths
