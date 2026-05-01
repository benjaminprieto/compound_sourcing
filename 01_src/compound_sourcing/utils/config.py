"""Configuration loading and path resolution.

`PROJECT_ROOT` is resolved by walking up from this file: utils/ -> compound_sourcing/
-> 01_src/ -> <root>. All campaign and result paths are anchored to that root, so
scripts can be invoked from anywhere as long as the layout is intact.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict

import yaml

PROJECT_ROOT: Path = Path(__file__).resolve().parents[3]
CAMPAIGNS_DIR: Path = PROJECT_ROOT / "04_data" / "campaigns"
RESULTS_DIR: Path = PROJECT_ROOT / "05_results"
CONFIGS_DIR: Path = PROJECT_ROOT / "03_configs"

logger = logging.getLogger(__name__)


def _read_yaml(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"YAML at {path} must be a mapping at the top level")
    return data


def load_module_config(path: str | Path) -> Dict[str, Any]:
    """Load a per-module YAML from 03_configs/."""
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    if not p.exists():
        raise FileNotFoundError(f"Module config not found: {p}")
    cfg = _read_yaml(p)
    cfg["_config_path"] = str(p)
    return cfg


def load_campaign_config(path: str | Path) -> Dict[str, Any]:
    """Load a campaign_config.yaml and attach resolved paths.

    Adds `_campaign_dir` and `_campaign_path` to the returned dict for downstream
    scripts to anchor relative paths from the campaign config.
    """
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    if not p.exists():
        raise FileNotFoundError(f"Campaign config not found: {p}")
    cfg = _read_yaml(p)
    if "campaign_id" not in cfg:
        raise ValueError(f"Campaign config {p} is missing required key: campaign_id")
    cfg["_campaign_path"] = str(p)
    cfg["_campaign_dir"] = str(p.parent)
    return cfg


def campaign_dir(campaign_id: str) -> Path:
    return CAMPAIGNS_DIR / campaign_id


def results_dir(campaign_id: str, module_subdir: str | None = None) -> Path:
    """Return (and create) the results directory for a campaign / module."""
    base = RESULTS_DIR / campaign_id
    out = base / module_subdir if module_subdir else base
    out.mkdir(parents=True, exist_ok=True)
    return out


def configure_logging(level: int = logging.INFO) -> None:
    """Idempotent root logger setup for CLI scripts."""
    root = logging.getLogger()
    if root.handlers:
        root.setLevel(level)
        return
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )