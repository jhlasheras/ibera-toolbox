
import xarray as xr 
import pandas as pd
from datetime import datetime, timedelta
import numpy as np
import argparse
import os
import sys
from pathlib import Path


from src.utils.dfutils import mask_country_df
from src.utils.xarrayutils import mask_country, get_dem_iberia


from src.analysis.krigging import *
from src.analysis.gridpp_interp import (
    get_mdt_orography,
    gridpp_interp,
    safe_ratio_name,
    validate_analysis,
)
from src.plotting.visualization import plot_map
from src.utils.xarrayutils import *
from src.utils.utils import load_obs_config, load_paths_config

from tqdm import tqdm


REPO_ROOT = Path(__file__).resolve().parents[1]


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument("--Lx", type=int, required=True)
    parser.add_argument("--Ly", type=int, required=True)
    parser.add_argument("--ratio", type=float, required=True)

    parser.add_argument(
        "--variable",
        choices=["tmax", "tmin", "precip", "precip3"],
        default="tmax",
        help="Variable preset to process: tmax uses Tx24h/mx2t, tmin uses Tn24h/mn2t, precip uses pcp24h/tp.",
    )
    parser.add_argument("--start", type=str, default="2012-01-01")
    parser.add_argument("--end", type=str, default="2012-06-30")

    parser.add_argument(
        "--path-fg",
        type=str,
        default=None,
        help="Background directory. Defaults to <gridpp.first_guess>/<bg_dir> from config_paths.",
    )
    parser.add_argument("--config-paths", default=str(REPO_ROOT / "config" / "config_paths.json"))
    parser.add_argument("--config-obs", default=None)
    parser.add_argument("--outdir", type=str, default="./gridpp_scores")

    parser.add_argument("--max-points", type=int, default=20)
    parser.add_argument("--frac-val", type=float, default=0.10)

    parser.add_argument("--depend", choices=["indep", "noindep"], default="indep")
    parser.add_argument("--structure", choices=["Barnes", "Toar"], default="Barnes")

    return parser.parse_args()

VARIABLE_CONFIG = {
    "tmax": {
        "obs_var": "Tx24h",
        "grib_short_name": "tmax",
        "grib_var": "mx2t",  #ECMWF
        "bg_var": "tmax",
        "bg_dir": "tmax",
        "forecast_step": "024",
        "convert_background": lambda da: da, # - 273.15, # uncomment to convert to Celsius
    },
    "tmin": {
        "obs_var": "Tn24h",
        "grib_short_name": "tmin",
        "grib_var": "mn2t",
        "bg_var": "tmin",
        "bg_dir": "tmin",
        "forecast_step": "024",
        "convert_background": lambda da: da, # - 273.15, # uncomment to convert to Celsius
    },
    "precip": {
        "obs_var": "pcp24h",
        "grib_short_name": "tp",
        "grib_var": "tp",
        "bg_var": "tp",
        "bg_dir": "ppt0606",
        "forecast_step": "030",
        "convert_background": lambda da: da,
    },
    "precip3": {
        "obs_var": "pcp24h",
        "grib_short_name": "tp",
        "grib_var": "tp",
        "bg_var": "tp",
        "bg_dir": "ppt0606a3",
        "forecast_step": "030",
        "convert_background": lambda da: da,
    },
}


