#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generador de DataFrame acumulativo de estaciones malas.
Los límites ±1*std se calculan por (DTG, obname, level, varname).
Se descartan grupos con menos de 5 observaciones válidas.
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

BASE_DIR_FIJO = "/MASIVO/pibera/obsmon_ibera/IBERA3/extract/ccma/"
OUTPUT_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA3/estaciones_malas_acumulativo.pkl"
HISTORICAL_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA3/estaciones_malas_historico.csv"
DETALLE_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA3/detalle_estaciones_malas.pkl"
PROGRESS_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA3/progreso_estaciones.pkl"

# ============================================================
# FUNCIONES AUXILIARES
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
            df['DTG'] = pd.to_datetime(
                df['DTG'].astype(str).str.slice(0, 10),
                format='%Y%m%d%H',
                errors='coerce'
            )
            df = df.dropna(subset=['DTG', 'statid'])
        return df
    except Exception as e:
        print(f"Error leyendo {db_path}: {e}")
        return pd.DataFrame()

def obtener_progreso():
    if os.path.exists(PROGRESS_FILE_FIJO):
        try:
            progreso = pd.read_pickle(PROGRESS_FILE_FIJO)
            return progreso.get('ultimo_archivo', None), progreso.get('estaciones_procesadas', set())
        except Exception as e:
            print(f"Error cargando progreso: {e}")
    return None, set()

def guardar_progreso(ultimo_archivo, estaciones_procesadas):
    try:
        progreso = {
            'ultimo_archivo': ultimo_archivo,
            'estaciones_procesadas': estaciones_procesadas,
            'fecha_actualizacion': datetime.now()
        }
        pd.to_pickle(progreso, PROGRESS_FILE_FIJO)
        print(f"  Progreso guardado: {ultimo_archivo}")
    except Exception as e:
        print(f"Error guardando progreso: {e}")

# ============================================================
# DETECCIÓN DE SECUENCIAS
# ============================================================

def detectar_secuencias_malas_global(df_anomalias):
    if df_anomalias.empty:
        return pd.DataFrame()

    resultados = []
    df_anomalias['DTG'] = pd.to_datetime(df_anomalias['DTG'], errors='coerce')
    df_anomalias = df_anomalias.dropna(subset=['DTG'])

    groupby_keys = ['statid', 'obname', 'level', 'varname']
    for (statid, obname, level, varname), group in df_anomalias.groupby(groupby_keys):
        group = group.sort_values('DTG').reset_index(drop=True)
        if len(group) < 2:
            continue

        print(f"    Analizando {statid}-{obname}-{varname}: {len(group)} observaciones anómalas")

        group['diff_days'] = group['DTG'].diff().dt.total_seconds() / (24 * 3600)
        group['break'] = (group['diff_days'] > 3) | (group['diff_days'].isna())
        group['seq_id'] = group['break'].cumsum()

        secuencias_iniciales = []
        for seq_id, seq in group.groupby('seq_id'):
            if len(seq) < 2:
                continue
            inicio, fin = seq['DTG'].min(), seq['DTG'].max()
            duracion = (fin - inicio).days
            secuencias_iniciales.append({
                'inicio': inicio, 'fin': fin, 'duracion': duracion, 'num_registros': len(seq)
            })

        # Unir secuencias dentro de 3 días
        secuencias_finales, actual = [], None
        for seq in secuencias_iniciales:
            if actual is None:
                actual = seq.copy()
            else:
                gap = (seq['inicio'] - actual['fin']).days
                if gap <= 3:
                    actual['fin'] = seq['fin']
                    actual['duracion'] = (actual['fin'] - actual['inicio']).days
                    actual['num_registros'] += seq['num_registros']
                else:
                    if actual['duracion'] >= 10:  
                        secuencias_finales.append(actual)
                    actual = seq.copy()

        if actual and actual['duracion'] >= 10: 
            secuencias_finales.append(actual)

        for seq in secuencias_finales:
            station_info = {}
            if not group.empty:
                station_info = {
                    'latitude': group['latitude'].iloc[0] if 'latitude' in group.columns else np.nan,
                    'longitude': group['longitude'].iloc[0] if 'longitude' in group.columns else np.nan
                }

            resultados.append({
                'statid': str(statid),
                'obname': obname,
                'level': str(level),
                'varname': varname,
                'fecha_inicio': seq['inicio'],
                'fecha_fin': seq['fin'],
                'duracion_dias': int(seq['duracion']),
                'latitude': station_info.get('latitude', np.nan),
                'longitude': station_info.get('longitude', np.nan),
                'periodo': f"{seq['inicio'].strftime('%Y-%m-%d')} a {seq['fin'].strftime('%Y-%m-%d')}",
                'num_registros': int(seq['num_registros']),
                'tipo': 'Satélite' if '@' in str(statid) else 'Estación',
                'is_bad': True,
                'fecha_analisis': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })

    return pd.DataFrame(resultados)

