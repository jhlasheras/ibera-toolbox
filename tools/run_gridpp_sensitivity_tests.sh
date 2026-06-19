#!/bin/bash
#SBATCH --job-name=gridpp_sens
#SBATCH --output=logs/gridpp_%A_%a.out
#SBATCH --error=logs/gridpp_%A_%a.err
#SBATCH --time=04:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-44%20

# =========================================================
# SLURM script to run GridPP sensitivity experiments
# using a job array.
#
# The script explores combinations of:
#   - Lx    : horizontal scale
#   - Ly    : vertical scale
#   - ratio : anisotropy ratio
#
# Supported variables:
#   tmax | tmin | precip
#
# Dependence options:
#   indep | noindep
#
# Structure options:
#   Barnes | Toar
#
# Usage:
#   sbatch tools/run_sensitivity_test.sh [VARIABLE] [DEPEND] [STRUCTURE]
#
# Examples:
#   sbatch tools/run_sensitivity_test.sh tmax indep Barnes
#   sbatch tools/run_sensitivity_test.sh precip noindep Toar
#
# Default values:
#   VARIABLE  = tmax
#   DEPEND    = indep
#   STRUCTURE = Barnes
#
# Log files:
#   logs/gridpp_<jobid>_<arrayid>.out
#   logs/gridpp_<jobid>_<arrayid>.err
# =========================================================


SCRIPT_DIR=$(pwd)
#REPO_ROOT=$(cd "$SCRIPT_DIR/.." && pwd)
REPO_ROOT="$SLURM_SUBMIT_DIR"
CONFIG_PATHS=${CONFIG_PATHS:-$REPO_ROOT/config/config_paths.json}

echo "SCRIPT_DIR=$SCRIPT_DIR"
echo "REPO_ROOT=$REPO_ROOT"
echo "CONFIG_PATHS=$CONFIG_PATHS"


mkdir -p "$REPO_ROOT/logs"

module purge
module load conda/24.11.3-2

# Activar conda correctamente
source activate ibera

LXS=(10000 15000 20000)
LYS=(200 400 600 800 1000)
RATIOS=(0.2 0.4 0.6)

N_LX=${#LXS[@]}
N_LY=${#LYS[@]}
N_RATIO=${#RATIOS[@]}

IDX=${SLURM_ARRAY_TASK_ID}

i_lx=$(( IDX / (N_LY * N_RATIO) ))
rem=$(( IDX % (N_LY * N_RATIO) ))
i_ly=$(( rem / N_RATIO ))
i_ratio=$(( rem % N_RATIO ))

LX=${LXS[$i_lx]}
LY=${LYS[$i_ly]}
RATIO=${RATIOS[$i_ratio]}

VARIABLE=${1:-${VARIABLE:-tmax}}
DEPEND=${2:-${DEPEND:-indep}}
STRUCTURE=${3:-${STRUCTURE:-Barnes}}

if [ "$VARIABLE" != "tmax" ] && [ "$VARIABLE" != "precip" ]  && [ "$VARIABLE" != "precip3" ]  && [ "$VARIABLE" != "tmin" ]; then
  echo "ERROR: VARIABLE must be 'tmax' or 'tmin' or 'precip' (got '$VARIABLE')" >&2
  exit 2
fi

BG_DIR=$VARIABLE
if [ "$VARIABLE" = "precip" ]; then
  BG_DIR=ppt0606
elif [ "$VARIABLE" = "precip3" ]; then
  BG_DIR=ppt0606a3
fi

if [ -z "${PATH_FG:-}" ]; then
  PATH_FG=$(python -c 'import copy, json, socket, sys; from pathlib import Path; p=Path(sys.argv[1]); cfg=json.load(open(p)); host=socket.gethostname().lower(); ov=p.with_name(f"{p.stem}_ecmwf{p.suffix}");
if not any(name in host for name in ("lgn", "noreste")) and ov.exists():
    override=json.load(open(ov))
    def deep_update(base, extra):
        for key, value in extra.items():
            if isinstance(value, dict) and isinstance(base.get(key), dict):
                deep_update(base[key], value)
            else:
                base[key]=value
        return base
    cfg=deep_update(copy.deepcopy(cfg), override)
print(str(Path(cfg["gridpp"]["first_guess"]) / sys.argv[2]))' "$CONFIG_PATHS" "$BG_DIR")
fi

if [ "$DEPEND" != "indep" ] && [ "$DEPEND" != "noindep" ]; then
  echo "ERROR: DEPEND must be 'indep' or 'noindep' (got '$DEPEND')" >&2
  exit 2
fi

if [ "$STRUCTURE" != "Barnes" ] && [ "$STRUCTURE" != "Toar" ]; then
  echo "ERROR: STRUCTURE must be 'Barnes' or 'Toar' (got '$STRUCTURE')" >&2
  exit 2
fi

echo "Running variable=$VARIABLE depend=$DEPEND structure=$STRUCTURE Lx=$LX Ly=$LY ratio=$RATIO path_fg=$PATH_FG"

cd "$REPO_ROOT"
export PYTHONPATH="$REPO_ROOT:${PYTHONPATH:-}"

python scripts/run_sensitivity_test.py \
  --Lx $LX \
  --Ly $LY \
  --ratio $RATIO \
  --variable $VARIABLE \
  --start 2012-01-01 \
  --end 2012-06-30 \
  --path-fg "$PATH_FG" \
  --depend "$DEPEND" \
  --outdir "./experiments/gridpp_scores_${VARIABLE}_${DEPEND}" \
  --structure "$STRUCTURE" \
  --config-paths "$CONFIG_PATHS"

