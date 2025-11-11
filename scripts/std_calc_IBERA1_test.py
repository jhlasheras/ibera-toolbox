#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generador de DataFrame acumulativo de estaciones malas
Versión extendida:
 - Guarda fg_dep medio, std y std de grupo en el acumulativo.
 - Detecta automáticamente la última fecha analizada y solo añade datos nuevos.
 - Crea también un archivo separado con la evolución temporal de fg_dep (solo de las estaciones malas).
"""

import os
import glob
import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import argparse

# ============================================================
# CONFIGURACIÓN FIJA
# ============================================================

BASE_DIR_FIJO = "/MASIVO/pibera/obsmon_ibera/IBERA1/extract/ccma/"
OUTPUT_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA1/estaciones_malas_acumulativo.pkl"
HISTORICAL_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA1/estaciones_malas_historico.csv"

FG_DEP_TEMPORAL_FILE = "/MASIVO/pn36/fg_dep_analysis/IBERA1/fg_dep_temporal.pkl"
FG_DEP_TEMPORAL_CSV = "/MASIVO/pn36/fg_dep_analysis/IBERA1/fg_dep_temporal.csv"

# ============================================================
# FUNCIONES
# ============================================================

def _read_one_db_station_sat(db_path: str) -> pd.DataFrame:
    """Lee usage de un ccma.db con decodificación robusta."""
    try:
        with sqlite3.connect(db_path) as con:
            con.text_factory = lambda b: b.decode(errors='ignore')
            q = """
                SELECT DTG, obname, statid, varname, level, obsvalue, fg_dep, an_dep, latitude, longitude
                FROM usage
            """
            df = pd.read_sql_query(q, con)
        if not df.empty:
            dtg_str = df["DTG"].astype(str).str.slice(0, 10)
            df["dtg"] = pd.to_datetime(dtg_str, format="%Y%m%d%H", errors='coerce')
        return df
    except Exception as e:
        print(f"Error leyendo {db_path}: {e}")
        return pd.DataFrame()


def load_all_ccma_station(base_dir: str) -> pd.DataFrame:
    """Escanea y carga todos los archivos ccma.db disponibles."""
    pattern = os.path.join(base_dir, "*/ccma.db")
    all_files = sorted(glob.glob(pattern))
    if not all_files:
        raise FileNotFoundError(f"No se encontraron ccma.db bajo: {base_dir}")

    print(f"Encontrados {len(all_files)} archivos ccma.db")

    frames = []
    for f in all_files:
        try:
            df_temp = _read_one_db_station_sat(f)
            if not df_temp.empty:
                folder_name = os.path.basename(os.path.dirname(f))
                df_temp['archivo_origen'] = folder_name
                frames.append(df_temp)
        except Exception as e:
            print(f"[AVISO] Fallo leyendo {f}: {e}")

    if not frames:
        raise RuntimeError("No se pudo leer ningún archivo ccma.db válido")

    out = pd.concat(frames, ignore_index=True).sort_values("dtg")
    print(f"Datos cargados: {len(out)} registros desde {out['dtg'].min()} hasta {out['dtg'].max()}")
    return out


def analizar_estaciones_malas(df: pd.DataFrame, std_multiplier: float = 4.0,
                             dias_minimos: int = 30, dias_tolerancia: int = 3) -> tuple:
    """Analiza estaciones malas e incluye fg_dep promedio y std de grupo.
    Retorna: (df_resultados_secuencias, df_temporal_malos)
    """
    if df is None or df.empty:
        return pd.DataFrame(), pd.DataFrame()

    try:
        df_analysis = df.copy()
        for col in ['DTG', 'fg_dep', 'statid', 'obname', 'level', 'varname', 'latitude', 'longitude']:
            if col not in df_analysis.columns:
                df_analysis[col] = np.nan

        df_analysis['DTG'] = pd.to_datetime(df_analysis['DTG'].astype(str).str.slice(0, 10),
                                            format='%Y%m%d%H', errors='coerce')

        # Calcular promedio y std por grupo (DTG, obname, level)
        group_stats = (
            df_analysis.groupby(['DTG', 'obname', 'level'])['fg_dep']
            .agg(['mean', 'std'])
            .reset_index()
            .rename(columns={'mean': 'mean_fg_dep_group', 'std': 'std_fg_dep_group'})
        )
        df_analysis = df_analysis.merge(group_stats, on=['DTG', 'obname', 'level'], how='left')

        # Marcar observaciones malas
        df_analysis['threshold'] = std_multiplier * df_analysis['std_fg_dep_group'].fillna(0.0)
        df_analysis['is_bad'] = np.abs(df_analysis['fg_dep'].fillna(0.0)) > df_analysis['threshold']

        # 🔹 Guardar df temporal de malos (para fg_dep_temporal.pkl)
        df_malos_temporal = df_analysis[df_analysis['is_bad']].copy()

        df_bad_only = df_malos_temporal.copy()
        if df_bad_only.empty:
            return pd.DataFrame(), df_malos_temporal

        resultados = []

        for (statid, obname, level, varname), group in df_bad_only.groupby(['statid', 'obname', 'level', 'varname']):
            group = group.sort_values('DTG').reset_index(drop=True)
            if len(group) < 2:
                continue

            group['diff_days'] = group['DTG'].diff().dt.total_seconds() / (24 * 3600)
            group['break'] = (group['diff_days'] > dias_tolerancia) | (group['diff_days'].isna())
            group['seq_id'] = group['break'].cumsum()

            secuencias_iniciales = []
            for seq_id, seq in group.groupby('seq_id'):
                if len(seq) < 2:
                    continue
                inicio, fin = seq['DTG'].min(), seq['DTG'].max()
                duracion = (fin - inicio).days
                secuencias_iniciales.append({
                    'inicio': inicio, 'fin': fin, 'duracion': duracion, 'num_registros': len(seq),
                    'fg_dep_mean': seq['fg_dep'].mean(),
                    'fg_dep_std': seq['fg_dep'].std(),
                    'std_fg_dep_group_mean': seq['std_fg_dep_group'].mean()
                })

            secuencias_finales, actual = [], None
            for seq in secuencias_iniciales:
                if actual is None:
                    actual = seq.copy()
                else:
                    gap = (seq['inicio'] - actual['fin']).days
                    if gap <= dias_tolerancia:
                        actual['fin'] = seq['fin']
                        actual['duracion'] = (actual['fin'] - actual['inicio']).days
                        actual['num_registros'] += seq['num_registros']
                    else:
                        if actual['duracion'] >= dias_minimos:
                            secuencias_finales.append(actual)
                        actual = seq.copy()
            if actual and actual['duracion'] >= dias_minimos:
                secuencias_finales.append(actual)

            for seq in secuencias_finales:
                lat = group['latitude'].iloc[0] if 'latitude' in group.columns else np.nan
                lon = group['longitude'].iloc[0] if 'longitude' in group.columns else np.nan
                resultados.append({
                    'statid': str(statid),
                    'obname': obname,
                    'level': str(level),
                    'varname': varname,
                    'fecha_inicio': seq['inicio'],
                    'fecha_fin': seq['fin'],
                    'duracion_dias': int(seq['duracion']),
                    'latitude': lat,
                    'longitude': lon,
                    'fg_dep_mean': seq['fg_dep_mean'],
                    'fg_dep_std': seq['fg_dep_std'],
                    'std_fg_dep_group_mean': seq['std_fg_dep_group_mean'],
                    'periodo': f"{seq['inicio'].strftime('%Y-%m-%d')} a {seq['fin'].strftime('%Y-%m-%d')}",
                    'num_registros': int(seq['num_registros']),
                    'tipo': 'Satélite' if '@' in str(statid) else 'Estación',
                    'is_bad': True,
                    'fecha_analisis': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })

        return pd.DataFrame(resultados), df_malos_temporal

    except Exception as e:
        print(f"Error en análisis: {e}")
        return pd.DataFrame(), pd.DataFrame()


def main():
    parser = argparse.ArgumentParser(description='Generar/Actualizar DataFrame acumulativo de estaciones malas')
    parser.add_argument('--incremental', action='store_true', help='Análisis incremental (opcional)')
    args = parser.parse_args()

    os.makedirs(os.path.dirname(OUTPUT_FILE_FIJO), exist_ok=True)

    if os.path.exists(OUTPUT_FILE_FIJO):
        print("Cargando DataFrame acumulativo existente...")
        df_existente = pd.read_pickle(OUTPUT_FILE_FIJO)
        print(f"Registros existentes: {len(df_existente)}")
        ultima_fecha = df_existente['fecha_fin'].max() if not df_existente.empty else None
        print(f"Última fecha analizada: {ultima_fecha}")
    else:
        df_existente = pd.DataFrame()
        ultima_fecha = None
        print("Creando nuevo DataFrame acumulativo...")

    print("Cargando datos CCMA...")
    df_completo = load_all_ccma_station(BASE_DIR_FIJO)

    if df_completo.empty:
        print("No se pudieron cargar datos.")
        return

    if ultima_fecha is not None:
        df_nuevos = df_completo[df_completo['dtg'] > ultima_fecha]
        print(f"Nuevos registros desde {ultima_fecha}: {len(df_nuevos)}")
        if df_nuevos.empty:
            print("No hay datos nuevos. Nada que actualizar.")
            return
        df_a_analizar = df_nuevos
    else:
        df_a_analizar = df_completo

    print("Analizando estaciones malas...")
    resultados_nuevos, df_malos_temporal = analizar_estaciones_malas(df_a_analizar)

    if resultados_nuevos.empty:
        print("No se encontraron nuevas estaciones malas.")
        return

    print(f"Nuevas secuencias malas encontradas: {len(resultados_nuevos)}")

    if not df_existente.empty:
        columnas_clave = ['statid', 'obname', 'level', 'varname', 'fecha_inicio', 'fecha_fin']
        df_combinado = pd.concat([df_existente, resultados_nuevos], ignore_index=True)
        df_combinado = df_combinado.drop_duplicates(subset=columnas_clave, keep='first')
    else:
        df_combinado = resultados_nuevos

    df_combinado.to_pickle(OUTPUT_FILE_FIJO)
    df_combinado.to_csv(HISTORICAL_FILE_FIJO, index=False)
    print(f"Guardado acumulativo en:\n• {OUTPUT_FILE_FIJO}\n• {HISTORICAL_FILE_FIJO}")

    # ============================================================
    # NUEVO BLOQUE: Guardar evolución temporal SOLO de los malos
    # ============================================================
    if df_malos_temporal.empty:
        print("No hay fg_dep malos para guardar.")
    else:
        df_fgdep_temporal = df_malos_temporal[['DTG', 'statid', 'obname', 'level', 'varname', 'fg_dep', 'latitude', 'longitude']].copy()
        df_fgdep_temporal.dropna(subset=['DTG', 'fg_dep'], inplace=True)

        if os.path.exists(FG_DEP_TEMPORAL_FILE):
            df_fgdep_existente = pd.read_pickle(FG_DEP_TEMPORAL_FILE)
            ultima_fecha_fg = df_fgdep_existente['DTG'].max()
            df_fgdep_nuevos = df_fgdep_temporal[df_fgdep_temporal['DTG'] > ultima_fecha_fg]
            print(f"FG_DEP temporal (malos) - nuevos registros desde {ultima_fecha_fg}: {len(df_fgdep_nuevos)}")
            df_fgdep_final = pd.concat([df_fgdep_existente, df_fgdep_nuevos], ignore_index=True)
            df_fgdep_final.drop_duplicates(subset=['DTG', 'statid', 'obname', 'level', 'varname'], inplace=True)
        else:
            df_fgdep_final = df_fgdep_temporal
            print(f"Creando nuevo archivo FG_DEP temporal (solo malos) con {len(df_fgdep_final)} registros")

        df_fgdep_final.to_pickle(FG_DEP_TEMPORAL_FILE)
        df_fgdep_final.to_csv(FG_DEP_TEMPORAL_CSV, index=False)
        print(f"FG_DEP temporal (solo malos) actualizado: {FG_DEP_TEMPORAL_FILE}")

    print("\n=== ESTADÍSTICAS FINALES ===")
    print(f"• Total secuencias malas: {len(df_combinado)}")
    print(f"• Estaciones únicas: {df_combinado['statid'].nunique()}")
    print(f"• Período cubierto: {df_combinado['fecha_inicio'].min()} a {df_combinado['fecha_fin'].max()}")
    print(f"• Última actualización: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")


if __name__ == '__main__':
    main()

