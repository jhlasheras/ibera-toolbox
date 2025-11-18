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

    html.Div(id='info-datos', style={'marginBottom': '12px'}),
    html.Div(id='estadisticas', style={'marginBottom': '12px'}),

    dcc.Loading(id="loading-map", type="circle",
                children=dcc.Graph(id='mapa', style={'height': '720px'})),

    html.Div(id='grafico-temporal-container', style={'marginTop': '20px'}),
    dcc.Graph(id='grafico-temporal', style={'display': 'none'})
])


# ============================================================
# FUNCIONES DE CARGA
# ============================================================

def cargar_datos(experimento):
    """Carga el DataFrame acumulativo del experimento especificado"""
    data_file = os.path.join(BASE_DATA_DIR, experimento, "estaciones_malas_acumulativo.pkl")
    if not os.path.exists(data_file):
        return pd.DataFrame()
    try:
        df = pd.read_pickle(data_file)
        if not df.empty:
            df['fecha_inicio'] = pd.to_datetime(df['fecha_inicio'])
            df['fecha_fin'] = pd.to_datetime(df['fecha_fin'])
        return df
    except Exception as e:
        print(f"Error cargando datos: {e}")
        return pd.DataFrame()


def cargar_detalle_fg_dep(experimento):
    """Carga los datos detallados de fg_dep de las estaciones malas"""
    detalle_file = os.path.join(BASE_DATA_DIR, experimento, "detalle_estaciones_malas.pkl")
    if not os.path.exists(detalle_file):
        return pd.DataFrame()
    try:
        df = pd.read_pickle(detalle_file)
        if not df.empty:
            df['DTG'] = pd.to_datetime(df['DTG'])
        return df
    except Exception as e:
        print(f"Error cargando detalle fg_dep: {e}")
        return pd.DataFrame()


def crear_mapa_vacio(experimento, mensaje="No hay observaciones malas para los filtros aplicados"):
    """Crea un mapa vacío con un mensaje informativo"""
    fig = go.Figure()
    
    # Añadir texto central
    fig.add_annotation(
        text=mensaje,
        xref="paper", yref="paper",
        x=0.5, y=0.5,
        showarrow=False,
        font=dict(size=16, color="red"),
        bgcolor="white",
        bordercolor="red",
        borderwidth=2,
        borderpad=10
    )
    
    # Configurar el layout del mapa
    fig.update_layout(
        title=f"Estaciones Malas - {experimento}",
        paper_bgcolor='lightgray',
        plot_bgcolor='lightgray',
        margin={"r": 0, "t": 50, "l": 0, "b": 0},
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False)
    )
    
    # Establecer un viewport global
    fig.update_geos(
        projection_type="equirectangular",
        showland=True,
        landcolor="lightgray",
        showocean=True,
        oceancolor="lightblue",
        showcountries=True,
        countrycolor="white",
        showcoastlines=True,
        coastlinecolor="white"
    )
    
    return fig


