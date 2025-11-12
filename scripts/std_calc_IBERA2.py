#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generador de DataFrame acumulativo de estaciones malas.
Los límites ±4*std se calculan por (DTG, obname, level, varname).
Se descartan grupos con menos de 5 observaciones válidas.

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

BASE_DIR_FIJO = "/MASIVO/pibera/obsmon_ibera/IBERA2/extract/ccma/"
OUTPUT_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA2/estaciones_malas_acumulativo.pkl"
HISTORICAL_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA2/estaciones_malas_historico.csv"
DETALLE_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA2/detalle_estaciones_malas.pkl"
PROGRESS_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA2/progreso_estaciones.pkl"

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
            # Convertir DTG a datetime (incluye hora)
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
    """Carga el progreso guardado."""
    if os.path.exists(PROGRESS_FILE_FIJO):
        try:
            progreso = pd.read_pickle(PROGRESS_FILE_FIJO)
            return progreso.get('ultimo_archivo', None), progreso.get('estaciones_procesadas', set())
        except Exception as e:
            print(f"Error cargando progreso: {e}")
    return None, set()

def guardar_progreso(ultimo_archivo, estaciones_procesadas):
    """Guarda el progreso."""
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
# FUNCIÓN PARA DETECTAR SECUENCIAS 
# ============================================================

