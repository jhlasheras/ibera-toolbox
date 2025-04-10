#!/bin/bash
 set -x
 set -e

# Script to get the already existing GNSS data and merge (cat) with the new ones
# There are monthly files on ecfs and the procesissing (this processing) is for whole years
#  or even if only part of it 
#   The first month with new data has also some days with old data. The last day of the GPSWeek of the old data 
# has data up to midnight of the last day. The new data has observations from midnight and hence, for the 00 cycle
# the two have to be merged.
# Furthermore, since only whole months are stored, the old data for the early days need to be merged with the new data 
# for the last days of the month. It is simply done with a cat even if only one of the date files exist in old and new.
# 
#  indata year_first year_last               ( e.g. 2019 2019 )
#         month_first month_last  TWO digits ( 01, 02 ...... 12 ) ( e.g. 03 09 )
#  
#
year_first=$1
year_last=$2
month_first=$3
month_last=$4
DATAPATH=$5

#  input and output directories


#DATAPATH=`pwd`
#DATAPATH=$SCRATCH/GNSS/EUR 
Indata=$DATAPATH/GPS_copy
Outdata=$DATAPATH/GPS_MM

YYYY=$year_first
MM=$month_first

[ -d $Indata ] || { echo "New run" ; mkdir $Indata ;}
[ -d $Outdata ] || { echo "New run" ; mkdir $Outdata ;}

# remove so clean directory so you don't accumulate 
[ -f ${DATAPATH}/GPS_copy/GPS* ] && rm ${DATAPATH}/GPS_copy/GPS*

# commented this due to new month -> no file on ecfs.
# Should maybe try to dld prev month from ecfs here instead? br Ludde
# [ ! -s ${DATAPATH}/GPS_${YYYY}${MM}.tar.gz ] &&  ecp ec:/smoz/Observations/GPS_MM/$YYYY/GPS_${YYYY}${MM}.tar.gz ${DATAPATH}
# tar xzvf ${DATAPATH}/GPS_${YYYY}${MM}.tar.gz -C ${DATAPATH}/GPS_copy 

# remove empty files before the period and after
find ${DATAPATH}/GPS/GPS* -empty -delete

# cd $Indata

# cat all the new data
# cd GPS
pwd
for gpsfile in ${DATAPATH}/GPS/GPS*
 do
# echo $gpsfile
gpsbase=`basename $gpsfile`
# echo  $gpsbase
cat ${DATAPATH}/GPS/$gpsbase >>${DATAPATH}/GPS_copy/$gpsbase
done
cd ..

# Create monthly tar files. Have to be in the directory

cd ${DATAPATH}/GPS_copy
pwd

for year in ` seq $year_first $year_last `
do
echo $year
[ -d $Outdata/${year} ] || { echo "New week" $year ; mkdir $Outdata/${year} ;}

# tar all files for one month into one tar file but skip if no files available
for mon in `seq 1 9`
do
month=0${mon}
echo $month
if [ $month -ge $month_first -a $month -le $month_last ]
then
#{ tar cvfz $Outdata/${year}/GPS_${year}${month}.tar.gz GPS${year}${month}* ; chgrp hirald $Outdata/${year}/GPS_${year}${month}.tar.gz ; } || { rm $Outdata/${year}/GPS_${year}${month}.tar.gz ; }
{ tar cvfz $Outdata/${year}/GPS_${year}${month}.tar.gz GPS${year}${month}* ; } || { rm $Outdata/${year}/GPS_${year}${month}.tar.gz ; }
fi
done
for mon in `seq 10 12`
do
month=${mon}
echo $month
if [ $month -ge $month_first -a $month -le $month_last ]
then
#{ tar cvfz $Outdata/${year}/GPS_${year}${month}.tar.gz GPS${year}${month}* ; chgrp hirald $Outdata/${year}/GPS_${year}${month}.tar.gz ; } || { rm $Outdata/${year}/GPS_${year}${month}.tar.gz ; }
{ tar cvfz $Outdata/${year}/GPS_${year}${month}.tar.gz GPS${year}${month}* ; } || { rm $Outdata/${year}/GPS_${year}${month}.tar.gz ; }
fi
done

done


exit

