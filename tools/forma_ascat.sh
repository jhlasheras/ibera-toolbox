#!/bin/ksh
# Script para generar una petición a la base de datos.
# Al utilizar el ejecutable mandtg, necesitamos correr este script en noreste
# Despues de ejecuta PD para introducir esos bufr en el modelo.

#set -x #v

# Directorio de trabajo
dir_input=/perm/esp9013/Observations/ASCAT_OASWC/ #home/maria/Downloads/Eumetsat_Ascat/OASWC12
dir_output=/perm/esp9013/Observations/ASCAT_OASWC_concat/
dir_mandtg=.   #/home/maria/Harmonie/scr


cd $dir_input

FInicial=2016063000   #2016010200
F_final=2016123100 #2016013121

while [ $FInicial -le $F_final ]
do

# Fecha inicial
FI=`${dir_mandtg}/mandtg $FInicial + -1`

anyoi=`echo $FI | cut -c1-4`
mesi=`echo $FI | cut -c5,6`
diai=`echo $FI | cut -c7,8`
horai=`echo $FI | cut -c9,10`

anyon=`echo $FInicial | cut -c1-4`
mesn=`echo $FInicial | cut -c5,6`
dian=`echo $FInicial | cut -c7,8`
horan=`echo $FInicial | cut -c9,10`
# Se concatenan los ficheros de ese corte horario

  cat  ${dir_input}OASWC12_*${anyoi}${mesi}${diai}_${horai}*.bufr ${dir_input}OASWC12_*${anyon}${mesn}${dian}_${horan}*.bufr >>  ${dir_output}ascat_${FInicial}.bufr

 if [ ! -s ascat_${FInicial}.bufr ]; then
    echo ascat_${FInicial}.bufr es cero
    Fnew=`$dir_mandtg/mandtg $FInicial + -3`
    cp ${dir_output}ascat_${Fnew}.bufr  ${dir_output}ascat_${FInicial}.bufr
 fi

FInicial=`$dir_mandtg/mandtg $FInicial + 3`

done 
