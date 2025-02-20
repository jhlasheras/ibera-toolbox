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
region_limits = {"IP": [-10., 4.5, 35., 45.], "CI": [-18.5, 1., 27.5, 35.]}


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
        "--var", type=str, default="pcp24h",
        help=(
            "variable to plot. Possible values are: pcp24h, Tx24h,"
            " Tn24h. Default is pcp24h"
        )
    )
    parser.add_argument(
        "--region", type=str, default="IP",
        help=(
            "region to plot. Possible values are 'IP': [-10., 4.5, 35., 45.]"
            " and 'CI': [-18.5, 1., 27.5, 35.]"
        )
    )

    args = parser.parse_args()
    if not args.config_obs:
        raise ValueError(
            "Config file for observations not found. Please add the file "
            "with the '--config_obs' argument"
        )

    # obs info
    data_obs = read_json(args.config_obs)
    path_nc = data_obs["path"]["nc"]
    path_maps = data_obs["path"]["maps"]
    databases = list(data_obs["BBDD"].keys())
    # var
    var_name = args.var
    var_nc = f"n_records_{var_name}"
    # region
    region_to_plot = args.region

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
            data_date = ds[var_nc].sel(time=date)
            data_filter = data_date.where(data_date > 0, drop=True)
            lats = data_filter.lat.values
            lons = data_filter.lon.values
            values = data_filter.values
            # create fig
            fig, axs = create_figure_and_axes(
                fig_height=10.0,
                title=f"{db}\nLocations for {var_name}",
                projection="latlon",
                extent=region_limits[region_to_plot]
            )
            sc = axs[0][0].scatter(
                data_filter.lon.values,
                data_filter.lat.values,
                s=6.,
                c=data_filter.values,
                cmap="Reds",
                vmin=0,
                vmax=31,
                edgecolor="black",
                linewidths=0.5,
                zorder=3,
                transform=ccrs.PlateCarree()
            )
            cbar = fig.colorbar(
                sc, ax=axs[0][0], orientation="vertical", shrink=0.9
            )
            cbar.set_label(
                f"Number of days available (month: {date.strftime('%Y%m')})",
                fontsize=8
            )
            cbar.ax.tick_params(labelsize=8)
            # save fig
            path_destin = date.strftime(
                (path_maps.replace("@bbdd@", db)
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
            fig.savefig(fig_name, dpi=300, bbox_inches='tight', pad_inches=0.05)
            plt.close(fig)
        
        ds.close()


if __name__ == "__main__":
    main()
