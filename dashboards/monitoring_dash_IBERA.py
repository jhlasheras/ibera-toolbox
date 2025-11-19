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
app.title = "Observaciones Malas"

# ============================================================
# LAYOUT
# ============================================================

app.layout = html.Div([
    html.H1("Observaciones Malas - Análisis",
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
    data_file = os.path.join(BASE_DATA_DIR, experimento, "estaciones_malas_acumulativo.pkl")
    if not os.path.exists(data_file):
        return pd.DataFrame()
    try:
        df = pd.read_pickle(data_file)
        if not df.empty:
            df['fecha_inicio'] = pd.to_datetime(df['fecha_inicio'])
            df['fecha_fin'] = pd.to_datetime(df['fecha_fin'])
        return df
    except:
        return pd.DataFrame()


def cargar_detalle_fg_dep(experimento):
    detalle_file = os.path.join(BASE_DATA_DIR, experimento, "detalle_estaciones_malas.pkl")
    if not os.path.exists(detalle_file):
        return pd.DataFrame()
    try:
        df = pd.read_pickle(detalle_file)
        if not df.empty:
            df['DTG'] = pd.to_datetime(df['DTG'])
        return df
    except:
        return pd.DataFrame()


def crear_mapa_vacio(experimento, mensaje="No hay observaciones malas para los filtros aplicados"):
    fig = go.Figure()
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
    fig.update_layout(
        title=f"Observaciones Malas - {experimento}",
        paper_bgcolor='lightgray',
        plot_bgcolor='lightgray',
        margin={"r": 0, "t": 50, "l": 0, "b": 0}
    )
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
            html.P("Estado: Sin datos malos identificados")
        ])

        stats = html.Div([
            html.H4("Estadísticas", style={'color': '#f39c12'}),
            html.P("No hay observaciones malas registradas"),
            html.P("Todas las observaciones están dentro de los límites aceptables")
        ])

        return fig_empty, stats, info

    # Determinar si mostrar todo o aplicar filtros
    button_id = ctx.triggered[0]['prop_id'].split('.')[0]

    if button_id == 'show-all-btn' or n_clicks_load == 0:
        # Mostrar todos los datos
        df_filtrado = df_completo.copy()
        titulo_mapa = f"{experimento}"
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
            titulo_mapa = f"{experimento} ({filtro_inicio} a {filtro_fin})"
            info_texto = f"Datos filtrados: {len(df_filtrado)} de {len(df_completo)} secuencias"
        else:
            titulo_mapa = f"{experimento}"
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
                        f"Duración: {periodo['duracion_dias']} días"
                    )
                    periodos_html.append(periodo_str)

                if periodos_html:
                    popup_html += "<br>".join(periodos_html) + "<br><br>"
                else:
                    popup_html += "No hay periodos registrados<br><br>"

        popup_html += f"<b>Duración total:</b> {int(row.get('duracion_dias', 0))} días"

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
        html.P(f"Observaciones con anomalías: {total_estaciones}"),
        html.P(f"Tipos observación afectados: {tipos_obs}"),
        html.P(f"Total periodos anómalos: {total_periodos}"),
        html.P(f"Período: {df_filtrado['fecha_inicio'].min().strftime('%Y-%m-%d')} a {df_filtrado['fecha_fin'].max().strftime('%Y-%m-%d')}")
    ])

    info = html.Div([
        html.H4("Base de Datos Acumulativa", style={'color': '#2c3e50'}),
        html.P(f"Experimento: {experimento}"),
        html.P(f"Parámetros fijos: 4×std | 30 días mínimos"),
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
    """Muestra el gráfico temporal de fg_dep cuando se hace clic en un punto del mapa. """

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

    # Aplicar filtros de fecha global (inputs del dashboard)
    if filtro_inicio:
        try:
            df_estacion = df_estacion[df_estacion['DTG'] >= pd.to_datetime(filtro_inicio)]
        except Exception:
            pass
    if filtro_fin:
        try:
            df_estacion = df_estacion[df_estacion['DTG'] <= pd.to_datetime(filtro_fin)]
        except Exception:
            pass

    if df_estacion.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No hay datos de fg_dep para {statid} en el período seleccionado")
        return fig, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")

    # Cargar acumulado para obtener las secuencias >30 días que aparecen en el popup
    df_acum = cargar_datos(experimento)
    if df_acum.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No hay información de secuencias acumuladas (>30 días) para {statid}")
        return fig, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")

    # Filtrar los periodos largos (>30 días) de la estación seleccionada
    df_periodos = df_acum[(df_acum['statid'] == statid) & (df_acum['duracion_dias'] >= 30)].copy()

    if df_periodos.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No hay secuencias >30 días para {statid}")
        return fig, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")

    # Filtrar df_estacion SOLO en los intervalos que corresponden a los periodos >30d
    mascaras = []
    for _, row in df_periodos.iterrows():
        inicio = row['fecha_inicio']
        fin = row['fecha_fin']
        mascaras.append((df_estacion['DTG'] >= inicio) & (df_estacion['DTG'] <= fin))

    if len(mascaras) == 0:
        fig = go.Figure()
        fig.update_layout(title=f"No hay datos en los periodos >30 días para {statid}")
        return fig, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")

    # Combinar todas las máscaras con OR
    try:
        mascara_total = np.logical_or.reduce(mascaras)
    except Exception:
        # Fallback en caso raro
        mascara_total = mascaras[0]
        for m in mascaras[1:]:
            mascara_total = mascara_total | m

    df_estacion = df_estacion[mascara_total].copy()

    if df_estacion.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No hay observaciones en los periodos >30 días para {statid}")
        return fig, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid}")

    # Filtrar solo observaciones malas (fuera de límites ±4σ)
    df_estacion['es_mala'] = (
        (df_estacion['fg_dep'] > df_estacion['mean_fg_dep_group'] + 4 * df_estacion['std_fg_dep_group']) |
        (df_estacion['fg_dep'] < df_estacion['mean_fg_dep_group'] - 4 * df_estacion['std_fg_dep_group'])
    )

    # Filtrar solo las observaciones malas
    df_malas = df_estacion[df_estacion['es_mala']].copy()

    if df_malas.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No hay observaciones malas para {statid} dentro de las secuencias >30 días")
        return fig, {'display': 'block'}, html.H4(f"Evolución Temporal - {statid} (Solo Observaciones Malas)")

    # OPTIMIZACIÓN: Limitar el número de puntos si hay demasiados registros
    if len(df_malas) > 10000:
        df_malas = df_malas.sort_values('DTG')
        sample_rate = max(1, len(df_malas) // 5000)
        df_malas = df_malas.iloc[::sample_rate].copy()

    # Crear columna combinada que incluya nivel
    df_malas['serie'] = df_malas['obname'] + ' - ' + df_malas['varname'] + ' - Nivel ' + df_malas['level'].astype(str)

    # Calcular stats promedio para la leyenda
    stats_promedio_por_serie = {}
    for serie in df_malas['serie'].unique():
        df_serie = df_malas[df_malas['serie'] == serie]
        if len(df_serie) > 0:
            mean_promedio = df_serie['mean_fg_dep_group'].mean()
            std_promedio = df_serie['std_fg_dep_group'].mean()
            stats_promedio_por_serie[serie] = {'mean': mean_promedio, 'std': std_promedio}
        else:
            stats_promedio_por_serie[serie] = {'mean': np.nan, 'std': np.nan}

    # Leyenda con valores promedio de ±4std+mean
    mapeo = {}
    for serie in df_malas['serie'].unique():
        vals = stats_promedio_por_serie.get(serie, {'std': np.nan, 'mean': np.nan})
        if not np.isnan(vals['std']) and not np.isnan(vals['mean']):
            upper_limit_promedio = vals['mean'] + 4 * vals['std']
            lower_limit_promedio = vals['mean'] - 4 * vals['std']
            label = f"{serie} [{lower_limit_promedio:.2f}, {upper_limit_promedio:.2f}]"
        else:
            label = f"{serie} (μ±4σ: N/A)"
        mapeo[serie] = label

    # Crear título con información del período
    if filtro_inicio and filtro_fin:
        titulo_grafico = f'Observaciones Malas - {statid} (Período: {filtro_inicio} a {filtro_fin})'
    elif filtro_inicio:
        titulo_grafico = f'Observaciones Malas - {statid} (Desde: {filtro_inicio})'
    elif filtro_fin:
        titulo_grafico = f'Observaciones Malas - {statid} (Hasta: {filtro_fin})'
    else:
        titulo_grafico = f'Observaciones Malas - {statid}'

    fig = go.Figure()

    # Todas las series con línea continua
    for serie in df_malas['serie'].unique():
        df_serie = df_malas[df_malas['serie'] == serie].sort_values('DTG')
        if df_serie.empty:
            continue

        label_actual = mapeo[serie]

        #Incluir información del umbral en el hover
        fig.add_trace(go.Scatter(
            x=df_serie['DTG'],
            y=df_serie['fg_dep'],
            mode='lines+markers',
            name=label_actual,
            marker=dict(size=5),
            line=dict(width=2),
            hovertemplate=(
                f"<b>{serie}</b><br>"
                "Fecha: %{x|%Y-%m-%d %H:%M}<br>"
                "fg_dep: %{y:.3f}<br>"
                "Umbral (±4σ): [%{customdata[0]:.3f}, %{customdata[1]:.3f}]<br>"
                "<extra></extra>"
            ),
            customdata=np.column_stack((
                df_serie['mean_fg_dep_group'] - 4 * df_serie['std_fg_dep_group'],
                df_serie['mean_fg_dep_group'] + 4 * df_serie['std_fg_dep_group']
            ))
        ))

    # Configurar layout con un solo eje Y
    layout_config = {
        'title': titulo_grafico,
        'xaxis': {'title': 'Fecha'},
        'yaxis': {
            'title': 'fg_dep',
            'side': 'left',
            'showgrid': True
        },
        'hovermode': 'closest',
        'legend': dict(
            font=dict(size=10),
            yanchor="top",
            y=0.99,
            xanchor="left",
            x=1.02,
            bgcolor='rgba(255,255,255,0.8)',
            bordercolor='black',
            borderwidth=1
        )
    }

    # Aplicar layout y comportamiento de la leyenda
    fig.update_layout(
        **layout_config,
        legend_itemclick="toggleothers",
        legend_itemdoubleclick="toggle"
    )

    titulo_html = html.H4(titulo_grafico, style={'color': '#2c3e50', 'marginBottom': '10px'})
    return fig, {'display': 'block'}, titulo_html


# ============================================================
# MAIN
# ============================================================

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=9045)
