#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Dashboard para visualización de estaciones malas acumulativas
"""

import pandas as pd
import numpy as np
from dash import Dash, dcc, html, Input, Output, State
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
import os

# ============================================================
# CONFIGURACIÓN
# ============================================================

BASE_DATA_DIR = "/MASIVO/pn36/fg_dep_analysis"

app = Dash(__name__)
app.title = "Estaciones Malas"

# ============================================================
# LAYOUT
# ============================================================

app.layout = html.Div([
    html.H1("Estaciones Malas - Análisis",
            style={'textAlign': 'center', 'color': '#2c3e50', 'marginBottom': 20}),

    # Controls
    html.Div([
        html.Div([
            html.Label("Experimento:", style={'fontWeight': 'bold'}),
            dcc.Input(id='experimento', type='text', placeholder='IBERA1, IBERA2, IBERA3',
                      value='IBERA1',
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '20%', 'padding': '6px'}),

        html.Div([
            html.Label("Fecha inicio filtro:", style={'fontWeight': 'bold'}),
            dcc.Input(id='filtro-inicio', type='text', placeholder='YYYY-MM-DD',
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '20%', 'padding': '6px'}),

        html.Div([
            html.Label("Fecha fin filtro:", style={'fontWeight': 'bold'}),
            dcc.Input(id='filtro-fin', type='text', placeholder='YYYY-MM-DD', 
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '20%', 'padding': '6px'}),

        html.Div([
            html.Button('Cargar Datos', id='load-btn', n_clicks=0,
                        style={'marginTop': '25px', 'padding': '10px 20px',
                               'backgroundColor': '#3498db', 'color': 'white',
                               'border': 'none', 'borderRadius': '5px', 'cursor': 'pointer'})
        ], style={'width': '20%', 'padding': '6px', 'display': 'flex', 'alignItems': 'center'}),
        
        html.Div([
            html.Button('Mostrar Todo', id='show-all-btn', n_clicks=0,
                        style={'marginTop': '25px', 'padding': '10px 20px',
                               'backgroundColor': '#27ae60', 'color': 'white',
                               'border': 'none', 'borderRadius': '5px', 'cursor': 'pointer'})
        ], style={'width': '20%', 'padding': '6px', 'display': 'flex', 'alignItems': 'center'})
    ], style={'display': 'flex', 'justifyContent': 'center', 'backgroundColor': '#f8f9fa',
              'padding': '10px', 'borderRadius': '6px', 'marginBottom': '12px'}),

    # Información de parámetros y datos
    html.Div(id='info-datos', style={'marginBottom': '12px'}),
    
    # Stats and map
    html.Div(id='estadisticas', style={'marginBottom': '12px'}),
    dcc.Loading(id="loading-map", type="circle",
                children=dcc.Graph(id='mapa', style={'height': '720px'}))
])


# ============================================================
# CALLBACKS
# ============================================================

def cargar_datos(experimento):
    """Carga el DataFrame acumulativo del experimento especificado"""
    data_file = os.path.join(BASE_DATA_DIR, experimento, "estaciones_malas_acumulativo.pkl")
    
    if not os.path.exists(data_file):
        return pd.DataFrame()
    
    try:
        df = pd.read_pickle(data_file)
        # Asegurar tipos de datos
        if not df.empty:
            df['fecha_inicio'] = pd.to_datetime(df['fecha_inicio'])
            df['fecha_fin'] = pd.to_datetime(df['fecha_fin'])
        return df
    except Exception as e:
        print(f"Error cargando datos: {e}")
        return pd.DataFrame()


@app.callback(
    [Output('mapa', 'figure'),
     Output('estadisticas', 'children'),
     Output('info-datos', 'children')],
    [Input('load-btn', 'n_clicks'),
     Input('show-all-btn', 'n_clicks')],
    [State('experimento', 'value'),
     State('filtro-inicio', 'value'),
     State('filtro-fin', 'value')]
)
def actualizar_dashboard(n_clicks_load, n_clicks_show_all, experimento, filtro_inicio, filtro_fin):
    # Usar el contexto de callback para determinar qué botón se presionó
    from dash import callback_context
    ctx = callback_context
    
    if not ctx.triggered:
        # Primera carga
        fig_inicial = go.Figure()
        fig_inicial.update_layout(
            title="Seleccione experimento y haga clic en 'Cargar Datos'",
            paper_bgcolor='lightgray'
        )
        info = html.Div([
            html.H4("Base de Datos Acumulativa", style={'color': '#2c3e50'}),
            html.P("Seleccione el experimento (IBERA1, IBERA2, IBERA3)")
        ])
        return fig_inicial, html.Div(""), info
    
    # Cargar datos del experimento seleccionado
    df_completo = cargar_datos(experimento)
    
    if df_completo.empty:
        fig_empty = go.Figure()
        fig_empty.update_layout(title=f"No hay datos disponibles para {experimento}")
        info = html.Div([
            html.H4("Base de Datos", style={'color': '#e74c3c'}),
            html.P(f"No se encontró el archivo de datos para {experimento}"),
            html.P("Ejecute primero: python generar_estaciones_malas.py")
        ])
        return fig_empty, html.Div(""), info
    
    # Determinar si mostrar todo o aplicar filtros
    button_id = ctx.triggered[0]['prop_id'].split('.')[0]
    
    if button_id == 'show-all-btn' or n_clicks_load == 0:
        # Mostrar todos los datos
        df_filtrado = df_completo.copy()
        titulo_mapa = f"Todas las Estaciones Malas - {experimento}"
        info_texto = f"Datos completos: {len(df_completo)} secuencias"
        filtro_aplicado = False
    else:
        # Aplicar filtros de fecha
        df_filtrado = df_completo.copy()
        filtro_aplicado = False
        
        if filtro_inicio:
            try:
                filtro_inicio_dt = pd.to_datetime(filtro_inicio)
                df_filtrado = df_filtrado[df_filtrado['fecha_inicio'] >= filtro_inicio_dt]
                filtro_aplicado = True
            except ValueError:
                error_div = html.Div("Formato de fecha inicio inválido. Use YYYY-MM-DD", 
                                   style={'color': 'red'})
                return go.Figure(), error_div, html.Div("")
        
        if filtro_fin:
            try:
                filtro_fin_dt = pd.to_datetime(filtro_fin)
                df_filtrado = df_filtrado[df_filtrado['fecha_fin'] <= filtro_fin_dt]
                filtro_aplicado = True
            except ValueError:
                error_div = html.Div("Formato de fecha fin inválido. Use YYYY-MM-DD", 
                                   style={'color': 'red'})
                return go.Figure(), error_div, html.Div("")
        
        if filtro_aplicado:
            titulo_mapa = f"Estaciones Malas - {experimento} ({filtro_inicio} a {filtro_fin})"
            info_texto = f"Datos filtrados: {len(df_filtrado)} de {len(df_completo)} secuencias"
        else:
            titulo_mapa = f"Todas las Estaciones Malas - {experimento}"
            info_texto = f"Datos completos: {len(df_completo)} secuencias"
    
    if df_filtrado.empty:
        fig_empty = go.Figure()
        fig_empty.update_layout(title="No hay datos con los filtros aplicados")
        stats = html.Div([
            html.H4("ℹ️ Sin resultados", style={'color': '#f39c12'}),
            html.P("No hay estaciones malas con los filtros aplicados")
        ])
        info = html.Div([
            html.H4("Base de Datos Acumulativa", style={'color': '#2c3e50'}),
            html.P(f"Experimento: {experimento}"),
            html.P(info_texto)
        ])
        return fig_empty, stats, info
    
    # Procesar datos para el mapa
    agrupado = (
        df_filtrado.groupby(['statid', 'obname', 'latitude', 'longitude'])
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

    # Crear mapa
    fig_mapa = px.scatter_map(
        agrupado,
        lat='latitude',
        lon='longitude',
        hover_name='statid',
        hover_data={'popup': True},
        color='obname',
        size='duracion_dias',
        size_max=25,
        title=titulo_mapa,
        zoom=2,
        height=700
    )

    fig_mapa.update_traces(hovertemplate="%{customdata[0]}<extra></extra>")
    fig_mapa.update_layout(mapbox_style="open-street-map", margin={"r": 0, "t": 50, "l": 0, "b": 0})

    # Estadísticas
    total_estaciones = df_filtrado['statid'].nunique()
    total_secuencias = len(df_filtrado)
    tipos_obs = df_filtrado['obname'].nunique()

    stats = html.Div([
        html.H4(f"Estaciones Malas - {experimento}", style={'color': '#e74c3c'}),
        html.P(f"Total secuencias anómalas: {total_secuencias}"),
        html.P(f"Estaciones con anomalías: {total_estaciones}"),
        html.P(f"Tipos observación afectados: {tipos_obs}"),
        html.P(f"Período: {df_filtrado['fecha_inicio'].min().strftime('%Y-%m-%d')} a {df_filtrado['fecha_fin'].max().strftime('%Y-%m-%d')}")
    ])

    info = html.Div([
        html.H4("Base de Datos Acumulativa", style={'color': '#2c3e50'}),
        html.P(f"Experimento: {experimento}"),
        html.P(f"Parámetros fijos: 4.0×std | 30 días mínimos"),
        html.P(info_texto),
        html.P(f"Última actualización: {pd.to_datetime(df_completo['fecha_analisis'].iloc[-1]) if 'fecha_analisis' in df_completo.columns and not df_completo.empty else 'N/A'}")
    ])

    return fig_mapa, stats, info


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=9011)
