#!/bin/bash

# Initialize variables
ORIG=""
DEST=""
USER_orig=""
CLIM=""
CC=""
OBS=""
DTG=""

# Show help
usage() {
    echo "Use: $0 -o ORIG -d DEST -u USER_orig [-c CLIM] [-b CC] [-s OBS] [-f DTG]"
    exit 1
}

# Parsing arguments
while getopts ":o:d:u:c:b:s:f:" opt; do
  case ${opt} in
    o ) ORIG=$OPTARG ;;
    d ) DEST=$OPTARG ;;
    u ) USER_orig=$OPTARG ;;
    c ) CLIM=$OPTARG ;;
    b ) CC=$OPTARG ;;
    s ) OBS=$OPTARG ;;
    f ) DTG=$OPTARG ;;
    \? )
      echo "ERROR: Invalid option: -$OPTARG" >&2
      usage
      ;;
    : )
      echo "ERROR: Option -$OPTARG requires and argument." >&2
      usage
      ;;
  esac
done

# Validate mandatory arguments
if [ -z "$ORIG" ] || [ -z "$DEST" ] || [ -z "$USER_orig" ]; then
    echo "ERROR: Need to specify -o ORIG -d DEST -u USER_orig"
    usage
fi

# Default values 
CLIM=${CLIM:-"/scratch/$USER_orig/hm_home/$ORIG"}
CC=${CC:-"/scratch/$USER_orig/hm_home/$ORIG"}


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

# If DTG is not defined get last date from orig exp
if [ -z "$DTG" ]; then
    LOG_FILE="$ORIG_HOME/progress.log"
    if [ -f "$LOG_FILE" ]; then
        DTG=$(grep -oP 'DTG=\d{10}' "$LOG_FILE" | head -1 | cut -d '=' -f2)
        echo "INFO: DTG extraído del log: $DTG" | tee -a "$HIST_FILE"
    else
        echo "ERROR: '$LOG_FILE' not found or given with -f" | tee -a "$HIST_FILE"
        exit 1
    fi
else
    echo "INFO: DTG given: $DTG" | tee -a "$HIST_FILE"

    # Modify original logs with new DTG
    sed -i "s/DTG=[0-9]\{10\}/DTG=$DTG/" "$ORIG_HOME/progress.log" 2>/dev/null
    sed -i "s/DTGPP=[0-9]\{10\}/DTGPP=$DTG/" "$ORIG_HOME/progressPP.log" 2>/dev/null
    sed -i "s/DTGMCI=[0-9]\{10\}/DTGMCI=$DTG/" "$ORIG_HOME/progressMCI.log" 2>/dev/null
    echo "INFO: DTG updated in log files from original experiment." | tee -a "$HIST_FILE"
fi

# Replace ECF_HOST in Env_system if USER in list
users_ecfg=("esp9013" "esp0754")
ENV_FILE="$ORIG_HOME/Env_system"

if [[ " ${users_ecfg[*]} " =~ " ${USER_orig} " && -f "$ENV_FILE" ]]; then
    sed -i "s/ecflow-gen-${USER_orig}-001/ecfg-${USER_orig}-1/g" "$ENV_FILE"
    echo "INFO: Reemplazado 'ecflow-gen-${USER_orig}-001' por 'ecfg-${USER_orig}-1' en Env_system" | tee -a "$HIST_FILE"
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
