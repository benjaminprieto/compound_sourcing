#!/bin/bash
# Dependency checker for compound-sourcing

echo "Checking compound-sourcing dependencies..."

if ! command -v conda &> /dev/null; then
    echo "ERROR: Conda not found. Please install Anaconda or Miniconda."
    exit 1
fi

if conda env list | grep -q "compound_sourcing_env"; then
    echo "[OK] conda environment 'compound_sourcing_env' found"
else
    echo "[WARN] conda environment 'compound_sourcing_env' not found"
    echo "       Run: conda env create -f environment.yaml"
fi

# shellcheck disable=SC1091
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate compound_sourcing_env 2>/dev/null || true

echo "Checking Python packages..."

check() {
    local label="$1"; local code="$2"
    python -c "$code" 2>/dev/null && echo "[OK] $label" || echo "[MISSING] $label"
}

check "RDKit"     "import rdkit; print(rdkit.__version__)"
check "pandas"    "import pandas; print(pandas.__version__)"
check "numpy"     "import numpy; print(numpy.__version__)"
check "PyYAML"    "import yaml"
check "requests"  "import requests"
check "matplotlib" "import matplotlib"
check "jinja2"    "import jinja2"
check "openpyxl"  "import openpyxl"
check "tqdm"      "import tqdm"
check "chemprice" "import chemprice"
check "compound_sourcing package" "import compound_sourcing"

echo "Dependency check complete."