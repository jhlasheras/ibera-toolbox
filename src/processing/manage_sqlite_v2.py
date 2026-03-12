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

# satélites conocidos (para clasificar conv vs sat)
SAT_OBNAMES = {
    "amsua","amsub","iasi","seviri","atms","mhs","scatt",
    #"ssmis","amsr2","avhrr","hirs","msu","saphir","mwri","mwhs","mwts","mws","viirs","gmi"
}

# canales IASI a conservar (puedes pasar otros en la llamada)
IASI_CHANNELS_DEFAULT = [38,205,386,389,2701,3098,3309,3438]

def _dtg_from_path(db_path: str):
    m = DTG_RE.search(db_path.replace("\\", "/"))
    return m.group(1) if m else None

def _aggregate_conv(d: pd.DataFrame) -> pd.DataFrame:
    if d.empty:
        return pd.DataFrame(columns=[
            "dtg","obname","varname",
            "nobs_total_sum",
            "fg_bias_total_wmean","fg_rms_total_wrms",
            "an_bias_total_wmean","an_rms_total_wrms"
        ])
    w = d["nobs_total"].fillna(0)
    d = d.assign(
        w_fg_bias = w * d["fg_bias_total"].fillna(0),
        w_an_bias = w * d["an_bias_total"].fillna(0),
        w_fg_rms2 = w * (d["fg_rms_total"].fillna(0) ** 2),
        w_an_rms2 = w * (d["an_rms_total"].fillna(0) ** 2),
        den_fg_bias = w * d["fg_bias_total"].notna(),
        den_an_bias = w * d["an_bias_total"].notna(),
        den_fg_rms2 = w * d["fg_rms_total"].notna(),
        den_an_rms2 = w * d["an_rms_total"].notna(),
    )
    grp = (d.groupby(["dtg","obname","varname"], dropna=False)
             .agg(
                nobs_total_sum=("nobs_total","sum"),
                w_fg_bias_sum=("w_fg_bias","sum"),
                w_an_bias_sum=("w_an_bias","sum"),
                w_fg_rms2_sum=("w_fg_rms2","sum"),
                w_an_rms2_sum=("w_an_rms2","sum"),
                den_fg_bias=("den_fg_bias","sum"),
                den_an_bias=("den_an_bias","sum"),
                den_fg_rms2=("den_fg_rms2","sum"),
                den_an_rms2=("den_an_rms2","sum"),
             ).reset_index())
    def safe_div(num, den):
        den = den.replace({0: np.nan})
        return num / den
    grp["fg_bias_total_wmean"] = safe_div(grp["w_fg_bias_sum"], grp["den_fg_bias"])
    grp["an_bias_total_wmean"] = safe_div(grp["w_an_bias_sum"], grp["den_an_bias"])
    grp["fg_rms_total_wrms"]   = np.sqrt(safe_div(grp["w_fg_rms2_sum"], grp["den_fg_rms2"]))
    grp["an_rms_total_wrms"]   = np.sqrt(safe_div(grp["w_an_rms2_sum"], grp["den_an_rms2"]))
    return grp[[
        "dtg","obname","varname",
        "nobs_total_sum",
        "fg_bias_total_wmean","fg_rms_total_wrms",
        "an_bias_total_wmean","an_rms_total_wrms"
    ]].sort_values(["dtg","obname","varname"])

