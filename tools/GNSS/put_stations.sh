#!/bin/bash
# set -x
# 
#  Script to create directories before station data can be written
#  indata gpsweek nnnn
#
gpsweek=$1
cat Indata/$gpsweek/${gpsweek}.stat_list | awk '{ print $1 }' >EUR_stat
echo " Go through all station names and see if directory needs to be created"
for station in $( cat EUR_stat )
do
echo $station
[ -d Stat_data/${station} ] || { echo "New station" $station ; mkdir Stat_data/${station} ;} 
done

exit

