#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generador de DataFrame acumulativo de estaciones malas
Versión ajustada: incluye 'varname' en el cálculo de mean/std por grupo.
Los límites ±3*std se calculan por (DTG, obname, level, varname),
y se descartan grupos con menos de 5 observaciones válidas.
CON CONTROL DE ÚLTIMA FECHA ANALIZADA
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
LAST_DATE_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA3/ultima_fecha_analizada.txt"

# ============================================================
# FUNCIONES AUXILIARES - CONTROL DE FECHAS
# ============================================================

def obtener_ultima_fecha_analizada():
    """Obtiene la última fecha analizada del archivo de control"""
    try:
        if os.path.exists(LAST_DATE_FILE_FIJO):
            with open(LAST_DATE_FILE_FIJO, 'r') as f:
                fecha_str = f.read().strip()
                return datetime.strptime(fecha_str, '%Y%m%d%H')
        else:
            return None
    except Exception as e:
        print(f"Error leyendo última fecha analizada: {e}")
        return None

def guardar_ultima_fecha_analizada(fecha):
    """Guarda la última fecha analizada en el archivo de control"""
    try:
        os.makedirs(os.path.dirname(LAST_DATE_FILE_FIJO), exist_ok=True)
        with open(LAST_DATE_FILE_FIJO, 'w') as f:
            f.write(fecha.strftime('%Y%m%d%H'))
        print(f"Última fecha analizada guardada: {fecha.strftime('%Y%m%d%H')}")
    except Exception as e:
        print(f"Error guardando última fecha analizada: {e}")

def obtener_archivos_desde_fecha(base_dir, fecha_inicio=None):
    """Obtiene archivos ccma.db, filtrando por fecha si se especifica"""
    pattern = os.path.join(base_dir, "*/ccma.db")
    all_files = sorted(glob.glob(pattern))
    
    if not all_files:
        raise FileNotFoundError(f"No se encontraron ccma.db bajo: {base_dir}")
    
    if fecha_inicio is None:
        return all_files
    
    # Filtrar archivos por fecha (asumiendo estructura de directorios con fechas)
    archivos_filtrados = []
    for archivo in all_files:
        try:
            # Extraer fecha del path del archivo (asumiendo estructura: .../YYYYMMDDHH/ccma.db)
            dir_path = os.path.dirname(archivo)
            dir_name = os.path.basename(dir_path)
            if len(dir_name) == 10 and dir_name.isdigit():
                archivo_fecha = datetime.strptime(dir_name, '%Y%m%d%H')
                if archivo_fecha >= fecha_inicio:
                    archivos_filtrados.append(archivo)
            else:
                # Si no podemos extraer la fecha, incluimos el archivo por seguridad
                archivos_filtrados.append(archivo)
        except Exception as e:
            print(f"Error procesando fecha del archivo {archivo}: {e}")
            archivos_filtrados.append(archivo)
    
    return archivos_filtrados

def obtener_fecha_maxima_archivos(archivos):
    """Obtiene la fecha máxima de los archivos analizados"""
    fechas = []
    for archivo in archivos:
        try:
            dir_path = os.path.dirname(archivo)
            dir_name = os.path.basename(dir_path)
            if len(dir_name) == 10 and dir_name.isdigit():
                archivo_fecha = datetime.strptime(dir_name, '%Y%m%d%H')
                fechas.append(archivo_fecha)
        except Exception:
            continue
    
    return max(fechas) if fechas else None

# ============================================================
# FUNCIONES AUXILIARES ORIGINALES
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
            df["dtg"] = pd.to_datetime(dtg_str, format="%Y%m%d%H", errors='coerce')
            df = df.dropna(subset=['dtg', 'statid'])
        return df
    except Exception as e:
        print(f"Error leyendo {db_path}: {e}")
        return pd.DataFrame()


# ============================================================
# FUNCIÓN PRINCIPAL DE ANÁLISIS
# ============================================================

