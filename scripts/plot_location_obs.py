import os
import argparse
import json
import pandas as pd
from datetime import datetime
import xarray as xr
import matplotlib.pyplot as plt
import cartopy.crs as ccrs

from visualization import create_figure_and_axes

namefile_nc = "n_records_@var@_@bbdd@.nc"
region_plot_params = {
    "IP": {
        "proj": "latlon",
        "extent": [-10., 4.5, 35., 45.],
        "fig_hgt": 10.0,
        "size_point": 6.,
        "admins": True
    },
    "CI": {
        "proj": "latlon",
        "extent": [-18.5, -13.2, 27.5, 29.5],
        "fig_hgt": 8.0,
        "size_point": 10.,
        "admins": True
    },
    "FR": {
        "proj": "latlon",
        "extent": [-5., 10., 41., 52.],
        "fig_hgt": 10.0,
        "size_point": 8.,
        "admins": True
    },
    "IBxxl": {
        "proj": "lambert",
        "extent": [-22., 9.0, 25.5, 47.5],
        "fig_hgt": 10.0,
        "size_point": 10.,
        "admins": False
    }
}
vars_surface = ["pcp24h", "Tx24h", "Tn24h"]


def read_json(file_json):
    """
    Load data from JSON file

    Args:
        file_json (str): Filename of the JSON file

    """
    with open(file_json, 'r') as file:
        data = json.load(file)
    return data


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Plots the location of stations and their availability within a "
            "defined time period for a fixed variable. Plots are split by "
            "month and database."
        )
    )
    parser.add_argument(
        "--config_obs", type=str, help="obs configuration file [.json]"
    )
    parser.add_argument(
        "--database", type=str, help="name of the database to be processed"
    )
    parser.add_argument(
        "--var", type=str, default="pcp24h",
        help=(
            "variable to get the summary. Possible values are: pcp24h, Tx24h,"
            " Tn24h, mslp, pcp6h, rh2m, T2m, ws10m. Default is pcp24h"
        )
    )
    parser.add_argument(
        "--region", type=str, default="IP",
        help=(
            "region to plot. Possible values are 'IP': [-10., 4.5, 35., 45.]"
            " and 'CI': [-18.5, -13.2, 27.5, 29.5]. Default is IP"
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
    if args.var in vars_surface:
        subreanalysis = "IBERA_Land"
        max_records = 31
    else:
        subreanalysis = "IBERA"
        max_records = 31 * 8
    path_nc = data_obs["path"]["nc"].replace("@subreanalysis@", subreanalysis)
    path_maps = data_obs["path"]["maps"].replace(
        "@subreanalysis@", subreanalysis
    )
    if args.database:
        databases = [args.database]
    else:
        databases = list(data_obs["BBDD"].keys())
    # var
    var_name = args.var
    var_nc = f"n_records_{var_name}"
    # region
    region_to_plot = args.region
    fig_hgt = region_plot_params[region_to_plot]["fig_hgt"]
    map_ext = region_plot_params[region_to_plot]["extent"]
    lon_min, lon_max, lat_min, lat_max = map_ext
    size_point = region_plot_params[region_to_plot]["size_point"]
    proj_map = region_plot_params[region_to_plot]["proj"]
    show_admins = region_plot_params[region_to_plot]["admins"]

    # loop for database
    for db in databases:
        print(f"INFO: collecting '{db}' database info")
        # load dataset
        filename_nc = os.path.join(
            path_nc.replace("@bbdd@", db),
            namefile_nc.replace("@var@", var_name).replace("@bbdd@", db)
        )
        ds = xr.open_dataset(filename_nc)
        dates = pd.to_datetime(ds.time.values)
        # loop for date
        for date in dates:
            # data filtering
            data_date = ds[var_nc].sel(time=date)
            mask_region = (
                (data_date.lat >= lat_min) & (data_date.lat <= lat_max) &
                (data_date.lon >= lon_min) & (data_date.lon <= lon_max)
            )
            try:
                data_filter_region = data_date.where(mask_region, drop=True)
                data_filter = data_filter_region.where(
                    data_filter_region > 0, drop=True
                )
                if data_filter.size > 0:
                    is_empty = False
                else:
                    is_empty = True
            except ValueError:
                is_empty = True
            if not is_empty:
                lats = data_filter.lat.values
                lons = data_filter.lon.values
                values = data_filter.values
                # create fig
                fig, axs = create_figure_and_axes(
                    fig_height=fig_hgt,
                    title=f"{db}\nLocations for {var_name}",
                    projection=proj_map,
                    extent=map_ext,
                    draw_admin_levels=show_admins
                )
                sc = axs[0][0].scatter(
                    data_filter.lon.values,
                    data_filter.lat.values,
                    s=size_point,
                    c=data_filter.values,
                    cmap="Reds",
                    vmin=0,
                    vmax=max_records,
                    edgecolor="black",
                    linewidths=0.5,
                    zorder=3,
                    transform=ccrs.PlateCarree()
                )
                cbar = fig.colorbar(
                    sc, ax=axs[0][0], orientation="vertical", shrink=0.9
                )
                cbar.set_label(
                    (
                        "Number of records available (month: "
                        f"{date.strftime('%Y%m')})"
                    ),
                    fontsize=8
                )
                cbar.ax.tick_params(labelsize=8)
                # save fig
                path_destin = date.strftime(
                    (
                        path_maps.replace("@bbdd@", db)
                                 .replace("@region@", region_to_plot)
                    )
                )
                os.makedirs(path_destin, exist_ok=True)
                fig_name = date.strftime(
                    os.path.join(
                        path_destin,
                        f"locations_{db}_{var_name}_{region_to_plot}_%Y%m.png"
                    )
                )
                print(f"INFO: saving figure '{fig_name}'")
                fig.savefig(
                    fig_name, dpi=300, bbox_inches="tight", pad_inches=0.05
                )
                plt.close(fig)

        ds.close()


if __name__ == "__main__":
    main()
