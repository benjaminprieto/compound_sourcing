"""File I/O for tabular and chemical data.

Conventions:
- Tabular data is the lingua franca between modules: a DataFrame with at least
  ``compound_id`` and ``smiles`` columns.
- ``save_results`` writes one DataFrame to multiple formats at once so each
  module can produce CSV (machine-readable) plus optional XLSX/SDF in one call.
"""

from __future__ import annotations

import logging
import pickle
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

import pandas as pd

logger = logging.getLogger(__name__)

SUPPORTED_TABLE_FORMATS = {"csv", "xlsx", "tsv", "parquet", "pkl"}


def load_dataframe(path: str | Path) -> pd.DataFrame:
    p = Path(path)
    suffix = p.suffix.lower().lstrip(".")
    if suffix == "csv":
        return pd.read_csv(p)
    if suffix == "tsv":
        return pd.read_csv(p, sep="\t")
    if suffix == "xlsx":
        return pd.read_excel(p)
    if suffix == "parquet":
        return pd.read_parquet(p)
    if suffix in {"pkl", "pickle"}:
        return pd.read_pickle(p)
    raise ValueError(f"Unsupported table format: {p.suffix}")


def save_dataframe(df: pd.DataFrame, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    suffix = p.suffix.lower().lstrip(".")
    if suffix == "csv":
        df.to_csv(p, index=False)
    elif suffix == "tsv":
        df.to_csv(p, sep="\t", index=False)
    elif suffix == "xlsx":
        df.to_excel(p, index=False)
    elif suffix == "parquet":
        df.to_parquet(p, index=False)
    elif suffix in {"pkl", "pickle"}:
        df.to_pickle(p)
    else:
        raise ValueError(f"Unsupported table format: {p.suffix}")
    return p


def save_results(
    df: pd.DataFrame,
    output_dir: str | Path,
    basename: str = "results",
    formats: Sequence[str] = ("csv",),
) -> List[Path]:
    """Save a DataFrame to ``output_dir/basename.<fmt>`` for each format requested."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []
    for fmt in formats:
        fmt = fmt.lower().lstrip(".")
        if fmt not in SUPPORTED_TABLE_FORMATS:
            raise ValueError(f"Unsupported format: {fmt}")
        target = out_dir / f"{basename}.{fmt}"
        save_dataframe(df, target)
        written.append(target)
        logger.info("Wrote %s rows to %s", len(df), target)
    return written


def load_molecules(path: str | Path):
    """Load molecules from SDF or SMI; returns list of RDKit Mol objects.

    Imports RDKit lazily so this module is importable without RDKit installed
    (useful for unit tests that don't touch chemistry).
    """
    from rdkit import Chem

    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".sdf":
        supplier = Chem.SDMolSupplier(str(p), removeHs=False)
        return [m for m in supplier if m is not None]
    if suffix in {".smi", ".smiles"}:
        mols = []
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                smi = line.split()[0]
                m = Chem.MolFromSmiles(smi)
                if m is not None:
                    mols.append(m)
        return mols
    raise ValueError(f"Unsupported molecule format: {suffix}")


def save_molecules(mols: Iterable, path: str | Path) -> Path:
    """Write RDKit Mols to SDF."""
    from rdkit import Chem

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.suffix.lower() != ".sdf":
        raise ValueError("save_molecules currently only writes SDF")
    writer = Chem.SDWriter(str(p))
    try:
        for m in mols:
            if m is not None:
                writer.write(m)
    finally:
        writer.close()
    return p


def iter_database_mols(path: str | Path, smiles_column: str = "smiles", id_column: Optional[str] = None):
    """Yield ``(compound_id, smiles, mol)`` tuples from a chemical DB file.

    Streams to keep memory bounded for large ZINC subsets. Supported:
    - ``.sdf`` (uses RDKit SDMolSupplier; ``compound_id`` from ``_Name`` or property)
    - ``.smi`` / ``.smiles`` (one SMILES per line, optional id as second whitespace token)
    - ``.csv`` / ``.tsv`` (columns named per ``smiles_column`` / ``id_column``)
    """
    from rdkit import Chem

    p = Path(path)
    suffix = p.suffix.lower()

    if suffix == ".sdf":
        supplier = Chem.SDMolSupplier(str(p), removeHs=False, sanitize=True)
        for i, mol in enumerate(supplier):
            if mol is None:
                continue
            props = mol.GetPropsAsDict()
            cid = props.get("compound_id") or props.get("ID")
            if not cid and mol.HasProp("_Name"):
                cid = mol.GetProp("_Name")
            cid = str(cid) if cid else f"db_{i}"
            smi = Chem.MolToSmiles(mol, canonical=True)
            yield cid, smi, mol
        return

    if suffix in {".smi", ".smiles"}:
        with p.open("r", encoding="utf-8", errors="ignore") as f:
            for i, line in enumerate(f):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                smi = parts[0]
                cid = parts[1] if len(parts) > 1 else f"db_{i}"
                mol = Chem.MolFromSmiles(smi)
                if mol is None:
                    continue
                yield cid, Chem.MolToSmiles(mol, canonical=True), mol
        return

    if suffix in {".csv", ".tsv"}:
        sep = "\t" if suffix == ".tsv" else ","
        df = pd.read_csv(p, sep=sep)
        if smiles_column not in df.columns:
            raise ValueError(f"{p} missing SMILES column '{smiles_column}'")
        id_col = id_column if id_column and id_column in df.columns else None
        for i, row in df.iterrows():
            smi = row[smiles_column]
            if not isinstance(smi, str) or not smi:
                continue
            mol = Chem.MolFromSmiles(smi)
            if mol is None:
                continue
            cid = str(row[id_col]) if id_col else f"db_{i}"
            yield cid, Chem.MolToSmiles(mol, canonical=True), mol
        return

    raise ValueError(f"Unsupported database format: {suffix}")


def save_pickle(obj, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("wb") as f:
        pickle.dump(obj, f)
    return p


def load_pickle(path: str | Path):
    with Path(path).open("rb") as f:
        return pickle.load(f)