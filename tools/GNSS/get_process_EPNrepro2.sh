#!/bin/bash
 set -x
# 
#  Script 
#  indata gpsweek_first gpsweek_last first_year last_year download_dir
#

gpsweek_first=$1
gpsweek_last=$2
first_year=$3
last_year=$4
download_dir=$5

echo "  get gnss tro data for one week at a time and process  "
echo "  gpsweek_first ",$1
echo "  gpsweek_last ",$2
echo "  first_year ",$3
echo "  last_year ",$4

url="https://igs.bkg.bund.de/root_ftp/EPNrepro2/products/"
echo $url

code_dir=$(pwd)
cd $download_dir
[ -d Indata ] || { echo "New run" ; mkdir Indata ;}
[ -d Stat_data ] || { echo "New run" ; mkdir Stat_data ;}
rm -rf Stat_data/*
[ -d SMHI ] || { echo "New run" ; mkdir SMHI ;}
rm -rf SMHI/*
[ -d GPS ] || { echo "New run" ; mkdir GPS ;}
rm -rf GPS/*
[ -d GPS_copy ] || { echo "New run" ; mkdir GPS_copy ;}
rm -rf GPS_copy/*
[ -d GPS_MM ] || { echo "New run" ; mkdir GPS_MM ;}
#rm -rf GPS_MM/*

for gpsweekint in ` seq $gpsweek_first $gpsweek_last `
do
gpsweek=$(printf "%04d" $gpsweekint)
echo $gpsweek
#export gpsweek

[ -d Indata/${gpsweek} ] || { echo "New week" $gpsweek ; mkdir Indata/${gpsweek} ;}
wget ${url}${gpsweek}/eu0${gpsweek}7.tro.Z

if [ -f eu0${gpsweek}7.tro.Z ]; then
	gzip -d eu0${gpsweek}7.tro.Z
	mv eu0${gpsweek}7.tro Indata/${gpsweek}
else 
	python3 ${code_dir}/strip_tro_files.py 'download' ${gpsweek} ${gpsweek}
	python3 ${code_dir}/strip_tro_files.py 'conv' ./Trofiles/not_conv_eur${gpsweek}7.tro ${gpsweek}
fi	

#   Read station list and construct list
${code_dir}/Read_conv_EPNrepro2.a $gpsweek 1
#   Create directories if needed
${code_dir}/put_stations.sh $gpsweek
#   Read tropospheric solution and convert to station format 
${code_dir}/Read_conv_EPNrepro2.a $gpsweek 2

done

# merge the gpsweek data to one file and remove 2014 data (only data from 2015 onwards)
# copy the EUREF station.dat.txt files and run the below only ONCE! otherwise remove the R2...

EPN=false
# only if all data from 1997 or 2000 to be processed, not needed for incremental updates

#if [ $EPN = true ]
#then

 for station in ` ls Stat_data `
 do 
  echo $station
  cat Stat_data/$station/????.tro | sed -e /2014\ 12\ [2][2-9]/d -e /2014\ 12\ 30/d >Stat_data/$station/Allweeks.tro      

  [ $EPN = true ] && cp ../EPN/SHMI/R2_EUR-${station}.dat.txt SMHI/R2_EUR-${station}.dat.txt
  cat Stat_data/$station/Allweeks.tro >>SMHI/R2_EUR-${station}.dat.txt
  [ $EPN = false ] && rm Stat_data/$station/????.tro

 done

#fi

# Finally run Read_file to read all the merged station data to produce 3 hourly files

 #   first year and last year for the whole data set : 1997 2019
cat <<EOD >inlist
t f
$first_year $last_year 
1 12
1 31
00 23
EOD
cp "$code_dir/sites_R2_EUR.txt" .
${code_dir}/Read_sta_EPNrepro2_wfiles_diag.a <inlist 

# append processing center in white list
python3 ${code_dir}/../../scripts/add_proccenter_whitelist.py

exit

