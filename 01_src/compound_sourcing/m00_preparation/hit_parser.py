"""00a — Parse and validate input hit compounds.

Reads the campaign's reference_hits file, validates required columns, drops
invalid/duplicate SMILES, and emits a canonical hits table consumed by the
similarity search modules.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Tuple

import pandas as pd

from compound_sourcing.utils.chemistry import standardize_smiles
from compound_sourcing.utils.validators import (
    ValidationError,
    filter_invalid_smiles,
    require_columns,
    require_nonempty,
)

logger = logging.getLogger(__name__)


class HitParser:
    """Parse and validate input hit compounds."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def parse_hits(
        self, input_path: str | Path, campaign_config: Dict[str, Any]
    ) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """Parse input hits, return (validated DataFrame, parsing report)."""
        from compound_sourcing.utils.io_handlers import load_dataframe

        df = load_dataframe(input_path)
        report: Dict[str, Any] = {"input_rows": len(df)}

        required = self.config.get("input_validation", {}).get(
            "required_columns", ["compound_id", "smiles"]
        )
        require_columns(df, required)
        require_nonempty(df, "input hits")

        if self.config.get("processing", {}).get("validate_chemistry", True):
            df = filter_invalid_smiles(df, smiles_column="smiles")
        if self.config.get("processing", {}).get("standardize_smiles", True):
            df = self.standardize_smiles(df)
        if self.config.get("processing", {}).get("remove_duplicates", True):
            before = len(df)
            df = df.drop_duplicates(subset=["smiles"]).reset_index(drop=True)
            report["duplicates_removed"] = before - len(df)

        max_n = self.config.get("input_validation", {}).get("max_compounds")
        if max_n and len(df) > max_n:
            raise ValidationError(f"Too many compounds: {len(df)} > max {max_n}")

        report["output_rows"] = len(df)
        return df, report

    def validate_compounds(self, df: pd.DataFrame) -> pd.DataFrame:
        """Validate chemical structures (drop invalid SMILES)."""
        return filter_invalid_smiles(df, smiles_column="smiles")

    def standardize_smiles(self, df: pd.DataFrame) -> pd.DataFrame:
        """Canonicalize the ``smiles`` column."""
        df = df.copy()
        df["smiles"] = df["smiles"].apply(standardize_smiles)
        return df.dropna(subset=["smiles"]).reset_index(drop=True)