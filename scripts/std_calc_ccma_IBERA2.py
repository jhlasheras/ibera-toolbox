#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generador de DataFrame acumulativo de estaciones malas
Se actualiza semanalmente con nuevos datos sin duplicados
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
HISTORICAL_FILE_FIJO = "//MASIVO/pn36/fg_dep_analysis/IBERA2/estaciones_malas_historico.csv"

# ============================================================
# FUNCIONES OPTIMIZADAS - ESTRATEGIA MEJORADA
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
            # Filtrar valores inválidos
            df = df.dropna(subset=['dtg', 'statid'])
        return df
    except Exception as e:
        print(f"Error leyendo {db_path}: {e}")
        return pd.DataFrame()


def process_by_station_groups(base_dir: str, stations_per_block: int = 1000) -> pd.DataFrame:
    """
    Estrategia: Procesar por grupos de estaciones en lugar de por tiempo.
    Esto asegura que cada estación se analice completamente.
    """
    pattern = os.path.join(base_dir, "*/ccma.db")
    all_files = sorted(glob.glob(pattern))
    if not all_files:
        raise FileNotFoundError(f"No se encontraron ccma.db bajo: {base_dir}")

    print(f"Encontrados {len(all_files)} archivos ccma.db")
    print("Cargando datos para identificar estaciones únicas...")

    # PRIMERA PASADA: Identificar todas las estaciones únicas
    all_stations = set()
    station_samples = {}
    
    for i, f in enumerate(all_files):
        if i % 100 == 0:  # Muestreo cada 100 archivos
            print(f"  Muestreo archivo {i}/{len(all_files)}...")
        try:
            df_temp = _read_one_db_station_sat_optimized(f)
            if not df_temp.empty:
                # Agregar estaciones únicas
                stations_in_file = df_temp['statid'].unique()
                all_stations.update(stations_in_file)
                
                # Guardar una muestra de datos por estación para estadísticas
                for station in stations_in_file[:5]:  # Solo primeras 5 por archivo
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
    print(f"Encontradas {len(all_stations)} estaciones únicas")
    
    # Cargar DataFrame existente si existe
    if os.path.exists(OUTPUT_FILE_FIJO):
        print("Cargando DataFrame acumulativo existente...")
        df_existente = pd.read_pickle(OUTPUT_FILE_FIJO)
        print(f"Registros existentes: {len(df_existente)}")
    else:
        print("Creando nuevo DataFrame acumulativo...")
        df_existente = pd.DataFrame()

    # SEGUNDA PASADA: Procesar por grupos de estaciones
    all_resultados = []
    total_stations_processed = 0
    
    # Dividir estaciones en grupos
    station_groups = [all_stations[i:i + stations_per_block] 
                     for i in range(0, len(all_stations), stations_per_block)]
    
    print(f"Procesando {len(station_groups)} grupos de estaciones...")
    
    for group_num, station_group in enumerate(station_groups, 1):
        print(f"\n--- Procesando grupo {group_num}/{len(station_groups)} ({len(station_group)} estaciones) ---")
        
        # Cargar datos solo para este grupo de estaciones
        group_data = []
        total_records = 0
        
        for f in all_files:
            try:
                df_temp = _read_one_db_station_sat_optimized(f)
                if not df_temp.empty:
                    # Filtrar solo las estaciones de este grupo
                    mask = df_temp['statid'].isin(station_group)
                    filtered_data = df_temp[mask].copy()
                    
                    if not filtered_data.empty:
                        folder_name = os.path.basename(os.path.dirname(f))
                        filtered_data['archivo_origen'] = folder_name
                        group_data.append(filtered_data)
                        total_records += len(filtered_data)
            except Exception as e:
                print(f"[AVISO] Fallo procesando {f}: {e}")

        if not group_data:
            print(f"  Grupo {group_num}: Sin datos para estas estaciones")
            continue
            
        # Combinar datos del grupo
        group_df = pd.concat(group_data, ignore_index=True)
        print(f"  Grupo {group_num}: {len(group_df)} registros para {len(station_group)} estaciones")
        
        # Analizar este grupo
        group_resultados = analizar_estaciones_malas_complete(group_df, station_samples)
        
        if not group_resultados.empty:
            all_resultados.append(group_resultados)
            print(f"  ✓ Grupo {group_num}: {len(group_resultados)} secuencias malas encontradas")
        else:
            print(f"  ○ Grupo {group_num}: 0 secuencias malas encontradas")
            
        total_stations_processed += len(station_group)
        
        # Liberar memoria
        del group_data, group_df

    print(f"\n=== PROCESAMIENTO COMPLETADO ===")
    print(f"Total estaciones procesadas: {total_stations_processed}")
    print(f"Total grupos con resultados: {len(all_resultados)}")

    # Combinar resultados
    if all_resultados:
        print("Combinando resultados de todos los grupos...")
        resultados_combinados = pd.concat(all_resultados, ignore_index=True)
        print(f"Resultados combinados: {len(resultados_combinados)} secuencias")
        
        # Combinar con existentes
        if not df_existente.empty:
            print("Combinando con datos existentes...")
            columnas_clave = ['statid', 'obname', 'level', 'varname', 'fecha_inicio', 'fecha_fin']
            df_final = pd.concat([df_existente, resultados_combinados], ignore_index=True)
            
            # Eliminar duplicados
            duplicados = df_final.duplicated(subset=columnas_clave, keep='first')
            if duplicados.any():
                print(f"Eliminando {duplicados.sum()} duplicados")
                df_final = df_final[~duplicados]
                
            print(f"Total después de combinar: {len(df_final)} secuencias")
        else:
            df_final = resultados_combinados
            
        return df_final
    else:
        print("No se encontraron secuencias malas")
        return df_existente if not df_existente.empty else pd.DataFrame()


