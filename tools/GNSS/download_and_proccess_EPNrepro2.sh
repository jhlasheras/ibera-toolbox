#!/bin/bash
# set -x
# 
#  Script 
#  indata data_store
#

echo ""
echo "  Script to get weekly gnss tro data, process these into 3-hourly files and store these as monthly tarballs."

if [ $# -eq 0 ] ; then
	echo "  Note: No arguments supplied. Will default to running previous month."
fi

if [ $# -gt 1 ] 2>/dev/null; then
	echo "  Usage: ./download_and_proccess_EPNrepro2.sh [path_to_store]"
	echo "  Example: ./download_and_proccess_EPNrepro2.sh $HPCPERM/GNSS/data/"
	exit
fi

first_year="1996"
first_mon="01"
last_year="2014"
last_mon="12"
data_path=${1-"$HPCPERM/GNSS"}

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
./get_process_EPNrepro2.sh $first_gps_week $last_gps_week $first_year $last_year $data_path >oogetp 2>&1

echo "Now running Get_old_merge.sh to merge with prev GPS file from ecfs + make monthly tarballs that are saved in the GPS_MM dir."
./Get_old_merge.sh $first_year $last_year $first_mon $last_mon $data_path > ooG 2>&1

echo "Now running gps_to_obsoul.py to process GPS data into obsoul format"
cd ../../ # repo level
python -m scripts.gps_to_obsoul $data_path "$first_year$first_mon" "$last_year$last_mon"

exit
