#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Dashboard analizar estaciones malas (CCMA)
"""

import os
import glob
import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime
from dash import Dash, dcc, html, Input, Output, State
from dash.exceptions import PreventUpdate
import plotly.express as px
import plotly.graph_objects as go

# ============================================================
# FUNCIONES DE LECTURA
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


def load_all_ccma_station(base_dir: str, periodo_inicio: str, periodo_fin: str) -> pd.DataFrame:
    """Escanea ficheros ccma.db dentro del rango de fechas [periodo_inicio, periodo_fin]."""
    pattern = os.path.join(base_dir, "*/ccma.db")
    all_files = sorted(glob.glob(pattern))
    if not all_files:
        raise FileNotFoundError(f"No se encontraron ccma.db bajo: {base_dir}")

    t_ini = datetime.strptime(periodo_inicio, "%Y%m%d")
    t_fin = datetime.strptime(periodo_fin, "%Y%m%d")

    files = []
    for f in all_files:
        folder_name = os.path.basename(os.path.dirname(f))
        try:
            folder_dt = datetime.strptime(folder_name[:10], "%Y%m%d%H")
            if t_ini <= folder_dt <= t_fin:
                files.append(f)
        except ValueError:
            continue

    if not files:
        raise FileNotFoundError(f"No se encontraron archivos ccma.db entre {periodo_inicio} y {periodo_fin}")

    frames = []
    for f in files:
        try:
            df_temp = _read_one_db_station_sat(f)
            if not df_temp.empty:
                frames.append(df_temp)
        except Exception as e:
            print(f"[AVISO] Fallo leyendo {f}: {e}")

    if not frames:
        raise RuntimeError("No se pudo leer ningún archivo ccma.db válido en el rango especificado")

    out = pd.concat(frames, ignore_index=True).sort_values("dtg")
    return out


# ============================================================
# FUNCIÓN DE ANÁLISIS DE ESTACIONES MALAS
# ============================================================

def analizar_estaciones_malas_dashboard(df: pd.DataFrame, std_multiplier: float = 3.0,
                                         dias_minimos: int = 20, dias_tolerancia: int = 3) -> pd.DataFrame:
    """
    Versión adaptada para dashboard del análisis de estaciones malas.
    Devuelve un DataFrame con columnas mínimas:
    ['statid','obname','level','varname','fecha_inicio','fecha_fin','duracion_dias','latitude','longitude','periodo','num_registros']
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

        resultados = []

        # Iterar por (statid, obname, level, varname)
        bad_groups = df_analysis[df_analysis['is_bad']].dropna(subset=['statid'])
        if bad_groups.empty:
            return pd.DataFrame()

        for (statid, obname, level, varname), group in bad_groups.groupby(['statid', 'obname', 'level', 'varname']):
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
                # proteger lat/lon si faltan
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
                    'tipo': 'Satélite' if '@' in str(statid) else 'Estación'
                })

        return pd.DataFrame(resultados)

    except Exception as e:
        print(f"Error en análisis: {e}")
        return pd.DataFrame()


# ============================================================
# DASHBOARD
# ============================================================

app = Dash(__name__)
app.title = "CCMA - Análisis de Estaciones Malas"

