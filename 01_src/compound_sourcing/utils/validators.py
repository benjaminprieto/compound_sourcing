"""Input validation for module configs and dataframes."""

from __future__ import annotations

from typing import Iterable, Sequence

import pandas as pd


class ValidationError(ValueError):
    """Raised when an input does not satisfy a stated contract."""


def require_columns(df: pd.DataFrame, required: Sequence[str]) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValidationError(f"DataFrame is missing required columns: {missing}")


def require_keys(mapping: dict, required: Sequence[str], context: str = "config") -> None:
    missing = [k for k in required if k not in mapping]
    if missing:
        raise ValidationError(f"{context} is missing required keys: {missing}")


def require_nonempty(df: pd.DataFrame, name: str = "DataFrame") -> None:
    if df is None or len(df) == 0:
        raise ValidationError(f"{name} is empty")


def filter_invalid_smiles(df: pd.DataFrame, smiles_column: str = "smiles") -> pd.DataFrame:
    """Drop rows with empty or unparseable SMILES."""
    from compound_sourcing.utils.chemistry import is_valid_smiles

    require_columns(df, [smiles_column])
    mask = df[smiles_column].apply(is_valid_smiles)
    dropped = (~mask).sum()
    if dropped:
        import logging

        logging.getLogger(__name__).warning("Dropping %d rows with invalid SMILES", dropped)
    return df[mask].reset_index(drop=True)