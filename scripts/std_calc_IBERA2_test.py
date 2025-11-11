#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generador de DataFrame acumulativo de estaciones malas
y archivo incremental con fg_dep de observaciones malas (is_bad=True).
Ambos se actualizan de forma incremental (sin duplicados).
"""

import os
import glob
import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime
import argparse

# ============================================================
# CONFIGURACIÓN FIJA
# ============================================================

BASE_DIR_FIJO = "/MASIVO/pibera/obsmon_ibera/IBERA2/extract/ccma/"
OUTPUT_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA2/estaciones_malas_acumulativo.pkl"
HISTORICAL_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA2/estaciones_malas_historico.csv"
FG_DEP_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA2/fg_dep_malas.pkl"  # NUEVO

# ============================================================
# FUNCIONES
# ============================================================

def _read_one_db_station_sat_optimized(db_path: str) -> pd.DataFrame:
    """Lee solo las columnas necesarias para ahorrar memoria."""
    try:
        with sqlite3.connect(db_path) as con:
            con.text_factory = lambda b: b.decode(errors='ignore')
            q = """
                SELECT DTG, obname, statid, varname, level, fg_dep, latitude, longitude
                FROM usage
                WHERE fg_dep IS NOT NULL 
                AND statid IS NOT NULL
            """
            df = pd.read_sql_query(q, con)
        if not df.empty:
            dtg_str = df["DTG"].astype(str).str.slice(0, 10)
            df["dtg"] = pd.to_datetime(dtg_str, format="%Y%m%d%H", errors="coerce")
            df = df.dropna(subset=["dtg", "statid"])
        return df
    except Exception as e:
        print(f"Error leyendo {db_path}: {e}")
        return pd.DataFrame()


def analizar_estaciones_malas_complete(df: pd.DataFrame, station_samples: dict, return_fgdep=False):
    """Detecta estaciones malas y devuelve opcionalmente los fg_dep de las observaciones malas."""
    if df is None or df.empty:
        return (pd.DataFrame(), pd.DataFrame()) if return_fgdep else pd.DataFrame()

    try:
        df_analysis = df.copy()
        df_analysis["DTG"] = pd.to_datetime(
            df_analysis["DTG"].astype(str).str.slice(0, 10),
            format="%Y%m%d%H",
            errors="coerce",
        )

        # Calcular std y marcar malas
        group_stats = (
            df_analysis.groupby(["DTG", "obname", "level"])["fg_dep"]
            .std()
            .reset_index()
            .rename(columns={"fg_dep": "std_fg_dep_group"})
        )
        df_analysis = df_analysis.merge(
            group_stats, on=["DTG", "obname", "level"], how="left"
        )
        df_analysis["threshold"] = 4.0 * df_analysis["std_fg_dep_group"].fillna(0.0)
        df_analysis["is_bad"] = np.abs(df_analysis["fg_dep"].fillna(0.0)) > df_analysis[
            "threshold"
        ]

        # Extraer observaciones malas
        df_bad_only = df_analysis[df_analysis["is_bad"]].copy()
        if df_bad_only.empty:
            return (pd.DataFrame(), pd.DataFrame()) if return_fgdep else pd.DataFrame()

        resultados = []
        for (statid, obname, level, varname), group in df_bad_only.groupby(
            ["statid", "obname", "level", "varname"]
        ):
            group = group.sort_values("DTG").reset_index(drop=True)
            if len(group) < 2:
                continue

            group["diff_days"] = group["DTG"].diff().dt.total_seconds() / (24 * 3600)
            group["break"] = (group["diff_days"] > 3) | (group["diff_days"].isna())
            group["seq_id"] = group["break"].cumsum()

            secuencias = []
            for seq_id, seq in group.groupby("seq_id"):
                if len(seq) < 2:
                    continue
                inicio, fin = seq["DTG"].min(), seq["DTG"].max()
                duracion = (fin - inicio).days
                if duracion >= 30:
                    secuencias.append((inicio, fin, duracion, len(seq)))

            for (inicio, fin, duracion, num_reg) in secuencias:
                info = station_samples.get(statid, {})
                resultados.append(
                    {
                        "statid": str(statid),
                        "obname": obname,
                        "level": str(level),
                        "varname": varname,
                        "fecha_inicio": inicio,
                        "fecha_fin": fin,
                        "duracion_dias": int(duracion),
                        "latitude": info.get("latitude", np.nan),
                        "longitude": info.get("longitude", np.nan),
                        "num_registros": int(num_reg),
                        "tipo": "Satélite" if "@" in str(statid) else "Estación",
                        "is_bad": True,
                        "fecha_analisis": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    }
                )

        df_resultados = pd.DataFrame(resultados)
        return (df_resultados, df_bad_only) if return_fgdep else df_resultados

    except Exception as e:
        print(f"Error en análisis: {e}")
        import traceback

        traceback.print_exc()
        return (pd.DataFrame(), pd.DataFrame()) if return_fgdep else pd.DataFrame()


def process_by_station_groups(base_dir: str, stations_per_block: int = 1000) -> pd.DataFrame:
    """Procesa por grupos de estaciones, actualizando incrementalmente ambos archivos."""
    pattern = os.path.join(base_dir, "*/ccma.db")
    all_files = sorted(glob.glob(pattern))
    if not all_files:
        raise FileNotFoundError(f"No se encontraron ccma.db bajo: {base_dir}")

    print(f"Encontrados {len(all_files)} archivos ccma.db")

    # Identificar estaciones únicas
    all_stations = set()
    station_samples = {}
    for i, f in enumerate(all_files):
        try:
            df_temp = _read_one_db_station_sat_optimized(f)
            if not df_temp.empty:
                stations = df_temp["statid"].unique()
                all_stations.update(stations)
                for s in stations[:5]:
                    if s not in station_samples:
                        sample = df_temp[df_temp["statid"] == s].iloc[0]
                        station_samples[s] = {
                            "obname": sample.get("obname", ""),
                            "latitude": sample.get("latitude", np.nan),
                            "longitude": sample.get("longitude", np.nan),
                        }
        except Exception as e:
            print(f"Error leyendo {f}: {e}")

    all_stations = list(all_stations)
    print(f"Estaciones únicas encontradas: {len(all_stations)}")

    # Cargar acumulativos previos (incrementales)
    df_acumulativo = pd.read_pickle(OUTPUT_FILE_FIJO) if os.path.exists(OUTPUT_FILE_FIJO) else pd.DataFrame()
    df_fgdep_acum = pd.read_pickle(FG_DEP_FILE_FIJO) if os.path.exists(FG_DEP_FILE_FIJO) else pd.DataFrame()

    # Dividir en grupos
    station_groups = [
        all_stations[i : i + stations_per_block]
        for i in range(0, len(all_stations), stations_per_block)
    ]

    all_nuevos = []
    for idx, group in enumerate(station_groups, 1):
        print(f"\n--- Grupo {idx}/{len(station_groups)} ({len(group)} estaciones) ---")

        group_data = []
        for f in all_files:
            df_temp = _read_one_db_station_sat_optimized(f)
            if df_temp.empty:
                continue
            mask = df_temp["statid"].isin(group)
            sub = df_temp[mask]
            if not sub.empty:
                group_data.append(sub)

        if not group_data:
            continue

        df_group = pd.concat(group_data, ignore_index=True)
        df_nuevos, df_bad_fgdep = analizar_estaciones_malas_complete(
            df_group, station_samples, return_fgdep=True
        )

        # === Incremental para fg_dep malas ===
        if not df_bad_fgdep.empty:
            df_light = df_bad_fgdep[
                ["DTG", "statid", "obname", "level", "varname", "fg_dep"]
            ].copy()
            df_light["fecha_proceso"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            df_fgdep_acum = pd.concat([df_fgdep_acum, df_light], ignore_index=True)
            df_fgdep_acum.drop_duplicates(
                subset=["DTG", "statid", "obname", "level", "varname"], inplace=True
            )
            df_fgdep_acum.to_pickle(FG_DEP_FILE_FIJO)
            print(f"💾 fg_dep_malas.pkl actualizado ({len(df_fgdep_acum)} registros)")

        # === Incremental para estaciones malas acumulativo ===
        if not df_nuevos.empty:
            df_acumulativo = pd.concat([df_acumulativo, df_nuevos], ignore_index=True)
            df_acumulativo.drop_duplicates(
                subset=["statid", "obname", "level", "varname", "fecha_inicio", "fecha_fin"],
                inplace=True,
            )
            df_acumulativo.to_pickle(OUTPUT_FILE_FIJO)
            print(f"💾 estaciones_malas_acumulativo.pkl actualizado ({len(df_acumulativo)} registros)")

            all_nuevos.append(df_nuevos)

    if all_nuevos:
        return pd.concat(all_nuevos, ignore_index=True)
    else:
        return df_acumulativo


# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="Actualizar datos de estaciones malas y fg_dep")
    parser.add_argument("--stations_per_block", type=int, default=500)
    args = parser.parse_args()

    os.makedirs(os.path.dirname(OUTPUT_FILE_FIJO), exist_ok=True)

    print("=" * 60)
    print("PROCESO INCREMENTAL DE ESTACIONES MALAS")
    print("=" * 60)

    df_final = process_by_station_groups(BASE_DIR_FIJO, args.stations_per_block)

    if df_final.empty:
        print("\n❌ No se encontraron estaciones malas nuevas.")
    else:
        df_final.to_csv(HISTORICAL_FILE_FIJO, index=False)
        print(f"📄 CSV histórico actualizado: {HISTORICAL_FILE_FIJO}")
        print(f"\n📊 Secuencias nuevas: {len(df_final)}")

    print("\n✅ COMPLETADO")


if __name__ == "__main__":
    main()

