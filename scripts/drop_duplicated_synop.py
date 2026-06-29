"""
Programa que realiza un analisis de las estaciones potencialmente duplicadas
de un archivo BUFR y realiza un filtrado de las mismas para crear un nuevo
BUFR

Se establecen los siguientes filtros de manera iterativa:
1) test de duplicidad: se suprimen aquellos registros que contienen
    exactamente la misma información que uno ya contenido.
2) agrupación por localización parecida: se persiguen aquellos
    registros que presentan las mismas coordenadas latitud y longitud cuando
    son truncados al segundo decimal. Verificamos si los registros son
    complementarios, i.e., no presentan valores en las mismas variables que
    que serán asimiladas. Dos casos:
    2.1) SÍ son complementarios. Nos quedamos con todos los registros.
    2.2) NO son complementarios. Verificamos si los registros contienen
        información redundante, i.e., la información común que proporcionan
        ambas estaciones tienen valores idénticos. Dos casos:
        2.2.1) SÍ son redundantes. Nos quedamos con la estación que presente
            un mayor número de datos. En caso de igualdad, priorizamos aquella
            que sea la única en contener un valor no nulo de snow > Td2m > rh
            > T2m > ws > wd. En caso de no poder seleccionar una, asumimos que
            se trata de la misma estación pero ha pasado el filtro de
            duplicidad porque la localizacion es aproximada. En ese caso, nos
            quedamos, por sencillez, con el primer registro.
        2.2.2) NO son redundantes. En este caso, o se trata de dos estaciones
            muy próximas o se trata de la misma estacion con datos
            incongruentes. Procedemos como en el caso 2.2.1 pero, esta vez, si
            no se puede seleccionar un registro sobre otro, descartamos ambos.
3) agrupación por ID idéntico pero coordenadas distintas: se persiguen
    aquellos registros que presentan los mismos campos de blockNumber y
    stationNumber pero por alguna razón tienen coordenadas latitud y longitud
    diferentes cuando son truncadas al segundo decimal. Una vez identificados,
    se procede a seleccionar como en los distintos apartados de los casos 2.

"""
import logging
import os
import argparse
import numpy as np
import pandas as pd
from eccodes import (
    codes_bufr_new_from_file, codes_get, codes_write, codes_release
)

from src.utils.utils import configure_logging
from src.processing.manage_bufr import get_data_from_bufr


FILE_LOGGING = "duplicated_obs.log"
VARS = {
    'totalSnowDepth': "snow",
    'pressureReducedToMeanSeaLevel': "mslp",
    'dewpointTemperatureAt2M': "Td2m",
    'relativeHumidity': "rh",
    'airTemperatureAt2M': "T2m",
    'windSpeedAt10M': "ws",
    'windDirectionAt10M': "wd"
}
ADDITIONAL_VARS = {
    'T2m': 'airTemperature',
    'Td2m': 'dewpointTemperature',
    'wd': 'windDirection',
    'ws': 'windSpeed'
}
KEYS = [
    'blockNumber', 'stationNumber', 'latitude', 'longitude',
    'heightOfStation', 'year', 'month', 'day', 'hour'
]


def build_df_from_bufr(file_bufr):
    """Aplica la función get_data_from_bufr para extraer la información del
    bufr y formatear apropiadamente el dataframe resultante

    """
    keys_to_get = KEYS.copy()
    for key in VARS:
        keys_to_get.append(key)
    for key in ADDITIONAL_VARS.values():
        keys_to_get.append(key)
    df = get_data_from_bufr(file_bufr, keys_to_get)
    # formatea el identificativo de la estacion apropiadamente
    for column, n_digits in zip(("blockNumber", "stationNumber"), (2, 3)):
        df[column] = df[column].apply(
            lambda x: str(int(x)).zfill(n_digits) if pd.notnull(x) else np.nan
        )
    # sustituye los posibles diccionarios con el primer valor encontrado
    for column in df.columns:
        df[column] = df[column].apply(
            lambda x: list(x.values())[0] if isinstance(x, dict) else x
        )
    df.rename(columns=VARS, inplace=True)
    df.drop("msg", axis=1, inplace=True)
    # algunas magnitudes hay que buscarlas con dos keys distintas
    for key_to_modif, key_orig in ADDITIONAL_VARS.items():
        df[key_to_modif] = df[key_to_modif].combine_first(df[key_orig])
    df.drop(ADDITIONAL_VARS.values(), axis=1, inplace=True)
    return df.copy()


def find_duplicates(df):
    """Selecciona los registros duplicados tal cual"""
    mask = df.duplicated()
    idx_wrong = df[mask].index.values
    msg_wrong = [idx + 1 for idx in idx_wrong]
    logging.info(f"Mensaje/s {msg_wrong} descartado/s por duplicidad")
    return mask


