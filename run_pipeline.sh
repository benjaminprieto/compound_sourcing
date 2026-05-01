#!/bin/bash
# Compound Sourcing Pipeline Runner
# Usage: ./run_pipeline.sh <campaign> [all|api|local|discovery|vendors|analysis] [start_module] [stop_module]
#
# Default mode is 'all' = API-first (00a, 00c, 01e, 01d, 02, 03). The local
# DB methods (00b, 01a, 01b, 01c) are still available — pass 'local' or
# 'discovery' to use them.

set -euo pipefail

CAMPAIGN_NAME="${1:-}"
MODULE_RANGE="${2:-all}"
START_MODULE="${3:-}"
STOP_MODULE="${4:-}"

if [ -z "$CAMPAIGN_NAME" ]; then
    cat <<'USAGE'
Usage: $0 <campaign_name> [all|discovery|vendors|analysis] [start_module] [stop_module]
Examples:
  $0 my_xylt1_campaign                    # Run full pipeline
  $0 my_xylt1_campaign discovery          # Run modules 00-01 only
  $0 my_xylt1_campaign vendors            # Run module 02 only
  $0 my_xylt1_campaign analysis           # Run module 03 only
  $0 my_xylt1_campaign all 01a 01d        # Run from 01a to 01d
USAGE
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

CAMPAIGN_DIR="04_data/campaigns/${CAMPAIGN_NAME}"
if [ ! -d "$CAMPAIGN_DIR" ]; then
    echo "Error: Campaign directory $CAMPAIGN_DIR not found"
    exit 1
fi

CAMPAIGN_CONFIG="${CAMPAIGN_DIR}/campaign_config.yaml"
if [ ! -f "$CAMPAIGN_CONFIG" ]; then
    echo "Error: Campaign config $CAMPAIGN_CONFIG not found"
    exit 1
fi

# Activate conda env if available
if command -v conda &> /dev/null; then
    # shellcheck disable=SC1091
    source "$(conda info --base)/etc/profile.d/conda.sh"
    conda activate compound_sourcing_env 2>/dev/null || \
        echo "Warning: conda env 'compound_sourcing_env' not active; using current Python"
fi

# Module sequences
LOCAL_DISCOVERY="00a 00b 00c 01a 01b 01c 01d"
API_DISCOVERY="00a 00c 01e 01d"
VENDORS="02a 02b 02c 02d 02e"
ANALYSIS="03a 03b 03c 03d"
ALL_LIST="00a 00b 00c 01a 01b 01c 01d 01e 02a 02b 02c 02d 02e 03a 03b 03c 03d"

# Default 'all' is API-first; pass 'local' to use the local-DB modules instead.
case "$MODULE_RANGE" in
    api)       RANGE_MODULES="$API_DISCOVERY $VENDORS $ANALYSIS" ;;
    local)     RANGE_MODULES="$LOCAL_DISCOVERY $VENDORS $ANALYSIS" ;;
    discovery) RANGE_MODULES="$LOCAL_DISCOVERY" ;;
    vendors)   RANGE_MODULES="$VENDORS" ;;
    analysis)  RANGE_MODULES="$ANALYSIS" ;;
    all)       RANGE_MODULES="$API_DISCOVERY $VENDORS $ANALYSIS" ;;
    *) echo "Error: Invalid range '$MODULE_RANGE' (use: all|api|local|discovery|vendors|analysis)"; exit 1 ;;
esac

# Custom start/stop slicing (uses the canonical ordering of all modules)
if [ -n "$START_MODULE" ] && [ -n "$STOP_MODULE" ]; then
    SELECTED=""
    STARTED=false
    STOPPED=false
    for m in $ALL_LIST; do
        [ "$m" = "$START_MODULE" ] && STARTED=true
        [ "$STARTED" = true ] && SELECTED="$SELECTED $m"
        if [ "$m" = "$STOP_MODULE" ]; then
            STOPPED=true
            break
        fi
    done
    if [ "$STARTED" != true ] || [ "$STOPPED" != true ]; then
        echo "Error: Invalid module range $START_MODULE to $STOP_MODULE"
        exit 1
    fi
    RANGE_MODULES="$SELECTED"
fi

declare -A SCRIPT_OF=(
    [00a]="00a_hit_parser"
    [00b]="00b_database_setup"
    [00c]="00c_reference_prep"
    [01a]="01a_pharmacophore_search"
    [01b]="01b_shape_similarity"
    [01c]="01c_fingerprint_search"
    [01d]="01d_analog_discovery"
    [01e]="01e_api_similarity"
    [02a]="02a_molport_check"
    [02b]="02b_chemspace_check"
    [02c]="02c_mcule_check"
    [02d]="02d_enamine_check"
    [02e]="02e_vendor_assessment"
    [03a]="03a_analog_ranking"
    [03b]="03b_clustering"
    [03c]="03c_visualization"
    [03d]="03d_reporting"
)

echo "Running compound sourcing pipeline for campaign: $CAMPAIGN_NAME"
echo "Module range: $MODULE_RANGE"
echo "Modules to run:$RANGE_MODULES"
echo

for MODULE in $RANGE_MODULES; do
    SCRIPT="${SCRIPT_OF[$MODULE]:-}"
    if [ -z "$SCRIPT" ]; then
        echo "Error: Unknown module $MODULE"
        exit 1
    fi
    echo "=== Running module $MODULE ($SCRIPT) ==="
    python "02_scripts/${SCRIPT}.py" \
        --config "03_configs/${SCRIPT}.yaml" \
        --campaign "$CAMPAIGN_CONFIG"
    echo "Module $MODULE completed"
    echo
done

echo "Pipeline completed successfully for campaign: $CAMPAIGN_NAME"