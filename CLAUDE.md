# Project guidance for Claude

## Working style
- **Autonomous mode.** Do not pause to ask clarifying questions or wait for approval between phases. Pick reasonable defaults from the spec / existing pattern and keep going. Note assumptions briefly in passing.
- Still confirm before destructive or externally-visible actions (force-push, deleting work, sending messages).

## Repo conventions (mirrors `molecular_docking`)
- `01_src/compound_sourcing/` — core library, importable, no CLI.
- `02_scripts/` — CLI entry points; pattern is `argparse(--config, --campaign)` → load YAMLs → instantiate core class → write to `05_results/{campaign_id}/{module_code}_{slug}/`.
- `03_configs/` — one YAML per module, named `{module_code}_{slug}.yaml`.
- `04_data/campaigns/{campaign_id}/` — input; `campaign_config.yaml` is source of truth.
- `05_results/{campaign_id}/{module_code}_{slug}/` — outputs.
- Module codes: `00a..00c` (prep), `01a..01d` (similarity), `02a..02e` (vendors), `03a..03d` (analysis).
- Always run scripts from project root.

## Pipeline runner
`bash run_pipeline.sh <campaign> [all|discovery|vendors|analysis] [start_module] [stop_module]`