def analizar_estaciones_malas_complete(df: pd.DataFrame, station_samples: dict):
    """
    Analiza todas las estaciones, detecta secuencias malas (>=30 días y 3*std),
    y genera un segundo DataFrame con el detalle de fg_dep, media y std
    solo para las estaciones confirmadas malas.
    """
    if df is None or df.empty:
        return pd.DataFrame(), pd.DataFrame()

    try:
        df_analysis = df.copy()
        df_analysis['DTG'] = pd.to_datetime(
            df_analysis['DTG'].astype(str).str.slice(0, 10),
            format='%Y%m%d%H', errors='coerce'
        )
        
        # ============================================================
        # Cálculo de media y desviaciones estándar
        # ============================================================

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

        # Filtrar grupos con menos de 5 observaciones
        group_stats = group_stats[group_stats['count_fg_dep_group'] >= 5].drop(columns=['count_fg_dep_group'])

        # Merge con el dataset principal
        df_analysis = df_analysis.merge(group_stats, on=['DTG', 'obname', 'level', 'varname'], how='left')

        # ============================================================
        # Cálculo de límites y detección de observaciones malas
        # ============================================================
        df_analysis['upper_limit'] = df_analysis['mean_fg_dep_group'] + 3 * df_analysis['std_fg_dep_group']
        df_analysis['lower_limit'] = df_analysis['mean_fg_dep_group'] - 3 * df_analysis['std_fg_dep_group']

        df_analysis['is_bad'] = (df_analysis['fg_dep'] > df_analysis['upper_limit']) | \
                                (df_analysis['fg_dep'] < df_analysis['lower_limit'])

        df_bad_only = df_analysis[df_analysis['is_bad']].copy()
        if df_bad_only.empty:
            return pd.DataFrame(), pd.DataFrame()

        print(f"  Procesando {len(df_bad_only)} observaciones malas...")
        resultados = []
        estaciones_confirmadas = set()

        # ============================================================
        # Agrupación por estación y detección de secuencias malas
        # ============================================================
        for (statid, obname, level, varname), group in df_bad_only.groupby(['statid', 'obname', 'level', 'varname']):
            group = group.sort_values('DTG').reset_index(drop=True)
            if len(group) < 2:
                continue

            # Detectar secuencias continuas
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
                        if actual['duracion'] >= 30:
                            secuencias_finales.append(actual)
                        actual = seq.copy()
            if actual and actual['duracion'] >= 30:
                secuencias_finales.append(actual)

            # Guardar secuencias válidas
            for seq in secuencias_finales:
                estaciones_confirmadas.add((statid, obname, level, varname))
                station_info = station_samples.get(statid, {})

                resultados.append({
                    'statid': str(statid),
                    'obname': obname,
                    'level': str(level),
                    'varname': varname,
                    'fecha_inicio': seq['inicio'],
                    'fecha_fin': seq['fin'],
                    'duracion_dias': int(seq['duracion']),
                    'latitude': station_info.get('latitude', group['latitude'].iloc[0] if 'latitude' in group.columns and not group['latitude'].isna().all() else np.nan),
                    'longitude': station_info.get('longitude', group['longitude'].iloc[0] if 'longitude' in group.columns and not group['longitude'].isna().all() else np.nan),
                    'periodo': f"{seq['inicio'].strftime('%Y-%m-%d')} a {seq['fin'].strftime('%Y-%m-%d')}",
                    'num_registros': int(seq['num_registros']),
                    'tipo': 'Satélite' if '@' in str(statid) else 'Estación',
                    'is_bad': True,
                    'fecha_analisis': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })

        df_resultados = pd.DataFrame(resultados)

        # ============================================================
        # Detalle de fg_dep para estaciones malas confirmadas
        # ============================================================
        if estaciones_confirmadas:
            mask_confirmadas = df_analysis.apply(
                lambda r: (r['statid'], r['obname'], r['level'], r['varname']) in estaciones_confirmadas,
                axis=1
            )
            df_malas_detalle = df_analysis[mask_confirmadas][[
                'statid', 'obname', 'level', 'varname', 'DTG',
                'fg_dep', 'mean_fg_dep_group', 'std_fg_dep_group',
                'is_bad', 'upper_limit', 'lower_limit'
            ]].copy()
        else:
            df_malas_detalle = pd.DataFrame()

        return df_resultados, df_malas_detalle

    except Exception as e:
        print(f"Error durante el análisis: {e}")
        return pd.DataFrame(), pd.DataFrame()


# ============================================================
# PROCESAMIENTO POR GRUPOS DE ESTACIONES
# ============================================================

