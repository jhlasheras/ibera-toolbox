#!/bin/bash
# set -x
# 
#  Script 
#  indata YYYY_first MM_first YYYY_last MM_last
#

echo ""
echo "  Script to get weekly gnss tro data, process these into 3-hourly files and then upload these to ecfs as monthly tarballs."

if [ $# -eq 0 ] ; then
	echo "  Note: No arguments supplied. Will default to running previous month."
fi

if [ $# -gt 0 ] && ! [ "$1" -eq "$1" ] 2>/dev/null; then
	echo "  Usage: ./make_gnss_ztd_files.sh [YYYY_start MM_start] [YYYY_end MM_end] [path_to_store]"
	echo "  Example: ./make_gnss_ztd_files.sh 2021 01 2022 12 $HPCPERM/GNSS/data/"
	echo "  Note: All arguments will default to YYYY/MM of previous month. So running wo args will process prev month."
	exit
fi

prev_mon_yr=$(date --date="$(date +%Y-%m-15) -1 month" -u +"%Y")
prev_mon_mon=$(date --date="$(date +%Y-%m-15) -1 month" -u +"%m")

first_year=${1-"$prev_mon_yr"}
first_mon=${2-"$prev_mon_mon"}
last_year=${3-"$prev_mon_yr"}
last_mon=${4-"$prev_mon_mon"}
data_path=${5-"$HPCPERM/GNSS"}

if [ ! -d "$data_path" ]; then
    mkdir -p "$data_path"
fi

if [ ${#first_mon} -eq 1 ] ; then
	first_mon="0$first_mon"
fi

if [ ${#last_mon} -eq 1 ] ; then
	last_mon="0$last_mon"
fi

echo ""
echo "  first_year: " $first_year
echo "  first_mon: " $first_mon
echo "  last_year: " $last_year
echo "  last_mon: " $last_mon
echo ""

gps_start_sec=$(date -d '19800106' +%s);
first_date_sec=$(date -d ${first_year}${first_mon}'01' +%s)
first_diff_sec=$((first_date_sec-gps_start_sec))
first_gps_week=$((first_diff_sec/(7*24*60*60)))

last_date_sec=$(date -d ${last_year}${last_mon}'01 + 1 month - 1 day' +%s)
last_diff_sec=$((last_date_sec-gps_start_sec))
last_gps_week=$((last_diff_sec/(7*24*60*60)))


gpsweek_first=$1
gpsweek_last=$2
echo "  gpsweek_first:" $first_gps_week
echo "  gpsweek_last:" $last_gps_week


## RUN the actual scripts

echo "Now running get_process.sh to download the GPS tro-files and write 3-hrly files into the GPS dir."
./get_process.sh $first_gps_week $last_gps_week $first_year $last_year $data_path >oogetp 2>&1

echo "Now running Get_old_merge.sh to merge with prev GPS file from ecfs + make monthly tarballs that are saved in the GPS_MM dir."
./Get_old_merge.sh $first_year $last_year $first_mon $last_mon $data_path > ooG 2>&1

echo "Now running gps_to_obsoul.py to process GPS data into obsoul format"
cd ../../ # repo level
PYTHONPATH=src python3 scripts/gps_to_obsoul.py $data_path "$first_year$first_mon" "$last_year$last_mon"

exit
