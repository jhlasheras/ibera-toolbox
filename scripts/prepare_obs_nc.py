import os
import argparse
import json
import math
import pandas as pd
from datetime import datetime, timedelta
import xarray as xr

varname_conv = {
    "pcp24h": "pluvio24", "Tx24h": "TMAX24k", "Tn24h": "TMIN24k"
}


def read_json(file_json):
    """
    Load data from JSON file

    Args:
        file_json (str): Filename of the JSON file

    """
    with open(file_json, 'r') as file:
        data = json.load(file)
    return data


def build_dataset(df, stations_data, var_name):
    df_crop = df.loc[df.any(axis=1)].copy()
    values = df_crop.values.copy()
    dates = df_crop.index.values.copy()
    stations_list = df_crop.columns.values.copy()
    ds = xr.Dataset(
        {f"n_records_{var_name}": xr.DataArray(
            values,
            dims=["time", "stations"],
            attrs={
                "coordinates": "time stations",
                "units": "1",
                "long_name": "number of records in each month"
            }
        )},
        coords={
            "time": dates,
            "stations": stations_list,
            "lat": (
                "stations",
                [stations_data[station]["lat"] for station in stations_list],
                {"units": "degrees_north"}
            ),
            "lon": (
                "stations",
                [stations_data[station]["lon"] for station in stations_list],
                {"units": "degrees_east"}
            ),
            "alt": (
                "stations",
                [stations_data[station]["alt"] for station in stations_list],
                {"units": "m"}
            ),
        },
        attrs={"history": (
            "file generated for a better control of the number of "
            "observations available."
        )
        }
    )
    return ds.copy()


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Compute the number of records available for each station and "
            "save the data in a netCDF file"
        )
    )
    parser.add_argument(
        "--config_obs", type=str, help="obs configuration file [.json]"
    )
    parser.add_argument(
        "--database", type=str, help="name of the database to be processed"
    )
    parser.add_argument(
        "--year_ini", type=int, default=2008,
        help="initial year for summary station's data"
    )
    parser.add_argument(
        "--year_end", type=int, default=2022,
        help="end year for summary station's data"
    )
    parser.add_argument(
        "--var", type=str, default="pcp24h",
        help=(
            "variable to get the summary. Possible values are: pcp24h, Tx24h,"
            " Tn24h, mslp, pcp6h, rh2m, T2m, ws10m. Default is pcp24h"
        )
    )

    args = parser.parse_args()
    if not args.config_obs:
        raise ValueError(
            "Config file for observations not found. Please add the file "
            "with the '--config_obs' argument"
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
    if args.database:
        databases = [args.database]
    else:
        databases = list(data_obs["BBDD"].keys())
    # dates
    year_ini = args.year_ini
    year_end = args.year_end
    date_ini = datetime(year_ini, 1, 1)
    date_end = datetime(year_end, 12, 31, 23)
    months_to_find = pd.date_range(
        date_ini, date_end, freq="MS"
    ).to_pydatetime()
    n_months = len(months_to_find)
    # var
    var_name = args.var
    if var_name in varname_conv:
        var_get = varname_conv[var_name]
    else:
        var_get = var_name

    # loop for database
    for db in databases:
        # filename ("K" units) is diferent in BNDC and SIAR
        if (
            (db == "BNDC" or db == "SIAR")
            and (var_name == "Tx24h" or var_name == "Tn24h")
        ):
            var_get = var_get.replace("k", "K")
        print(f"INFO: collecting '{db}' database info")

        path_save_nc = path_nc_outputs.replace("@bbdd@", db)
        os.makedirs(path_save_nc, exist_ok=True)

        # empty dataframe
        df = pd.DataFrame(
            [],
            columns=[],
            index=pd.Index(months_to_find, name="Months")
        )
        # loop for month
        all_stations_data = {}
        for month in months_to_find:
            # dates to find in the selected month
            try:
                next_month = datetime(month.year, month.month + 1, 1)
            except ValueError:
                next_month = datetime(month.year + 1, 1, 1)
            dates_to_find = pd.date_range(
                month, next_month, freq="1h"
            ).to_pydatetime()
            # loop for hours
            for date in dates_to_find[:-1]:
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
                    df_day = pd.read_csv(
                        filename,
                        sep="\t",
                        dtype={"IND": str},
                        index_col="IND"
                    )
                    repeated_stations = []
                    for station in df_day.index:
                        try:
                            len(df_day.loc[station, "LAT"])
                            repeated_stations.append(station)
                            print(
                                f"INFO: station '{station}' has more than one"
                                f" record in file '{filename}'"
                            )
                        except TypeError:
                            pass
                        if station in df.columns:
                            if station not in repeated_stations:
                                # another day for the registered station
                                df.loc[month, station] += 1
                            else:
                                print(
                                    f"INFO: station '{station}' has been "
                                    "previously registered"
                                )
                        else:
                            # new station
                            df = df.copy()
                            try:
                                df[station] = [0] * n_months
                            except ValueError:
                                df.insert(
                                    len(df.columns), station, [0] * n_months
                                )
                            df.loc[month, station] += 1
                            if station not in repeated_stations:
                                all_stations_data[station] = {
                                    "lat": df_day.loc[station, "LAT"],
                                    "lon": df_day.loc[station, "LON"],
                                    "alt": df_day.loc[station, "ALT"],
                                }
                            else:
                                all_stations_data[station] = {
                                    "lat": df_day.loc[station, "LAT"][0],
                                    "lon": df_day.loc[station, "LON"][0],
                                    "alt": df_day.loc[station, "ALT"][0],
                                }
        # save data into netCDF format
        ds = build_dataset(df, all_stations_data, var_name)
        file_nc = os.path.join(
            path_save_nc,
            f"n_records_{var_name}_{db}.nc"
        )
        ds.to_netcdf(
            file_nc,
            encoding={'time': {'units': 'seconds since 1950-01-01'}}
        )
        print(f"INFO: Data saved in '{file_nc}'")

        # reset name of variable after possible change in K
        if var_name in varname_conv:
            var_get = varname_conv[var_name]
        else:
            var_get = var_name


if __name__ == "__main__":
    main()
