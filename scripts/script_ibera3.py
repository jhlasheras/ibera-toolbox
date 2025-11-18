#!/bin/bash
# Configuración
SCRIPT_PYTHON="std_calc_ccma_ibera3.py"
LOG_FILE="/MASIVO/pn36/fg_dep_analysis/IBERA3/cron_$(date +\%Y\%m\%d).log"

echo "=== EJECUCIÓN: $(date) ===" >> $LOG_FILE
python3 $SCRIPT_PYTHON --max_archivos 50 >> $LOG_FILE 2>&1
echo "=== FINALIZADO: $(date) ===" >> $LOG_FILE
