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

BASE_DIR_FIJO = "/MASIVO/pibera/obsmon_ibera/IBERA1/extract/ccma/"
OUTPUT_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA1/estaciones_malas_acumulativo.pkl"
HISTORICAL_FILE_FIJO = "//MASIVO/pn36/fg_dep_analysis/IBERA1/estaciones_malas_historico.csv"

# ============================================================
# FUNCIONES
# ============================================================

def _read_one_db_station_sat(db_path: str) -> pd.DataFrame:
    """Lee usage para traer datos a nivel de estación (statid) con decodificación robusta."""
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
    """Escanea TODOS los ficheros ccma.db disponibles en el directorio base."""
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
                # Extraer fecha de la carpeta para tracking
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
                             dias_minimos: int = 30, dias_tolerancia: int = 3) -> pd.DataFrame:
    """
    Versión para generación de DataFrame con parámetros fijos.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    try:
        df_analysis = df.copy()
        # Asegurar columnas necesarias
        for col in ['DTG', 'fg_dep', 'statid', 'obname', 'level', 'varname', 'latitude', 'longitude']:
            if col not in df_analysis.columns:
                df_analysis[col] = np.nan

        # Normalizar DTG como datetime
        df_analysis['DTG'] = pd.to_datetime(df_analysis['DTG'].astype(str).str.slice(0, 10),
                                            format='%Y%m%d%H', errors='coerce')

        # Calcular std del grupo (DTG, obname, level)
        group_stats = (
            df_analysis.groupby(['DTG', 'obname', 'level'])['fg_dep']
            .std()
            .reset_index()
            .rename(columns={'fg_dep': 'std_fg_dep_group'})
        )
        df_analysis = df_analysis.merge(group_stats, on=['DTG', 'obname', 'level'], how='left')

        # Marcar observaciones malas
        df_analysis['threshold'] = std_multiplier * df_analysis['std_fg_dep_group'].fillna(0.0)
        df_analysis['is_bad'] = np.abs(df_analysis['fg_dep'].fillna(0.0)) > df_analysis['threshold']

        # Filtrar SOLO las observaciones malas para el resultado
        df_bad_only = df_analysis[df_analysis['is_bad']].copy()
        
        if df_bad_only.empty:
            return pd.DataFrame()

        resultados = []

        # Iterar por (statid, obname, level, varname) sobre datos MALOS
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
                    'inicio': inicio, 'fin': fin, 'duracion': duracion, 'num_registros': len(seq)
                })

            # Unir secuencias dentro de la tolerancia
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

            # Guardar secuencias válidas
            for seq in secuencias_finales:
                lat = group['latitude'].iloc[0] if 'latitude' in group.columns and not group['latitude'].isna().all() else np.nan
                lon = group['longitude'].iloc[0] if 'longitude' in group.columns and not group['longitude'].isna().all() else np.nan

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
                    'periodo': f"{seq['inicio'].strftime('%Y-%m-%d')} a {seq['fin'].strftime('%Y-%m-%d')}",
                    'num_registros': int(seq['num_registros']),
                    'tipo': 'Satélite' if '@' in str(statid) else 'Estación',
                    'is_bad': True,
                    'fecha_analisis': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })

        return pd.DataFrame(resultados)

    except Exception as e:
        print(f"Error en análisis: {e}")
        return pd.DataFrame()


def obtener_nuevos_datos_periodo() -> tuple:
    """
    Determina automáticamente el período de la última semana
    para análisis incremental (opcional)
    """
    hoy = datetime.now()
    ultima_semana_fin = hoy - timedelta(days=1)  # Hasta ayer
    ultima_semana_inicio = ultima_semana_fin - timedelta(days=6)  # Últimos 7 días
    
    return ultima_semana_inicio.strftime("%Y%m%d"), ultima_semana_fin.strftime("%Y%m%d")


def main():
    """Función principal para generar y actualizar el DataFrame acumulativo"""
    
    parser = argparse.ArgumentParser(description='Generar/Actualizar DataFrame acumulativo de estaciones malas')
    parser.add_argument('--incremental', action='store_true', 
                       help='Análisis incremental de la última semana (opcional)')
    
    args = parser.parse_args()
    
    # Asegurar que existe el directorio de salida
    os.makedirs(os.path.dirname(OUTPUT_FILE_FIJO), exist_ok=True)
    
    # Cargar DataFrame existente si existe
    if os.path.exists(OUTPUT_FILE_FIJO):
        print("Cargando DataFrame acumulativo existente...")
        df_existente = pd.read_pickle(OUTPUT_FILE_FIJO)
        print(f"Registros existentes: {len(df_existente)}")
        
        # Determinar la última fecha analizada
        if not df_existente.empty:
            ultima_fecha = df_existente['fecha_fin'].max()
            print(f"Última fecha en datos existentes: {ultima_fecha}")
    else:
        print("Creando nuevo DataFrame acumulativo...")
        df_existente = pd.DataFrame()
    
    # Cargar TODOS los datos disponibles
    print("Cargando todos los datos disponibles...")
    df_completo = load_all_ccma_station(BASE_DIR_FIJO)
    
    if df_completo.empty:
        print("No se pudieron cargar datos")
        return
    
    # Si es análisis incremental, filtrar datos nuevos
    if args.incremental and not df_existente.empty:
        fecha_ultimo_analisis = df_existente['fecha_fin'].max()
        df_nuevos = df_completo[df_completo['dtg'] > fecha_ultimo_analisis]
        print(f"Datos nuevos desde {fecha_ultimo_analisis}: {len(df_nuevos)} registros")
        
        if df_nuevos.empty:
            print("No hay datos nuevos para analizar")
            return
            
        df_a_analizar = df_nuevos
    else:
        df_a_analizar = df_completo
    
    # Analizar estaciones malas
    print("Analizando estaciones malas (std_multiplier=4, dias_minimos=30)...")
    resultados_nuevos = analizar_estaciones_malas(df_a_analizar, std_multiplier=4.0, dias_minimos=30)
    
    if resultados_nuevos.empty:
        print("No se encontraron nuevas estaciones malas")
        if df_existente.empty:
            print("Guardando DataFrame vacío...")
            pd.DataFrame().to_pickle(OUTPUT_FILE_FIJO)
        return
    
    print(f"Encontradas {len(resultados_nuevos)} nuevas secuencias malas")
    
    # Combinar con existentes (eliminar duplicados)
    if not df_existente.empty:
        # Concatenar y eliminar duplicados basados en clave única
        columnas_clave = ['statid', 'obname', 'level', 'varname', 'fecha_inicio', 'fecha_fin']
        df_combinado = pd.concat([df_existente, resultados_nuevos], ignore_index=True)
        
        # Eliminar duplicados exactos
        duplicados = df_combinado.duplicated(subset=columnas_clave, keep='first')
        if duplicados.any():
            print(f"Eliminando {duplicados.sum()} duplicados")
            df_combinado = df_combinado[~duplicados]
        
        print(f"Total acumulado: {len(df_combinado)} secuencias")
    else:
        df_combinado = resultados_nuevos
    
    # Guardar DataFrame actualizado
    df_combinado.to_pickle(OUTPUT_FILE_FIJO)
    print(f"DataFrame acumulativo guardado en: {OUTPUT_FILE_FIJO}")
    
    # También guardar como CSV para inspección
    df_combinado.to_csv(HISTORICAL_FILE_FIJO, index=False)
    print(f"CSV histórico guardado en: {HISTORICAL_FILE_FIJO}")
    
    # Estadísticas finales
    print("\nESTADÍSTICAS FINALES:")
    print(f"• Total secuencias malas: {len(df_combinado)}")
    print(f"• Estaciones únicas: {df_combinado['statid'].nunique()}")
    print(f"• Período cubierto: {df_combinado['fecha_inicio'].min()} a {df_combinado['fecha_fin'].max()}")
    print(f"• Última actualización: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")


if __name__ == '__main__':
    main()
