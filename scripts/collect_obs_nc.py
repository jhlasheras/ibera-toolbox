import logging
import os
import argparse
import shutil
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import xarray as xr

from src.utils.utils import read_json, configure_logging
from src.utils.dfutils import create_datetime_column_from_columns

varname_conv = {
    "pcp24h": "pluvio24", "Tx24h": "TMAX24k", "Tn24h": "TMIN24k"
}
vars_descrp = {
    "pcp24h": {
        "units": "mm",
        "descrp" : "total ammount of precipitation in 24 h"
    },
    "Tx24h": {
        "units": "K",
        "descrp" : "maximum temperature of selected day"
    },
    "Tn24h": {
        "units": "K",
        "descrp" : "minimum temperature of selected day"
    },
    "T2m": {
        "units": "K",
        "descrp" : "air temperature at 2 m"
    },
    "rh2m": {
        "units": "%",
        "descrp" : "relative humidity at 2 m"
    },
    "ws10m": {
        "units": "m/s",
        "descrp" : "wind speed at 10 m"
    },
    "pcp6h": {
        "units": "mm",
        "descrp" : "total ammount of precipitation in 6 h"
    },
    "mslp": {
        "units": "Pa",
        "descrp" : "mean sea level pressure"
    },
    "snow": {
        "units": "m",
        "descrp" : "snow depth"
    }
}
DTG_FORMAT = "%Y%m%d%H"
WRONG_STATIONS = []
WARNING_STATIONS = {}


def check_span_csv_date(df, date):
    df_with_date = create_datetime_column_from_columns(
        df, "Date", "YEAR", "MONTH", "DAY", date_format="%Y%m%d"
    )
    date_file = df_with_date["Date"].unique().to_pydatetime()
    date_day = datetime(date.year, date.month, date.day)
    if len(date_file) > 1:
        msg = (
            f"File with date {date.strftime('%Y%m%d')} has more than 1 "
            f"unique date: {date_file}"
        )
        logging.error(msg)
    elif date_file.item() != date_day:
        msg = (
            f"File with date {date_day} has different date inside: "
            f"'{date_file}'"
        )
        logging.error(msg)
    else:
        return


def build_dataset_from_span_csv(df, date, column, var, var_attrs):
    df["time"] = date
    # SEMA have duplicate records at Dec 31th with different coordinates
    df_crop = df.drop_duplicates(["IND", "ALT", column]).copy()
    try:
        pivot = df_crop.pivot(index="time", columns="IND", values=column)
    except ValueError:
        # BNDC has two stations with the same synoptic code (08221) but 
        # different climatological codes (3129 and 3129A) located at different
        # sites. There is no way to distinguish them. The first record is 
        # taken
        df_crop = df.drop_duplicates(["IND"]).copy()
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


def check_stations_datasets(
    ds, ds_all, wrong_stations=WRONG_STATIONS,
    warning_stations=WARNING_STATIONS
):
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
        if station not in wrong_stations:
            if station in coords_all:
                lat0, lon0 = coords_all[station]
                very_near_lat = np.isclose(lat, lat0, atol=2e-4, rtol=0)
                very_near_lon = np.isclose(lon, lon0, atol=2e-4, rtol=0)
                near_lat = np.isclose(lat, lat0, atol=2e-2, rtol=0)
                near_lon = np.isclose(lon, lon0, atol=2e-2, rtol=0)
                if not (very_near_lat and very_near_lon):
                    msg = (
                        f"File for date '{date}': Inconsistent coordinates for "
                        f"station '{station}': NetCDF=({lat0}, {lon0}), "
                        f"CSV=({lat}, {lon})"
                    )
                    if not (near_lat and near_lon):
                        msg += ". Removing station"
                        logging.error(msg)
                        ds = ds.drop_sel(stations=station)
                        wrong_stations.append(station)
                    else:
                        msg += ". Replacing coordinates"
                        try:
                            lat_warn = warning_stations[station]["lat"]
                            lon_warn = warning_stations[station]["lon"]
                        except KeyError:
                            lat_warn = -9999.999
                            lon_warn = -9999.999
                        if station not in warning_stations or (lat != lat_warn or lon != lon_warn):
                            warning_stations[station] = {}
                            warning_stations[station]["lat"] = lat
                            warning_stations[station]["lon"] = lon
                            logging.warning(msg)
            else:
                for sid, (lat0, lon0) in coords_all.items():
                    #very_near_lat = np.isclose(lat, lat0, atol=2e-4, rtol=0)
                    #very_near_lon = np.isclose(lon, lon0, atol=2e-4, rtol=0)
                    #if very_near_lat and very_near_lon:
                    if lat == lat0 and lon == lon0:
                        msg = (
                            f"File for date '{date}': New station '{station}' has"
                            f" the same coordinates ({lat}, {lon}) that one "
                            f"previous-recorded station '{sid}': ({lat0}, {lon0})"
                        )
                        logging.warning(msg)
    ds = replace_coords(ds_all, ds)
    return ds


def replace_coords(ds_total, ds_new):
    """
    Replace coordinates from common stations once they pass de tolerance of 
    0.02
    """
    common_stations = np.intersect1d(ds_total.stations, ds_new.stations)
    for coord in ['lat', 'lon', 'alt']:
        ds_new[coord].loc[dict(stations=common_stations)] = ds_total[coord].sel(stations=common_stations)
    return ds_new