def process_by_station_groups(base_dir: str, stations_per_block: int = 1000) -> pd.DataFrame:
    # Obtener última fecha analizada
    ultima_fecha = obtener_ultima_fecha_analizada()
    
    if ultima_fecha:
        print(f"Última fecha analizada: {ultima_fecha.strftime('%Y%m%d%H')}")
        print("Buscando archivos desde esa fecha...")
    else:
        print("No se encontró última fecha analizada. Procesando todos los archivos...")
    
    # Obtener archivos a procesar
    archivos_a_procesar = obtener_archivos_desde_fecha(base_dir, ultima_fecha)
    
    if not archivos_a_procesar:
        print("No hay archivos nuevos para procesar.")
        if os.path.exists(OUTPUT_FILE_FIJO):
            return pd.read_pickle(OUTPUT_FILE_FIJO)
        else:
            return pd.DataFrame()
    
    print(f"Encontrados {len(archivos_a_procesar)} archivos ccma.db para procesar")

    all_stations = set()
    station_samples = {}

    for i, f in enumerate(archivos_a_procesar):
        if i % 100 == 0:
            print(f"  Muestreo archivo {i}/{len(archivos_a_procesar)}...")
        try:
            df_temp = _read_one_db_station_sat_optimized(f)
            if not df_temp.empty:
                stations_in_file = df_temp['statid'].unique()
                all_stations.update(stations_in_file)
                for station in stations_in_file[:5]:
                    if station not in station_samples:
                        sample_data = df_temp[df_temp['statid'] == station].iloc[0]
                        station_samples[station] = {
                            'obname': sample_data.get('obname', ''),
                            'latitude': sample_data.get('latitude', np.nan),
                            'longitude': sample_data.get('longitude', np.nan)
                        }
        except Exception as e:
            print(f"[AVISO] Fallo leyendo {f}: {e}")

    all_stations = list(all_stations)
    print(f"Encontradas {len(all_stations)} estaciones únicas en los archivos nuevos")

    if os.path.exists(OUTPUT_FILE_FIJO):
        df_existente = pd.read_pickle(OUTPUT_FILE_FIJO)
        print(f"Registros existentes: {len(df_existente)}")
    else:
        df_existente = pd.DataFrame()

    all_resultados = []
    all_detalles = []

    station_groups = [all_stations[i:i + stations_per_block] 
                     for i in range(0, len(all_stations), stations_per_block)]
    
    print(f"Procesando {len(station_groups)} grupos de estaciones...")

    for group_num, station_group in enumerate(station_groups, 1):
        print(f"\n--- Procesando grupo {group_num}/{len(station_groups)} ({len(station_group)} estaciones) ---")
        group_data = []
        for f in archivos_a_procesar:
            try:
                df_temp = _read_one_db_station_sat_optimized(f)
                if not df_temp.empty:
                    mask = df_temp['statid'].isin(station_group)
                    filtered_data = df_temp[mask].copy()
                    if not filtered_data.empty:
                        group_data.append(filtered_data)
            except Exception as e:
                print(f"[AVISO] Fallo procesando {f}: {e}")

        if not group_data:
            continue

        group_df = pd.concat(group_data, ignore_index=True)
        group_resultados, df_detalle = analizar_estaciones_malas_complete(group_df, station_samples)

        if not group_resultados.empty:
            all_resultados.append(group_resultados)
        if not df_detalle.empty:
            all_detalles.append(df_detalle)

        del group_data, group_df

    # Actualizar última fecha analizada
    fecha_maxima = obtener_fecha_maxima_archivos(archivos_a_procesar)
    if fecha_maxima:
        guardar_ultima_fecha_analizada(fecha_maxima)

    if not all_resultados:
        print("No se encontraron secuencias malas en los archivos nuevos")
        return df_existente

    print("Combinando resultados...")
    resultados_combinados = pd.concat(all_resultados, ignore_index=True)

    if all_detalles:
        detalle_combinado = pd.concat(all_detalles, ignore_index=True)
        if os.path.exists(DETALLE_FILE_FIJO):
            df_det_existente = pd.read_pickle(DETALLE_FILE_FIJO)
            detalle_combinado = pd.concat([df_det_existente, detalle_combinado], ignore_index=True).drop_duplicates()
        detalle_combinado.to_pickle(DETALLE_FILE_FIJO)
        print(f"Guardado detalle observacional en {DETALLE_FILE_FIJO} ({len(detalle_combinado)} filas)")

    if not df_existente.empty:
        columnas_clave = ['statid', 'obname', 'level', 'varname', 'fecha_inicio', 'fecha_fin']
        df_final = pd.concat([df_existente, resultados_combinados], ignore_index=True)
        df_final = df_final.drop_duplicates(subset=columnas_clave, keep='first')
    else:
        df_final = resultados_combinados

    return df_final


# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser(description='Generar/Actualizar DataFrame acumulativo de estaciones malas (agrupando por varname)')
    parser.add_argument('--stations_per_block', type=int, default=500,
                       help='Número de estaciones por bloque (default: 500)')
    parser.add_argument('--reset_date', action='store_true',
                       help='Reiniciar el control de fecha y procesar todos los archivos')
    args = parser.parse_args()
    
    # Reiniciar fecha si se solicita
    if args.reset_date:
        if os.path.exists(LAST_DATE_FILE_FIJO):
            os.remove(LAST_DATE_FILE_FIJO)
            print("Control de fecha reiniciado. Procesando todos los archivos.")
    
    os.makedirs(os.path.dirname(OUTPUT_FILE_FIJO), exist_ok=True)

    print("=" * 60)
    print("PROCESAMIENTO POR GRUPOS DE ESTACIONES")
    print("=" * 60)

    df_final = process_by_station_groups(BASE_DIR_FIJO, stations_per_block=args.stations_per_block)

    if df_final.empty:
        print("\n No se encontraron estaciones malas")
        if not os.path.exists(OUTPUT_FILE_FIJO):
            pd.DataFrame().to_pickle(OUTPUT_FILE_FIJO)
    else:
        df_final.to_pickle(OUTPUT_FILE_FIJO)
        df_final.to_csv(HISTORICAL_FILE_FIJO, index=False)
        print(f"\n DataFrame principal guardado: {OUTPUT_FILE_FIJO}")
        print(f" CSV histórico guardado: {HISTORICAL_FILE_FIJO}")
        print(f" • Secuencias malas: {len(df_final)}")
        print(f" • Estaciones únicas: {df_final['statid'].nunique()}")
        print(f" • Actualización: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    print("\nCOMPLETADO")


if __name__ == '__main__':
    main()
