import os
import argparse
import json
import math
import pandas as pd
from datetime import datetime
import cartopy.crs as ccrs

from visualization import create_figure_and_axes

region_limits = {"IP": [-10., 4., 35., 45.], "CI": [-18.5, 1., 27.5, 35.]}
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


def compute_n_rows_cols_for_n_panels(n_panels):
    """
    Compute the number of rows and columns of a figure composed by 'n_panels'
    panels and a maximum of 2 panels per row

    Args:
        n_panels (int): Number of panels of the figure

    """
    n_cols = min(n_panels, 2)
    n_rows = math.ceil(n_panels / 2)
    return n_rows, n_cols


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Plots the location of stations and their availability within a "
            "defined time period for a fixed variable. Plots are split by "
            "database."
        )
    )
    parser.add_argument(
        "--config_obs", type=str, help="obs configuration file [.json]"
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
            " Tn24h. Default is pcp24h"
        )
    )
    parser.add_argument(
        "--region", type=str, default="IP",
        help=(
            "region to plot. Possible values are 'IP': [-10., 4., 35., 45.]"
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
    path_obs = data_obs["path"]["new"]
    databases = list(data_obs["BBDD"].keys())
    n_databases = len(databases)
    # dates
    year_ini = args.year_ini
    year_end = args.year_end
    date_ini = datetime(year_ini, 1, 1)
    date_end = datetime(year_end, 12, 31, 23)
    dates_to_find = pd.date_range(
        date_ini, date_end, freq="1h"
    ).to_pydatetime()
    n_days = (date_end - date_ini).days
    # var
    var_name = args.var
    var_get = varname_conv[var_name]
    # region
    region_to_plot = args.region

    # loop for database
    dfs = {}
    for db in databases:
        # filename ("K" units) is diferent in BNDC and SIAR
        if db == "BNDC" or db == "SIAR":
            var_get = var_get.replace("k", "K")
        print(f"INFO: collecting '{db}' database info")
        # empty dataframe
        df = pd.DataFrame(
            [],
            columns=["LAT", "LON", "n_days_av"],
            index=pd.Index([], name="IND")
        )
        # loop for hour
        for date in dates_to_find:
            filename = date.strftime(
                os.path.join(
                    path_obs.replace("@bbdd@", db),
                    data_obs["BBDD"][db]["namefile"].replace(
                        "@var@", var_get
                    )
                )
            )
            # check file exists
            if os.path.isfile(filename):
                df_day = pd.read_csv(
                    filename, sep="\t", index_col="IND"
                )
                for station in df_day.index:
                    if station in df.index:
                        # another day with data for the registered station
                        df.loc[station, "n_days_av"] += 1
                    else:
                        # new station
                        df_copy = df_day.loc[[station], ["LAT", "LON"]].copy()
                        df_copy["n_days_av"] = 1
                        df = pd.concat([df.copy(), df_copy], axis=0).copy()

        # fraction of days with records for each station
        df["time_avail"] = df["n_days_av"] / n_days * 100.
        dfs[db] = df.copy()
        print(f"INFO: data collected from '{db}':\n{dfs[db]}")
        # reset name of variable after possible change in K
        var_get = varname_conv[var_name]

    # create figure
    n_rows, n_cols = compute_n_rows_cols_for_n_panels(n_databases)
    fig, axs = create_figure_and_axes(
        fig_height=4.5 * n_rows,
        ncols=n_cols,
        nrows=n_rows,
        title=f"Locations for {var_name}",
        projection="latlon",
        extent=region_limits[region_to_plot]
    )
    for id_row in range(n_rows):
        for id_col in range(n_cols):
            db_iter = databases[id_row * 2 + id_col]
            axs[id_row][id_col].set_title(db_iter, fontsize=8)
            sc = axs[id_row][id_col].scatter(
                dfs[db_iter]["LON"],
                dfs[db_iter]["LAT"],
                s=6.,
                c=dfs[db_iter]["time_avail"],
                cmap="Reds",
                vmin=0.,
                vmax=100.,
                edgecolor="black",
                zorder=3,
                transform=ccrs.PlateCarree()
            )
    cbar = fig.colorbar(
        sc,
        ax=axs.ravel().tolist(),
        orientation="vertical",
    )
    cbar.set_label(
        f"Time availability ({year_ini}-{year_end}) [%]", fontsize=8
    )
    cbar.ax.tick_params(labelsize=8)
    fig_name = (
        f"locations{region_to_plot}_{var_name}data_{year_ini}-{year_end}.png"
    )
    print(f"INFO: saving figure '{fig_name}' in current directory")
    fig.savefig(fig_name, dpi=300, bbox_inches='tight', pad_inches=0.05)


if __name__ == "__main__":
    main()
