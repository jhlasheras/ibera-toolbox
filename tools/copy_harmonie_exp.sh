#!/bin/bash

# ORIG DEST and USER_orig arguments are required. CLIM, CC and OBS are optional
if [ "$#" -lt 3 ]; then
    echo "Use: $0 ORIG DEST USER_orig [CLIM] [CC] [OBS] (default: ORIG)"
    exit 1
fi

ORIG=$1
DEST=$2
USER_orig=$3
CLIM=${4:-"/scratch/$USER_orig/hm_home/$ORIG"}
CC=${5:-"/scratch/$USER_orig/hm_home/$ORIG"}
# OBS=$6 in process...

# Base paths
HM_HOME="$HOME/hm_home"
HM_TEMP="$SCRATCH/hm_home"

# Log file
[ -d $"$HM_HOME/$DEST" ] || mkdir -p "$HM_HOME/$DEST"
HIST_FILE="$HM_HOME/$DEST/history.log"
echo "-- Experiment created on $(date) --" > "$HIST_FILE"

# Check ORIG exists
if [ ! -d "/home/$USER_orig/hm_home/$ORIG" ]; then
    echo "ERROR: orig exp '/home/$USER_orig/hm_home/$ORIG' does not exist." | tee -a "$HIST_FILE"
    exit 1
fi

# Get last date from orig exp
LOG_FILE="/home/$USER_orig/hm_home/$ORIG/progress.log"
if [ -f "$LOG_FILE" ]; then
    DTG=$(grep -oP 'DTG=\d{10}' "$LOG_FILE" | head -1 | cut -d '=' -f2)
    echo "INFO: Continue date: $DTG" | tee -a "$HIST_FILE"
else
    echo "ERROR: '$LOG_FILE' not found" | tee -a "$HIST_FILE"
    exit 1
fi

# Copy experiment
HIST_FILE_ORIG="/home/$USER_orig/hm_home/$ORIG/history.log"
if [ -f "$HIST_FILE_ORIG" ]; then
    mv "$HIST_FILE_ORIG" "${HIST_FILE_ORIG}_orig"
fi
cp -r /home/$USER_orig/hm_home/$ORIG/* "$HM_HOME/$DEST"
if [ -f "${HIST_FILE}_orig" ]; then
    rm "${HIST_FILE}_orig"
fi
if [ $? -eq 0 ]; then
    echo "INFO: experiment '$DEST' copied from experiment '$ORIG' into '$HM_HOME'" | tee -a "$HIST_FILE"
else
    echo "ERROR: Error copying directory '/home/$USER_orig/hm_home/$ORIG'" | tee -a "$HIST_FILE"
    exit 1
fi

# Create SCRATCH directory
[ -d $"$HM_TEMP/$DEST" ] || mkdir -p "$HM_TEMP/$DEST"
echo "INFO: Created directory: '$HM_TEMP/$DEST'" | tee -a "$HIST_FILE"

# create symbolic links for climate and boundaries conditions
ln -s "$CLIM/climate" "$HM_TEMP/$DEST/climate"
ln -s "$CC/ECMWF" "$HM_TEMP/$DEST/ECMWF"
echo -e "INFO: Created symbolic links in '$HM_TEMP/$DEST':\n  climate --> '$CLIM/climate'\n  boundaries --> '$CC/ECMWF'" | tee -a "$HIST_FILE"

# Create archive directories
date_prev=$(date -d "${DTG:0:8} ${DTG:8:2} -1 day" +%Y%m%d%H)
date_end=$DTG
date_iter=$date_prev

while [[ "$date_iter" -le "$date_end" ]]; do
    archive_dir="$HM_TEMP/$DEST/archive/${date_iter:0:4}/${date_iter:4:2}/${date_iter:6:2}/${date_iter:8:2}"
    mkdir -p "$archive_dir"
    echo "INFO: Created directory: $archive_dir" | tee -a "$HIST_FILE"
    date_iter=$(date -d "${date_iter:0:8} ${date_iter:8:2} +3 hours" +%Y%m%d%H)
done

# Copy VARBC files
date_iter=$date_prev
while [[ "$date_iter" -le "$date_end" ]]; do
    src_dir="/scratch/$USER_orig/hm_home/$ORIG/archive/${date_iter:0:4}/${date_iter:4:2}/${date_iter:6:2}/${date_iter:8:2}"
    dest_dir="$HM_TEMP/$DEST/archive/${date_iter:0:4}/${date_iter:4:2}/${date_iter:6:2}/${date_iter:8:2}"
    ecfs_dir="ec:/$USER_orig/harmonie/$ORIG/${date_iter:0:4}/${date_iter:4:2}/${date_iter:6:2}/${date_iter:8:2}"

    if [ -d "$src_dir" ]; then
        if [ -z "$(ls -A "$src_dir" 2>/dev/null)" ]; then
            ecp "$ecfs_dir/VARBC.cycle" "$dest_dir/" 2>/dev/null
            echo "INFO: $ecfs_dir/VARBC.cycle copied in $dest_dir/" | tee -a "$HIST_FILE"
        else
            cp "$src_dir/VARBC.cycle" "$dest_dir/" 2>/dev/null
            echo "INFO: $src_dir/VARBC.cycle copied in $dest_dir/" | tee -a "$HIST_FILE"
        fi
    else
        ecp "$ecfs_dir/VARBC.cycle" "$dest_dir/" 2>/dev/null
        echo "INFO: $ecfs_dir/VARBC.cycle copied in $dest_dir/" | tee -a "$HIST_FILE"
    fi

    date_iter=$(date -d "${date_iter:0:8} ${date_iter:8:2} +3 hours" +%Y%m%d%H)
done

# Copy FG files
date_prev=$(date -d "${DTG:0:8} ${DTG:8:2} -3 hours" +%Y%m%d%H)
src_dir="/scratch/$USER_orig/hm_home/$ORIG/archive/${date_prev:0:4}/${date_prev:4:2}/${date_prev:6:2}/${date_prev:8:2}"
dest_dir="$HM_TEMP/$DEST/archive/${date_prev:0:4}/${date_prev:4:2}/${date_prev:6:2}/${date_prev:8:2}"
ecfs_dir="ec:/$USER_orig/harmonie/$ORIG/${date_prev:0:4}/${date_prev:4:2}/${date_prev:6:2}/${date_prev:8:2}"

if [ -d "$src_dir" ]; then
    if [ -z "$(ls -A "$src_dir" 2>/dev/null)" ]; then
        ecp "$ecfs_dir/ICMSHHARM+0003*" "$dest_dir/" 2>/dev/null
        echo "INFO: $ecfs_dir/ICMSHHARM+0003* copied in $dest_dir/" | tee -a "$HIST_FILE"  
    else
        cp $src_dir/ICMSHHARM+0003* "$dest_dir/" 2>/dev/null
        echo "INFO: $src_dir/ICMSHHARM+0003* copied in $dest_dir/" | tee -a "$HIST_FILE"
    fi
else
    ecp "$ecfs_dir/ICMSHHARM+0003*" "$dest_dir/" 2>/dev/null
    echo "INFO: $ecfs_dir/ICMSHHARM+0003* copied in $dest_dir/" | tee -a "$HIST_FILE" 
fi

echo "Compile with: ./Harmonie continue BUILD=yes"
echo "-- Aditional modifications --" >> "$HIST_FILE"
