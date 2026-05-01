"""00b — Prepare local chemical databases (ZINC, custom libraries).

Resolves database paths declared in ``campaign_config.databases``, validates
their presence, and produces a manifest that downstream similarity modules
read to know what to search against.

ZINC auto-download is not implemented (would saturate the network for any
non-trivial subset); when ``download_if_missing`` is requested but the file
is absent, the manifest entry is marked ``missing`` so the user knows to
populate it manually.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

logger = logging.getLogger(__name__)

ZINC_DRUGLIKE_URL = "https://files.docking.org/2D/AB/ABAB.smi"  # placeholder example


class DatabaseSetup:
    """Discover, validate, and report on chemical databases declared in the campaign."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def setup_databases(self, campaign_config: Dict[str, Any]) -> Dict[str, Any]:
        """Resolve all enabled databases for the campaign and return a manifest.

        For each enabled DB, the manifest records:
        - ``name``: key from campaign_config.databases
        - ``resolved_path``: absolute path
        - ``exists``: bool
        - ``size_bytes``: file size if present
        - ``n_compounds``: count if SDF/SMI and small enough to scan
        - ``status``: one of ``ok | missing | invalid``
        """
        databases = campaign_config.get("databases", {}) or {}
        manifest: Dict[str, Any] = {"campaign_id": campaign_config.get("campaign_id"), "databases": []}
        campaign_dir = Path(campaign_config["_campaign_dir"])

        validation = self.config.get("validation", {})
        check_smiles = validation.get("check_smiles", True)
        min_size_mb = validation.get("min_size_mb", 0)

        for name, spec in databases.items():
            if not isinstance(spec, dict):
                continue
            if not spec.get("enabled", False):
                continue
            entry = self._inspect_one(name, spec, campaign_dir, check_smiles, min_size_mb)
            manifest["databases"].append(entry)

        # Custom libraries: list of paths
        custom = databases.get("custom_libraries", {}) or {}
        if custom.get("enabled"):
            for p in custom.get("paths", []):
                entry = self._inspect_one(
                    f"custom:{Path(p).name}",
                    {"path": p, "enabled": True},
                    campaign_dir,
                    check_smiles,
                    min_size_mb,
                )
                manifest["databases"].append(entry)

        n_ok = sum(1 for e in manifest["databases"] if e.get("status") == "ok")
        manifest["n_ok"] = n_ok
        manifest["n_total"] = len(manifest["databases"])
        logger.info("Database manifest: %d/%d ok", n_ok, len(manifest["databases"]))
        return manifest

    def _inspect_one(
        self,
        name: str,
        spec: Dict[str, Any],
        campaign_dir: Path,
        check_smiles: bool,
        min_size_mb: float,
    ) -> Dict[str, Any]:
        entry: Dict[str, Any] = {"name": name, "spec": spec}
        path_str = spec.get("path")
        if not path_str:
            entry["status"] = "invalid"
            entry["error"] = "no path provided"
            return entry

        p = Path(path_str)
        if not p.is_absolute():
            p = campaign_dir / p
        entry["resolved_path"] = str(p)
        entry["exists"] = p.exists()

        if not p.exists():
            entry["status"] = "missing"
            if spec.get("download_if_missing"):
                entry["hint"] = (
                    "download_if_missing=true but auto-download is not implemented; "
                    "populate the file manually."
                )
            return entry

        size_bytes = p.stat().st_size
        entry["size_bytes"] = size_bytes
        if min_size_mb and size_bytes < min_size_mb * 1024 * 1024:
            entry["status"] = "invalid"
            entry["error"] = f"file smaller than min_size_mb={min_size_mb}"
            return entry

        if check_smiles:
            n = self._count_compounds(p)
            if n is not None:
                entry["n_compounds"] = n

        entry["status"] = "ok"
        return entry

    @staticmethod
    def _count_compounds(path: Path, max_scan: int = 200_000) -> Optional[int]:
        """Cheap structural count: ``$$$$`` for SDF, non-empty lines for SMI/CSV.

        Returns None for unsupported formats. Caps at ``max_scan`` to avoid
        scanning multi-GB ZINC files in full; in that case returns ``-1``.
        """
        suffix = path.suffix.lower()
        try:
            if suffix == ".sdf":
                count = 0
                with path.open("r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if line.startswith("$$$$"):
                            count += 1
                            if count >= max_scan:
                                return -1
                return count
            if suffix in {".smi", ".smiles", ".csv", ".tsv"}:
                count = 0
                with path.open("r", encoding="utf-8", errors="ignore") as f:
                    if suffix in {".csv", ".tsv"}:
                        next(f, None)  # skip header
                    for line in f:
                        if line.strip():
                            count += 1
                            if count >= max_scan:
                                return -1
                return count
        except OSError as e:
            logger.warning("Could not count compounds in %s: %s", path, e)
        return None

    def download_zinc(self, target_path: Path) -> Path:
        """Not implemented; users must provide ZINC subsets manually."""
        raise NotImplementedError(
            "Auto-download of ZINC is not implemented. "
            "Place the SDF/SMI file under the campaign's databases/ directory "
            "and reference it in campaign_config.yaml."
        )
