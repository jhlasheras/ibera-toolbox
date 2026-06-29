#!/usr/bin/env python

"""
Titanlib QC + GridPP pipeline

This script loads observations, runs Titanlib QC,
performs GridPP interpolation and saves the analysis.

Examples
--------
Single date:

    python pipeline_titanlib_gridpp.py \
        --date 2012-02-10 \
        --variable tmax \
        --outdir ./results

Date range:

    python pipeline_titanlib_gridpp.py \
        --start-date 2012-02-01 \
        --end-date 2012-02-29 \
        --variable precip \
        --outdir ./results

Full year:

    python pipeline_titanlib_gridpp.py \
        --year 2012 \
        --variable tmax \
        --outdir ./results_2012

Outputs
-------
obs_raw_<var>_<date>.parquet
obs_qc_<var>_<date>.parquet
obs_gridpp_<var>_<date>.parquet
analysis_gridpp_<var>_<date>.nc
"""

import argparse
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from eccodes import *   

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.analysis.gridpp_interp import get_mdt_orography, gridpp_interp  # noqa: E402
from src.analysis.krigging import load_observations  # noqa: E402
from src.analysis.titanlib_qc import QCController  # noqa: E402
from src.utils.utils import load_obs_config, load_paths_config  # noqa: E402
from src.utils.xarrayutils import read_grib  # noqa: E402



VARIABLE_CONFIG = {
    "tmax": {
        "obs_var": "Tx24h",
        "qc_config": "config/paramstitan_Tmax.yaml",
        "qc_offset": 273.15,
        "grib_short_name": "tmax",
        "grib_var": "mx2t",
        "bg_var": "tmax",
        "bg_dir": "tmax",
        "forecast_step": "024",
        "convert_background": lambda da: da - 273.15,
    },
    "tmin": {
        "obs_var": "Tn24h",
        "qc_config": "config/paramstitan_Tmax.yaml",
        "qc_offset": 273.15,
        "grib_short_name": "tmin",
        "grib_var": "mn2t",
        "bg_var": "tmin",
        "bg_dir": "tmin",
        "forecast_step": "024",
        "convert_background": lambda da: da - 273.15,
    },
    "precip": {
        "obs_var": "pcp24h",
        "qc_config": "config/paramstitan_pcp24h.yaml",
        "qc_offset": 0.0,
        "grib_short_name": "tp",
        "grib_var": "tp",
        "bg_var": "tp",
        "bg_dir": "ppt0606",
        "forecast_step": "030",
        "convert_background": lambda da: da,
    },
}


def parse_args():

    parser = argparse.ArgumentParser(
        description="""
    Load observations, run Titanlib QC and GridPP interpolation,
    and save the resulting analysis field.
    """
    )
    parser.add_argument("--date", default=None, help="Single date YYYY-MM-DD")
    parser.add_argument("--start-date", default=None, help="Start date YYYY-MM-DD")
    parser.add_argument("--end-date", default=None, help="End date YYYY-MM-DD")
    parser.add_argument("--year", type=int, default=None, help="Run full year")
    parser.add_argument(
        "--variable",
        choices=VARIABLE_CONFIG.keys(),
        default="tmax",
        help="Variable preset: tmax uses Tx24h/mx2t, precip uses pcp24h/tp.",
    )
    parser.add_argument("--dbs", nargs="+", default=["BNDC", "SIAR", "SEMA", "IPMA", "SNIRH"])
    parser.add_argument("--outdir", default="./pipeline_titanlib_gridpp")
    parser.add_argument("--path-fg", default=None)
    parser.add_argument("--orography", default=None)
    parser.add_argument("--config-paths", default=str(REPO_ROOT / "config" / "config_paths.json"))
    parser.add_argument("--config-obs", default=None)
    parser.add_argument("--Lx", type=int, default=10_000)
    parser.add_argument("--Ly", type=int, default=400)
    parser.add_argument("--ratio", type=float, default=0.2)
    parser.add_argument("--max-points", type=int, default=20)
    parser.add_argument("--no-mdt", action="store_true")
    parser.add_argument("--plot-qc", action="store_true")
    parser.add_argument("--structure", choices=["Barnes", "Toar"], default="Barnes")
    return parser.parse_args()


