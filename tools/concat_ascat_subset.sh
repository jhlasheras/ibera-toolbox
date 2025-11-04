#!/bin/ksh

#######################################################################################
#
#  Concatenates for a selected year all Scatterometer files for eeach
#  assimilation cycle from original files previously subset to a given boundary box.

#
######################################################################################3

YEAR=$1
# Directorios
dir_input=/MASIVO/pno/Observations/ASCAT_subset/${YEAR}/
dir_output=/MASIVO/pno/Observations/ASCAT_concat_sset/
dir_mandtg=/home/spred/pno/python_tools/ibera/tools/

cd $dir_input

FInicial=${YEAR}010100
F_final=${YEAR}123121

# Log de uso de ficheros madre
log_use_files=${dir_output}/log_use_files_${YEAR}.txt
> $log_use_files

while [ $FInicial -le $F_final ]
do
  # Fecha -1 paso
  FI=`${dir_mandtg}/mandtg $FInicial + -1`

  anyoi=`echo $FI | cut -c1-4`
  mesi=`echo $FI | cut -c5,6`
  diai=`echo $FI | cut -c7,8`
  horai=`echo $FI | cut -c9,10`

  anyon=`echo $FInicial | cut -c1-4`
  mesn=`echo $FInicial | cut -c5,6`
  dian=`echo $FInicial | cut -c7,8`
  horan=`echo $FInicial | cut -c9,10`

  # Crear carpeta por año si no existe
  mkdir -p ${dir_output}/${anyon}
  output_file=${dir_output}/${anyon}/ob${FInicial}
  > $output_file

  # Concatenar ficheros madre
  for f in ${dir_input}*${anyoi}${mesi}${diai}_${horai}*.bufr ${dir_input}*${anyon}${mesn}${dian}_${horan}*.bufr
  do
    if [ -f "$f" ]; then
      cat "$f" >> "$output_file"
      echo "$(basename "$f") -> ob${FInicial}" >> $log_use_files
    fi
  done

  # Si está vacío, copiar fichero anterior
  if [ ! -s "$output_file" ]; then
    echo "$output_file es cero"
    Fnew=$("$dir_mandtg/mandtg" "$FInicial" + -3)
    anyo_new=$(echo "$Fnew" | cut -c1-4)
    cp "${dir_output}/${anyo_new}/ob${Fnew}" "$output_file"
  fi


  # Avanza 3 horas
  FInicial=`$dir_mandtg/mandtg $FInicial + 3`
done


# Comprimir por mes y eliminar los ob<fecha> (solo el año pedido)
cd "${dir_output}/${YEAR}" || { echo "No existe ${dir_output}/${YEAR}"; exit 1; }

# Detecta meses presentes en obYYYYMMDDHH (evita .tar usando [0-9]*)
meses=$(ls ob*[0-9]* 2>/dev/null | cut -c3-8 | sort -u)
[ -z "$meses" ] && { echo "No hay ob* para empaquetar en ${YEAR}"; exit 0; }

for mes in $meses; do
  # Expande SOLO los ob<mes><fecha...> (no .tar)
  set -- ob${mes}[0-9]*
  # Si no hay coincidencias reales, salta
  [ "$1" = "ob${mes}[0-9]*" ] && continue

  # (Opcional) no sobreescribir tars ya existentes:
  # [ -f "ob${mes}.tar" ] && echo "Salto ob${mes}.tar (ya existe)" && continue

  # Crear tar de forma atómica y borrar solo las fuentes
  tar -cf "ob${mes}.tar.tmp" "$@"
  mv -f "ob${mes}.tar.tmp" "ob${mes}.tar"
  rm -f "$@"
done






