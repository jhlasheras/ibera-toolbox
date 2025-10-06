import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
import os, re, glob
from itables import show

from datetime import datetime, timedelta
import numpy as np
from pathlib import Path

# Base directory containing subfolders like YYYYMMDDHH/ccma.db
BASE_DIR = "/ec/res4/hpcperm/esp9013/obsmon_ibera/IBERA2/extract/ccma"

# If you want to use an explicit file list instead of scanning:
EXPLICIT_FILES = None  # e.g.: ["/.../1999092200/ccma.db", "/.../1999092300/ccma.db"]

# ---------- Utilities ----------
DTG_RE = re.compile(r"(\d{10})(?=/ccma\.db$)")

def _dtg_from_path(db_path: str):
    """Try to extract DTG (YYYYMMDDHH) from the path."""
    m = DTG_RE.search(db_path.replace("\\", "/"))
    return m.group(1) if m else None

def _read_one_db(db_path: str) -> pd.DataFrame:
    """
    Read minimal columns from obsmon, set DTG as datetime,
    aggregate by obname+varname and return a DF with:
    [dtg, obname, varname, nobs_total_sum, fg_bias_total_wmean]
    """
    with sqlite3.connect(db_path) as con:
        # Read only the needed columns
        q = """
            SELECT DTG, obname, varname, nobs_total, fg_bias_total
            FROM obsmon
        """
        df = pd.read_sql_query(q, con)

    # DTG: prefer the value stored in the table; if missing, fallback to the path
    if "DTG" in df.columns and df["DTG"].notna().any():
        # Ensure string and convert
        dtg_str = df["DTG"].astype(str).str.slice(0, 10)  # in case it comes with .0
        dtg_parsed = pd.to_datetime(dtg_str, format="%Y%m%d%H", errors="coerce")
        df["dtg"] = dtg_parsed
        # If there were multiple DTGs (rare in a single file), this still works.
    else:
        dtg_str = _dtg_from_path(db_path)
        df["dtg"] = pd.to_datetime(dtg_str, format="%Y%m%d%H") if dtg_str else pd.NaT

    # Numeric types
    df["nobs_total"] = pd.to_numeric(df["nobs_total"], errors="coerce").fillna(0)
    df["fg_bias_total"] = pd.to_numeric(df["fg_bias_total"], errors="coerce")

    # Aggregate by dtg × obname × varname
    df["wbias"] = df["nobs_total"] * df["fg_bias_total"]
    grp = (df.groupby(["dtg", "obname", "varname"], dropna=False)
             .agg(nobs_total_sum=("nobs_total", "sum"),
                  wbias_sum=("wbias", "sum"))
             .reset_index())
    # Weighted mean (avoid division by zero)
    grp["fg_bias_total_wmean"] = np.where(
        grp["nobs_total_sum"] > 0,
        grp["wbias_sum"] / grp["nobs_total_sum"],
        np.nan
    )
    grp = grp.drop(columns=["wbias_sum"])
    return grp

def load_all_ccma(base_dir: str, explicit_files=None) -> pd.DataFrame:
    """Scan for files or use an explicit list, then concatenate all aggregates."""
    if explicit_files:
        files = [str(p) for p in explicit_files]
    else:
        # Look for .../YYYYMMDDHH/ccma.db
        files = sorted(glob.glob(os.path.join(base_dir, "*/ccma.db")))
    if not files:
        raise FileNotFoundError(f"No ccma.db files found under: {base_dir}")

    frames = []
    for f in files:
        try:
            frames.append(_read_one_db(f))
        except Exception as e:
            print(f"[WARNING] Failed reading {f}: {e}")
    if not frames:
        raise RuntimeError("Could not read any ccma.db file")
    out = pd.concat(frames, ignore_index=True).sort_values("dtg")
    return out