def get_background_filename(date, cfg, paths_cfg, path_fg=None):
    datestr = date.strftime("%Y%m%d")
    if path_fg is None:
        path_fg = f"{paths_cfg['gridpp']['first_guess'].rstrip('/')}/{cfg['bg_dir']}"

    file_fg = (
        f"{path_fg}/{date.year}/{datestr[4:6]}/"
        f"fc{datestr}00+{cfg['forecast_step']}"
    )
    return file_fg


def load_background(date, cfg, paths_cfg, path_fg=None):
    
    if path_fg is None:
        path_fg = f"{paths_cfg['gridpp']['first_guess'].rstrip('/')}/{cfg['bg_dir']}"

    file_fg = get_background_filename(date, cfg, paths_cfg, path_fg)

    ds_fg = read_grib(file_fg, var=cfg["grib_short_name"])
    ds_fg[cfg["grib_var"]] = cfg["convert_background"](ds_fg[cfg["grib_var"]])

    if cfg["grib_var"] != cfg["bg_var"]:
        ds_fg = ds_fg.rename({cfg["grib_var"]: cfg["bg_var"]})

    return ds_fg.rio.write_crs("EPSG:4326")


def format_obs_for_qc(df_obs, obs_var, qc_offset=0.0):
    df_qc = df_obs.rename(columns={"id": "ID", "alt": "height"}).copy()
    df_qc["DB"] = df_qc.get("bbdd", "all")
    df_qc = df_qc[["ID", "lat", "lon", "height", obs_var, "DB"]]
    df_qc = df_qc.dropna(subset=["ID", "lat", "lon", "height", obs_var])
    if qc_offset:
        df_qc[obs_var] = df_qc[obs_var] + qc_offset
    return df_qc.set_index("ID")


def format_qc_for_gridpp(df_qc, obs_var, qc_offset=0.0):
    df_gridpp = df_qc[df_qc["QC"] == 0].copy()
    if qc_offset:
        df_gridpp[obs_var] = df_gridpp[obs_var] - qc_offset
    df_gridpp = df_gridpp.reset_index().rename(
        columns={"ID": "id", "height": "alt"}
    )
    df_gridpp = df_gridpp.dropna(subset=["lon", "lat", "alt", obs_var])
    return df_gridpp[["id", "lon", "lat", "alt", obs_var, "DB", "QC"]]


def get_dates(args):
    if args.year is not None:
        return pd.date_range(
            f"{args.year}-01-01",
            f"{args.year}-12-31",
            freq="D"
        ).to_pydatetime()

    if args.start_date is not None and args.end_date is not None:
        return pd.date_range(
            args.start_date,
            args.end_date,
            freq="D"
        ).to_pydatetime()

    if args.date is not None:
        return [datetime.strptime(args.date, "%Y-%m-%d")]

    raise ValueError("Use --date, --start-date/--end-date, or --year")


def save_analysis_grib(ds, template_grib, outfile, variable):   

    values = ds[variable].values.flatten()

    with open(template_grib, "rb") as fin:
        gid = codes_grib_new_from_file(fin)

        codes_set_values(gid, values)

        with open(outfile, "wb") as fout:
            codes_write(gid, fout)

        codes_release(gid)