def is_monot_incr(ds_total, ds_new):
    dates_all = ds_total["time"].values.copy()
    try:
        date_prev = pd.to_datetime(dates_all[-2])
        date_last = pd.to_datetime(dates_all[-1])
    except IndexError:
        return True
    date_next = pd.to_datetime(ds_new["time"].values.item())
    if date_next > date_last:
        res_time = int((date_last - date_prev).total_seconds() / 3600.)
        if date_last + timedelta(hours=res_time) == date_next:
            return True
        else:
            return False
    else:
        return False


def concat_datasets(ds_total, ds_new):
    all_stations = np.union1d(
        ds_total.stations.values,
        ds_new.stations.values
    )
    ds_total_reind = ds_total.reindex(stations=all_stations)
    ds_new_reind = ds_new.reindex(stations=all_stations)
    for var in ["lat", "lon", "alt"]:
        ds_total_reind[var] = ds_total_reind[var].fillna(ds_new_reind[var])
        ds_new_reind[var] = ds_new_reind[var].fillna(ds_total_reind[var])
    ds_concat = xr.concat([ds_total_reind, ds_new_reind], dim="time")
    ds_concat = ds_concat.sortby("time")
    return ds_concat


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
        "--dtg_ini", type=int, default=2020,
        help="initial year for summary station's data"
    )
    parser.add_argument(
        "--dtg_end", type=int, default=2020,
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

    data_obs = read_json(args.config_obs)
    # var
    var_name = args.var
    if var_name in varname_conv:
        var_get = varname_conv[var_name]
        model = "SPAN"
        subreanalysis = "IBERA_Land"
    else:
        var_get = var_name
        model = "HARMONIE"
        subreanalysis = "IBERA"
    # obs info
    path_obs = data_obs["path"][model]["proc"]["value"]
    obs_format_orig = data_obs["path"][model]["orig"]["format"]
    path_nc_outputs = data_obs["path"]["nc"].replace(
        "@subreanalysis@", subreanalysis
    )
    # dates
    dtg_ini = args.dtg_ini
    dtg_end = args.dtg_end
    date_ini = datetime.strptime(str(dtg_ini), DTG_FORMAT)
    date_end = datetime.strptime(str(dtg_end), DTG_FORMAT)
    dates_to_find = pd.date_range(
        date_ini, date_end, freq="1h"
    ).to_pydatetime()

    # collect obs
    db = args.database
    file_logging = f"collect_{var_name}_{db}.log"
    configure_logging(file_logging)
    column_var = data_obs["BBDD"][db][obs_format_orig]["column_values"][var_name]
    # filename ("K" units) is diferent in BNDC and SIAR
    if (
        (db == "BNDC" or db == "SIAR")
        and (var_name == "Tx24h" or var_name == "Tn24h")
    ):
        var_get = var_get.replace("k", "K")
    logging.info(
        f"Collecting '{var_get}' info from '{db}' database. Column to get: "
        f"'{column_var}'"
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
            logging.info(f"Reading '{filename}'")
            df_day = pd.read_csv(
                filename,
                sep="\t",
                dtype={"IND": str},
            )
            if not df_day.empty:
                check_span_csv_date(df_day, date)
                ds = build_dataset_from_span_csv(
                    df=df_day,
                    date=date,
                    column=column_var,
                    var=var_name,
                    var_attrs=vars_descrp[var_name]
                )
                if os.path.isfile(file_nc):
                    logging.info(f"File '{file_nc}' found. Combining...")
                    with xr.open_dataset(file_nc) as ds_all:
                        ds_all = ds_all.load()
                    ds = check_stations_datasets(ds, ds_all)
                    ds = ds.assign_coords(stations=ds.stations.astype("<U18"))
                    ds_all = ds_all.assign_coords(
                        stations=ds_all.stations.astype("<U18")
                    )
                    if is_monot_incr(ds_all, ds) and ds.sizes["stations"] > 1:
                        # En el caso en que un timestep sólo contenga una
                        # estación, el dataset resultante de aplicar
                        # xr.combine_by_coords me esta generando una
                        # duplicidad. Es por ello que lo hackeo de esta forma
                        try:
                            ds_to_save = xr.combine_by_coords(
                                [ds_all, ds],
                                compat="no_conflicts",
                                combine_attrs="override",
                                join="outer",
                                fill_value=np.nan
                            )
                        except ValueError:
                            logging.warning(
                                "Resulting object does not have monotonic global "
                                "indexes along dimension 'stations'. Trying to "
                                "concat"
                            )
                            ds_to_save = concat_datasets(ds_all, ds)
                    else:
                        ds_to_save = concat_datasets(ds_all, ds)
                else:
                    ds_to_save = ds.copy()
                
                ds_to_save.to_netcdf(
                    file_nc, 
                    encoding={'time': {'units': 'seconds since 1950-01-01'}}
                )
                logging.info(f"New file '{file_nc}' saved")

    # move log file
    if os.path.isfile(os.path.join(path_save_nc, file_logging)):
        file_logging_old = file_logging
        date_now = datetime.now()
        file_logging = date_now.strftime(
            f"{file_logging.split('.')[0]}_%Y%m%d%H%M.log"
        )
        os.rename(file_logging_old, file_logging)
    shutil.move(file_logging, path_save_nc)


if __name__ == "__main__":
    main()