def add_running_stats(df, window="24H", weighted_bias=True, nobs_mode="mean", min_periods=1):
    """
    Compute rolling stats by (obname, varname):
      - nobs_win: mean/sum/max of nobs in 'window'  --> nobs_mode: "mean" | "sum" | "max"
      - fg_bias_win:
          * if weighted_bias=True: weighted mean by nobs in the window -> sum(w*b)/sum(w)
          * if weighted_bias=False: simple mean ignoring timestamps with zero obs
    """
    def _one(g):
        g = g.sort_values("dtg").set_index("dtg")
        n = pd.to_numeric(g["nobs_total_sum"], errors="coerce").fillna(0)
        b = pd.to_numeric(g["fg_bias_total_wmean"], errors="coerce")

        # --- rolling nobs ---
        if nobs_mode == "sum":
            n_win = n.rolling(window, min_periods=min_periods).sum()
        elif nobs_mode == "max":
            n_win = n.rolling(window, min_periods=min_periods).max()
        else:  # "mean"
            n_win = n.rolling(window, min_periods=min_periods).mean()

        # --- rolling bias ---
        if weighted_bias:
            # weighted mean: sum(b*w) / sum(w) within the window
            num = (b * n).rolling(window, min_periods=min_periods).sum()
            den = n.rolling(window, min_periods=min_periods).sum()
            b_win = np.where(den > 0, num / den, np.nan)
        else:
            # simple mean ignoring instants with zero obs
            b_win = b.where(n > 0).rolling(window, min_periods=min_periods).mean()

        return g.assign(nobs_win=n_win, fg_bias_win=b_win).reset_index()

    return (df.groupby(["obname","varname"], group_keys=False).apply(_one))


def plot_obname_rows(df, obname, window="24H", weighted_bias=True, nobs_mode="mean",
                     fill_obs=False, min_periods=1, legend_loc="upper left", output_fig=None):
    """
    One figure per 'obname' with subplots in a SINGLE column (one row per varname with observations).
    Left axis: fg_bias_win; right axis: nobs_win (dashed line or area).
    """
    d0 = df[df["obname"] == obname].copy()
    if d0.empty:
        print(f"No data for obname={obname}")
        return

    # compute rolling if missing
    if not {"fg_bias_win","nobs_win"}.issubset(d0.columns):
        d0 = add_running_stats(d0, window=window, weighted_bias=weighted_bias,
                               nobs_mode=nobs_mode, min_periods=min_periods)

    # only varnames with any observations in total
    var_ok = (d0.groupby("varname")["nobs_total_sum"].sum() > 0)
    varlist = sorted(var_ok[var_ok].index.tolist())
    if not varlist:
        print(f"{obname}: no varnames with observations.")
        return

    nrows = len(varlist)
    fig, axes = plt.subplots(nrows, 1, figsize=(11, 2.8*nrows), sharex=True)
    if nrows == 1:
        axes = [axes]

    for ax, var in zip(axes, varlist):
        sub = d0[d0["varname"] == var].sort_values("dtg")
        ax2 = ax.twinx()

        # bias (left)
        ln_bias, = ax.plot(sub["dtg"], sub["fg_bias_win"], label="bias")

        # nobs (right)
        if fill_obs:
            # area with label for the legend
            fill = ax2.fill_between(sub["dtg"], 0, sub["nobs_win"], alpha=0.2, label="nobs")
            handles = [ln_bias, fill]
            labels = ["bias", "nobs"]
        else:
            ln_nobs, = ax2.plot(sub["dtg"], sub["nobs_win"], linestyle="--", label="nobs")
            handles = [ln_bias, ln_nobs]
            labels = ["bias", "nobs"]

        ax.set_title(f"{obname} · {var}")
        ax.set_ylabel("fg_bias")
        ax.grid(True, linestyle=":", alpha=0.6)
        ax2.set_ylabel("nobs")

        # combined legend (bias + nobs) in each subplot
        ax.legend(handles, labels, loc=legend_loc, ncol=2, frameon=True, fontsize=9)

    axes[-1].set_xlabel("Date (DTG)")
    # right-axis label on the last subplot if you prefer:
    # axes[-1].twinx().set_ylabel("nobs (running)")

    fig.suptitle(f"{obname} · window={window} · nobs={nobs_mode} · weighted_bias={weighted_bias}", y=0.99)
    fig.tight_layout()
    plt.show()

    if output_fig:
        fig.savefig(output_fig, dpi=250)
        print(f"   Saved: {output_fig}")

    