def main():
    args = parse_args()

    Lx = args.Lx
    Ly = args.Ly
    ratio = args.ratio
    structure = args.structure
    depend = args.depend
    var_cfg = VARIABLE_CONFIG[args.variable]
    obs_var = var_cfg["obs_var"]
    bg_var = var_cfg["bg_var"]
    paths_cfg = load_paths_config(args.config_paths)
    load_obs_config(args.config_obs)
    path_fg = args.path_fg
    if path_fg is None:
        path_fg = f'{paths_cfg["gridpp"]["first_guess"].rstrip("/")}/{var_cfg["bg_dir"]}'

    if structure == "Barnes":
        outdir = args.outdir
    else:
        outdir = F"{args.outdir}_{structure}"

    os.makedirs(outdir, exist_ok=True)

    ds_mdt = get_mdt_orography(paths_cfg["gridpp"]["orography"])

    dates = pd.date_range(args.start, args.end, freq="D")

    rows = []

    for date in dates:
        datestr = date.strftime("%Y%m%d")
        print(f"\n===== {datestr} | Lx={Lx} Ly={Ly} ratio={ratio} =====")

        try:
            # -------------------------
            # Observaciones
            # -------------------------
            df = load_observations(date, "BNDC", variable=obs_var, config_obs=args.config_obs)

            df = df.dropna(subset=["lon", "lat", "alt", obs_var]).copy()

            if len(df) < 20:
                print(f"{datestr}: pocas observaciones")
                continue

            df = df.sort_values("id").reset_index(drop=True)

            if depend == "indep":
                df_val = df.sample(
                    frac=args.frac_val,
                    random_state=int(datestr),
                )
                df_train = df.drop(df_val.index)
            else:
                df_val = df.copy()
                df_train = df.copy()

            if len(df_val) < 3:
                print(f"{datestr}: pocas estaciones de validación")
                continue

            # -------------------------
            # Background HARMONIE
            # -------------------------
            file_fg = (
                f"{path_fg}/{date.year}/{datestr[4:6]}/"
                f"fc{datestr}00+{var_cfg['forecast_step']}"
            )

            ds_fg = read_grib(file_fg, var=var_cfg["grib_short_name"])

            ds_fg[var_cfg["grib_var"]] = var_cfg["convert_background"](
                ds_fg[var_cfg["grib_var"]]
            )
            if var_cfg["grib_var"] != bg_var:
                ds_fg = ds_fg.rename({var_cfg["grib_var"]: bg_var})
            ds_fg = ds_fg.rio.write_crs("EPSG:4326")

            da_bg = ds_fg[bg_var]

            # -------------------------
            # Métricas background
            # -------------------------
            _, metrics_bg = validate_analysis(
                df_val,
                da=da_bg,
                obs_var=obs_var,
                new_col="bg",
            )

            rows.append({
                "date": date,
                "method": "background",
                "Lx": np.nan,
                "Ly": np.nan,
                "ratio": np.nan,
                "use_mdt": False,
                "rmse": metrics_bg.get("rmse", np.nan),
                "mae": metrics_bg.get("mae", np.nan),
                "r2": metrics_bg.get("r2", np.nan),
                "corr": metrics_bg.get("corr", np.nan),
                "n_obs_total": len(df),
                "n_train": len(df_train),
                "n_val": len(df_val),
                "val_ids": ",".join(df_val["id"].astype(str).values),
                "error": None,
            })

            print(
                f"{datestr} | BG | "
                f"RMSE={metrics_bg.get('rmse', np.nan):.3f}"
            )

            # -------------------------
            # GridPP con MDT
            # -------------------------
            try:
                ds_gridpp_mdt = gridpp_interp(
                    ds_fg,
                    df_train,
                    max_points=args.max_points,
                    Lx=Lx,
                    Ly=Ly,
                    ratio=ratio,
                    structure=structure,
                    var_bg=bg_var,
                    x_bg="longitude",
                    y_bg="latitude",
                    var_obs=obs_var,
                    x_obs="lon",
                    y_obs="lat",
                    ds_mdt=ds_mdt,
                )

                da_gridpp_mdt = ds_gridpp_mdt[bg_var]

                _, metrics_mdt = validate_analysis(
                    df_val,
                    da=da_gridpp_mdt,
                    obs_var=obs_var,
                    new_col="gridpp_mdt",
                )

                rows.append({
                    "date": date,
                    "method": "gridpp_mdt",
                    "Lx": Lx,
                    "Ly": Ly,
                    "ratio": ratio,
                    "use_mdt": True,
                    "rmse": metrics_mdt.get("rmse", np.nan),
                    "mae": metrics_mdt.get("mae", np.nan),
                    "r2": metrics_mdt.get("r2", np.nan),
                    "corr": metrics_mdt.get("corr", np.nan),
                    "n_obs_total": len(df),
                    "n_train": len(df_train),
                    "n_val": len(df_val),
                    "val_ids": ",".join(df_val["id"].astype(str).values),
                    "error": None,
                })

                print(
                    f"{datestr} | MDT | "
                    f"RMSE={metrics_mdt.get('rmse', np.nan):.3f}"
                )

            except Exception as e:
                print(f"{datestr} | error GridPP MDT: {e}")

                rows.append({
                    "date": date,
                    "method": "gridpp_mdt",
                    "Lx": Lx,
                    "Ly": Ly,
                    "ratio": ratio,
                    "use_mdt": True,
                    "rmse": np.nan,
                    "mae": np.nan,
                    "r2": np.nan,
                    "corr": np.nan,
                    "n_obs_total": len(df),
                    "n_train": len(df_train),
                    "n_val": len(df_val),
                    "val_ids": ",".join(df_val["id"].astype(str).values),
                    "error": str(e),
                })

            # -------------------------
            # GridPP sin MDT
            # -------------------------
            try:
                ds_gridpp_nomdt = gridpp_interp(
                    ds_fg,
                    df_train,
                    max_points=args.max_points,
                    Lx=Lx,
                    Ly=Ly,
                    ratio=ratio,
                    structure=structure,
                    var_bg=bg_var,
                    x_bg="longitude",
                    y_bg="latitude",
                    var_obs=obs_var,
                    x_obs="lon",
                    y_obs="lat",
                    ds_mdt=None,
                )

                da_gridpp_nomdt = ds_gridpp_nomdt[bg_var]

                _, metrics_nomdt = validate_analysis(
                    df_val,
                    da=da_gridpp_nomdt,
                    obs_var=obs_var,
                    new_col="gridpp_nomdt",
                )

                rows.append({
                    "date": date,
                    "method": "gridpp_nomdt",
                    "Lx": Lx,
                    "Ly": np.nan,
                    "ratio": ratio,
                    "use_mdt": False,
                    "rmse": metrics_nomdt.get("rmse", np.nan),
                    "mae": metrics_nomdt.get("mae", np.nan),
                    "r2": metrics_nomdt.get("r2", np.nan),
                    "corr": metrics_nomdt.get("corr", np.nan),
                    "n_obs_total": len(df),
                    "n_train": len(df_train),
                    "n_val": len(df_val),
                    "val_ids": ",".join(df_val["id"].astype(str).values),
                    "error": None,
                })

                print(
                    f"{datestr} | NO MDT | "
                    f"RMSE={metrics_nomdt.get('rmse', np.nan):.3f}"
                )

            except Exception as e:
                print(f"{datestr} | error GridPP NO MDT: {e}")

                rows.append({
                    "date": date,
                    "method": "gridpp_nomdt",
                    "Lx": Lx,
                    "Ly": np.nan,
                    "ratio": ratio,
                    "use_mdt": False,
                    "rmse": np.nan,
                    "mae": np.nan,
                    "r2": np.nan,
                    "corr": np.nan,
                    "n_obs_total": len(df),
                    "n_train": len(df_train),
                    "n_val": len(df_val),
                    "val_ids": ",".join(df_val["id"].astype(str).values),
                    "error": str(e),
                })

        except Exception as e:
            print(f"{datestr}: error general -> {e}")

            rows.append({
                "date": date,
                "method": "failed_day",
                "Lx": Lx,
                "Ly": Ly,
                "ratio": ratio,
                "use_mdt": np.nan,
                "rmse": np.nan,
                "mae": np.nan,
                "r2": np.nan,
                "corr": np.nan,
                "n_obs_total": np.nan,
                "n_train": np.nan,
                "n_val": np.nan,
                "val_ids": None,
                "error": str(e),
            })

    # -------------------------
    # Guardar resultados
    # -------------------------
    df_scores = pd.DataFrame(rows)
    df_scores["date"] = pd.to_datetime(df_scores["date"])

    ratio_name = safe_ratio_name(ratio)

    outfile = (
        f"scores_{args.variable}_Lx{Lx}_Ly{Ly}_ratio{ratio_name}_"
        f"{args.start.replace('-', '')}_{args.end.replace('-', '')}.parquet"
    )

    outfile = os.path.join(outdir, outfile)

    df_scores.to_parquet(outfile, index=False)

    print(f"\nGuardado: {outfile}")


if __name__ == "__main__":
    main()
