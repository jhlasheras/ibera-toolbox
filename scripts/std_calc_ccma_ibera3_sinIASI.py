#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generador de DataFrame acumulativo de estaciones malas
Versión optimizada
- Lectura por chunks desde SQLite
- PRAGMA para acelerar SQLite
- Conversión temprana a dtypes ligeros
- mergesort estable donde importa
- Recolección de basura explícita
- IGNORA satélites: iasi
"""

import os
import glob
import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import argparse
import concurrent.futures
import multiprocessing
import gc
import warnings

warnings.filterwarnings("ignore", category=FutureWarning)

# ============================================================
# CONFIGURACIÓN FIJA
# ============================================================

BASE_DIR_FIJO = "/MASIVO/pharmonie/ibera_obsmon/IBERA3/extract/ccma/"
OUTPUT_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA5/estaciones_malas_acumulativo.pkl"
HISTORICAL_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA5/estaciones_malas_historico.csv"
DETALLE_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA5/detalle_estaciones_malas.pkl"
LAST_DATE_FILE_FIJO = "/MASIVO/pn36/fg_dep_analysis/IBERA5/ultima_fecha_analizada.txt"

# ============================================================
# TUNEOS GLOBALES 
# ============================================================

# Intentar activar copy_on_write si está disponible (reduce copias innecesarias)
try:
    pd.options.mode.copy_on_write = True
except Exception:
    pass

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

def obtener_archivos_desde_fecha(base_dir, fecha_inicio=None, max_archivos=None):
    """Obtiene archivos ccma.db, filtrando por fecha y límite si se especifica"""
    pattern = os.path.join(base_dir, "*/ccma.db")
    all_files = sorted(glob.glob(pattern))
    
    if not all_files:
        raise FileNotFoundError(f"No se encontraron ccma.db bajo: {base_dir}")
    
    archivos_filtrados = []
    
    for archivo in all_files:
        try:
            # Si hay fecha de inicio, filtrar por fecha
            if fecha_inicio is not None:
                dir_path = os.path.dirname(archivo)
                dir_name = os.path.basename(dir_path)
                if len(dir_name) == 10 and dir_name.isdigit():
                    archivo_fecha = datetime.strptime(dir_name, '%Y%m%d%H')
                    if archivo_fecha < fecha_inicio:
                        continue  # Saltar archivos anteriores a la fecha de inicio
            
            archivos_filtrados.append(archivo)
            
            # Si se especificó máximo de archivos y ya llegamos al límite, salir
            if max_archivos is not None and len(archivos_filtrados) >= max_archivos:
                break
                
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
# LECTURA OPTIMIZADA DE SQLITE (CHUNKS + PRAGMA + DTYPES)
# ============================================================

def _read_one_db_station_sat_optimized(db_path: str, chunksize: int = 200_000) -> pd.DataFrame:
    """
    Lee solo las columnas necesarias para ahorrar memoria, usando chunks.
    No cambia la lógica: devuelve un DataFrame con columna 'DTG' en formato datetime.
    FILTRA satélites: iasi
    """
    try:
        with sqlite3.connect(db_path, timeout=30.0) as con:
            # Ajustes para rendimiento
            try:
                con.execute("PRAGMA journal_mode=WAL;")
                con.execute("PRAGMA synchronous=OFF;")
                con.execute("PRAGMA temp_store=MEMORY;")
                con.execute("PRAGMA mmap_size=30000000000;")  # 30GB mapping si está disponible
            except Exception:
                pass

            con.text_factory = lambda b: b.decode(errors='ignore')

            q = """
                SELECT DTG, obname, statid, varname, level, fg_dep, latitude, longitude
                FROM usage
                WHERE fg_dep IS NOT NULL 
                AND statid IS NOT NULL
                AND obname NOT IN ('iasi')
            """

            chunk_list = []
            # Leer por chunks
            for chunk in pd.read_sql_query(q, con, chunksize=chunksize):
                if chunk.empty:
                    continue

                # Normalizar columnas faltantes
                for c in ['DTG','obname','statid','varname','level','fg_dep','latitude','longitude']:
                    if c not in chunk.columns:
                        chunk[c] = np.nan

                # Recortar DTG string a 10 chars y parsear datetime
                # Mantener columna 'DTG' como datetime para compatibilidad con lógica existente
                dtg_str = chunk["DTG"].astype(str).str.slice(0, 10)
                chunk["DTG"] = pd.to_datetime(dtg_str, format="%Y%m%d%H", errors='coerce')

                # Conversión a dtypes livianos (reduce memoria)
                # statid/obname/varname -> category (ahorra memoria y acelera groupby)
                try:
                    chunk["statid"] = chunk["statid"].astype("category")
                    chunk["obname"] = chunk["obname"].astype("category")
                    chunk["varname"] = chunk["varname"].astype("category")
                except Exception:
                    # si falla, dejar tal cual
                    pass

                # level puede ser float o int: forzamos a Int32 si es posible
                try:
                    chunk["level"] = pd.to_numeric(chunk["level"], errors='coerce').astype('Int32')
                except Exception:
                    pass

                # Valores numéricos en float32 para ahorro de memoria
                for col in ['fg_dep','latitude','longitude']:
                    if col in chunk.columns:
                        try:
                            chunk[col] = pd.to_numeric(chunk[col], errors='coerce').astype('float32')
                        except Exception:
                            pass

                # Eliminar filas sin DTG o sin statid
                chunk = chunk.dropna(subset=['DTG', 'statid'])
                if not chunk.empty:
                    chunk_list.append(chunk)

            if not chunk_list:
                return pd.DataFrame()

            df = pd.concat(chunk_list, ignore_index=True, copy=False)
            # Asegurar tipos finales que usa el resto del código
            df['DTG'] = pd.to_datetime(df['DTG'], errors='coerce')
            df = df.dropna(subset=['DTG', 'statid'])
            return df
    except Exception as e:
        print(f"Error leyendo {db_path}: {e}")
        return pd.DataFrame()

# ============================================================
# PROCESAMIENTO DE UN ARCHIVO 
# ============================================================

def obtener_fecha_desde_path(db_path: str) -> datetime:
    """Extrae la fecha del path del archivo"""
    try:
        dir_path = os.path.dirname(db_path)
        dir_name = os.path.basename(dir_path)
        if len(dir_name) == 10 and dir_name.isdigit():
            return datetime.strptime(dir_name, '%Y%m%d%H')
    except Exception:
        pass
    return None

def procesar_archivo_individual(db_path: str) -> pd.DataFrame:
    """
    Procesa un archivo ccma.db individualmente, calcula estadísticas por grupo
    y marca observaciones que exceden el threshold de 3×std.
    """
    try:
        print(f"  Procesando: {os.path.basename(os.path.dirname(db_path))}")
        df = _read_one_db_station_sat_optimized(db_path)
        if df.empty:
            return pd.DataFrame()

        # (La función de lectura ya hizo esto, pero lo repetimos por seguridad)
        df['DTG'] = pd.to_datetime(df['DTG'], errors='coerce')
        df = df.dropna(subset=['DTG', 'statid'])
        if df.empty:
            return pd.DataFrame()

        # Calcular estadísticas por grupo (DTG, obname, level, varname)
        group_stats = (
            df.groupby(['DTG', 'obname', 'level', 'varname'], observed=True)['fg_dep']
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
        df = df.merge(group_stats, on=['DTG', 'obname', 'level', 'varname'], how='left')

        # Calcular límites y marcar observaciones malas
        df['upper_limit'] = df['mean_fg_dep_group'] + 4 * df['std_fg_dep_group']
        df['lower_limit'] = df['mean_fg_dep_group'] - 4 * df['std_fg_dep_group']
        df['is_bad'] = (df['fg_dep'] > df['upper_limit']) | (df['fg_dep'] < df['lower_limit'])

        # Añadir metadatos del archivo
        df['archivo_fecha'] = obtener_fecha_desde_path(db_path)
        df['procesado_en'] = datetime.now()

        print(f"    ✓ Observaciones: {len(df)}, Malas: {int(df['is_bad'].sum())}")
        return df

    except Exception as e:
        print(f"Error procesando archivo {db_path}: {e}")
        return pd.DataFrame()
    finally:
        # recolectar basura local del proceso trabajador
        gc.collect()

# ============================================================
# EVALUACIÓN TEMPORAL SOBRE DATOS COMBINADOS 
# ============================================================

def evaluar_secuencias_temporales(df_completo: pd.DataFrame) -> pd.DataFrame:
    """
    Evalúa el criterio temporal (secuencias de ≥30 días) sobre todos los datos combinados.
    optimiza memoria seleccionando solo las columnas necesarias.
    """
    if df_completo.empty:
        return pd.DataFrame()
    
    print("Evaluando secuencias temporales sobre todos los datos...")

    # Seleccionar sólo columnas requeridas para ahorrar memoria y tiempo
    cols_needed = ['statid','obname','level','varname','DTG','is_bad','latitude','longitude']
    df_completo = df_completo[[c for c in cols_needed if c in df_completo.columns]].copy()
    
    # Filtrar solo observaciones malas
    df_bad_only = df_completo[df_completo['is_bad'] == True].copy()
    if df_bad_only.empty:
        return pd.DataFrame()
    
    print(f"  Observaciones malas para análisis temporal: {len(df_bad_only)}")
    
    resultados = []
    estaciones_confirmadas = set()

    # Agrupación por estación y detección de secuencias malas
    # Usamos observed=True para acelerar groupby con categorical
    for (statid, obname, level, varname), group in df_bad_only.groupby(['statid', 'obname', 'level', 'varname'], observed=True):
        # ordenar por DTG usando mergesort (estable y menos memoria)
        group = group.sort_values('DTG', kind="mergesort").reset_index(drop=True)
        if len(group) < 2:
            continue

        # Detectar secuencias continuas
        group['diff_days'] = group['DTG'].diff().dt.total_seconds() / (24 * 3600)
        group['break'] = (group['diff_days'] > 3) | (group['diff_days'].isna())
        group['seq_id'] = group['break'].cumsum()

        secuencias_iniciales = []
        for seq_id, seq in group.groupby('seq_id', observed=True):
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
            
            # Obtener información de ubicación de la primera observación del grupo
            primera_obs = group.iloc[0]
            
            resultados.append({
                'statid': str(statid),
                'obname': obname,
                'level': str(level),
                'varname': varname,
                'fecha_inicio': seq['inicio'],
                'fecha_fin': seq['fin'],
                'duracion_dias': int(seq['duracion']),
                'latitude': primera_obs.get('latitude', np.nan),
                'longitude': primera_obs.get('longitude', np.nan),
                'periodo': f"{seq['inicio'].strftime('%Y-%m-%d')} a {seq['fin'].strftime('%Y-%m-%d')}",
                'num_registros': int(seq['num_registros']),
                'tipo': 'Estación',  # Ya no hay satélites en los datos
                'is_bad': True,
                'fecha_analisis': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })

    df_resultados = pd.DataFrame(resultados)
    print(f"  Secuencias temporales identificadas: {len(df_resultados)}")
    return df_resultados

# ============================================================
# PROCESAMIENTO PRINCIPAL (PARALELO + CONCAT EFICIENTE)
# ============================================================

def procesar_archivos_nuevos(base_dir: str, max_archivos: int = None) -> pd.DataFrame:
    """
    Procesa archivos nuevos individualmente y combina con datos existentes
    para evaluación temporal completa.
    """
    # Obtener última fecha analizada
    ultima_fecha = obtener_ultima_fecha_analizada()
    
    if ultima_fecha:
        print(f"Última fecha analizada: {ultima_fecha.strftime('%Y%m%d%H')}")
        print("Buscando archivos desde esa fecha...")
    else:
        print("No se encontró última fecha analizada. Procesando todos los archivos...")
    
    # Obtener archivos a procesar
    archivos_a_procesar = obtener_archivos_desde_fecha(base_dir, ultima_fecha, max_archivos)
    
    if not archivos_a_procesar:
        print("No hay archivos nuevos para procesar.")
        # Cargar datos existentes si los hay
        if os.path.exists(OUTPUT_FILE_FIJO):
            return pd.read_pickle(OUTPUT_FILE_FIJO)
        else:
            return pd.DataFrame()
    
    print(f"Encontrados {len(archivos_a_procesar)} archivos ccma.db para procesar")
    if max_archivos:
        print(f"(Límite: {max_archivos} archivos)")

    # Cargar datos existentes de detalle (si existen)
    if os.path.exists(DETALLE_FILE_FIJO):
        df_existente_detalle = pd.read_pickle(DETALLE_FILE_FIJO)
        print(f"Datos existentes cargados: {len(df_existente_detalle)} observaciones")
    else:
        df_existente_detalle = pd.DataFrame()
        print("No hay datos existentes de detalle")

    # Procesamiento secuencial de archivos (más estable en memoria)
    datos_nuevos = []
    print("Procesando archivos secuencialmente (sin multiprocessing)...")

    for i, archivo in enumerate(archivos_a_procesar, 1):
        print(f"[{i}/{len(archivos_a_procesar)}]", end="")
        dfp = procesar_archivo_individual(archivo)
        if isinstance(dfp, pd.DataFrame) and not dfp.empty:
            datos_nuevos.append(dfp)

    # Concatenar datos nuevos una sola vez
    if datos_nuevos:
        # concat con copy=False para ahorrar memoria
        df_nuevos_combinados = pd.concat(datos_nuevos, ignore_index=True, copy=False)
        print(f"Datos nuevos procesados: {len(df_nuevos_combinados)} observaciones")
        
        if not df_existente_detalle.empty:
            # Combinar datos existentes con nuevos
            df_todos_detalle = pd.concat([df_existente_detalle, df_nuevos_combinados], ignore_index=True, copy=False)
            print(f"Total de observaciones combinadas: {len(df_todos_detalle)}")
        else:
            df_todos_detalle = df_nuevos_combinados
    else:
        print("No se procesaron datos nuevos")
        df_todos_detalle = df_existente_detalle

    # SIEMPRE actualizar última fecha analizada con el archivo más reciente procesado
    fecha_maxima = obtener_fecha_maxima_archivos(archivos_a_procesar)
    if fecha_maxima:
        guardar_ultima_fecha_analizada(fecha_maxima)
        print(f"Fecha analizada actualizada: {fecha_maxima.strftime('%Y%m%d%H')}")

    # Evaluar secuencias temporales sobre todos los datos combinados
    if not df_todos_detalle.empty:
        print(f"\nEvaluando secuencias sobre {len(df_todos_detalle)} observaciones totales...")
        df_secuencias = evaluar_secuencias_temporales(df_todos_detalle)
        
        # Guardar detalle completo de todas las observaciones procesadas (pickle con protocolo 4)
        try:
            df_todos_detalle.to_pickle(DETALLE_FILE_FIJO, protocol=4)
        except Exception:
            # fallback
            df_todos_detalle.to_pickle(DETALLE_FILE_FIJO)
        print(f"Detalle de observaciones guardado: {DETALLE_FILE_FIJO} ({len(df_todos_detalle)} registros)")

        # limpiar memoria grande antes de devolver
        gc.collect()
        return df_secuencias
    else:
        print("No hay datos para evaluar secuencias temporales")
        return pd.DataFrame()

# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser(description='Generar/Actualizar DataFrame acumulativo de estaciones malas (IGNORA satélites)')
    parser.add_argument('--reset_date', action='store_true',
                       help='Reiniciar el control de fecha y procesar todos los archivos')
    parser.add_argument('--reprocess_all', action='store_true',
                       help='Eliminar datos existentes y reprocesar todo desde cero')
    parser.add_argument('--max_archivos', type=int, default=None,
                       help='Número máximo de archivos a procesar (útil para testing)')
    args = parser.parse_args()
    
    # Reiniciar fecha si se solicita
    if args.reset_date:
        if os.path.exists(LAST_DATE_FILE_FIJO):
            os.remove(LAST_DATE_FILE_FIJO)
            print("Control de fecha reiniciado.")
    
    # Reprocesar todo si se solicita
    if args.reprocess_all:
        print("Modo reprocesamiento completo activado...")
        # Eliminar archivos existentes
        for archivo in [OUTPUT_FILE_FIJO, DETALLE_FILE_FIJO, HISTORICAL_FILE_FIJO, LAST_DATE_FILE_FIJO]:
            if os.path.exists(archivo):
                os.remove(archivo)
                print(f"Eliminado: {archivo}")
    
    os.makedirs(os.path.dirname(OUTPUT_FILE_FIJO), exist_ok=True)

    print("=" * 60)
    print("PROCESAMIENTO INCREMENTAL (VERSIÓN OPTIMIZADA - IGNORA IASI)")
    print("Satélites ignorados: iasi")
    print("=" * 60)

    df_final = procesar_archivos_nuevos(BASE_DIR_FIJO, max_archivos=args.max_archivos)

    if df_final.empty:
        print("\nNo se encontraron secuencias malas")
        if not os.path.exists(OUTPUT_FILE_FIJO):
            pd.DataFrame().to_pickle(OUTPUT_FILE_FIJO)
    else:
        try:
            df_final.to_pickle(OUTPUT_FILE_FIJO, protocol=4)
        except Exception:
            df_final.to_pickle(OUTPUT_FILE_FIJO)
        df_final.to_csv(
           HISTORICAL_FILE_FIJO,
           index=False,
           escapechar='\\',
           quoting=1   # csv.QUOTE_ALL
        )

        print(f"\nDataFrame principal guardado: {OUTPUT_FILE_FIJO}")
        print(f"CSV histórico guardado: {HISTORICAL_FILE_FIJO}")
        print(f"• Secuencias malas: {len(df_final)}")
        try:
            unique_est = df_final['statid'].nunique()
        except Exception:
            unique_est = "N/A"
        print(f"• Estaciones únicas: {unique_est}")
        print(f"• Actualización: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    print("\nCOMPLETADO")

if __name__ == '__main__':
    main()
