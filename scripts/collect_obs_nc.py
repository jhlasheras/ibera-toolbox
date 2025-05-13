import logging
import os
import argparse
from datetime import datetime

import numpy as np
import pandas as pd
import xarray as xr

logging.basicConfig(
    filename='errores.log',
    level=logging.ERROR,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

from src.utils.utils import read_json
from src.utils.dfutils import create_datetime_column_from_columns, get_values_filter_dataframe

varname_conv = {
    "pcp24h": "pluvio24", "Tx24h": "TMAX24k", "Tn24h": "TMIN24k"
}
vars_descrp = {
    "pcp24h": {
        "units": "mm",
        "descrp" : "total ammount of precipitation in 24 h"
    }
}


def check_span_csv_date(df, date):
    df_with_date = create_datetime_column_from_columns(
        df, "Date", "YEAR", "MONTH", "DAY", date_format="%Y%m%d"
    )
    date_file = df_with_date["Date"].unique().to_pydatetime()
    date_day = datetime(date.year, date.month, date.day)
    if len(date_file) > 1:
        raise ValueError(
            f"File with date {date.strftime('%Y%m%d')} has more than 1 "
            f"unique date: {date_file}"
        )
    elif date_file.item() != date_day:
        raise ValueError(
            f"File with date {date_day} has different date inside: "
            f"'{date_file}'"
        )
    else:
        pass


def build_dataset_from_span_csv(df, date, column, var, var_attrs):
    df["time"] = date
    df_crop= df.drop_duplicates().copy()
    pivot = df_crop.pivot(index="time", columns="IND", values=column)
    stations_list = pivot.columns.values.copy()
    df_crop.set_index("IND", inplace=True)
    attrs_var_nc = var_attrs.update({"coordinates": "time stations"})
    ds = xr.Dataset(
        {var: xr.DataArray(
            pivot.values,
            dims=["time", "stations"],
            attrs=attrs_var_nc
        )},
        coords={
            "time": [date],
            "stations": stations_list,
            "lat": (
                "stations",
                [df_crop.loc[station]["LAT"] for station in stations_list],
                {"units": "degrees_north"}
            ),
            "lon": (
                "stations",
                [df_crop.loc[station]["LON"] for station in stations_list],
                {"units": "degrees_east"}
            ),
            "alt": (
                "stations",
                [df_crop.loc[station]["ALT"] for station in stations_list],
                {"units": "m"}
            ),
        },
        attrs={"history": (
            "test file generated"
        )
        }
    )
    return ds.copy()


def check_stations_datasets(ds, ds_all):
    date = ds["time"].values
    values_to_check = zip(
        ds["stations"].values,
        ds["lat"].values,
        ds["lon"].values,
    )
    coords_all = dict(
        zip(
            ds_all["stations"].values,
            zip(
                ds_all["lat"].values,
                ds_all["lon"].values
            )
        )
    )
    for station, lat, lon in values_to_check:
        if station in coords_all:
            lat0, lon0 = coords_all[station]
            if not (np.isclose(lat, lat0) and np.isclose(lon, lon0)):
                raise ValueError(
                    f"Coordenadas inconsistentes para estación '{station_id}': "
                    f"NetCDF=({lat0}, {lon0}), CSV=({lat}, {lon})"
                )
        else:
            for sid, (lat0, lon0) in coords_all.items():
                if np.isclose(lat, lat0) and np.isclose(lon, lon0):
                    msg = (
                        f"File for date '{date}': New station '{station}' has the same coordinates ({lat}, {lon}) that one previous-recorded station '{sid}': ({lat0}, {lon0})"
                    )
                    logging.error(msg)


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Recopila la información de los diferentes csv usados para SPAN "
            "en un mismo netCDF separados por base de datos"
        )
    )
    parser.add_argument(
        "--config_obs", type=str, help="obs configuration file [.json]"
    )
    parser.add_argument(
        "--database", type=str, help="name of the database to be processed"
    )
    parser.add_argument(
        "--year_ini", type=int, default=2020,
        help="initial year for summary station's data"
    )
    parser.add_argument(
        "--year_end", type=int, default=2020,
        help="end year for summary station's data"
    )
    parser.add_argument(
        "--var", type=str, default="pcp24h",
        help=(
            "variable to collect in the nc file. Possible values are: pcp24h,"
            " Tx24h, Tn24h, mslp, pcp6h, rh2m, T2m, ws10m. Default is pcp24h"
        )
    )

    args = parser.parse_args()
    if not args.config_obs or not args.database:
        raise ValueError(
            "Config file for observations and/or database not especified. "
            "Please set arguments with '--config_obs' and '--database' "
            "options"
        )

    # obs info + subset of the reanalysis
    data_obs = read_json(args.config_obs)
    if args.var in varname_conv:
        path_obs = data_obs["path"]["proc"]["ascii"]
        subreanalysis = "IBERA_Land"
    else:
        path_obs = data_obs["path"]["proc"]["bufr"]
        subreanalysis = "IBERA"
    path_nc_outputs = data_obs["path"]["nc"].replace(
        "@subreanalysis@", subreanalysis
    )

    # dates
    year_ini = args.year_ini
    year_end = args.year_end
    date_ini = datetime(year_ini, 1, 1)
    date_end = datetime(year_end, 12, 31, 23)
    dates_to_find = pd.date_range(
        date_ini, date_end, freq="1h"
    ).to_pydatetime()

    # var
    var_name = args.var
    if var_name in varname_conv:
        var_get = varname_conv[var_name]
        obs_format_orig = "ascii"
    else:
        var_get = var_name
        obs_format_orig = "bufr"

    # collect obs
    db = args.database
    column_var = data_obs["BBDD"][db][obs_format_orig]["column_values"][var_name]
    # filename ("K" units) is diferent in BNDC and SIAR
    if (
        (db == "BNDC" or db == "SIAR")
        and (var_name == "Tx24h" or var_name == "Tn24h")
    ):
        var_get = var_get.replace("k", "K")
    print(
        f"INFO: collecting '{var_get}' info from '{db}' database. Column to "
        f"get: '{column_var}'"
    )

    # make output dir
    path_save_nc = path_nc_outputs.replace("@bbdd@", db)
    file_nc = os.path.join(
        path_save_nc,
        f"data_{var_name}_{db}.nc"
    )
    os.makedirs(path_save_nc, exist_ok=True)

    # loop for hours
    for date in dates_to_find:
        filename = date.strftime(
            os.path.join(
                path_obs.replace("@bbdd@", db),
                data_obs["BBDD"][db]["ascii"]["namefile"].replace(
                    "@var@", var_get
                )
            )
        )        
        # check file exists
        if os.path.isfile(filename):
            print(f"INFO: reading '{filename}'")
            df_day = pd.read_csv(
                filename,
                sep="\t",
                dtype={"IND": str},
                #index_col="IND"
            )
            check_span_csv_date(df_day, date)
            ds = build_dataset_from_span_csv(
                df=df_day,
                date=date,
                column=column_var,
                var=var_name,
                var_attrs=vars_descrp[var_name]
            )
            if os.path.isfile(file_nc):
                print(f"INFO: file '{file_nc}' found. Combining...")
                ds_all = xr.open_dataset(file_nc)
                check_stations_datasets(ds, ds_all)
                ds_to_save = xr.combine_by_coords(
                    [ds_all, ds],
                    compat="no_conflicts",
                    combine_attrs="override",
                    join="outer",
                    fill_value=np.nan
                )
                ds_all.close()
            else:
                ds_to_save = ds.copy()
            ds_to_save.to_netcdf(file_nc)
            print(f"INFO: file '{file_nc}' saved")
        else:
            print(f"INFO: file '{filename}' not found")


if __name__ == "__main__":
    main()
