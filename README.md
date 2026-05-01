# compound-sourcing

Analog discovery and vendor assessment for drug discovery pipelines.

Expands chemical space around promising hits (similarity / pharmacophore / shape) and evaluates commercial availability via vendor APIs (MolPort, ChemSpace, Mcule, Enamine).

## Installation

```bash
conda env create -f environment.yaml
conda activate compound_sourcing_env
pip install -e .
```

Verify dependencies:

```bash
bash check_dependencies.sh
```

## Usage

### 1. Create a campaign

```bash
cp -r 04_data/campaigns/example_campaign 04_data/campaigns/my_campaign
# edit 04_data/campaigns/my_campaign/campaign_config.yaml
# place input hits at 04_data/campaigns/my_campaign/reference_hits/top_hits.csv
```

### 2. Run the pipeline

```bash
bash run_pipeline.sh my_campaign                  # full pipeline (16 modules)
bash run_pipeline.sh my_campaign discovery        # modules 00-01 only
bash run_pipeline.sh my_campaign vendors          # module 02 only
bash run_pipeline.sh my_campaign analysis         # module 03 only
bash run_pipeline.sh my_campaign all 01a 01d      # custom range
```

### 3. Run an individual module

```bash
python 02_scripts/01d_analog_discovery.py \
    --config 03_configs/01d_analog_discovery.yaml \
    --campaign 04_data/campaigns/my_campaign/campaign_config.yaml
```

## Layout

```
01_src/compound_sourcing/   # core library (importable)
02_scripts/                 # CLI entry points (argparse + YAML)
03_configs/                 # per-module algorithmic parameters
04_data/campaigns/          # input data, one folder per campaign
05_results/                 # outputs, mirrored by campaign / module
tests/                      # pytest suite
```

## Modules

| Stage | Code | Purpose |
| --- | --- | --- |
| Prep | 00a–00c | Parse hits, set up databases, prep references |
| Similarity | 01a–01d | Pharmacophore, shape, fingerprint, consolidated analogs |
| Vendors | 02a–02e | MolPort, ChemSpace, Mcule, Enamine, consolidated assessment |
| Analysis | 03a–03d | Ranking, clustering, visualization, reporting |

## Status

Alpha. Module skeletons are in place; algorithmic logic is being filled in module by module.