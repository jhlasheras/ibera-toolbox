#!/bin/bash
#SBATCH --job-name=boundary_%a
#SBATCH --output=/home/esp9013/logs/log_%A_%a.out
#SBATCH --error=/home/esp9013/logs/log_%A_%a.err
#SBATCH --time=02:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --array=0-23   # Esto es el array de 24 jobs, uno por cada hora

# -----------------------------
# Argumentos
DATESTR=$1  # se lo das al llamar: bash run_boundaries.sh 20160301
HH=$(printf "%02d" ${SLURM_ARRAY_TASK_ID})  # SLURM te da 0 a 23
# -----------------------------

module load conda
conda activate ovt

echo "==============================="
echo "⏰ START date=${DATESTR} hour=${HH} at $(date)   (TaskID=${SLURM_ARRAY_TASK_ID})"
echo "==============================="

# ---- medida de tiempo ----
start_time=$(date +%s)

python ../scripts/download_era5_boundaries.py ${DATESTR} ${HH}

end_time=$(date +%s)
elapsed=$((end_time - start_time))
elapsed_min=$((elapsed / 60))
elapsed_sec=$((elapsed % 60))

echo "==============================="
echo "✅ Finished date=${DATESTR} hour=${HH} at $(date)"
echo "⏱️ Total time: ${elapsed_min} minutes and ${elapsed_sec} seconds"
echo "==============================="