def run_one_day(args, date):
    datestr = date.strftime("%Y%m%d")
    dtg = f"{datestr}00"

    cfg = VARIABLE_CONFIG[args.variable]
    obs_var = cfg["obs_var"]
    bg_var = cfg["bg_var"]
    structure = args.structure

    paths_cfg = load_paths_config(args.config_paths)
    load_obs_config(args.config_obs)
    orography = args.orography or paths_cfg["gridpp"]["orography"]

    #outdir = Path(args.outdir)
    outdir = paths_cfg["gridpp"]["analysis_output"]
    outdir = Path(F"{outdir}{datestr[0:4]}/{datestr[4:6]}/{datestr[6:8]}/")
    outdir_obs = Path(F"{outdir}/observations/")
    outdir.mkdir(parents=True, exist_ok=True)
    outdir_obs.mkdir(parents=True, exist_ok=True)

    print(f"INFO: processing {datestr} {args.variable}")
    print(f"INFO: loading observations {datestr} {args.dbs} {obs_var}")
    df_obs = load_observations(date, args.dbs, variable=obs_var, config_obs=args.config_obs)
    df_obs = df_obs.dropna(subset=["lon", "lat", "alt", obs_var]).copy()
    if len(df_obs) == 0:
        raise ValueError(f"No observations found for {datestr} {obs_var}")

    obs_raw_file = outdir_obs / f"obs_raw_{args.variable}_{datestr}.parquet"
    df_obs.to_parquet(obs_raw_file, index=False)

    print(f"INFO: running titanlib QC with {len(df_obs)} observations")
    df_qc_input = format_obs_for_qc(
        df_obs,
        obs_var,
        qc_offset=cfg["qc_offset"],
    )
    qc = QCController(
        str(REPO_ROOT / cfg["qc_config"]),
        obs_var,
        dtg=dtg,
        data=df_qc_input,
    )
    qc.run_qc()

    df_qc = qc.get_qc()
    qc_file = outdir_obs / f"obs_qc_{args.variable}_{datestr}.parquet"
    df_qc.to_parquet(qc_file)

    if args.plot_qc:
        qc.plot_qc(str(outdir_obs / f"qc_{args.variable}_{datestr}.png"))

    df_gridpp = format_qc_for_gridpp(
        df_qc,
        obs_var,
        qc_offset=cfg["qc_offset"],
    )
    gridpp_obs_file = outdir_obs / f"obs_gridpp_{args.variable}_{datestr}.parquet"
    df_gridpp.to_parquet(gridpp_obs_file, index=False)

    if len(df_gridpp) < 3:
        raise ValueError(f"Only {len(df_gridpp)} stations passed QC; need >= 3")

    print(f"INFO: loading background and running GridPP with {len(df_gridpp)} stations")
    ds_fg = load_background(date, cfg, paths_cfg, path_fg=args.path_fg)
    ds_mdt = None if args.no_mdt else get_mdt_orography(orography)

    ds_analysis = gridpp_interp(
        ds_fg,
        df_gridpp,
        max_points=args.max_points,
        Lx=args.Lx,
        Ly=args.Ly,
        ratio=args.ratio,
        structure=structure,
        var_bg=bg_var,
        x_bg="longitude",
        y_bg="latitude",
        var_obs=obs_var,
        x_obs="lon",
        y_obs="lat",
        ds_mdt=ds_mdt,
    )
    ds_analysis[bg_var].attrs.update(
        {
            "long_name": f"GridPP analysis after titanlib QC for {obs_var}",
            "gridpp_Lx": args.Lx,
            "gridpp_Ly": args.Ly if not args.no_mdt else np.nan,
            "gridpp_ratio": args.ratio,
            "gridpp_max_points": args.max_points,
            "Obs_DDBB": ', '.join(args.dbs), 
            "n_obs_raw": len(df_obs),
            "n_obs_qc_ok": len(df_gridpp),
        }
    )

    file_fg = get_background_filename(date, cfg, paths_cfg, path_fg=args.path_fg)

    if args.variable == 'precip':
        datestr_pcp = (date + timedelta(days=1)).strftime("%Y%m%d")
        analysis_file = outdir / f"an{datestr_pcp}06_000.nc"
        ds_analysis[bg_var].attrs["long_name2"] = f"Accumulated pcp24 from the previous day at 06 UTC to the present day at 06 UTC."

    else:
        analysis_file = outdir / f"an{datestr}00_000{cfg['bg_var']}.nc"
        ds_analysis[bg_var].attrs["long_name2"] = f"{cfg['bg_var']} during present day (24h)"
        # convert to Kelvin
        ds_analysis[bg_var] = ds_analysis[bg_var] + 273.15

    ds_analysis.to_netcdf(analysis_file)

    save_analysis_grib(ds_analysis, 
                       template_grib=file_fg, 
                       outfile=analysis_file.with_suffix(".grib2"), 
                       variable=bg_var)

    print(f"INFO: saved raw observations: {obs_raw_file}")
    print(f"INFO: saved QC observations: {qc_file}")
    print(f"INFO: saved GridPP observations: {gridpp_obs_file}")
    print(f"INFO: saved analysis field: {analysis_file}")


def main():
    args = parse_args()

    for date in get_dates(args):
        try:
            run_one_day(args, date)
        except Exception as e:
            print(f"ERROR: failed {date:%Y-%m-%d}: {e}")

if __name__ == "__main__":
    main()
