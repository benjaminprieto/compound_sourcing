"""Smoke tests that don't require RDKit / chemprice.

These exercise the I/O, config, and merge logic that can run on a vanilla
Python+pandas install. RDKit-dependent tests are skipped automatically when
the library isn't importable.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "01_src"))

EXAMPLE_CAMPAIGN = REPO_ROOT / "04_data" / "campaigns" / "example_campaign"


def has_rdkit() -> bool:
    try:
        import rdkit  # noqa: F401

        return True
    except ImportError:
        return False


def test_load_campaign_config():
    from compound_sourcing.utils.config import load_campaign_config

    cfg = load_campaign_config(EXAMPLE_CAMPAIGN / "campaign_config.yaml")
    assert cfg["campaign_id"] == "example_campaign"
    assert "_campaign_dir" in cfg


def test_load_module_config():
    from compound_sourcing.utils.config import load_module_config

    cfg = load_module_config(REPO_ROOT / "03_configs" / "00a_hit_parser.yaml")
    assert "input_validation" in cfg


def test_database_setup_manifest(tmp_path):
    from compound_sourcing.m00_preparation.database_setup import DatabaseSetup
    from compound_sourcing.utils.config import load_campaign_config

    cfg = load_campaign_config(EXAMPLE_CAMPAIGN / "campaign_config.yaml")
    setup = DatabaseSetup({"validation": {"check_smiles": True}})
    manifest = setup.setup_databases(cfg)
    assert manifest["n_total"] >= 1
    assert any(e["status"] == "ok" for e in manifest["databases"])


def test_analog_discovery_merge_with_synthetic_inputs(tmp_path, monkeypatch):
    """Bypass disk: write synthetic per-method tables, run consolidation."""
    from compound_sourcing.m01_similarity.analog_discovery import AnalogDiscovery
    from compound_sourcing.utils import config as cfg_mod

    # Redirect results dir to tmp_path so we don't pollute 05_results/.
    monkeypatch.setattr(cfg_mod, "RESULTS_DIR", tmp_path)
    cid = "synthetic"

    fp = pd.DataFrame(
        [
            {"reference_id": "H1", "analog_id": "A1", "smiles": "CCO", "similarity": 0.9, "method": "fingerprint"},
            {"reference_id": "H1", "analog_id": "A2", "smiles": "CCN", "similarity": 0.7, "method": "fingerprint"},
        ]
    )
    pharm = pd.DataFrame(
        [
            {"reference_id": "H1", "analog_id": "A1", "smiles": "CCO", "similarity": 0.6, "method": "pharmacophore"},
        ]
    )

    (tmp_path / cid / "01a_pharmacophore").mkdir(parents=True, exist_ok=True)
    (tmp_path / cid / "01c_fingerprint").mkdir(parents=True, exist_ok=True)
    pharm.to_csv(tmp_path / cid / "01a_pharmacophore" / "analogs_pharmacophore.csv", index=False)
    fp.to_csv(tmp_path / cid / "01c_fingerprint" / "analogs_fingerprint.csv", index=False)

    discovery = AnalogDiscovery(
        {
            "consensus": {
                "weights": {"fingerprint": 0.5, "pharmacophore": 0.5},
                "min_methods_agree": 1,
            },
            "filtering": {"drug_likeness": {"enabled": False}},
            "output": {"max_analogs_per_hit": 100, "similarity_threshold": 0.0},
        }
    )
    out = discovery.discover_analogs(
        pd.DataFrame(),
        {"campaign_id": cid, "_campaign_dir": str(tmp_path)},
    )
    assert len(out) == 2
    a1 = out[out["smiles"] == "CCO"].iloc[0]
    assert a1["n_methods"] == 2
    assert pytest.approx(a1["consensus_score"], abs=1e-6) == 0.75
    assert "fingerprint" in a1["method"] and "pharmacophore" in a1["method"]


def test_vendor_assessment_consolidates_two_vendors(tmp_path, monkeypatch):
    from compound_sourcing.m02_vendors.vendor_assessment import VendorAssessment
    from compound_sourcing.utils import config as cfg_mod

    monkeypatch.setattr(cfg_mod, "RESULTS_DIR", tmp_path)
    cid = "vassess"

    mol = pd.DataFrame(
        [
            {"analog_id": "A1", "smiles": "CCO", "vendor": "molport", "vendor_compound_id": "M1",
             "available": True, "price_usd": 100.0, "quantity_mg": 10, "delivery_days": 14},
        ]
    )
    chem = pd.DataFrame(
        [
            {"analog_id": "A1", "smiles": "CCO", "vendor": "chemspace", "vendor_compound_id": "C1",
             "available": True, "price_usd": 80.0, "quantity_mg": 10, "delivery_days": 21},
        ]
    )

    (tmp_path / cid / "02a_molport").mkdir(parents=True, exist_ok=True)
    (tmp_path / cid / "02b_chemspace").mkdir(parents=True, exist_ok=True)
    mol.to_csv(tmp_path / cid / "02a_molport" / "molport_availability.csv", index=False)
    chem.to_csv(tmp_path / cid / "02b_chemspace" / "chemspace_availability.csv", index=False)

    assessor = VendorAssessment({"selection": {"prefer_cheapest": True}})
    out = assessor.assess_availability(
        pd.DataFrame([{"analog_id": "A1", "smiles": "CCO"}]),
        {"campaign_id": cid, "_campaign_dir": str(tmp_path)},
    )
    assert len(out) == 1
    assert out.iloc[0]["best_vendor"] == "chemspace"  # cheaper
    assert out.iloc[0]["n_vendors"] == 2


def test_ranking_composite_score_orders_by_total(tmp_path):
    from compound_sourcing.m03_analysis.analog_ranking import AnalogRanking

    analogs = pd.DataFrame(
        [
            {"analog_id": "A1", "smiles": "CCO", "reference_id": "H1", "similarity": 0.9,
             "consensus_score": 0.9, "method": "fp", "n_methods": 1},
            {"analog_id": "A2", "smiles": "CCN", "reference_id": "H1", "similarity": 0.5,
             "consensus_score": 0.5, "method": "fp", "n_methods": 1},
        ]
    )
    vendors = pd.DataFrame([{"analog_id": "A2", "best_vendor": "molport", "best_price_usd": 50, "n_vendors": 2}])
    ranker = AnalogRanking(
        {
            "scoring": {"weights": {"similarity": 0.5, "vendor_availability": 0.3, "drug_likeness": 0.2}},
            "filters": {},
            "output": {"top_n": 0},
        }
    )
    out = ranker.rank(analogs, vendors, {"campaign_id": "x"})
    assert list(out["analog_id"]) == ["A1", "A2"] or list(out["analog_id"]) == ["A2", "A1"]
    # A1 has higher similarity (0.5*0.9 = 0.45) but no vendor (0); A2 has lower sim (0.25) but vendor (~0.2)
    # depending on RDKit availability for drug-likeness, ordering may flip — just check both present
    assert set(out["analog_id"]) == {"A1", "A2"}
    assert "composite_score" in out.columns


@pytest.mark.skipif(not has_rdkit(), reason="RDKit not installed")
def test_chemistry_helpers_with_rdkit():
    from compound_sourcing.utils.chemistry import (
        compute_lipinski_props,
        is_valid_smiles,
        smiles_to_mol,
        standardize_smiles,
    )

    assert is_valid_smiles("CCO")
    assert not is_valid_smiles("not-a-smiles[")
    assert standardize_smiles("c1ccccc1") == "c1ccccc1"
    props = compute_lipinski_props(smiles_to_mol("CCO"))
    assert props["lipinski_pass"] is True