# ============================================================
# CALLBACKS
# ============================================================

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
    from dash import callback_context
    ctx = callback_context
    
    if not ctx.triggered:
        # Primera carga
        fig_inicial = crear_mapa_vacio(experimento, "Seleccione experimento y haga clic en 'Cargar Datos'")
        info = html.Div([
            html.H4("Base de Datos Acumulativa", style={'color': '#2c3e50'}),
            html.P("Seleccione el experimento (IBERA1, IBERA2, IBERA3)")
        ])
        return fig_inicial, html.Div(""), info
    
    # Cargar datos del experimento seleccionado
    df_completo = cargar_datos(experimento)
    
    if df_completo.empty:
        # Archivo vacío o no existe - crear mapa informativo
        data_file = os.path.join(BASE_DATA_DIR, experimento, "estaciones_malas_acumulativo.pkl")
        if os.path.exists(data_file):
            # Archivo existe pero está vacío
            mensaje = f"No hay observaciones malas para {experimento}. El archivo existe pero está vacío."
            fecha_actualizacion = datetime.fromtimestamp(os.path.getmtime(data_file)).strftime('%Y-%m-%d %H:%M:%S')
            mensaje += f"<br>Última actualización: {fecha_actualizacion}"
        else:
            # Archivo no existe
            mensaje = f"No se encontró el archivo de datos para {experimento}"
            mensaje += "<br>Ejecute primero: python generar_estaciones_malas.py"
        
        fig_empty = crear_mapa_vacio(experimento, mensaje)
        
        info = html.Div([
            html.H4("Base de Datos", style={'color': '#e74c3c'}),
            html.P(f"Experimento: {experimento}"),
            html.P("Estado: Sin datos de estaciones malas")
        ])
        
        stats = html.Div([
            html.H4("Estadísticas", style={'color': '#f39c12'}),
            html.P("No hay estaciones malas registradas"),
            html.P("Todas las observaciones están dentro de los límites aceptables")
        ])
        
        return fig_empty, stats, info
    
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
                return crear_mapa_vacio(experimento), error_div, html.Div("")
        
        if filtro_fin:
            try:
                filtro_fin_dt = pd.to_datetime(filtro_fin)
                df_filtrado = df_filtrado[df_filtrado['fecha_fin'] <= filtro_fin_dt]
                filtro_aplicado = True
            except ValueError:
                error_div = html.Div("Formato de fecha fin inválido. Use YYYY-MM-DD", 
                                   style={'color': 'red'})
                return crear_mapa_vacio(experimento), error_div, html.Div("")
        
        if filtro_aplicado:
            titulo_mapa = f"Estaciones Malas - {experimento} ({filtro_inicio} a {filtro_fin})"
            info_texto = f"Datos filtrados: {len(df_filtrado)} de {len(df_completo)} secuencias"
        else:
            titulo_mapa = f"Todas las Estaciones Malas - {experimento}"
            info_texto = f"Datos completos: {len(df_completo)} secuencias"
    
    if df_filtrado.empty:
        # Datos filtrados están vacíos
        if filtro_aplicado:
            mensaje = f"No hay estaciones malas para {experimento} en el período {filtro_inicio} a {filtro_fin}"
        else:
            mensaje = f"No hay estaciones malas para {experimento}"
        
        # Añadir información de cobertura temporal
        fecha_min = df_completo['fecha_inicio'].min() if not df_completo.empty else 'N/A'
        fecha_max = df_completo['fecha_fin'].max() if not df_completo.empty else 'N/A'
        mensaje += f"<br>Cobertura temporal disponible: {fecha_min} a {fecha_max}"
        
        fig_empty = crear_mapa_vacio(experimento, mensaje)
        
        stats = html.Div([
            html.H4("ℹ️ Sin resultados", style={'color': '#f39c12'}),
            html.P("No hay estaciones malas con los filtros aplicados"),
            html.P(f"Período disponible: {fecha_min} a {fecha_max}")
        ])
        
        info = html.Div([
            html.H4("Base de Datos Acumulativa", style={'color': '#2c3e50'}),
            html.P(f"Experimento: {experimento}"),
            html.P(info_texto),
            html.P(f"Cobertura temporal: {fecha_min} a {fecha_max}")
        ])
        
        return fig_empty, stats, info
    
    # Crear un diccionario con todos los periodos por estación, agrupando por obname
    periodos_por_estacion = {}
    for _, row in df_filtrado.iterrows():
        statid = row['statid']
        obname = row['obname']
        
        if statid not in periodos_por_estacion:
            periodos_por_estacion[statid] = {}
        
        if obname not in periodos_por_estacion[statid]:
            periodos_por_estacion[statid][obname] = []
        
        periodo_info = {
            'fecha_inicio': row['fecha_inicio'],
            'fecha_fin': row['fecha_fin'],
            'varname': row['varname'],
            'level': row['level'],
            'duracion_dias': row['duracion_dias'],
            'num_registros': row['num_registros']
        }
        periodos_por_estacion[statid][obname].append(periodo_info)

    # Agrupar por statid para el mapa (un punto por statid)
    agrupado = (
        df_filtrado.groupby(['statid', 'latitude', 'longitude'])
        .agg({
            'duracion_dias': 'sum',
            'num_registros': 'sum',
            'obname': lambda x: ', '.join(sorted(set(x)))  # Mostrar todos los obname
        })
        .reset_index()
    )
    # Evitar que los puntos de 0 días desaparezcan
    agrupado['duracion_dias_plot'] = agrupado['duracion_dias'].apply(lambda x: x if x > 0 else 0.1)

    def format_popup(row):
        """Formatea la información para el popup del mapa mostrando TODOS los periodos agrupados por obname"""
        statid = row['statid']
        obnames = row['obname'].split(', ')
        
        if statid not in periodos_por_estacion:
            return f"<b>ID: {statid}</b><br>No hay periodos registrados"
        
        # Construir el HTML para el popup
        popup_html = f"<b>ID: {statid}</b><br>"
        popup_html += f"<b>Tipos de observación: {', '.join(obnames)}</b><br><br>"
        
        # Para cada obname, mostrar sus periodos
        for obname in obnames:
            if obname in periodos_por_estacion[statid]:
                periodos = periodos_por_estacion[statid][obname]
                # Ordenar periodos por fecha de inicio
                periodos_ordenados = sorted(periodos, key=lambda x: x['fecha_inicio'])
                
                popup_html += f"<b>{obname}:</b><br>"
                
                # Construir la lista de periodos para este obname
                periodos_html = []
                for i, periodo in enumerate(periodos_ordenados, 1):
                    periodo_str = (
                        f"{i}. {periodo['fecha_inicio'].strftime('%Y-%m-%d')} a "
                        f"{periodo['fecha_fin'].strftime('%Y-%m-%d')} | "
                        f"Var: {periodo['varname']} | Nivel: {periodo['level']} | "
                        f"Duración: {periodo['duracion_dias']} días | "
                        f"Registros: {periodo['num_registros']}"
                    )
                    periodos_html.append(periodo_str)
                
                if periodos_html:
                    popup_html += "<br>".join(periodos_html) + "<br><br>"
                else:
                    popup_html += "No hay periodos registrados<br><br>"
        
        popup_html += f"<b>Duración total:</b> {int(row.get('duracion_dias', 0))} días<br>"
        popup_html += f"<b>Registros anómalos totales:</b> {int(row.get('num_registros', 0))}"
        
        return popup_html

    agrupado["popup"] = agrupado.apply(format_popup, axis=1)

    # Crear mapa con scatter_map
    fig_mapa = px.scatter_map(
        agrupado,
        lat='latitude',
        lon='longitude',
        hover_name='statid',
        hover_data={'popup': True},
        color='obname',  # Color por los tipos de observación
        size='duracion_dias_plot',
        size_max=25,
        title=titulo_mapa,
        zoom=2,
        height=700
    )

    fig_mapa.update_traces(
        hovertemplate="%{customdata[0]}<extra></extra>",
        marker=dict(sizemin=5)
    )
    
    # Configurar el layout del mapa para scatter_map
    fig_mapa.update_layout(
        margin={"r": 0, "t": 50, "l": 0, "b": 0}
    )

    # Estadísticas
    total_estaciones = df_filtrado['statid'].nunique()
    total_secuencias = len(df_filtrado)
    tipos_obs = df_filtrado['obname'].nunique()
    total_periodos = sum(len(periodos) for statid_data in periodos_por_estacion.values() 
                        for periodos in statid_data.values())

    stats = html.Div([
        html.P(f"Total secuencias anómalas: {total_secuencias}"),
        html.P(f"Estaciones con anomalías: {total_estaciones}"),
        html.P(f"Tipos observación afectados: {tipos_obs}"),
        html.P(f"Total periodos anómalos: {total_periodos}"),
        html.P(f"Período: {df_filtrado['fecha_inicio'].min().strftime('%Y-%m-%d')} a {df_filtrado['fecha_fin'].max().strftime('%Y-%m-%d')}")
    ])

    info = html.Div([
        html.H4("Base de Datos Acumulativa", style={'color': '#2c3e50'}),
        html.P(f"Experimento: {experimento}"),
        html.P(f"Parámetros fijos: 3×std | 30 días mínimos"),  # CORREGIDO: 3×std y 30 días
        html.P(info_texto),
        html.P(f"Última actualización: {pd.to_datetime(df_completo['fecha_analisis'].iloc[-1]) if 'fecha_analisis' in df_completo.columns and not df_completo.empty else 'N/A'}")
    ])

    return fig_mapa, stats, info

