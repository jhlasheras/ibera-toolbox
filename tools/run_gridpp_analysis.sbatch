#!/bin/bash
#SBATCH --job-name=gridpp_analysis
#SBATCH --output=logs/gridpp_%j.out
#SBATCH --error=logs/gridpp_%j.err
#SBATCH --time=08:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G

# ---------------------------------------------------------------------------
# Submit the Titanlib + GridPP analysis pipeline on the HPC.
#
# This wrapper executes:
#
#     scripts/pipeline_titanlib_gridpp.py
#
# using the IBERA micromamba environment and the custom ecCodes
# definitions required for HARMONIE/IBERA products.
#
# Usage examples
# --------------
#
# Single date:
#
#     sbatch run_analysis.sh  --date 2012-02-10  --variable tmax 
#
# Date range:
#
#     sbatch run_analysis.sh  --start-date 2012-01-01 --end-date 2012-12-31 --variable precip
#
# Full year:
#
#     sbatch run_analysis.sh --year 2012 --variable tmin
#
# Supported variables
# -------------------
#
#     tmax    Daily maximum temperature
#     tmin    Daily minimum temperature
#     precip  Daily accumulated precipitation
#
# Outputs
# -------
#
# The pipeline creates one analysis per processed date:
#
#     analysis_gridpp_<variable>_<YYYYMMDD>.nc
#
# together with the intermediate QC and observation files.
#
# Notes
# -----
#
# - The output and inputs directories are defined in config/config_paths.json
# - ecCodes uses the local HARMONIE definitions:
#
#       /perm/pred/harmonie/definitions/
#
# - All command line arguments are passed directly to
#   pipeline_titanlib_gridpp.py.
#
# ---------------------------------------------------------------------------


set -euo pipefail

VARIABLE=$1

cd /pred/pno/python_tools/dev_krig

#source ~/micromamba/etc/profile.d/micromamba.sh
#micromamba activate ibera

export OPENBLAS_NUM_THREADS=${SLURM_CPUS_PER_TASK}
export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK}
export ECCODES_DEFINITION_PATH=/perm/pred/harmonie/definitions/

PYTHON=/lustre/utmp/pno/micromamba/envs/ibera/bin/python

$PYTHON scripts/pipeline_titanlib_gridpp.py "$@"