# ============================================================
# ANÁLISIS DE ANOMALÍAS INDIVIDUALES
# ============================================================

def analizar_estaciones_malas_complete(df: pd.DataFrame):
    if df is None or df.empty:
        return pd.DataFrame(), pd.DataFrame()

    try:
        df_analysis = df.copy()
        group_stats = (
            df_analysis.groupby(['DTG', 'obname', 'level', 'varname'])['fg_dep']
            .agg(['mean', 'std', 'count'])
            .reset_index()
            .rename(columns={
                'mean': 'mean_fg_dep_group',
                'std': 'std_fg_dep_group',
                'count': 'count_fg_dep_group'
            })
        )

        group_stats = group_stats[group_stats['count_fg_dep_group'] >= 5].drop(columns=['count_fg_dep_group'])
        df_analysis = df_analysis.merge(group_stats, on=['DTG', 'obname', 'level', 'varname'], how='left')

        df_analysis['upper_limit'] = df_analysis['mean_fg_dep_group'] + 1 * df_analysis['std_fg_dep_group']  
        df_analysis['lower_limit'] = df_analysis['mean_fg_dep_group'] - 1 * df_analysis['std_fg_dep_group']  

        df_analysis['is_bad'] = (df_analysis['fg_dep'] > df_analysis['upper_limit']) | \
                                (df_analysis['fg_dep'] < df_analysis['lower_limit'])

        df_anomalias = df_analysis[df_analysis['is_bad']].copy()
        if df_anomalias.empty:
            return pd.DataFrame(), pd.DataFrame()

        print(f"    Encontradas {len(df_anomalias)} observaciones anómalas")

        df_detalle = df_analysis[df_analysis['is_bad']][[
            'statid', 'obname', 'level', 'varname', 'DTG',
            'fg_dep', 'mean_fg_dep_group', 'std_fg_dep_group',
            'is_bad', 'upper_limit', 'lower_limit', 'latitude', 'longitude'
        ]].copy()

        return df_anomalias, df_detalle

    except Exception as e:
        print(f"Error durante el análisis: {e}")
        return pd.DataFrame(), pd.DataFrame()

# ============================================================
# PROCESAMIENTO HÍBRIDO
# ============================================================

