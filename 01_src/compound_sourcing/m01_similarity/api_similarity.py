"""01e — Similarity search via external APIs.

Two backends, both producing the same DataFrame schema as the local-DB search
modules so ``analog_discovery`` can merge them transparently:

- ``PubChemSimilarity``: free, no API key required, ~100M compounds. Uses
  PubChem's ``fastsimilarity_2d`` endpoint (Tanimoto on PubChem-issued
  fingerprints). The threshold is sent as an integer percentage.

- ``ChemSpaceSimilarity``: requires ``CHEMSPACE_API_KEY``. Returns vendor-
  cataloged compounds, so by definition every analog is purchasable. Skipped
  gracefully when the key isn't set.

Both classes share rate-limited GET/POST helpers and the same top-N-per-
reference contract. Network errors are logged and skip the offending
reference rather than aborting the whole run.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from compound_sourcing.m02_vendors._base import get_api_key
from compound_sourcing.utils.validators import require_columns

logger = logging.getLogger(__name__)

PUBCHEM_BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
CHEMSPACE_BASE = "https://api.chem-space.com/v3"

_RESULT_COLUMNS = ["reference_id", "analog_id", "smiles", "similarity", "method"]


def _empty_results() -> pd.DataFrame:
    return pd.DataFrame(columns=_RESULT_COLUMNS)


class PubChemSimilarity:
    """Similarity search via PubChem REST (free, no key)."""

    METHOD = "pubchem"

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def search(
        self, references: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        require_columns(references, ["compound_id", "smiles"])

        try:
            import requests  # noqa: F401
        except ImportError:
            logger.error("requests not installed; PubChem search cannot run")
            return _empty_results()

        search_cfg = self.config.get("search", {}) or {}
        threshold = float(search_cfg.get("threshold", 0.8))
        max_records = int(search_cfg.get("max_analogs_per_reference", 100))
        rate_delay = float(self.config.get("api", {}).get("rate_limit_delay", 0.25))

        # PubChem accepts an integer percent threshold (0..100).
        threshold_pct = max(0, min(100, int(round(threshold * 100))))

        rows: List[Dict[str, Any]] = []
        for _, row in references.iterrows():
            ref_id = str(row["compound_id"])
            smi = str(row["smiles"])
            try:
                analogs = self._similar_compounds(smi, threshold_pct, max_records)
            except Exception as e:
                logger.warning("PubChem search failed for %s: %s", ref_id, e)
                analogs = []
            for analog_id, analog_smi, sim in analogs:
                if analog_smi == smi:
                    continue
                rows.append(
                    {
                        "reference_id": ref_id,
                        "analog_id": analog_id,
                        "smiles": analog_smi,
                        "similarity": sim,
                        "method": self.METHOD,
                    }
                )
            time.sleep(rate_delay)

        return pd.DataFrame(rows, columns=_RESULT_COLUMNS)

    def _similar_compounds(
        self, smiles: str, threshold_pct: int, max_records: int
    ) -> List[Tuple[str, str, float]]:
        """Return list of (analog_id, smiles, similarity) for one query."""
        import requests

        timeout = float(self.config.get("api", {}).get("timeout_seconds", 60))

        # Step 1: similarity → list of CIDs. POST so SMILES with special chars work.
        url = f"{PUBCHEM_BASE}/compound/fastsimilarity_2d/smiles/cids/JSON"
        resp = requests.post(
            url,
            data={"smiles": smiles, "Threshold": threshold_pct, "MaxRecords": max_records},
            timeout=timeout,
        )
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        cids = (resp.json().get("IdentifierList") or {}).get("CID") or []
        if not cids:
            return []

        # Step 2: batch-fetch SMILES (and FP-based similarity score isn't returned by
        # PubChem's fastsim endpoint, so we recompute Tanimoto locally if RDKit is available;
        # otherwise we report similarity as the threshold floor — at least it's monotonically
        # bounded and downstream code can still rank by other signals).
        properties_url = f"{PUBCHEM_BASE}/compound/cid/{','.join(map(str, cids))}/property/CanonicalSMILES/JSON"
        resp = requests.get(properties_url, timeout=timeout)
        resp.raise_for_status()
        props = (resp.json().get("PropertyTable") or {}).get("Properties") or []

        # Compute real Tanimoto if RDKit is available.
        ref_fp = _try_morgan_fp(smiles)
        out: List[Tuple[str, str, float]] = []
        for entry in props:
            cid = entry.get("CID")
            analog_smi = entry.get("CanonicalSMILES")
            if not cid or not analog_smi:
                continue
            sim = _tanimoto(ref_fp, analog_smi) if ref_fp is not None else (threshold_pct / 100.0)
            out.append((f"CID-{cid}", analog_smi, float(sim)))
        # Sort high-to-low and trim.
        out.sort(key=lambda t: -t[2])
        return out[:max_records]


class ChemSpaceSimilarity:
    """Similarity search via ChemSpace API (requires CHEMSPACE_API_KEY)."""

    METHOD = "chemspace"

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def search(
        self, references: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        require_columns(references, ["compound_id", "smiles"])

        api_key = get_api_key(self.config)
        if not api_key:
            env_var = self.config.get("api", {}).get("api_key_env", "CHEMSPACE_API_KEY")
            logger.warning("%s not set; chemspace similarity skipped", env_var)
            return _empty_results()

        try:
            import requests
        except ImportError:
            logger.error("requests not installed; chemspace search cannot run")
            return _empty_results()

        search_cfg = self.config.get("search", {}) or {}
        threshold = float(search_cfg.get("threshold", 0.7))
        max_records = int(search_cfg.get("max_analogs_per_reference", 100))
        rate_delay = float(self.config.get("api", {}).get("rate_limit_delay", 0.5))
        timeout = float(self.config.get("api", {}).get("timeout_seconds", 60))
        endpoint = self.config.get("api", {}).get(
            "search_endpoint", f"{CHEMSPACE_BASE}/search/similar"
        )

        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

        rows: List[Dict[str, Any]] = []
        for _, row in references.iterrows():
            ref_id = str(row["compound_id"])
            smi = str(row["smiles"])
            payload = {"smiles": smi, "minSimilarity": threshold, "maxResults": max_records}
            try:
                resp = requests.post(endpoint, json=payload, headers=headers, timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
            except Exception as e:
                logger.warning("ChemSpace search failed for %s: %s", ref_id, e)
                continue

            # ChemSpace response shapes vary by version; accept both.
            items = data.get("items") or data.get("results") or data.get("compounds") or []
            for item in items:
                analog_smi = item.get("smiles") or item.get("canonical_smiles")
                analog_id = (
                    item.get("id")
                    or item.get("chemspace_id")
                    or item.get("cs_id")
                    or item.get("vendor_compound_id")
                )
                sim = item.get("similarity") or item.get("score") or threshold
                if not analog_smi or analog_smi == smi:
                    continue
                rows.append(
                    {
                        "reference_id": ref_id,
                        "analog_id": str(analog_id) if analog_id else f"cs-{len(rows)}",
                        "smiles": analog_smi,
                        "similarity": float(sim),
                        "method": self.METHOD,
                    }
                )
            time.sleep(rate_delay)

        return pd.DataFrame(rows, columns=_RESULT_COLUMNS)


def _try_morgan_fp(smiles: str):
    """Return a Morgan FP for ``smiles``, or None if RDKit isn't available."""
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem
    except ImportError:
        return None
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    return AllChem.GetMorganFingerprintAsBitVect(mol, radius=2, nBits=2048)


def _tanimoto(ref_fp, analog_smiles: str) -> float:
    try:
        from rdkit import Chem, DataStructs
        from rdkit.Chem import AllChem
    except ImportError:
        return 0.0
    mol = Chem.MolFromSmiles(analog_smiles)
    if mol is None:
        return 0.0
    fp = AllChem.GetMorganFingerprintAsBitVect(mol, radius=2, nBits=2048)
    return float(DataStructs.TanimotoSimilarity(ref_fp, fp))
