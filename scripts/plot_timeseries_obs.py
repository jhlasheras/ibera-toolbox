import argparse

from src.utils.utils import load_obs_config
from src.plotting.visualization import create_figure_and_axes
from src.plotting.plot_time_evolution import plot_monthly_obs_ts

NAMEFILE_NC = "n_records_@var@_@bbdd@.nc"
VARS_SURFACE = ["pcp24h", "Tx24h", "Tn24h"]


def main():
    parser = argparse.ArgumentParser(
        description=(
            ""
        )
    )
    parser.add_argument(
        "--config_obs", type=str, help="obs configuration file [.json]"
    )
    parser.add_argument(
        "--database", type=str, help="name of the database to be plotted"
    )
    parser.add_argument(
        "--var", type=str, default="pcp24h",
        help=(
            "variable to plot timeseries. Possible values are: pcp24h, Tx24h,"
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
    data_obs = load_obs_config(args.config_obs)
    if args.var in VARS_SURFACE:
        subreanalysis = "IBERA_Land"
        format_obs = "ascii"
    else:
        subreanalysis = "IBERA"
        format_obs = "bufr"
    path_nc = data_obs["path"]["nc"].replace("@subreanalysis@", subreanalysis)
    path_ts = data_obs["path"]["timeseries"].replace(
        "@subreanalysis@", subreanalysis
    )

    # var
    var_name = args.var
    var_nc = f"n_records_{var_name}"

    # databases to plot
    if args.database:
        databases = [args.database]
    else:
        databases = []
        all_db = list(data_obs["BBDD"].keys())
        for db in all_db:
            try:
                vars_available = list(data_obs["BBDD"][db][format_obs]["column_values"].keys())
            except KeyError:
                vars_available = []
            if args.var in vars_available:
                databases.append(db)

    # plotting
    plot_monthly_obs_ts(
        path_data=path_nc,
        path_output=path_ts,
        fuentes=databases,
        variable=var_name,
        font_size=10,
        save_fig=True
    )


if __name__ == "__main__":
    main()