def _aggregate_sat(d: pd.DataFrame) -> pd.DataFrame:
    if d.empty:
        return pd.DataFrame(columns=[
            "dtg","obname","varname","satname","level",
            "nobs_total_sum",
            "fg_bias_total_wmean","fg_rms_total_wrms",
            "an_bias_total_wmean","an_rms_total_wrms"
        ])
    w = d["nobs_total"].fillna(0)
    d = d.assign(
        w_fg_bias = w * d["fg_bias_total"].fillna(0),
        w_an_bias = w * d["an_bias_total"].fillna(0),
        w_fg_rms2 = w * (d["fg_rms_total"].fillna(0) ** 2),
        w_an_rms2 = w * (d["an_rms_total"].fillna(0) ** 2),
        den_fg_bias = w * d["fg_bias_total"].notna(),
        den_an_bias = w * d["an_bias_total"].notna(),
        den_fg_rms2 = w * d["fg_rms_total"].notna(),
        den_an_rms2 = w * d["an_rms_total"].notna(),
    )
    grp = (d.groupby(["dtg","obname","varname","satname","level"], dropna=False)
             .agg(
                nobs_total_sum=("nobs_total","sum"),
                w_fg_bias_sum=("w_fg_bias","sum"),
                w_an_bias_sum=("w_an_bias","sum"),
                w_fg_rms2_sum=("w_fg_rms2","sum"),
                w_an_rms2_sum=("w_an_rms2","sum"),
                den_fg_bias=("den_fg_bias","sum"),
                den_an_bias=("den_an_bias","sum"),
                den_fg_rms2=("den_fg_rms2","sum"),
                den_an_rms2=("den_an_rms2","sum"),
             ).reset_index())
    def safe_div(num, den):
        den = den.replace({0: np.nan})
        return num / den
    grp["fg_bias_total_wmean"] = safe_div(grp["w_fg_bias_sum"], grp["den_fg_bias"])
    grp["an_bias_total_wmean"] = safe_div(grp["w_an_bias_sum"], grp["den_an_bias"])
    grp["fg_rms_total_wrms"]   = np.sqrt(safe_div(grp["w_fg_rms2_sum"], grp["den_fg_rms2"]))
    grp["an_rms_total_wrms"]   = np.sqrt(safe_div(grp["w_an_rms2_sum"], grp["den_an_rms2"]))
    return grp[[
        "dtg","obname","varname","satname","level",
        "nobs_total_sum",
        "fg_bias_total_wmean","fg_rms_total_wrms",
        "an_bias_total_wmean","an_rms_total_wrms"
    ]].sort_values(["dtg","obname","varname","satname","level"])




