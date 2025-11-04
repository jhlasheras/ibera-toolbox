#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Script para detectar estaciones anómalas a partir de bases de datos ccma.db
y generar un mapa interactivo con resultados filtrados por fechas.

Ejemplo de uso:
    python analizar_estaciones_malas.py --inicio 20250101 --fin 20250115 --base_dir /datos/ccma --output_dir ./salidas
"""

import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
import os, re, glob
from itables import show
import titanlib
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import numpy as np
import folium
from folium import plugins
from datetime import timedelta
from pathlib import Path



def _read_one_db_station_sat(db_path: str) -> pd.DataFrame:
    """Lee usage para traer datos a nivel de estación (statid) con decodificación robusta."""
    with sqlite3.connect(db_path) as con:
        con.text_factory = lambda b: b.decode(errors='ignore')
        q = """
            SELECT DTG, obname, statid, varname, level, obsvalue, fg_dep, an_dep, latitude, longitude
            FROM usage
        """
        df = pd.read_sql_query(q, con)
    dtg_str = df["DTG"].astype(str).str.slice(0, 10)
    df["dtg"] = pd.to_datetime(dtg_str, format="%Y%m%d%H", errors="coerce")
    return df


def load_all_ccma_station(base_dir: str, periodo_inicio: str, periodo_fin: str, explicit_files=None) -> pd.DataFrame:
    """
    Escanea ficheros ccma.db dentro del rango de fechas [periodo_inicio, periodo_fin].
    Las carpetas deben tener formato YYYYMMDDHH.
    """
    if explicit_files:
        files = [str(p) for p in explicit_files]
    else:
        # Busca rutas tipo .../YYYYMMDDHH/ccma.db
        pattern = os.path.join(base_dir, "*/ccma.db")
        all_files = sorted(glob.glob(pattern))
        if not all_files:
            raise FileNotFoundError(f"No se encontraron ccma.db bajo: {base_dir}")

        # Convertir rango a datetime
        t_ini = datetime.strptime(periodo_inicio, "%Y%m%d")
        t_fin = datetime.strptime(periodo_fin, "%Y%m%d")

        # Filtrar solo los archivos cuya carpeta esté dentro del rango
        files = []
        for f in all_files:
            folder_name = os.path.basename(os.path.dirname(f))
            try:
                folder_dt = datetime.strptime(folder_name[:10], "%Y%m%d%H")
                if t_ini <= folder_dt <= t_fin:
                    files.append(f)
            except ValueError:
                continue  # Ignora carpetas que no siguen formato YYYYMMDDHH

    if not files:
        raise FileNotFoundError(f"No se encontraron archivos ccma.db entre {periodo_inicio} y {periodo_fin}")

    # Leer archivos seleccionados
    frames = []
    for f in files:
        try:
            frames.append(_read_one_db_station_sat(f))
        except Exception as e:
            print(f"[AVISO] Fallo leyendo {f}: {e}")

    if not frames:
        raise RuntimeError("No se pudo leer ningún archivo ccma.db válido en el rango especificado")

    out = pd.concat(frames, ignore_index=True).sort_values("dtg")
    return out


def analizar_estaciones_malas(
    periodo_inicio,
    periodo_fin,
    std_multiplier=3,
    dias_minimos=20,
    dias_tolerancia=3,
    path = BASE_DIR,
    output_dir = BASE_DIR #Por defecto se guardaría donde estén los datos ccma
):
    """
    Detecta y visualiza estaciones con comportamiento anómalo durante un periodo dado,
    usando la desviación estándar de grupo como referencia.

    Parámetros
    ----------
    periodo_inicio : str
        Fecha de inicio del análisis ('YYYYMMDD')
    periodo_fin : str
        Fecha de fin del análisis ('YYYYMMDD')
    std_multiplier : float
        Multiplicador de la desviación estándar grupal
    dias_minimos : int
        Duración mínima (en días) para considerar una estación mala
    dias_tolerancia : int
        Tolerancia (en días) entre secuencias para unirlas
    path: 
        Ruta donde se encuentran los ccma
    Returns
    -------
    resultados_filtrados : pd.DataFrame
        Estaciones que cumplieron el criterio de duración anómala
    mapa_interactivo : folium.Map
        Mapa interactivo con las estaciones malas detectadas
    """

    #Preparar datos
    print(f"\nAnalizando desde {periodo_inicio} hasta {periodo_fin} con umbral = {std_multiplier}×std(grupo)")
    
    df_station = load_all_ccma_station(BASE_DIR, periodo_inicio, periodo_fin) #DataFrame con columnas: ['DTG','statid','obname','level','varname','fg_dep','an_dep','latitude','longitude']
    df = df_station.copy()
    df['DTG'] = pd.to_datetime(df['DTG'], format='%Y%m%d%H', errors='coerce')
    fecha_ini = pd.to_datetime(periodo_inicio, format='%Y%m%d')
    fecha_fin = pd.to_datetime(periodo_fin, format='%Y%m%d')

    df = df[(df['DTG'] >= fecha_ini) & (df['DTG'] <= fecha_fin)].copy()
    print(f"Rango temporal: {fecha_ini.strftime('%Y-%m-%d')} → {fecha_fin.strftime('%Y-%m-%d')} ({len(df)} registros)")

    # Calcular std del grupo (DTG, obname, level)
    group_stats = (
        df.groupby(['DTG', 'obname', 'level'])['fg_dep']
        .std()
        .reset_index()
        .rename(columns={'fg_dep': 'std_fg_dep_group'})
    )
    df = df.merge(group_stats, on=['DTG', 'obname', 'level'], how='left')

    # Marcar observaciones malas
    df['threshold'] = std_multiplier * df['std_fg_dep_group']
    df['is_bad'] = np.abs(df['fg_dep']) > df['threshold']
    print(f"Observaciones fuera del umbral: {df['is_bad'].sum()}")

    # Analizar secuencias por estación
    resultados, secuencias = [], []

    for (statid, obname, level, varname), group in df[df['is_bad']].groupby(['statid', 'obname', 'level', 'varname']):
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
                'inicio': inicio, 'fin': fin, 'duracion': duracion,
                'registros': seq, 'num_registros': len(seq)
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
                    actual['registros'] = pd.concat([actual['registros'], seq['registros']])
                else:
                    if actual['duracion'] >= dias_minimos:
                        secuencias_finales.append(actual)
                    actual = seq.copy()
        if actual and actual['duracion'] >= dias_minimos:
            secuencias_finales.append(actual)

        # Guardar secuencias válidas
        for seq in secuencias_finales:
            registros = seq['registros']
            resultados.append({
                'statid': statid,
                'obname': obname,
                'level': level,
                'varname': varname,
                'fecha_inicio': seq['inicio'],
                'fecha_fin': seq['fin'],
                'duracion_dias': seq['duracion'],
                'latitud': registros['latitude'].iloc[0],
                'longitud': registros['longitude'].iloc[0],
                'periodo': f"{seq['inicio'].strftime('%Y-%m-%d')} a {seq['fin'].strftime('%Y-%m-%d')}",
                'num_registros': seq['num_registros']
            })
            registros = registros.copy()
            registros['periodo'] = f"{seq['inicio'].strftime('%Y-%m-%d')} a {seq['fin'].strftime('%Y-%m-%d')}"
            secuencias.append(registros)

    # Mapa
    if len(df) == 0:
        print("No hay datos dentro del periodo especificado.")
        center_lat, center_lon = 0, 0
    else:
        center_lat = df['latitude'].mean()
        center_lon = df['longitude'].mean()

    m = folium.Map(location=[center_lat, center_lon], zoom_start=3.5, tiles='OpenStreetMap')

    colores_obs = {
        'synop': 'red', 'temp': 'blue', 'aircraft': 'green',
        'satob': 'orange', 'satem': 'pink', 'scatt': 'brown','ship': 'purple'
    }

    # Caso sin resultados
    if not resultados:
        legend_html = f"""
        <div style="
            position: fixed; bottom: 30px; left: 30px; width: 360px;
            background: white; border: 2px solid grey; z-index:9999;
            font-size: 13px; padding: 10px; border-radius: 8px;
            box-shadow: 0 0 10px rgba(0,0,0,0.3);">
            <h4 style="margin-top:0;">Análisis de Estaciones Malas</h4>
            <p><b>Periodo:</b><br>{fecha_ini.strftime('%Y-%m-%d')} → {fecha_fin.strftime('%Y-%m-%d')}</p>
            <p><b>Criterios:</b><br>
            Umbral = {std_multiplier}×std(grupo)<br>
            Duración ≥ {dias_minimos} días<br>
            Tolerancia ≤ {dias_tolerancia} días</p>
            <hr style="margin:5px 0;">
            <p style="color:red;"><b>❌ No se detectaron estaciones malas</b><br>
            para este periodo con los criterios establecidos.</p>
        </div>
        """
        m.get_root().html.add_child(folium.Element(legend_html))
        print(" No se detectaron estaciones malas, pero se generó el mapa con la leyenda informativa.")
        return pd.DataFrame(), m

    # Caso con resultados
    resultados_df = pd.DataFrame(resultados)
    print(f"{len(resultados_df)} secuencias encontradas | {resultados_df['statid'].nunique()} estaciones únicas.")

    resultados_df['periodo_var'] = resultados_df.apply(
        lambda x: f"{x['periodo']} ({x['varname']} nivel {x['level']}, {x['duracion_dias']} días)", axis=1
    )

    estaciones = resultados_df.groupby(['statid', 'latitud', 'longitud']).agg({
        'obname': lambda x: ', '.join(sorted(set(x))),
        'varname': lambda x: ', '.join(sorted(set(x))),
        'duracion_dias': 'sum',
        'periodo_var': list
    }).reset_index()

    cluster = plugins.MarkerCluster().add_to(m)
    
    # POPUP
    for _, e in estaciones.iterrows():
        obname_val = str(e.get('obname', '')).strip().lower()
        color = colores_obs.get(obname_val.split(', ')[0], 'black')
        if not color:  # por si obname está vacío o no está en el diccionario
            color = 'black'

        radio = min(15, max(6, e['duracion_dias'] / 10))

        # Detectar si statid es numérico o "raro" (ignorando espacios y comillas)
        statid_str = str(e['statid']).strip().replace("'", "").replace('"', '')
        limpio = ''.join(ch for ch in statid_str if ch.isprintable())
        sin_espacios = limpio.replace(" ", "")
        tiene_caracteres_raros = any(not ch.isalnum() for ch in sin_espacios)
        es_numerico = sin_espacios.isdigit()

        # Determinar el tipo de estación
        if es_numerico and not tiene_caracteres_raros:
            titulo_estacion = f"Estación {sin_espacios}"
        else:
            titulo_estacion = "Satélite"

    for _, e in estaciones.iterrows():
        obname_val = str(e.get('obname', '')).strip().lower()
        color = colores_obs.get(obname_val.split(', ')[0], 'black')
        if not color:  # por si obname está vacío o no está en el diccionario
            color = 'black'

        radio = min(15, max(6, e['duracion_dias'] / 10))

        # Detectar si statid contiene @
        statid_str = str(e['statid']).strip().replace("'", "").replace('"', '')
        limpio = ''.join(ch for ch in statid_str if ch.isprintable())
        
        # Determinar el tipo de estación
        if '@' in statid_str:
            titulo_estacion = "Satélite"
        else:
            titulo_estacion = statid_str  # Usar el statid como nombre para todos los demás casos

        # Construcción del popup
        popup_html = f"""
        <div style="width: 350px; max-height: 400px; overflow-y: auto;">
            <h4 style="color:black;margin:5px 0;">{titulo_estacion}</h4>
            
            <div style="margin-bottom: 8px;">
                <strong>📍 Ubicación:</strong><br>
                Lat: {e['latitud']:.3f}°, Lon: {e['longitud']:.3f}°
            </div>
            
            <div style="margin-bottom: 8px;">
                <strong>Tipos de observación:</strong><br>
                {e['obname']}
            </div>
            
            <div style="margin-bottom: 8px;">
                <strong>Variables:</strong><br>
                {e['varname']}
            </div>

            <div style="margin-bottom: 8px;">
                <strong>Periodos detectados:</strong><br>
                <div style="margin-left: 10px; font-size: 12px;">
        """

        # Añadir periodos
        if 'periodo_var' in e and isinstance(e['periodo_var'], list):
            for i, periodo in enumerate(e['periodo_var'][:8]):
                periodo_tipo = obname_val.split(', ')[0] if obname_val else 'desconocido'
                periodo_color = colores_obs.get(periodo_tipo, 'black')
                popup_html += f'<div style="color:{periodo_color}; margin: 2px 0;">• <strong>{periodo_tipo}</strong>: {periodo}</div>'
            if len(e['periodo_var']) > 8:
                popup_html += f'<div style="color:gray; font-size: 11px; margin: 2px 0;">• ... y {len(e["periodo_var"]) - 8} periodos más</div>'
        else:
            popup_html += '<div style="color:gray; font-size: 12px;">No hay periodos disponibles</div>'
        
        popup_html += """
                </div>
            </div>
        </div>
        """

        # Añadir marcador
        folium.CircleMarker(
            [e['latitud'], e['longitud']],
            radius=radio,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.7,
            popup=folium.Popup(popup_html, max_width=400),
            tooltip=f"{titulo_estacion} - {e['duracion_dias']:.0f} días"
        ).add_to(cluster)
        
    # Leyenda 
    legend_html = f"""
    <div style="
        position: fixed; bottom: 30px; left: 30px; width: 340px;
        background: white; border: 2px solid grey; z-index:9999;
        font-size: 13px; padding: 10px; border-radius: 8px;
        box-shadow: 0 0 10px rgba(0,0,0,0.3);">
        <h4 style="margin-top:0;">Análisis de observaciones malas</h4>
        <p><b>Periodo:</b><br>{fecha_ini.strftime('%Y-%m-%d')} → {fecha_fin.strftime('%Y-%m-%d')}</p>
        <p><b>Criterios:</b><br>
        Umbral = {std_multiplier}×std(grupo)<br>
        Duración ≥ {dias_minimos} días<br>
        Tolerancia ≤ {dias_tolerancia} días</p>
        <hr style="margin:5px 0;">
        <p><b>Resultados:</b><br>
        • {len(resultados_df)} secuencias malas<br>
        • {resultados_df['statid'].nunique()} estaciones únicas<br>
        • {resultados_df['obname'].nunique()} tipos de observación</p>
        <p><b>Colores:</b></p>
        <div style="font-size: 15px;">
    """
    
    
    for obs_type, color in colores_obs.items():
        if obs_type in resultados_df['obname'].unique():
            legend_html += f'<span style="color:{color}">●</span> {obs_type}<br>'

   
    legend_html += '<span style="color:black">●</span> Satélite<br>'

    legend_html += """
        </div>
    </div>
    """

    
    m.get_root().html.add_child(folium.Element(legend_html))

    # Guardar mapa si existe
    if guardar_mapa and mapa is not None:
        os.makedirs(output_dir, exist_ok=True)

        nombre_archivo = f"mapa_estaciones_malas_{periodo_inicio}_{periodo_fin}.html"
        ruta_salida = os.path.join(output_dir, nombre_archivo)

        mapa.save(ruta_salida)
        print(f"✅ Mapa guardado en: '{ruta_salida}'")

    print("✅ Mapa interactivo generado correctamente.")
    return resultados_df, m

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Analiza estaciones ccma y genera mapa de anomalías.")
    parser.add_argument("--inicio", required=True, help="Fecha de inicio (YYYYMMDD)")
    parser.add_argument("--fin", required=True, help="Fecha de fin (YYYYMMDD)")
    parser.add_argument("--base_dir", required=True, help="Directorio base donde buscar ccma.db")
    parser.add_argument("--output_dir", default="./output", help="Directorio de salida para guardar resultados")
    parser.add_argument("--std", type=float, default=3.0, help="Multiplicador de desviación estándar")
    parser.add_argument("--dias_minimos", type=int, default=20, help="Duración mínima en días")
    parser.add_argument("--dias_tolerancia", type=int, default=3, help="Tolerancia en días entre secuencias")
    args = parser.parse_args()

    analizar_estaciones_malas(
        periodo_inicio=args.inicio,
        periodo_fin=args.fin,
        std_multiplier=args.std,
        dias_minimos=args.dias_minimos,
        dias_tolerancia=args.dias_tolerancia,
        path=args.base_dir,
        output_dir=args.output_dir
    )