def loc_same_coords(df):
    """Devuelve los registros duplicados de un dataframe con las mismas
    coordenadas y misma fecha pero distintos valores

    """
    df_cat = pd.DataFrame()
    columns = KEYS[2:].copy()
    columns.remove("heightOfStation")
    for idx in df[df.duplicated(subset=columns)].index:
        lat, lon, yyyy, mm, dd, hh = df.loc[idx, columns].values
        df_subset = df[(
            (df["latitude"] == lat) &
            (df["longitude"] == lon) &
            (df["year"] == yyyy) &
            (df["month"] == mm) &
            (df["day"] == dd) &
            (df["hour"] == hh)
        )].copy()
        df_cat = pd.concat([df_cat.copy(), df_subset.copy()])
    df_cat.sort_index(inplace=True)
    return df_cat


def loc_approx_coords(df, n_digits=2):
    """Aplica la función loc_same_coords pero buscando coordenadas similares,
    i.e., que sean iguales hasta la <n_digits> cifra decimal

    """
    df_round = df.round(n_digits).copy()
    df_subset = loc_same_coords(df_round)
    return df_subset


def add_label_coords(df_old):
    """Devuelve un nuevo pandas.DataFrame con una nueva columna que contiene
    el identificativo de la localizacion y la fecha

    """
    df = df_old.copy()
    df["group_id"] = (
        df["latitude"].astype(str) +
        "," +
        df["longitude"].astype(str) +
        "_" +
        df["year"].astype(str) +
        df["month"].astype(str).str.zfill(2) +
        df["day"].astype(str).str.zfill(2) +
        df["hour"].astype(str).str.zfill(2)
    )
    return df


def loc_same_ids(df):
    """Devuelve los registros duplicados de un dataframe con la misma
    id pero distintas coordenadas

    """
    df_cat = pd.DataFrame()
    columns = [x for x in KEYS if x not in ['latitude', 'longitude', 'heightOfStation']]
    for idx in df[df.duplicated(subset=columns)].index:
        block, stat, yyyy, mm, dd, hh = df.loc[idx, columns].values
        df_subset = df[(
            (df["blockNumber"] == block) &
            (df["stationNumber"] == stat) &
            (df["year"] == yyyy) &
            (df["month"] == mm) &
            (df["day"] == dd) &
            (df["hour"] == hh)
        )].copy()
        df_cat = pd.concat([df_cat.copy(), df_subset.copy()])
    df_cat.sort_index(inplace=True)
    return df_cat


def add_label_ids(df_old):
    """Devuelve un nuevo pandas.DataFrame con una nueva columna que contiene
    el identificativo del ID y la fecha

    """
    df = df_old.copy()
    df["group_id"] = (
        df["blockNumber"].astype(str) +
        df["stationNumber"].astype(str) +
        "_" +
        df["year"].astype(str) +
        df["month"].astype(str).str.zfill(2) +
        df["day"].astype(str).str.zfill(2) +
        df["hour"].astype(str).str.zfill(2)
    )
    return df


def series_contains_1_valid_value(series):
    """Comprueba que un pandas.Series contenga un sólo elemento no nulo. Si es
    el caso, devuelve la lista de índices que son NaN para filtrarlos en un
    paso posterior

    """
    if series.notna().sum() == 1:
        return True, series[series.isna()].index.tolist()
    else:
        return False, None


def are_complementary(df_old):
    """Itera sobre las columnas que contienen valores de magnitudes
    meteorológicas y comprueba si no hay más de un valor distinto de NaN

    """
    df = df_old.copy()
    unique_values = []
    for var in list(VARS.values()):
        if df[var].notna().sum() <= 1:
            unique = True
        else:
            unique = False
        unique_values.append(unique)
    return all(unique_values)


def are_redundant(df_old):
    """Comprueba si los valores válidos de magnitudes meteorológicas son
    iguales en todos los registros. Sólo válido para conjuntos de dos filas

    """
    df = df_old.copy()
    cols = VARS.values()
    if len(df) > 2:
        return False
    else:
        first_row = df.iloc[0]
        secnd_row = df.iloc[1]
        mask = first_row[cols].notna() & secnd_row[cols].notna()
        if (first_row[cols][mask] == secnd_row[cols][mask]).all():
            return True
        else:
            return False


