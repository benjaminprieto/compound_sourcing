"""00c — Prepare reference compounds (canonical SMILES + optional 3D conformers).

Takes the parsed-hits table from 00a and emits a ``references.csv`` that the
01a/01b/01c modules consume. By default this just normalises columns and
attaches Lipinski properties; conformer generation is opt-in via the module
config (``conformers.generate_3d``) and writes ``references.sdf`` alongside.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from compound_sourcing.utils.chemistry import (
    compute_lipinski_props,
    smiles_to_mol,
    standardize_smiles,
)
from compound_sourcing.utils.validators import require_columns

logger = logging.getLogger(__name__)


class ReferencePrep:
    """Build the 3D-ready reference compound set for similarity search."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def prepare_references(
        self, hits_df: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        """Normalize hits, attach drug-likeness props, optionally embed 3D coords."""
        require_columns(hits_df, ["compound_id", "smiles"])
        df = hits_df.copy()
        df["smiles"] = df["smiles"].apply(standardize_smiles)
        df = df.dropna(subset=["smiles"]).reset_index(drop=True)

        props = df["smiles"].apply(self._safe_props)
        props_df = pd.DataFrame(props.tolist())
        df = pd.concat([df, props_df], axis=1)

        if self.config.get("conformers", {}).get("generate_3d", False):
            self._attach_conformers_sdf(df, campaign_config)

        return df

    @staticmethod
    def _safe_props(smiles: str) -> Dict[str, Any]:
        try:
            mol = smiles_to_mol(smiles)
            if mol is None:
                return {}
            return compute_lipinski_props(mol)
        except Exception as e:  # RDKit can raise on exotic inputs
            logger.debug("Property calc failed for %s: %s", smiles, e)
            return {}

    def _attach_conformers_sdf(
        self, df: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> Optional[Path]:
        """Embed 3D conformers and write an SDF next to references.csv."""
        try:
            from rdkit import Chem
            from rdkit.Chem import AllChem
        except ImportError:
            logger.warning("RDKit unavailable; skipping conformer generation")
            return None

        conf_cfg = self.config.get("conformers", {}) or {}
        n_conf = int(conf_cfg.get("num_conformers", 1))
        minimize = bool(conf_cfg.get("energy_minimization", True))
        ff = conf_cfg.get("force_field", "MMFF94")

        from compound_sourcing.utils.config import results_dir

        out_dir = results_dir(campaign_config["campaign_id"], "00c_references")
        sdf_path = out_dir / "references.sdf"
        writer = Chem.SDWriter(str(sdf_path))
        try:
            for _, row in df.iterrows():
                mol = Chem.MolFromSmiles(row["smiles"])
                if mol is None:
                    continue
                mol = Chem.AddHs(mol)
                params = AllChem.ETKDGv3()
                params.randomSeed = 0xC0FFEE
                cids = AllChem.EmbedMultipleConfs(mol, numConfs=n_conf, params=params)
                if not cids:
                    continue
                if minimize:
                    if ff.upper().startswith("MMFF"):
                        AllChem.MMFFOptimizeMoleculeConfs(mol, maxIters=200)
                    else:
                        AllChem.UFFOptimizeMoleculeConfs(mol, maxIters=200)
                mol.SetProp("compound_id", str(row["compound_id"]))
                writer.write(mol, confId=cids[0])
        finally:
            writer.close()
        logger.info("Wrote conformers SDF → %s", sdf_path)
        return sdf_path