def _read_one_db(db_path: str, iasi_channels=IASI_CHANNELS_DEFAULT):
    """Lee un ccma.db y devuelve (df_conv, df_sat) ya agregados.
       En sat: filtra IASI a los canales indicados (level IN ...)."""
    with sqlite3.connect(db_path) as con:
        # --- CONV: sin satname y obnames satélite ---
        q_conv = f"""
            SELECT DTG, obname, varname,
                   '' AS satname, NULL AS level,
                   nobs_total, fg_bias_total, fg_rms_total, an_bias_total, an_rms_total
            FROM obsmon
            WHERE (satname IS NULL OR TRIM(LOWER(satname)) IN ('', 'undefined', 'none'))
              AND TRIM(LOWER(obname)) NOT IN ({",".join(["?"]*len(SAT_OBNAMES))})
        """
        conv_params = tuple(SAT_OBNAMES)

        # --- SAT: incluye todo lo satelital PERO para IASI restringe por canales ---
        # condición: (es sat) AND (obname!='iasi' OR level IN (...))
        in_ph = ",".join(["?"]*len(iasi_channels))
        q_sat = f"""
            SELECT DTG, obname, varname, satname, level,
                   nobs_total, fg_bias_total, fg_rms_total, an_bias_total, an_rms_total
            FROM obsmon
            WHERE (
                    (satname IS NOT NULL AND TRIM(LOWER(satname)) NOT IN ('', 'undefined', 'none'))
                 OR TRIM(LOWER(obname)) IN ({",".join(["?"]*len(SAT_OBNAMES))})
                  )
              AND ( TRIM(LOWER(obname)) != 'iasi' OR CAST(level AS INTEGER) IN ({in_ph}) )
        """
        sat_params = tuple(SAT_OBNAMES) + tuple(int(x) for x in iasi_channels)

        df_conv_raw = pd.read_sql_query(q_conv, con, params=conv_params)
        df_sat_raw  = pd.read_sql_query(q_sat,  con, params=sat_params)

    # --- DTG ---
    for df in (df_conv_raw, df_sat_raw):
        if "DTG" in df.columns and df["DTG"].notna().any():
            dtg_str = df["DTG"].astype(str).str.slice(0, 10)
            df["dtg"] = pd.to_datetime(dtg_str, format="%Y%m%d%H", errors="coerce")
        else:
            dtg = _dtg_from_path(db_path)
            df["dtg"] = pd.to_datetime(dtg, format="%Y%m%d%H") if dtg else pd.NaT

    # --- tipos numéricos ---
    for df in (df_conv_raw, df_sat_raw):
        for c in ["nobs_total","fg_bias_total","fg_rms_total","an_bias_total","an_rms_total"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # --- agrega ---
    df_conv = _aggregate_conv(df_conv_raw)
    df_sat  = _aggregate_sat(df_sat_raw)
    return df_conv, df_sat


def load_all_ccma(base_dir: str, explicit_files=None, iasi_channels=IASI_CHANNELS_DEFAULT):
    files = [str(p) for p in explicit_files] if explicit_files else sorted(glob.glob(os.path.join(base_dir, "*/ccma.db")))
    if not files:
        raise FileNotFoundError(f"No ccma.db files found under: {base_dir}")
    conv_frames, sat_frames = [], []
    for f in files:
        try:
            df_c, df_s = _read_one_db(f, iasi_channels=iasi_channels)
            if not df_c.empty: conv_frames.append(df_c)
            if not df_s.empty: sat_frames.append(df_s)
        except Exception as e:
            print(f"[WARN] {f}: {e}")
    conv_all = pd.concat(conv_frames, ignore_index=True).sort_values("dtg") if conv_frames else pd.DataFrame()
    sat_all  = pd.concat(sat_frames,  ignore_index=True).sort_values("dtg") if sat_frames  else pd.DataFrame()
    return conv_all, sat_all


def add_running_stats(df, window="24H", nobs_mode="mean", min_periods=1,
                      do_bias=True, do_rms=True):
    """
    Añade columnas rolling por cada grupo presente en df.
    Agrega: nobs_win, fg_bias_win/an_bias_win, fg_rms_win/an_rms_win.
    """
    def _one(g):
        g = g.sort_values("dtg").set_index("dtg")
        n = pd.to_numeric(g["nobs_total_sum"], errors="coerce").fillna(0)

        # nobs rolling
        if nobs_mode == "sum":
            n_win = n.rolling(window, min_periods=min_periods).sum()
        elif nobs_mode == "max":
            n_win = n.rolling(window, min_periods=min_periods).max()
        else:
            n_win = n.rolling(window, min_periods=min_periods).mean()

        out = {"nobs_win": n_win}

        if do_bias:
            for src, col_out in [("fg_bias_total_wmean","fg_bias_win"),
                                 ("an_bias_total_wmean","an_bias_win")]:
                b = pd.to_numeric(g[src], errors="coerce")
                num = (b * n).rolling(window, min_periods=min_periods).sum()
                den = n.rolling(window, min_periods=min_periods).sum()
                out[col_out] = np.where(den > 0, num / den, np.nan)

        if do_rms:
            for src, col_out in [("fg_rms_total_wrms","fg_rms_win"),
                                 ("an_rms_total_wrms","an_rms_win")]:
                r = pd.to_numeric(g[src], errors="coerce")
                num = (r**2 * n).rolling(window, min_periods=min_periods).sum()
                den = n.rolling(window, min_periods=min_periods).sum()
                out[col_out] = np.where(den > 0, np.sqrt(num / den), np.nan)

        return g.assign(**out).reset_index()

    metric_cols = {
        "nobs_total_sum",
        "fg_bias_total_wmean","an_bias_total_wmean",
        "fg_rms_total_wrms","an_rms_total_wrms"
    }
    keys = [c for c in df.columns if c not in {"dtg"} | metric_cols]
   
    return (df.groupby(keys, group_keys=False)
              .apply(_one, include_groups=True))



def _collapse_levels_weighted(d: pd.DataFrame) -> pd.DataFrame:
    """
    Colapsa niveles -> (dtg, obname, varname, satname) con ponderación por nobs.
    Espera columnas nobs_total_sum y métricas *_wmean / *_wrms.
    """
    d = d.copy()
    for c in ["nobs_total_sum",
              "fg_bias_total_wmean","an_bias_total_wmean",
              "fg_rms_total_wrms","an_rms_total_wrms"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")

    w = d["nobs_total_sum"].fillna(0)

    d["fg_bias_num"] = w * d["fg_bias_total_wmean"].fillna(0)
    d["fg_bias_den"] = w * d["fg_bias_total_wmean"].notna()

    d["an_bias_num"] = w * d["an_bias_total_wmean"].fillna(0)
    d["an_bias_den"] = w * d["an_bias_total_wmean"].notna()

    d["fg_rms2_num"] = w * (d["fg_rms_total_wrms"].fillna(0)**2)
    d["fg_rms2_den"] = w * d["fg_rms_total_wrms"].notna()

    d["an_rms2_num"] = w * (d["an_rms_total_wrms"].fillna(0)**2)
    d["an_rms2_den"] = w * d["an_rms_total_wrms"].notna()

    keys = ["dtg","obname","varname","satname"]
    grp = (d.groupby(keys, dropna=False)
             .agg(
                 nobs_total_sum=("nobs_total_sum","sum"),
                 fg_bias_num=("fg_bias_num","sum"),
                 fg_bias_den=("fg_bias_den","sum"),
                 an_bias_num=("an_bias_num","sum"),
                 an_bias_den=("an_bias_den","sum"),
                 fg_rms2_num=("fg_rms2_num","sum"),
                 fg_rms2_den=("fg_rms2_den","sum"),
                 an_rms2_num=("an_rms2_num","sum"),
                 an_rms2_den=("an_rms2_den","sum"),
             ).reset_index())

    def safe_div(num, den):
        den = den.replace({0: np.nan})
        return num / den

    grp["fg_bias_total_wmean"] = safe_div(grp["fg_bias_num"], grp["fg_bias_den"])
    grp["an_bias_total_wmean"] = safe_div(grp["an_bias_num"], grp["an_bias_den"])
    grp["fg_rms_total_wrms"]   = np.sqrt(safe_div(grp["fg_rms2_num"], grp["fg_rms2_den"]))
    grp["an_rms_total_wrms"]   = np.sqrt(safe_div(grp["an_rms2_num"], grp["an_rms2_den"]))

    keep = ["dtg","obname","varname","satname",
            "nobs_total_sum",
            "fg_bias_total_wmean","fg_rms_total_wrms",
            "an_bias_total_wmean","an_rms_total_wrms"]
    return grp[keep].sort_values(["dtg","satname","varname"]).reset_index(drop=True)




def plot_sat_instrument(df_sat,
                        obname: str,
                        satname: str,
                        levels='all',             # 'all' / None / lista de niveles
                        var_filter=None,          # p.ej. ["t_bright", ...]
                        window="24H",
                        nobs_mode="mean",
                        min_periods=1,
                        left_metric="fg_bias",    # "fg_bias","an_bias","fg_rms","an_rms"
                        fill_obs=False,
                        legend_loc="upper left",
                        output_fig=None,
                        cycle_hour=None,
                        add_title=""):
    """
    Dibuja una imagen por satélite (obname+satname).
    - levels='all' -> único panel colapsando TODOS los niveles.
    - levels=[...] -> un subplot por nivel solicitado.
    En cada panel: líneas por varname (métrica izquierda), nobs (derecha).
    """
    d = df_sat.copy()
    m_ob = d["obname"].astype(str).str.lower() == str(obname).lower()
    m_sa = d["satname"].astype(str).str.lower() == str(satname).lower()
    d = d[m_ob & m_sa].copy()

    if var_filter is not None:
        d = d[d["varname"].isin(var_filter)]

    if cycle_hour is not None:
        d = select_cycle(d, hour=cycle_hour, local_tz=None)  # o "Europe/Madrid" si quieres hora local
        if d.empty:
            print(f"No data for {obname} · {satname} at hour={cycle_hour}")
            return
        
    if d.empty:
        print(f"No data for {obname} · {satname}")
        return

    # Elegir columna métrica
    metric_map = {
        "fg_bias": "fg_bias_win",
        "an_bias": "an_bias_win",
        "fg_rms":  "fg_rms_win",
        "an_rms":  "an_rms_win",
    }
    y_col = metric_map.get(left_metric, "fg_bias_win")
    y_label = y_col.replace("_win","").replace("_"," ")

    # --- caso A: niveles 'all' -> colapsar levels a 1 panel ---
    if (levels is None) or (levels == "all") or (levels == []):
        d_all = _collapse_levels_weighted(d)
        d_all = add_running_stats(d_all, window=window, nobs_mode=nobs_mode, min_periods=min_periods,
                                  do_bias=True, do_rms=True)

        fig, ax = plt.subplots(1, 1, figsize=(11, 3.2))
        ax2 = ax.twinx()

        for var, sub in d_all.sort_values("dtg").groupby("varname"):
            ln_err, = ax.plot(sub["dtg"], sub[y_col], label=str(var), linewidth=0.8, c='darkred', alpha=0.8)
            ax.axhline(y=0, color='k', linestyle='--', linewidth=0.8)

        # nobs: suma sobre varnames (contexto)
        nobs = d_all.groupby("dtg", as_index=False)["nobs_win"].sum()
        if fill_obs:
            fill = ax2.fill_between(nobs["dtg"], 0, nobs["nobs_win"], alpha=0.2, label="nobs")
            handles = [ln_err, fill]
            labels = [str(var), "nobs"]
        else:
            ln_obs, = ax2.plot(nobs["dtg"], nobs["nobs_win"], linestyle="--", label="nobs")
            handles = [ln_err, ln_obs]
            labels = [str(var), "nobs"]

        ax.set_title(f"{obname.upper()} · {satname.upper()} (levels: ALL) {add_title}")
        ax.set_ylabel(y_label); ax2.set_ylabel("nobs")
        ax.grid(True, linestyle=":", alpha=0.6)

        h1,l1 = ax.get_legend_handles_labels()
        h2,l2 = ax2.get_legend_handles_labels()
        ax.legend(h1+h2, l1+l2, loc=legend_loc, ncol=2, frameon=True, fontsize=9)

        ax.set_xlabel("Date (DTG)")
        fig.suptitle(f"{obname} · {satname} · window={window} · nobs={nobs_mode} · metric={left_metric}", y=0.99)
        fig.tight_layout()
        if output_fig:
            fig.savefig(output_fig, dpi=250)
            print(f"Saved: {output_fig}")
        plt.show()
        return

    # --- caso B: lista de niveles -> un subplot por nivel ---
    # normaliza niveles a lista
    levels_list = list(levels)
    d = d[d["level"].isin(levels_list)].copy()
    if d.empty:
        print(f"No data for {obname} · {satname} with levels={levels_list}")
        return

    # rolling por grupo (dtg,obname,varname,satname,level)
    d = add_running_stats(d, window=window, nobs_mode=nobs_mode, min_periods=min_periods,
                          do_bias=True, do_rms=True)

    # orden de subplots según el orden dado en levels_list (si existen)
    # puede haber niveles ausentes tras filtrar → nos quedamos con los que existan
    levels_present = [lv for lv in levels_list if lv in set(d["level"])]
    if not levels_present:
        print(f"No requested levels present for {obname} · {satname}")
        return

    nrows = len(levels_present)
    fig, axes = plt.subplots(nrows, 1, figsize=(11, 2.8*nrows), sharex=True)
    if nrows == 1:
        axes = [axes]

    for ax, lv in zip(axes, levels_present):
        sub_lv = d[d["level"] == lv].sort_values("dtg")
        ax2 = ax.twinx()

        # línea por varname
        for var, sub in sub_lv.groupby("varname"):
            
            ln_err, = ax.plot(sub["dtg"], sub[y_col], label=str(var), linewidth=0.8, c='darkred', alpha=0.8)
            ax.axhline(y=0, color='k', linestyle='--', linewidth=0.8)

        # nobs: suma sobre varnames en ese level
        nobs = sub_lv.groupby("dtg", as_index=False)["nobs_win"].sum()
        if fill_obs:
            fill = ax2.fill_between(nobs["dtg"], 0, nobs["nobs_win"], alpha=0.2, label="nobs")

        else:
            ln_obs, = ax2.plot(nobs["dtg"], nobs["nobs_win"], linestyle="--", label="nobs")

        ax.set_title(f"{obname.upper()} · {satname.upper()} · level={lv} {add_title}")
        ax.set_ylabel(y_label); ax2.set_ylabel("nobs")
        ax.grid(True, linestyle=":", alpha=0.6)

        # leyenda combinada por subplot
        h1,l1 = ax.get_legend_handles_labels()
        h2,l2 = ax2.get_legend_handles_labels()
        ax.legend(h1+h2, l1+l2, loc=legend_loc, ncol=2, frameon=True, fontsize=9)

    axes[-1].set_xlabel("Date (DTG)")
    fig.suptitle(f"{obname} · {satname} · window={window} · nobs={nobs_mode} · metric={left_metric}", y=0.99)
    fig.tight_layout()
    if output_fig:
        fig.savefig(output_fig, dpi=250)
        print(f"Saved: {output_fig}")
        plt.close()
    #plt.show()



def plot_obname_rows(df, obname, window="24H", weighted_bias=True, nobs_mode="mean",
                     fill_obs=False, min_periods=1, legend_loc="upper left", output_fig=None):
    """
    Versión compatible con manage_sqlite_v2:
    - Ignora weighted_bias (v2 siempre pondera con nobs)
    - Usa add_running_stats de v2 (sin weighted_bias)
    """
    d0 = df[df["obname"] == obname].copy()
    if d0.empty:
        print(f"No hay datos para obname={obname}")
        return

    # calcula rolling si falta
    if not {"fg_bias_win","nobs_win"}.issubset(d0.columns):
        d0 = add_running_stats(
            d0, window=window, nobs_mode=nobs_mode, min_periods=min_periods,
            do_bias=True, do_rms=False
        )

    var_ok = (d0.groupby("varname")["nobs_total_sum"].sum() > 0)
    varlist = sorted(var_ok[var_ok].index.tolist())
    if not varlist:
        print(f"{obname}: sin varnames con observaciones.")
        return

    nrows = len(varlist)
    fig, axes = plt.subplots(nrows, 1, figsize=(11, 2.8*nrows), sharex=True)
    if nrows == 1:
        axes = [axes]

    for ax, var in zip(axes, varlist):
        sub = d0[d0["varname"] == var].sort_values("dtg")
        ax2 = ax.twinx()

        ln_bias, = ax.plot(sub["dtg"], sub["fg_bias_win"], label="bias", linewidth=0.8, c="darkred", alpha=0.8)
        ax.axhline(y=0, color="k", linestyle="--", linewidth=0.8)

        if fill_obs:
            fill = ax2.fill_between(sub["dtg"], 0, sub["nobs_win"], alpha=0.4, label="nobs")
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

        ax.legend(handles, labels, loc=legend_loc, ncol=2, frameon=True, fontsize=9)

    axes[-1].set_xlabel("Fecha (DTG)")
    fig.suptitle(f"{obname} · window={window} · nobs={nobs_mode}", y=0.99)
    fig.tight_layout()
    plt.close()

    if output_fig:
        fig.savefig(output_fig, dpi=250)
        print(f"   Saved: {output_fig}")





def _build_file_index(files):
    rows = []
    for p in files:
        try:
            st = os.stat(p)
            rows.append({
                "ccma_path": str(Path(p).resolve()),
                "mtime": int(st.st_mtime),
                "size": int(st.st_size),
            })
        except FileNotFoundError:
            continue
    return pd.DataFrame(rows)

def _load_manifest(path):
    if os.path.exists(path):
        m = pd.read_parquet(path)
        m["ccma_path"] = m["ccma_path"].astype(str)
        return m
    return pd.DataFrame(columns=["ccma_path","mtime","size","loaded_at"])

def _diff_new_or_changed(current_idx, manifest):
    if current_idx.empty:
        return []

    if manifest.empty:
        return current_idx["ccma_path"].tolist()

    merged = current_idx.merge(
        manifest[["ccma_path","mtime","size"]],
        on="ccma_path",
        how="left",
        suffixes=("", "_old")
    )
    is_new = merged["mtime_old"].isna()
    is_changed = (~is_new) & (
        (merged["mtime"] != merged["mtime_old"]) |
        (merged["size"]  != merged["size_old"])
    )
    return merged[is_new | is_changed]["ccma_path"].tolist()

def _update_manifest(path, current_idx, manifest):
    now = pd.Timestamp.utcnow()
    cur = current_idx.copy()
    cur["loaded_at"] = now
    out = pd.concat([manifest, cur], ignore_index=True)
    out = out.sort_values(["ccma_path","loaded_at"]).drop_duplicates("ccma_path", keep="last")
    out.to_parquet(path, index=False)
    return out

def _read_parquet_or_none(path):
    if os.path.exists(path):
        df = pd.read_parquet(path)
        if "dtg" in df.columns:
            df["dtg"] = pd.to_datetime(df["dtg"])
        return df
    return None

def _append_and_dedupe(old_df, new_df, subset=None):
    if old_df is None and new_df is None:
        return None
    if old_df is None:
        out = new_df
    elif new_df is None:
        out = old_df
    else:
        out = pd.concat([old_df, new_df], ignore_index=True)

    if out is None or out.empty:
        return out

    # dedupe rápido si defines subset
    if subset is not None and all(c in out.columns for c in subset):
        out = out.drop_duplicates(subset=subset, keep="last")
    else:
        out = out.drop_duplicates()

    return out


def load_all_ccma_incremental(
    base_dir: str,
    explicit_files=None,
    iasi_channels=IASI_CHANNELS_DEFAULT,
    cache_dir=None,
    tag="default",
    conv_latest_name=None,
    sat_latest_name=None,
):
    """
    Lee SOLO ccma.db nuevos/cambiados desde el último run y actualiza parquets latest.
    - cache_dir: dónde guardar manifest y parquets (si None -> base_dir)
    - tag: etiqueta para diferenciar varios streams/instancias
    """
    cache_dir = cache_dir or base_dir
    os.makedirs(cache_dir, exist_ok=True)

    conv_latest = conv_latest_name or os.path.join(cache_dir, f"ccma_postproc_conv_{tag}_latest.parquet")
    sat_latest  = sat_latest_name  or os.path.join(cache_dir, f"ccma_postproc_sat_{tag}_latest.parquet")
    manifest_pq = os.path.join(cache_dir, f"ccma_manifest_{tag}.parquet")

    files = [str(p) for p in explicit_files] if explicit_files else sorted(
        glob.glob(os.path.join(base_dir, "*/ccma.db"))
    )
    if not files:
        raise FileNotFoundError(f"No ccma.db files found under: {base_dir}")

    # index actual vs manifest
    current_idx = _build_file_index(files)
    manifest = _load_manifest(manifest_pq)
    to_read = _diff_new_or_changed(current_idx, manifest)

    # cargar latest existente
    df_conv_old = _read_parquet_or_none(conv_latest)
    df_sat_old  = _read_parquet_or_none(sat_latest)

    if len(to_read) == 0:
        print(f"✅ Incremental: 0 nuevos/cambiados (total disco={len(files)}).")
        return df_conv_old if df_conv_old is not None else pd.DataFrame(), \
               df_sat_old  if df_sat_old  is not None else pd.DataFrame()

    print(f"📥 Incremental: leyendo {len(to_read)} de {len(files)} ccma.db ...")
    df_conv_new, df_sat_new = load_all_ccma(
        base_dir=base_dir,
        explicit_files=to_read,
        iasi_channels=iasi_channels
    )

    # DEDUPE: define claves razonables para conv/sat (ajusta si tienes más columnas)
    conv_subset = [c for c in ["dtg","obname","varname"] if (df_conv_old is None or c in df_conv_old.columns)]
    sat_subset  = [c for c in ["dtg","obname","varname","satname","level"] if (df_sat_old is None or c in df_sat_old.columns)]

    df_conv = _append_and_dedupe(df_conv_old, df_conv_new, subset=conv_subset or None)
    df_sat  = _append_and_dedupe(df_sat_old,  df_sat_new,  subset=sat_subset  or None)

    # guardar latest actualizados
    if df_conv is not None:
        df_conv.to_parquet(conv_latest, index=False)
    if df_sat is not None:
        df_sat.to_parquet(sat_latest, index=False)

    # actualizar manifest
    _update_manifest(manifest_pq, current_idx, manifest)

    return (df_conv if df_conv is not None else pd.DataFrame(),
            df_sat  if df_sat  is not None else pd.DataFrame())