def select_worst_stations(df_old, select_one):
    """Criterio de seleccion de estaciones potencialmente duplicadas a partir
    de los datos que ofrecen. Devuelve los índices que contienen un mayor
    número de NaNs. En caso de empate, sobrevive aquella estación única que
    contiene valores de (en orden de prioridad): VARS.values(). En caso de que
    no se cumpla la condición, tenemos la posibilidad de seleccionar una (la
    primera) o descartas todas

    """
    df = df_old.copy()
    df["n_NAN"] = df[VARS.values()].isna().sum(axis=1)
    if df["n_NAN"].nunique() > 1:
        idx_best = df["n_NAN"].idxmin()
        idx_worst = df.index.difference([idx_best])
        return idx_worst
    else:
        for var in list(VARS.values()):
            unique, idx_worst = series_contains_1_valid_value(df[var])
            if unique:
                return idx_worst
        if select_one:
            return df.index[1:]
        else:
            return df.index


def get_bad_idx(df_complete, df_group, case_n):
    idx_to_mask = []
    for id in df_group["group_id"].unique():
        idx = df_group[df_group["group_id"] == id].index
        df_crop = df_complete[df_complete.index.isin(idx)].copy()
        logging.info(f"\n{df_crop}")
        if are_complementary(df_crop):
            idx_worst = []
            idx_comp = df_crop.index
            msg_comp = [idx + 1 for idx in idx_comp]
            logging.info(f"Mensajes {msg_comp} son complementarios (caso {case_n}.1). Se mantienen todos")
        elif are_redundant(df_crop):
            idx_worst = select_worst_stations(df_crop, select_one=True)
            msg_worst = [idx + 1 for idx in idx_worst]
            logging.info(f"Mensaje/s {msg_worst} descartado/s por caso {case_n}.2.1")
        else:
            idx_worst = select_worst_stations(df_crop, select_one=False)
            msg_worst = [idx + 1 for idx in idx_worst]
            logging.info(f"Mensaje/s {msg_worst} descartado/s por caso {case_n}.2.2")
        for idx_iter in idx_worst:
            idx_to_mask.append(idx_iter)
    return idx_to_mask


def find_cases_2(df):
    """Aplica las condiciones de selección del caso 2 (ver informacion del
    preámbulo) y devuelve la máscara de registros a eliminar

    """
    df_subset = loc_approx_coords(df)
    if not df_subset.empty:
        df_group = add_label_coords(df_subset)
        idx_to_mask = get_bad_idx(df, df_group, case_n=2)
        mask = df.index.isin(idx_to_mask)
    else:
        mask = [False] * len(df)
    return mask


def find_cases_3(df):
    """Aplica las condiciones de selección del caso 2 (ver informacion del
    preámbulo) y devuelve la máscara de registros a eliminar

    """
    df_subset = loc_same_ids(df)
    if not df_subset.empty:
        df_group = add_label_ids(df_subset)
        idx_to_mask = get_bad_idx(df, df_group, case_n=3)
        mask = df.index.isin(idx_to_mask)
    else:
        mask = [False] * len(df)
    return mask


def rm_masked(df, mask):
    """Borra los registros marcados como True en mask"""
    if any(mask):
        return df[~mask].copy()
    else:
        return df.copy()


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Programa que realiza un analisis de las estaciones "
            "potencialmente duplicadas del archivo <file_bufr> y realiza un "
            "filtrado de las mismas para crear un nuevo BUFR"
        )
    )
    parser.add_argument("file_bufr", type=str, help="Archivo BUFR original")
    parser.add_argument(
        "-p",
        "--path_to_save",
        type=str,
        default=".",
        help=(
            "Path donde guardar el BUFR resultante. Si el archivo ya existe, "
            "el BUFR resultante se renombrará añadiendo el sujifo '_unique' "
            "para evitar que se reescriba el original. Argumento opcional. "
            "Por defecto es '.'"
        )
    )
    args = parser.parse_args()
    configure_logging(os.path.join(args.path_to_save, FILE_LOGGING))
    logging.info(f"Leyendo {args.file_bufr}")
    df_orig = build_df_from_bufr(args.file_bufr)
    df_filt = df_orig.copy()
    for test in (find_duplicates, find_cases_2, find_cases_3):
        mask = test(df_filt)
        df_filt = rm_masked(df_filt, mask)
    idx_to_rm = df_orig.index.difference(df_filt.index).values
    msg_to_rm = [idx + 1 for idx in idx_to_rm]

    # Write new bufr file
    fin = open(args.file_bufr, 'rb')
    namefile = args.file_bufr.split("/")[-1]
    file_output = os.path.join(args.path_to_save, namefile)
    if os.path.isfile(file_output):
        file_output = os.path.join(args.path_to_save, f"{namefile}_unique")
    fout = open(file_output, 'wb')
    while 1:
        bufr = codes_bufr_new_from_file(fin)
        if bufr is None: break
        Nmensaje = codes_get(bufr,'count')
        if (Nmensaje in msg_to_rm): continue
        codes_write(bufr, fout)    
        codes_release(bufr)
    fin.close()
    fout.close()


if __name__ == "__main__":
    main()