def analizar_estaciones_malas_complete(df: pd.DataFrame, station_samples: dict) -> pd.DataFrame:
    """
    Versión completa que analiza todas las estaciones en el DataFrame proporcionado.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    try:
        df_analysis = df.copy()
        
        # Preparar datos
        df_analysis['DTG'] = pd.to_datetime(df_analysis['DTG'].astype(str).str.slice(0, 10),
                                           format='%Y%m%d%H', errors='coerce')
        
        # Calcular std del grupo (DTG, obname, level)
        print("  Calculando desviaciones estándar...")
        group_stats = (
            df_analysis.groupby(['DTG', 'obname', 'level'])['fg_dep']
            .std()
            .reset_index()
            .rename(columns={'fg_dep': 'std_fg_dep_group'})
        )
        df_analysis = df_analysis.merge(group_stats, on=['DTG', 'obname', 'level'], how='left')

        # Marcar observaciones malas
        df_analysis['threshold'] = 4.0 * df_analysis['std_fg_dep_group'].fillna(0.0)
        df_analysis['is_bad'] = np.abs(df_analysis['fg_dep'].fillna(0.0)) > df_analysis['threshold']

        # Filtrar SOLO las observaciones malas
        df_bad_only = df_analysis[df_analysis['is_bad']].copy()
        
        if df_bad_only.empty:
            return pd.DataFrame()

        print(f"  Procesando {len(df_bad_only)} observaciones malas...")
        resultados = []

        # Iterar por estaciones malas
        for (statid, obname, level, varname), group in df_bad_only.groupby(['statid', 'obname', 'level', 'varname']):
            group = group.sort_values('DTG').reset_index(drop=True)
            if len(group) < 2:
                continue

            # Detectar secuencias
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

            # Unir secuencias dentro de la tolerancia (3 días)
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
                # Usar información de la muestra si está disponible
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

        return pd.DataFrame(resultados)

    except Exception as e:
        print(f"Error en análisis: {e}")
        import traceback
        traceback.print_exc()
        return pd.DataFrame()


def main():
    """Función principal optimizada"""
    
    parser = argparse.ArgumentParser(description='Generar/Actualizar DataFrame acumulativo de estaciones malas')
    parser.add_argument('--stations_per_block', type=int, default=500,
                       help='Número de estaciones por bloque (default: 500)')
    
    args = parser.parse_args()
    
    # Asegurar que existe el directorio de salida
    os.makedirs(os.path.dirname(OUTPUT_FILE_FIJO), exist_ok=True)
    
    print("=" * 60)
    print("PROCESAMIENTO POR GRUPOS DE ESTACIONES")
    print("=" * 60)
    
    # Procesar por grupos de estaciones
    df_final = process_by_station_groups(BASE_DIR_FIJO, stations_per_block=args.stations_per_block)
    
    if df_final.empty:
        print("\n❌ No se encontraron estaciones malas")
        pd.DataFrame().to_pickle(OUTPUT_FILE_FIJO)
        print("DataFrame vacío guardado")
    else:
        df_final.to_pickle(OUTPUT_FILE_FIJO)
        print(f"\n💾 DataFrame guardado: {OUTPUT_FILE_FIJO}")
        
        df_final.to_csv(HISTORICAL_FILE_FIJO, index=False)
        print(f"📄 CSV guardado: {HISTORICAL_FILE_FIJO}")
        
        print("\n📊 ESTADÍSTICAS FINALES:")
        print(f"   • Secuencias malas: {len(df_final)}")
        print(f"   • Estaciones únicas: {df_final['statid'].nunique()}")
        if not df_final.empty:
            print(f"   • Período: {df_final['fecha_inicio'].min()} a {df_final['fecha_fin'].max()}")
        print(f"   • Actualización: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    print("\n✅ COMPLETADO")


if __name__ == '__main__':
    main()