@app.callback(
    [Output('grafico-temporal', 'figure'),
     Output('grafico-temporal', 'style'),
     Output('grafico-temporal-container', 'children')],
    [Input('mapa', 'clickData')],
    [State('experimento', 'value'),
     State('filtro-inicio', 'value'),
     State('filtro-fin', 'value')]
)
def mostrar_grafico_temporal(click_data, experimento, filtro_inicio, filtro_fin):
    """Muestra el gráfico temporal de fg_dep cuando se hace clic en un punto del mapa"""
    if click_data is None:
        return go.Figure(), {'display': 'none'}, ""
    
    statid = click_data['points'][0]['hovertext']
    
    # Cargar datos detallados de fg_dep
    df_detalle = cargar_detalle_fg_dep(experimento)
    if df_detalle.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No hay datos detallados de fg_dep para {statid}")
        return fig, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")

    # Filtrar datos para la estación seleccionada
    df_estacion = df_detalle[df_detalle['statid'] == statid].copy()
    if df_estacion.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No hay datos de fg_dep para {statid}")
        return fig, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")

    # Filtros de fecha
    if filtro_inicio:
        try:
            df_estacion = df_estacion[df_estacion['DTG'] >= pd.to_datetime(filtro_inicio)]
        except ValueError:
            pass
    if filtro_fin:
        try:
            df_estacion = df_estacion[df_estacion['DTG'] <= pd.to_datetime(filtro_fin)]
        except ValueError:
            pass

    if df_estacion.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No hay datos de fg_dep para {statid} en el período seleccionado")
        return fig, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")

    # Crear columna combinada para diferenciar series
    df_estacion['serie'] = df_estacion['obname'] + ' - ' + df_estacion['varname']

    # Calcular stats promedio para la leyenda
    stats_promedio_por_serie = {}
    for serie in df_estacion['serie'].unique():
        df_serie = df_estacion[df_estacion['serie'] == serie]
        if len(df_serie) > 0:
            # Calcular promedios para la leyenda
            mean_promedio = df_serie['mean_fg_dep_group'].mean()
            std_promedio = df_serie['std_fg_dep_group'].mean()
            stats_promedio_por_serie[serie] = {
                'mean': mean_promedio,
                'std': std_promedio
            }
        else:
            stats_promedio_por_serie[serie] = {'mean': np.nan, 'std': np.nan}

    # Leyenda con valores promedio de ±3std+mean (CORREGIDO: 3×std)
    mapeo = {}
    for serie in df_estacion['serie'].unique():
        vals = stats_promedio_por_serie.get(serie, {'std': np.nan, 'mean': np.nan})
        if not np.isnan(vals['std']) and not np.isnan(vals['mean']):
            # Calcular los límites promedio ±3std+mean para la leyenda
            upper_limit_promedio = vals['mean'] + 3 * vals['std']
            lower_limit_promedio = vals['mean'] - 3 * vals['std']
            label = f"{serie} [{lower_limit_promedio:.2f}, {upper_limit_promedio:.2f}]"
        else:
            label = f"{serie} (μ±3σ: N/A)"
        mapeo[serie] = label
    df_estacion['serie_con_stats'] = df_estacion['serie'].map(mapeo)

    # Crear título con información del período
    if filtro_inicio and filtro_fin:
        titulo_grafico = f'Evolución Temporal de fg_dep - {statid} (Período: {filtro_inicio} a {filtro_fin})'
    elif filtro_inicio:
        titulo_grafico = f'Evolución Temporal de fg_dep - {statid} (Desde: {filtro_inicio})'
    elif filtro_fin:
        titulo_grafico = f'Evolución Temporal de fg_dep - {statid} (Hasta: {filtro_fin})'
    else:
        titulo_grafico = f'Evolución Temporal de fg_dep - {statid} (Todos los datos)'

    # Crear gráfico principal con hover personalizado
    fig = px.line(df_estacion, x='DTG', y='fg_dep', color='serie_con_stats',
                  title=titulo_grafico, 
                  labels={'DTG': 'Fecha', 'fg_dep': 'fg_dep', 'serie_con_stats': 'Observación - Variable'}, 
                  height=500)

    # Personalizar el hover para mostrar solo información esencial
    for trace in fig.data:
        # Obtener la serie original del nombre del trace
        for serie_original, label in mapeo.items():
            if trace.name == label:
                # Crear texto de hover personalizado
                df_serie = df_estacion[df_estacion['serie'] == serie_original].sort_values('DTG')
                
                # Crear arrays para el hover personalizado
                hover_texts = []
                for idx, row in df_serie.iterrows():
                    fecha = row['DTG'].strftime('%Y-%m-%d %H:%M')
                    fg_dep_val = row['fg_dep']
                    mean_val = row['mean_fg_dep_group']
                    std_val = row['std_fg_dep_group']
                    upper_limit = mean_val + 3 * std_val  # CORREGIDO: 3×std
                    lower_limit = mean_val - 3 * std_val  # CORREGIDO: 3×std
                    
                    hover_text = (
                        f"<b>{serie_original}</b><br>"
                        f"Fecha: {fecha}<br>"
                        f"fg_dep: {fg_dep_val:.3f}<br>"
                        f"Umbral: [{lower_limit:.3f}, {upper_limit:.3f}]"
                    )
                    hover_texts.append(hover_text)
                
                trace.hovertemplate = "%{text}<extra></extra>"
                trace.text = hover_texts
                break

    # Añadir líneas de referencia VARIABLES en el tiempo (sin hover)
    for serie in df_estacion['serie'].unique():
        df_serie = df_estacion[df_estacion['serie'] == serie].sort_values('DTG')
        
        if df_serie.empty:
            continue
            
        # Encontrar el color de la serie
        label_actual = mapeo[serie]
        color = next((tr.line.color for tr in fig.data if tr.name == label_actual), None)
        
        if color is None:
            continue
            
        # Añadir líneas VARIABLES para cada serie (sin hover)
        # 1. Línea de la media (variable)
        fig.add_trace(go.Scatter(
            x=df_serie['DTG'], 
            y=df_serie['mean_fg_dep_group'],
            mode='lines',
            line=dict(dash='dash', color=color, width=1),
            opacity=0.7,
            name=f'Media {serie.split(" - ")[0]}',
            showlegend=False,
            hoverinfo='skip'  # Sin hover para las líneas de referencia
        ))
        
        # 2. Límite superior: mean + 3*std (variable) - CORREGIDO: 3×std
        fig.add_trace(go.Scatter(
            x=df_serie['DTG'], 
            y=df_serie['mean_fg_dep_group'] + 3 * df_serie['std_fg_dep_group'],
            mode='lines',
            line=dict(dash='dot', color=color, width=1),
            opacity=0.5,
            name=f'+3σ {serie.split(" - ")[0]}',
            showlegend=False,
            hoverinfo='skip'  # Sin hover para las líneas de referencia
        ))
        
        # 3. Límite inferior: mean - 3*std (variable) - CORREGIDO: 3×std
        fig.add_trace(go.Scatter(
            x=df_serie['DTG'], 
            y=df_serie['mean_fg_dep_group'] - 3 * df_serie['std_fg_dep_group'],
            mode='lines',
            line=dict(dash='dot', color=color, width=1),
            opacity=0.5,
            name=f'-3σ {serie.split(" - ")[0]}',
            showlegend=False,
            hoverinfo='skip'  # Sin hover para las líneas de referencia
        ))

    fig.update_layout(
        xaxis_title='Fecha', 
        yaxis_title='fg_dep', 
        hovermode='x unified',
        legend_title='Umbral promedio [μ±3σ]',  # CORREGIDO: μ±3σ
        legend=dict(
            font=dict(size=12),
            yanchor="top", 
            y=0.99, 
            xanchor="left", 
            x=1.02,
            bgcolor='rgba(255,255,255,0.8)',
            bordercolor='black',
            borderwidth=1
        )
    )

    titulo_html = html.H4(titulo_grafico, style={'color': '#2c3e50', 'marginBottom': '10px'})
    return fig, {'display': 'block'}, titulo_html

# ============================================================
# MAIN
# ============================================================

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=9046)
