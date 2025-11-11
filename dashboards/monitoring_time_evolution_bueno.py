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
                children=dcc.Graph(id='mapa', style={'height': '720px'})),
    
    # Gráfico temporal de fg_dep (aparece al hacer clic)
    html.Div(id='grafico-temporal-container', style={'marginTop': '20px'}),
    dcc.Graph(id='grafico-temporal', style={'display': 'none'})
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

def cargar_fg_dep_temporal(experimento):
    """Carga los datos temporales de fg_dep"""
    fg_dep_file = os.path.join(BASE_DATA_DIR, experimento, "fg_dep_temporal.pkl")
    
    if not os.path.exists(fg_dep_file):
        return pd.DataFrame()
    
    try:
        df = pd.read_pickle(fg_dep_file)
        # Asegurar tipos de datos
        if not df.empty:
            df['DTG'] = pd.to_datetime(df['DTG'])
        return df
    except Exception as e:
        print(f"Error cargando fg_dep temporal: {e}")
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
        size='duracion_dias',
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
        html.H4(f"Estaciones Malas - {experimento}", style={'color': '#e74c3c'}),
        html.P(f"Total secuencias anómalas: {total_secuencias}"),
        html.P(f"Estaciones con anomalías: {total_estaciones}"),
        html.P(f"Tipos observación afectados: {tipos_obs}"),
        html.P(f"Total periodos anómalos: {total_periodos}"),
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
    
    # Obtener el statid del punto clickeado
    statid = click_data['points'][0]['hovertext']
    
    # Cargar datos temporales de fg_dep
    df_fg_dep = cargar_fg_dep_temporal(experimento)
    
    if df_fg_dep.empty:
        fig_empty = go.Figure()
        fig_empty.update_layout(title=f"No hay datos temporales de fg_dep para {statid}")
        return fig_empty, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")
    
    # Filtrar datos para la estación seleccionada
    df_estacion = df_fg_dep[df_fg_dep['statid'] == statid].copy()
    
    if df_estacion.empty:
        fig_empty = go.Figure()
        fig_empty.update_layout(title=f"No hay datos de fg_dep para {statid}")
        return fig_empty, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")
    
    # APLICAR LOS MISMOS FILTROS DE FECHA QUE EN EL DASHBOARD
    if filtro_inicio:
        try:
            filtro_inicio_dt = pd.to_datetime(filtro_inicio)
            df_estacion = df_estacion[df_estacion['DTG'] >= filtro_inicio_dt]
        except ValueError:
            # Si el formato de fecha es inválido, mostrar todos los datos
            pass
    
    if filtro_fin:
        try:
            filtro_fin_dt = pd.to_datetime(filtro_fin)
            df_estacion = df_estacion[df_estacion['DTG'] <= filtro_fin_dt]
        except ValueError:
            # Si el formato de fecha es inválido, mostrar todos los datos
            pass
    
    if df_estacion.empty:
        fig_empty = go.Figure()
        fig_empty.update_layout(
            title=f"No hay datos de fg_dep para {statid} en el período seleccionado",
            xaxis_title="Fecha",
            yaxis_title="fg_dep"
        )
        titulo = html.H4(
            f"Evolución Temporal de fg_dep - {statid} (Período: {filtro_inicio} a {filtro_fin})", 
            style={'color': '#2c3e50', 'marginBottom': '10px'}
        )
        return fig_empty, {'display': 'block'}, titulo
    
    # Cargar datos de estaciones malas para obtener std_fg_dep_group y mean_fg_dep_group
    df_estaciones_malas = cargar_datos(experimento)
    df_estacion_stats = df_estaciones_malas[df_estaciones_malas['statid'] == statid].copy()
    
    # Crear una columna combinada para diferenciar series por obname y varname
    df_estacion['serie'] = df_estacion['obname'] + ' - ' + df_estacion['varname']
    
    # Obtener std_fg_dep_group y mean_fg_dep_group para cada combinación obname-varname
    stats_por_serie = {}
    for _, row in df_estacion_stats.iterrows():
        serie_key = f"{row['obname']} - {row['varname']}"
        if serie_key not in stats_por_serie:
            stats_por_serie[serie_key] = {
                'std': row.get('std_fg_dep_group_mean', np.nan),
                'mean': row.get('mean_fg_dep_group', np.nan)
            }
    
    # Crear nombres de leyenda con std_fg_dep_group
    nombres_leyenda = []
    for serie in df_estacion['serie'].unique():
        stats_val = stats_por_serie.get(serie, {'std': np.nan, 'mean': np.nan})
        if not np.isnan(stats_val['std']):
            nombre = f"{serie} (std_grupo: {stats_val['std']:.3f})"
        else:
            nombre = f"{serie} (std_grupo: N/A)"
        nombres_leyenda.append(nombre)
    
    # Mapear nombres originales a nombres con std
    mapeo_leyenda = dict(zip(df_estacion['serie'].unique(), nombres_leyenda))
    df_estacion['serie_con_std'] = df_estacion['serie'].map(mapeo_leyenda)
    
    # Crear título con información del período
    if filtro_inicio and filtro_fin:
        titulo_grafico = f'Evolución Temporal de fg_dep - {statid} (Período: {filtro_inicio} a {filtro_fin})'
    elif filtro_inicio:
        titulo_grafico = f'Evolución Temporal de fg_dep - {statid} (Desde: {filtro_inicio})'
    elif filtro_fin:
        titulo_grafico = f'Evolución Temporal de fg_dep - {statid} (Hasta: {filtro_fin})'
    else:
        titulo_grafico = f'Evolución Temporal de fg_dep - {statid} (Todos los datos)'
    
    # Crear el gráfico temporal
    fig = px.line(
        df_estacion,
        x='DTG',
        y='fg_dep',
        color='serie_con_std',  # Usar la serie con información de std
        title=titulo_grafico,
        labels={'DTG': 'Fecha', 'fg_dep': 'fg_dep', 'serie_con_std': 'Observación - Variable'},
        height=500
    )
    
    # Personalizar el gráfico
    fig.update_layout(
        xaxis_title='Fecha',
        yaxis_title='fg_dep',
        hovermode='x unified',
        legend_title='Observación - Variable (std_grupo)',
        legend=dict(
            font=dict(size=10),
            yanchor="top",
            y=0.99,
            xanchor="left",
            x=1.02
        )
    )
    
    # Añadir líneas de referencia usando la MEDIA DEL GRUPO como punto central
    for serie_original, serie_con_std in mapeo_leyenda.items():
        stats_val = stats_por_serie.get(serie_original, {'std': np.nan, 'mean': np.nan})
        if not np.isnan(stats_val['std']) and not np.isnan(stats_val['mean']):
            # Encontrar el color de la línea correspondiente
            color_linea = None
            for trace in fig.data:
                if trace.name == serie_con_std:
                    color_linea = trace.line.color
                    break
            
            if color_linea:
                # Línea de referencia en la MEDIA del grupo (punto central)
                fig.add_hline(y=stats_val['mean'], line_dash="dash", line_color=color_linea, 
                            opacity=0.7, line_width=2, 
                            annotation_text=f"Media {serie_original.split(' - ')[0]}")
                
                # Líneas de ±4×std desde la MEDIA del grupo
                fig.add_hline(y=stats_val['mean'] + 4 * stats_val['std'], line_dash="dot", 
                            line_color=color_linea, opacity=0.7, line_width=1, 
                            annotation_text=f"+4σ {serie_original.split(' - ')[0]}")
                fig.add_hline(y=stats_val['mean'] - 4 * stats_val['std'], line_dash="dot", 
                            line_color=color_linea, opacity=0.7, line_width=1, 
                            annotation_text=f"-4σ {serie_original.split(' - ')[0]}")
    
    # Crear título para el contenedor
    titulo_container = html.H4(
        titulo_grafico, 
        style={'color': '#2c3e50', 'marginBottom': '10px'}
    )
    
    return fig, {'display': 'block'}, titulo_container

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=9022
)