def detectar_secuencias_malas_global(df_anomalias):

    if df_anomalias.empty:
        return pd.DataFrame()
    
    resultados = []
    
    # Asegurarnos que DTG es datetime
    df_anomalias['DTG'] = pd.to_datetime(df_anomalias['DTG'], errors='coerce')
    df_anomalias = df_anomalias.dropna(subset=['DTG'])
    
    # Agrupar por estación y variable (con TODOS los datos)
    groupby_keys = ['statid', 'obname', 'level', 'varname']
    for (statid, obname, level, varname), group in df_anomalias.groupby(groupby_keys):
        
        # ORDENAR POR FECHA 
        group = group.sort_values('DTG').reset_index(drop=True)
        
        if len(group) < 2:
            continue

        print(f"    Analizando {statid}-{obname}-{varname}: {len(group)} observaciones anómalas")

        # DETECTAR SECUENCIAS CONTINUAS 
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

        # UNIR SECUENCIAS DENTRO DE 3 DÍAS 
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
        
        # NO OLVIDAR LA ÚLTIMA SECUENCIA 
        if actual and actual['duracion'] >= 30:
            secuencias_finales.append(actual)

        # GUARDAR SECUENCIAS VÁLIDAS 
        for seq in secuencias_finales:
            # Obtener información de ubicación
            station_info = {}
            if not group.empty:
                station_info = {
                    'latitude': group['latitude'].iloc[0] if 'latitude' in group.columns and not group['latitude'].isna().all() else np.nan,
                    'longitude': group['longitude'].iloc[0] if 'longitude' in group.columns and not group['longitude'].isna().all() else np.nan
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
# FUNCIÓN PRINCIPAL DE ANÁLISIS
# ============================================================

def analizar_estaciones_malas_complete(df: pd.DataFrame):
    """
    - Detecta anomalías individuales (fuera de ±4σ) por (DTG, obname, level, varname)
    - Devuelve las anomalías para acumulación GLOBAL (sin detectar secuencias aquí)
    """
    if df is None or df.empty:
        return pd.DataFrame(), pd.DataFrame()

    try:
        df_analysis = df.copy()
        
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
        # Cálculo de límites y detección de observaciones anómalas
        # ============================================================
        df_analysis['upper_limit'] = df_analysis['mean_fg_dep_group'] + 4 * df_analysis['std_fg_dep_group']
        df_analysis['lower_limit'] = df_analysis['mean_fg_dep_group'] - 4 * df_analysis['std_fg_dep_group']

        df_analysis['is_bad'] = (df_analysis['fg_dep'] > df_analysis['upper_limit']) | \
                                (df_analysis['fg_dep'] < df_analysis['lower_limit'])

        df_anomalias = df_analysis[df_analysis['is_bad']].copy()
        
        if df_anomalias.empty:
            return pd.DataFrame(), pd.DataFrame()

        print(f"    Encontradas {len(df_anomalias)} observaciones anómalas")
        
        # Devolver anomalías para acumulación global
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
# PROCESAMIENTO HÍBRIDO OPTIMIZADO 
# ============================================================

def procesar_hibrido_corregido(base_dir: str, stations_per_block: int = 500):
    """
    1. Acumula TODAS las anomalías primero
    2. Luego detecta secuencias de 30+ días de forma GLOBAL
    3. Usa el mismo algoritmo exacto que el Código 1 para detección
    """
    
    pattern = os.path.join(base_dir, "*/ccma.db")
    all_files = sorted(glob.glob(pattern))
    
    if not all_files:
        raise FileNotFoundError(f"No se encontraron archivos en: {base_dir}")
    
    print(f"Encontrados {len(all_files)} archivos ccma.db")
    
    # Cargar progreso y datos existentes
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
    
    # ACUMULADORES GLOBALES
    todas_anomalias = []      # Para detectar secuencias globales
    todos_detalles = []       # Para el archivo de detalle
    
    # Determinar por dónde empezar
    if ultimo_archivo:
        try:
            indice_inicio = all_files.index(ultimo_archivo)
            archivos_pendientes = all_files[indice_inicio:]
            print(f"Continuando desde archivo {indice_inicio + 1}/{len(all_files)}")
        except ValueError:
            archivos_pendientes = all_files
            print("Archivo de progreso no encontido, comenzando desde inicio")
    else:
        archivos_pendientes = all_files
        print("Comenzando desde el primer archivo")
    
    # ============================================================
    # FASE 1: ACUMULAR TODAS LAS ANOMALÍAS
    # ============================================================
    print("\n" + "="*50)
    print("FASE 1: ACUMULANDO ANOMALÍAS")
    print("="*50)
    
    for archivo_num, archivo_actual in enumerate(archivos_pendientes, 1):
        nombre_archivo = os.path.basename(os.path.dirname(archivo_actual))
        print(f"\n--- [{archivo_num}/{len(archivos_pendientes)}] Acumulando anomalías: {nombre_archivo} ---")
        
        # Leer UN SOLO archivo
        df_archivo = _read_one_db_station_sat_optimized(archivo_actual)
        if df_archivo.empty:
            print("  Archivo vacío, saltando...")
            guardar_progreso(archivo_actual, estaciones_procesadas)
            continue
        
        # Procesar por bloques dentro del archivo
        estaciones_en_archivo = df_archivo['statid'].unique()
        estaciones_pendientes = [s for s in estaciones_en_archivo if s not in estaciones_procesadas]
        
        if not estaciones_pendientes:
            print("  Todas las estaciones ya procesadas, saltando...")
            guardar_progreso(archivo_actual, estaciones_procesadas)
            continue
        
        bloques_estaciones = [estaciones_pendientes[i:i + stations_per_block] 
                            for i in range(0, len(estaciones_pendientes), stations_per_block)]
        
        for bloque_num, bloque in enumerate(bloques_estaciones, 1):
            print(f"    Bloque {bloque_num}/{len(bloques_estaciones)} - {len(bloque)} estaciones")
            
            # Filtrar datos del archivo para este bloque
            mask = df_archivo['statid'].isin(bloque)
            df_bloque = df_archivo[mask].copy()
            
            if df_bloque.empty:
                estaciones_procesadas.update(bloque)
                continue
            
            # OBTENER ANOMALÍAS (sin detectar secuencias todavía)
            anomalias_bloque, detalle_bloque = analizar_estaciones_malas_complete(df_bloque)
            
            if not anomalias_bloque.empty:
                todas_anomalias.append(anomalias_bloque)
            if not detalle_bloque.empty:
                todos_detalles.append(detalle_bloque)
            
            estaciones_procesadas.update(bloque)
        
        guardar_progreso(archivo_actual, estaciones_procesadas)
        
        # Guardar parcial cada 5 archivos para liberar memoria
        if archivo_num % 5 == 0 and todas_anomalias:
            print(f"\nGuardando acumulación parcial...")
            _guardar_acumulacion_parcial(todas_anomalias, todos_detalles)
    
    # ============================================================
    # FASE 2: DETECTAR SECUENCIAS GLOBALES (30+ DÍAS) - ALGORITMO IDÉNTICO AL CÓDIGO 1
    # ============================================================
    print("\n" + "="*50)
    print("FASE 2: DETECTANDO SECUENCIAS GLOBALES (MISMO ALGORITMO QUE CÓDIGO 1)")
    print("="*50)
    
    if not todas_anomalias:
        print("No se encontraron anomalías para analizar")
        return df_existente
    
    # Combinar TODAS las anomalías acumuladas
    print("Combinando todas las anomalías acumuladas...")
    df_todas_anomalias = pd.concat(todas_anomalias, ignore_index=True)
    print(f"Total anomalías acumuladas: {len(df_todas_anomalias)}")
    
    # DETECTAR SECUENCIAS DE 30+ DÍAS (ALGORITMO IDÉNTICO AL CÓDIGO 1)
    print("Detectando secuencias de 30+ días (algoritmo idéntico al código original)...")
    df_secuencias_globales = detectar_secuencias_malas_global(df_todas_anomalias)
    
    if df_secuencias_globales.empty:
        print("No se encontraron secuencias de 30+ días")
        return df_existente
    
    print(f"Secuencias de 30+ días encontradas: {len(df_secuencias_globales)}")
    
    # ============================================================
    # FASE 3: COMBINAR RESULTADOS
    # ============================================================
    return _combinar_resultados_finales_corregido(df_existente, df_secuencias_globales, todos_detalles)

def _guardar_acumulacion_parcial(todas_anomalias, todos_detalles):
    """Guarda acumulación parcial de anomalías."""
    try:
        if todas_anomalias:
            df_anomalias_parcial = pd.concat(todas_anomalias, ignore_index=True)
            print(f" Anomalías acumuladas: {len(df_anomalias_parcial)}")
        
        if todos_detalles:
            df_detalle_parcial = pd.concat(todos_detalles, ignore_index=True)
            # Guardar detalle acumulado
            if os.path.exists(DETALLE_FILE_FIJO):
                try:
                    df_det_existente = pd.read_pickle(DETALLE_FILE_FIJO)
                    df_detalle_parcial = pd.concat([df_det_existente, df_detalle_parcial], ignore_index=True)
                except Exception as e:
                    print(f"  Error cargando detalle existente: {e}")
            df_detalle_parcial.to_pickle(DETALLE_FILE_FIJO)
            print(f" Detalle acumulado: {len(df_detalle_parcial)}")
            
    except Exception as e:
        print(f"Error guardando acumulación parcial: {e}")

def _combinar_resultados_finales_corregido(df_existente, df_secuencias, todos_detalles):
    """Combina resultados finales."""
    if df_secuencias.empty:
        return df_existente
    
    # Combinar secuencias
    df_final = pd.concat([df_existente, df_secuencias], ignore_index=True)
    
    # Eliminar duplicados
    columnas_clave = ['statid', 'obname', 'level', 'varname', 'fecha_inicio', 'fecha_fin']
    df_final = df_final.drop_duplicates(subset=columnas_clave, keep='first')
    
    # Guardar detalle final
    if todos_detalles:
        df_detalle_final = pd.concat(todos_detalles, ignore_index=True)
        if os.path.exists(DETALLE_FILE_FIJO):
            try:
                df_det_existente = pd.read_pickle(DETALLE_FILE_FIJO)
                df_detalle_final = pd.concat([df_det_existente, df_detalle_final], ignore_index=True)
            except Exception as e:
                print(f"Error cargando detalle existente: {e}")
        df_detalle_final.to_pickle(DETALLE_FILE_FIJO)
        print(f"Detalle final guardado: {len(df_detalle_final)} registros")
    
    return df_final

# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser(description='Generar/Actualizar DataFrame acumulativo de estaciones malas')
    parser.add_argument('--stations_per_block', type=int, default=500,
                       help='Número de estaciones por bloque (default: 500)')
    parser.add_argument('--reset_progress', action='store_true',
                       help='Reiniciar el progreso y procesar todos los archivos desde el inicio')
    args = parser.parse_args()
    
    os.makedirs(os.path.dirname(OUTPUT_FILE_FIJO), exist_ok=True)

    if args.reset_progress:
        if os.path.exists(PROGRESS_FILE_FIJO):
            os.remove(PROGRESS_FILE_FIJO)
            print("Progreso reiniciado. Se procesarán todos los archivos.")
        else:
            print("No hay progreso previo para reiniciar.")

    print("=" * 60)
    print("VERSIÓN MODIFICADA - MISMO ALGORITMO QUE CÓDIGO ORIGINAL")
    print("=" * 60)
    print(f"Stations per block: {args.stations_per_block}")

    try:
        df_final = procesar_hibrido_corregido(BASE_DIR_FIJO, stations_per_block=args.stations_per_block)
        
        if df_final.empty:
            print("\nNo se encontraron secuencias de 30+ días")
            pd.DataFrame().to_pickle(OUTPUT_FILE_FIJO)
        else:
            df_final.to_pickle(OUTPUT_FILE_FIJO)
            df_final.to_csv(HISTORICAL_FILE_FIJO, index=False)
            print(f"\nCOMPLETADO - SECUENCIAS IDÉNTICAS AL CÓDIGO ORIGINAL")
            print(f"Secuencias de 30+ días: {len(df_final)}")
            print(f"Estaciones únicas: {df_final['statid'].nunique()}")
            print(f"Rango temporal: {df_final['fecha_inicio'].min().strftime('%Y-%m-%d')} a {df_final['fecha_fin'].max().strftime('%Y-%m-%d')}")

    except Exception as e:
        print(f" Error durante el procesamiento: {e}")
        raise

    print("\nPROCESAMIENTO TERMINADO")

if __name__ == '__main__':
    main()