app.layout = html.Div([
    html.H1("Análisis de Estaciones Malas (CCMA)",
            style={'textAlign': 'center', 'color': '#2c3e50', 'marginBottom': 20}),

    # Controls
    html.Div([
        html.Div([
            html.Label("Directorio base de datos CCMA:", style={'fontWeight': 'bold'}),
            dcc.Input(id='base-dir', type='text', value='./data',
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '30%', 'padding': '6px'}),

        html.Div([
            html.Label("Fecha inicio (YYYYMMDD):", style={'fontWeight': 'bold'}),
            dcc.Input(id='inicio', type='text', value='20250101', debounce=True,
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '15%', 'padding': '6px'}),

        html.Div([
            html.Label("Fecha fin (YYYYMMDD):", style={'fontWeight': 'bold'}),
            dcc.Input(id='fin', type='text', value='20250115', debounce=True,
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '15%', 'padding': '6px'}),

        html.Div([
            html.Label("Umbral (×std):", style={'fontWeight': 'bold'}),
            dcc.Input(id='std-multiplier', type='number', value=3.0, min=1.0, max=10.0, step=0.5,
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '10%', 'padding': '6px'}),

        html.Div([
            html.Label("Días mínimos:", style={'fontWeight': 'bold'}),
            dcc.Input(id='dias-minimos', type='number', value=20, min=1, max=100, step=1,
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '10%', 'padding': '6px'}),

        html.Div([
            html.Button('Analizar', id='run-btn', n_clicks=0,
                        style={'marginTop': '25px', 'padding': '10px 20px',
                               'backgroundColor': '#3498db', 'color': 'white',
                               'border': 'none', 'borderRadius': '5px', 'cursor': 'pointer'})
        ], style={'width': '15%', 'padding': '6px', 'display': 'flex', 'alignItems': 'center'})
    ], style={'display': 'flex', 'justifyContent': 'center', 'backgroundColor': '#f8f9fa',
              'padding': '10px', 'borderRadius': '6px', 'marginBottom': '12px'}),

    # Stats and map placeholder
    html.Div(id='estadisticas', style={'marginBottom': '12px'}),
    dcc.Loading(id="loading-map", type="circle",
                children=dcc.Graph(id='mapa', style={'height': '720px'}))
])


# ============================================================
# CALLBACK
# ============================================================

@app.callback(
    [Output('mapa', 'figure'),
     Output('estadisticas', 'children')],
    [Input('run-btn', 'n_clicks')],
    [State('inicio', 'value'),
     State('fin', 'value'),
     State('base-dir', 'value'),
     State('std-multiplier', 'value'),
     State('dias-minimos', 'value')]
)
def actualizar_dashboard(n_clicks, inicio, fin, base_dir, std_multiplier, dias_minimos):
    # Inicio
    if n_clicks == 0:
        fig_inicial = go.Figure()
        fig_inicial.update_layout(
            title="Ingrese los parámetros y haga clic en 'Analizar'",
            paper_bgcolor='lightgray'
        )
        return fig_inicial, html.Div("Esperando análisis...")

    # Validación inputs
    if not all([inicio, fin, base_dir]):
        fig_error = go.Figure()
        fig_error.update_layout(title="Complete todos los campos requeridos")
        return fig_error, html.Div("Por favor, complete todos los campos.", style={'color': 'red'})

    try:
        # Cargar datos
        df = load_all_ccma_station(base_dir, inicio, fin)

        if df is None or df.empty:
            fig_empty = go.Figure()
            fig_empty.update_layout(title="No hay datos disponibles")
            stats = html.Div([
                html.H4("❌ No se encontraron datos", style={'color': '#e74c3c'}),
                html.P(f"Directorio: {base_dir}"),
                html.P(f"Período: {inicio} a {fin}"),
                html.P("Verifique la ruta y las fechas")
            ])
            return fig_empty, stats

        # Analizar estaciones malas
        resultados_df = analizar_estaciones_malas_dashboard(
            df,
            std_multiplier=std_multiplier,
            dias_minimos=dias_minimos
        )

        # Si no hay anomalías detectadas: mostrar todas las estaciones
        if resultados_df is None or resultados_df.empty:
            df_summary = (
                df.groupby(['statid'])
                .agg({'latitude': 'first', 'longitude': 'first', 'obname': 'first'})
                .reset_index()
            )

            fig_mapa = px.scatter_map(
                df_summary,
                lat='latitude',
                lon='longitude',
                hover_name='statid',
                hover_data={'obname': True},
                color='obname',
                title=f"Todas las Estaciones ({inicio} a {fin}) - Sin anomalías detectadas",
                zoom=2,
                height=700
            )

            fig_mapa.update_layout(mapbox_style="open-street-map", margin={"r": 0, "t": 50, "l": 0, "b": 0})
            stats = html.Div([
                html.H4("✅ Análisis Completado", style={'color': '#27ae60'}),
                html.P(f"Total registros: {len(df):,}"),
                html.P(f"Total estaciones: {df['statid'].nunique()}"),
                html.P(f"Tipos observación: {df['obname'].nunique()}"),
                html.P("No se detectaron estaciones malas con los criterios actuales")
            ])
            return fig_mapa, stats

        # Agrupar anomalías por estación y observación
        # Asegurar columnas y tipos
        for c in ['statid', 'obname', 'level', 'varname', 'periodo', 'duracion_dias', 'num_registros', 'latitude', 'longitude']:
            if c not in resultados_df.columns:
                resultados_df[c] = np.nan

        resultados_df['statid'] = resultados_df['statid'].fillna('desconocido').astype(str)
        resultados_df['obname'] = resultados_df['obname'].fillna('desconocido').astype(str)
        resultados_df['level'] = resultados_df['level'].fillna('NA').astype(str)
        resultados_df['varname'] = resultados_df['varname'].fillna('NA').astype(str)
        resultados_df['periodo'] = resultados_df['periodo'].fillna('NA').astype(str)

        agrupado = (
            resultados_df.groupby(['statid', 'obname', 'latitude', 'longitude'])
            .agg({
                'varname': lambda x: ', '.join(sorted(set(x))),
                'level': lambda x: ', '.join(sorted(set(x))),
                'periodo': lambda x: ' | '.join(sorted(set(x))),
                'duracion_dias': 'sum',
                'num_registros': 'sum'
            })
            .reset_index()
        )

        def format_popup(row):
            vars_list = [v.strip() for v in str(row.get('varname', '')).split(',') if v.strip()]
            levels_list = [l.strip() for l in str(row.get('level', '')).split(',') if l.strip()]
            periodos_list = [p.strip() for p in str(row.get('periodo', '')).split('|') if p.strip()]

            vars_str = "<br>".join(f"• {v}" for v in vars_list) if vars_list else "–"
            levels_str = "<br>".join(f"• {l}" for l in levels_list) if levels_list else "–"
            per_str = "<br>".join(f"• {p}" for p in periodos_list) if periodos_list else "–"

            return (
                f"<b>obname: {row.get('obname', 'desconocido')}</b><br>"
                f"<b>ID:{row.get('statid', 'desconocido')}</b><br><br>"
                f"<b>Variable(s):</b><br>{vars_str}<br>"
                f"<b>Nivel(es):</b><br>{levels_str}<br>"
                f"<b>Período(s):</b><br>{per_str}<br><br>"
                f"<b>Duración total:</b> {int(row.get('duracion_dias', 0))} días<br>"
                f"<b>Registros anómalos:</b> {int(row.get('num_registros', 0))}"
            )

        agrupado["popup"] = agrupado.apply(format_popup, axis=1)

        # Crear mapa de anomalías
        fig_mapa = px.scatter_map(
            agrupado,
            lat='latitude',
            lon='longitude',
            hover_name='statid',
            hover_data={'popup': True},
            color='obname',
            size='duracion_dias',
            size_max=25,
            title=f"Estaciones Malas Detectadas ({inicio} a {fin})",
            zoom=2,
            height=700
        )

        # Mostrar solo el popup HTML formateado
        fig_mapa.update_traces(hovertemplate="%{customdata[0]}<extra></extra>")

        fig_mapa.update_layout(mapbox_style="open-street-map", margin={"r": 0, "t": 50, "l": 0, "b": 0})

        total_estaciones = resultados_df['statid'].nunique()
        total_secuencias = len(resultados_df)
        tipos_obs = resultados_df['obname'].nunique()

        stats = html.Div([
            html.H4("Anomalías Detectadas", style={'color': '#e74c3c'}),
            html.P(f"Total registros analizados: {len(df):,}"),
            html.P(f"Estaciones con anomalías: {total_estaciones}"),
            html.P(f"Secuencias anómalas: {total_secuencias}"),
            html.P(f"Tipos observación afectados: {tipos_obs}"),
            html.P(f"Umbral: {std_multiplier}×std | Días mínimos: {dias_minimos}")
        ])

        return fig_mapa, stats

    except Exception as e:
        error_msg = str(e)
        print(f"Error en el análisis: {error_msg}")
        error_fig = go.Figure()
        error_fig.update_layout(title=f"Error en el análisis: {error_msg}")
        stats = html.Div([
            html.H4("❌ Error en el análisis", style={'color': '#e74c3c'}),
            html.P(f"Detalles: {error_msg}"),
            html.P("Verifique los parámetros e intente nuevamente")
        ])
        return error_fig, stats


# ============================================================
# EJECUCIÓN
# ============================================================

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=8091)

