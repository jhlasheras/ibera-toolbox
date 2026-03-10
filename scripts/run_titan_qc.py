import argparse
import subprocess
import os
import pandas as pd
import numpy as np
from datetime import datetime

from src.processing.manage_bufr import get_data_from_bufr
from src.utils.utils import unpack_targz
from src.utils.dfutils import create_datetime_column_from_columns
from src.analysis.titanlib_qc import QCController

from scripts.drop_duplicated_synop import KEYS, VARS


DATE_FORMAT = "%Y%m%d%H"
PATH_ALLOBS = "/MASIVO/harmonie/ibera/observations/bufr/allobs/%Y/"
OB_FILES_TAR = "ob%Y%m.tar.gz"
OB_FILES = f"ob{DATE_FORMAT}"


def filter_category_bufr(bufr_file):
    try:
        print(f"INFO: Filtering {bufr_file}")
        subprocess.run(
            [
                "bufr_copy",
                "-w",
                "dataCategory=0/1,dataSubCategory=1/3/9/11/13/19/21/22/23/110/170/172/176/178/180/181/182/183",
                bufr_file,
                f"{bufr_file}_filtered"
            ],
            check=True
        )
    except subprocess.CalledProcessError as e:
        print(f"ERROR: {e}")


def filter_duplicated_obs(bufr_file, path_to_save):
    try:
        subprocess.run(
            [
                "python",
                "-m",
                "scripts.drop_duplicated_synop",
                "-p",
                path_to_save,
                bufr_file
            ],
            check=True
        )
    except subprocess.CalledProcessError as e:
        print(f"ERROR: {e}")


def build_df_from_bufr(file_bufr, vars):
    """Aplica la función get_data_from_bufr para extraer la información del
    bufr y formatear apropiadamente el dataframe resultante

    """
    keys_to_get = KEYS.copy()
    if isinstance(vars, list):
        pass
    elif isinstance(vars, str):
        vars = [vars]
    else:
        raise ValueError(f"Wrong dtype for vars argument: {type(vars)}")
    for key in vars:
        keys_to_get.append(key)
    df = get_data_from_bufr(file_bufr, keys_to_get)
    for column, n_digits in zip(("blockNumber", "stationNumber"), (2, 3)):
        df[column] = df[column].apply(
            lambda x: str(int(x)).zfill(n_digits) if pd.notnull(x) else np.nan
        )
    df.rename(columns=VARS, inplace=True)
    df.drop("msg", axis=1, inplace=True)
    return df.copy()


def formate_df_to_qc(df, date, var):
    """Vuelve a formatear el dataframe de manera que se pueda introducir como 
    argumento 'data' en la clase de QC.
    
    """
    df_copy = df.copy()
    df_copy["ID"] = df["blockNumber"] + df["stationNumber"]
    df_copy.rename(
        columns={
            "latitude": "lat",
            "longitude": "lon",
            "heightOfStation": "height"
        },
        inplace=True
    )
    df_date = create_datetime_column_from_columns(df_copy, "Date_UTC", "year", "month", "day", "hour")
    df_filter = df_date[((df_date["Date_UTC"] == date) & (~df_date[var].isna()))].copy()
    df_crop = df_filter[["ID", "lat", "lon", "height", var]].copy()
    df_crop.set_index("ID", inplace=True)
    df_crop["DB"] = np.repeat("all", len(df_crop))
    return df_crop


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Programa que aplica el QC de Titanlib para los valores de una "
            "variable especificada en un intervalo de fechas concreto y "
            "devuelve un listado con las estaciones que pasan y no pasan el "
            "test para cada una de las fechas analizadas."
        )
    )
    parser.add_argument(
        "dtg_ini", type=str, help="Fecha inicial en formato YYYYMMDDHH"
    )
    parser.add_argument(
        "dtg_end", type=str, help="Fecha final en formato YYYYMMDDHH"
    )
    parser.add_argument("--var", type=str, default="pcp24h")
    parser.add_argument("--dbs", nargs="+", default="BNDC")
    parser.add_argument("--allobs_bufr", action="store_true")
    parser.add_argument("--path_unpack", type=str, default=".")

    args = parser.parse_args()
    dtg_ini = datetime.strptime(args.dtg_ini, DATE_FORMAT)
    dtg_end = datetime.strptime(args.dtg_end, DATE_FORMAT)
    var_verif = args.var
    ddbb = args.dbs
    if isinstance(ddbb, str):
        ddbb = [ddbb]
    path_unpack = args.path_unpack

    # unpack monthly tar files if allobs
    if args.allobs_bufr:
        months_to_unpack = pd.date_range(
            datetime(dtg_ini.year, dtg_ini.month, 1),
            datetime(dtg_end.year, dtg_end.month, 30),
            freq="MS"
        )
        for date in months_to_unpack:
            file_unpack = date.strftime(os.path.join(PATH_ALLOBS, OB_FILES_TAR))
            unpack_targz(file_unpack, path_unpack=path_unpack)
    
    # run QC over selected period
    dates_to_check = pd.date_range(dtg_ini, dtg_end, freq="3h")
    for date in dates_to_check:
        # reduce information of original bufr (~ only synop)
        if args.allobs_bufr:
            obs_raw = os.path.join(
                args.path_unpack,
                date.strftime(OB_FILES)
            )
            filter_category_bufr(obs_raw)
            obs_filter = f"{obs_raw}_filtered"

            # drop duplicated stations
            filter_duplicated_obs(obs_filter, path_to_save=args.path_unpack)
            obs_unique = f"{obs_filter}_unique"

            # build 'data' argument of QC
            df_bufr = build_df_from_bufr(obs_unique)
            df_qc = formate_df_to_qc(df_bufr, date)
        else:
            # TO DO: load several databases from netcdf
            df_qc = pd.DataFrame()
            for db in ddbb:
                qc_1db = QCController(
                    f"config/paramstitan_{var_verif}.yaml",
                    var_verif,
                    dtg=date.strftime(DATE_FORMAT),
                    db=db
                )
                df_db = qc_1db.get_input_data()
                df_qc = pd.concat([df_qc, df_db])

        # run QC
        titan_qc = QCController(
            f"config/paramstitan_{var_verif}.yaml",
            var_verif,
            dtg=date.strftime(DATE_FORMAT),
            data=df_qc
        )
        titan_qc.run_qc()

        # save results
        result = titan_qc.get_qc()
        titan_qc.plot_qc(date.strftime(f"QC_{DATE_FORMAT}.png"))
        bad_stations = result[result["QC"] != 0].index.to_list()
        good_stations = result[result["QC"] == 0].index.to_list()
        df_filter = result.loc[
            good_stations,
            ["lat", "lon", "height", var_verif]
        ].copy()
        df_filter.to_csv(
            date.strftime(f"QC_{DATE_FORMAT}.csv"),
            sep=";",
            index=True
        )
        print(f'Date: {date.strftime("%Y%m%d%H")} --> Excluded: {bad_stations}')


if __name__ == "__main__":
    main()