def procesar_hibrido_corregido(base_dir: str, stations_per_block: int = 500):
    pattern = os.path.join(base_dir, "*/ccma.db")
    all_files = sorted(glob.glob(pattern))
    if not all_files:
        raise FileNotFoundError(f"No se encontraron archivos en: {base_dir}")

    print(f"Encontrados {len(all_files)} archivos ccma.db")
    ultimo_archivo, estaciones_procesadas = obtener_progreso()

    if os.path.exists(OUTPUT_FILE_FIJO):
        try:
            df_existente = pd.read_pickle(OUTPUT_FILE_FIJO)
            print(f"Datos existentes cargados: {len(df_existente)} registros")
        except Exception as e:
            print(f"Error cargando datos existentes: {e}")
            df_existente = pd.DataFrame()
    else:
        df_existente = pd.DataFrame()

    todas_anomalias, todos_detalles = [], []

    if ultimo_archivo:
        try:
            indice_inicio = all_files.index(ultimo_archivo)
            archivos_pendientes = all_files[indice_inicio:]
            print(f"Continuando desde archivo {indice_inicio + 1}/{len(all_files)}")
        except ValueError:
            archivos_pendientes = all_files
            print("Archivo de progreso no encontrado, comenzando desde inicio")
    else:
        archivos_pendientes = all_files
        print("Comenzando desde el primer archivo")

    print("\n===== FASE 1: ACUMULANDO ANOMALÍAS =====")
    for archivo_num, archivo_actual in enumerate(archivos_pendientes, 1):
        nombre_archivo = os.path.basename(os.path.dirname(archivo_actual))
        print(f"\n--- [{archivo_num}/{len(archivos_pendientes)}] {nombre_archivo} ---")

        df_archivo = _read_one_db_station_sat_optimized(archivo_actual)
        if df_archivo.empty:
            print("  Archivo vacío, saltando...")
            guardar_progreso(archivo_actual, estaciones_procesadas)
            continue

        estaciones_en_archivo = df_archivo['statid'].unique()
        estaciones_pendientes = [s for s in estaciones_en_archivo if s not in estaciones_procesadas]
        if not estaciones_pendientes:
            print("  Todas las estaciones ya procesadas, saltando...")
            guardar_progreso(archivo_actual, estaciones_procesadas)
            continue

        bloques = [estaciones_pendientes[i:i + stations_per_block]
                   for i in range(0, len(estaciones_pendientes), stations_per_block)]

        for bloque_num, bloque in enumerate(bloques, 1):
            print(f"    Bloque {bloque_num}/{len(bloques)} - {len(bloque)} estaciones")
            df_bloque = df_archivo[df_archivo['statid'].isin(bloque)].copy()

            if df_bloque.empty:
                estaciones_procesadas.update(bloque)
                continue

            anomalias, detalle = analizar_estaciones_malas_complete(df_bloque)
            if not anomalias.empty:
                todas_anomalias.append(anomalias)
            if not detalle.empty:
                todos_detalles.append(detalle)

            estaciones_procesadas.update(bloque)

        guardar_progreso(archivo_actual, estaciones_procesadas)

    print("\n===== FASE 2: DETECTANDO SECUENCIAS (≥10 DÍAS) =====")
    if not todas_anomalias:
        print("No se encontraron anomalías para analizar")
        return df_existente

    df_todas = pd.concat(todas_anomalias, ignore_index=True)
    print(f"Total anomalías acumuladas: {len(df_todas)}")

    df_secuencias = detectar_secuencias_malas_global(df_todas)
    if df_secuencias.empty:
        print("No se encontraron secuencias de 10+ días")
        return df_existente

    print(f"Secuencias encontradas: {len(df_secuencias)}")
    return _combinar_resultados_finales_corregido(df_existente, df_secuencias, todos_detalles)

def _combinar_resultados_finales_corregido(df_existente, df_secuencias, todos_detalles):
    if df_secuencias.empty:
        return df_existente

    df_final = pd.concat([df_existente, df_secuencias], ignore_index=True)
    df_final = df_final.drop_duplicates(subset=['statid', 'obname', 'level', 'varname', 'fecha_inicio', 'fecha_fin'])

    if todos_detalles:
        df_detalle_final = pd.concat(todos_detalles, ignore_index=True)
        df_detalle_final.to_pickle(DETALLE_FILE_FIJO)
        print(f"Detalle final guardado: {len(df_detalle_final)} registros")

    return df_final

# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser(description='Generar/Actualizar DataFrame acumulativo de estaciones malas')
    parser.add_argument('--stations_per_block', type=int, default=500)
    parser.add_argument('--reset_progress', action='store_true')
    args = parser.parse_args()

    os.makedirs(os.path.dirname(OUTPUT_FILE_FIJO), exist_ok=True)

    if args.reset_progress and os.path.exists(PROGRESS_FILE_FIJO):
        os.remove(PROGRESS_FILE_FIJO)
        print("Progreso reiniciado.")

    df_final = procesar_hibrido_corregido(BASE_DIR_FIJO, args.stations_per_block)

    if df_final.empty:
        print("No se encontraron secuencias de 10+ días")
        pd.DataFrame().to_pickle(OUTPUT_FILE_FIJO)
    else:
        df_final.to_pickle(OUTPUT_FILE_FIJO)
        df_final.to_csv(HISTORICAL_FILE_FIJO, index=False)
        print(f"Secuencias de 10+ días: {len(df_final)}")
        print(f"Estaciones únicas: {df_final['statid'].nunique()}")
        print(f"Rango temporal: {df_final['fecha_inicio'].min().strftime('%Y-%m-%d')} a {df_final['fecha_fin'].max().strftime('%Y-%m-%d')}")

    print("\nPROCESAMIENTO TERMINADO")

if __name__ == '__main__':
    main()

