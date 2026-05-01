"""03c — Structure visualization (RDKit grid images).

Renders the top-ranked analogs as a paginated PNG grid. Each grid contains
``max_structures_per_image`` molecules, in batches by rank order. Returns a
mapping of stem → output path so 03d can embed them.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict

import pandas as pd

logger = logging.getLogger(__name__)


class Visualization:
    """Render structure grids for ranked analogs."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def render(
        self,
        analogs: pd.DataFrame,
        output_dir: Path,
        campaign_config: Dict[str, Any],
    ) -> Dict[str, Path]:
        if analogs is None or analogs.empty:
            return {}

        try:
            from rdkit import Chem
            from rdkit.Chem import Draw
        except ImportError:
            logger.error("RDKit not installed; visualization skipped")
            return {}

        grid_cfg = self.config.get("grid", {}) or {}
        per_image = int(grid_cfg.get("max_structures_per_image", 20))
        size = grid_cfg.get("image_size", [400, 400])
        mols_per_row = int(grid_cfg.get("mols_per_row", 4))

        df = analogs.copy()
        if "rank" in df.columns:
            df = df.sort_values("rank")

        output_dir.mkdir(parents=True, exist_ok=True)
        outputs: Dict[str, Path] = {}

        chunks = [df.iloc[i : i + per_image] for i in range(0, len(df), per_image)]
        for page, chunk in enumerate(chunks, start=1):
            mols = []
            legends = []
            for _, row in chunk.iterrows():
                mol = Chem.MolFromSmiles(str(row["smiles"]))
                if mol is None:
                    continue
                mols.append(mol)
                rank = row.get("rank")
                aid = row.get("analog_id", "")
                score = row.get("composite_score")
                parts = []
                if rank is not None and pd.notna(rank):
                    parts.append(f"#{int(rank)}")
                parts.append(str(aid))
                if score is not None and pd.notna(score):
                    parts.append(f"{float(score):.2f}")
                legends.append(" | ".join(parts))

            if not mols:
                continue
            try:
                img = Draw.MolsToGridImage(
                    mols,
                    molsPerRow=mols_per_row,
                    subImgSize=tuple(size),
                    legends=legends,
                    useSVG=False,
                )
            except Exception as e:
                logger.warning("MolsToGridImage failed (page %d): %s", page, e)
                continue
            out_path = output_dir / f"analogs_grid_p{page:02d}.png"
            try:
                img.save(out_path)
            except AttributeError:
                # Some RDKit builds return PIL; some return raw bytes-like.
                with out_path.open("wb") as f:
                    f.write(img.data if hasattr(img, "data") else bytes(img))
            outputs[out_path.stem] = out_path
        logger.info("Rendered %d grid pages → %s", len(outputs), output_dir)
        return outputs
