#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Dashboard for visualizing cumulative bad stations
"""

import pandas as pd
import numpy as np
from dash import Dash, dcc, html, Input, Output, State
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
import os

# ============================================================
# CONFIGURATION
# ============================================================

BASE_DATA_DIR = "/MASIVO/pnl/IBERA_DASHBOARDS/fg_dep_analysis"


#app = Dash(__name__)
app = Dash(
    __name__,
    requests_pathname_prefix="/suspicious_observations/",
)
server = app.server

app.title = "Bad Observations"

# ============================================================
# LAYOUT
# ============================================================

app.layout = html.Div([
    html.H1("Bad Observations - Analysis",
            style={'textAlign': 'center', 'color': '#2c3e50', 'marginBottom': 20}),

    # Controls
    html.Div([
        html.Div([
            html.Label("Experiment:", style={'fontWeight': 'bold'}),
            dcc.Input(id='experimento', type='text', placeholder='IBERA1, IBERA2, IBERA3',
                      value='IBERA1',
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '20%', 'padding': '6px'}),

        html.Div([
            html.Label("Start filter date:", style={'fontWeight': 'bold'}),
            dcc.Input(id='filtro-inicio', type='text', placeholder='YYYY-MM-DD',
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '20%', 'padding': '6px'}),

        html.Div([
            html.Label("End filter date:", style={'fontWeight': 'bold'}),
            dcc.Input(id='filtro-fin', type='text', placeholder='YYYY-MM-DD', 
                      style={'width': '100%', 'padding': '8px', 'marginTop': '5px'}),
        ], style={'width': '20%', 'padding': '6px'}),

        html.Div([
            html.Button('Load Data', id='load-btn', n_clicks=0,
                        style={'marginTop': '25px', 'padding': '10px 20px',
                               'backgroundColor': '#3498db', 'color': 'white',
                               'border': 'none', 'borderRadius': '5px', 'cursor': 'pointer'})
        ], style={'width': '20%', 'padding': '6px', 'display': 'flex', 'alignItems': 'center'}),
        
        html.Div([
            html.Button('Show All', id='show-all-btn', n_clicks=0,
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
# LOAD FUNCTIONS
# ============================================================

def load_data(experimento):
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


def load_fg_dep_detail(experimento):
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


def create_empty_map(experimento, message="No bad observations for the applied filters"):
    fig = go.Figure()
    fig.add_annotation(
        text=message,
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
        title=f"Bad Observations - {experimento}",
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
def update_dashboard(n_clicks_load, n_clicks_show_all, experimento, filtro_inicio, filtro_fin):
    from dash import callback_context
    ctx = callback_context

    if not ctx.triggered:
        # Initial load
        initial_fig = create_empty_map(experimento, "Select experiment and click 'Load Data'")
        info = html.Div([
            html.H4("Cumulative Database", style={'color': '#2c3e50'}),
            html.P("Select the experiment (IBERA1, IBERA2, IBERA3)")
        ])
        return initial_fig, html.Div(""), info

    # Load data for the selected experiment
    df_completo = load_data(experimento)

    if df_completo.empty:
        # Empty file or doesn't exist - create informative map
        data_file = os.path.join(BASE_DATA_DIR, experimento, "estaciones_malas_acumulativo.pkl")
        if os.path.exists(data_file):
            # File exists but is empty
            message = f"No bad observations for {experimento}. File exists but is empty."
            update_date = datetime.fromtimestamp(os.path.getmtime(data_file)).strftime('%Y-%m-%d %H:%M:%S')
            message += f"<br>Last update: {update_date}"
        else:
            # File doesn't exist
            message = f"Data file not found for {experimento}"
            message += "<br>Run first: python generar_estaciones_malas.py"

        fig_empty = create_empty_map(experimento, message)

        info = html.Div([
            html.H4("Database", style={'color': '#e74c3c'}),
            html.P(f"Experiment: {experimento}"),
            html.P("Status: No bad data identified")
        ])

        stats = html.Div([
            html.H4("Statistics", style={'color': '#f39c12'}),
            html.P("No bad observations registered"),
            html.P("All observations are within acceptable limits")
        ])

        return fig_empty, stats, info

    # Determine whether to show all or apply filters
    button_id = ctx.triggered[0]['prop_id'].split('.')[0]

    if button_id == 'show-all-btn' or n_clicks_load == 0:
        # Show all data
        df_filtrado = df_completo.copy()
        map_title = f"{experimento}"
        info_text = f"Complete data: {len(df_completo)} sequences"
        filter_applied = False
    else:
        # Apply date filters
        df_filtrado = df_completo.copy()
        filter_applied = False

        if filtro_inicio:
            try:
                filter_start_dt = pd.to_datetime(filtro_inicio)
                df_filtrado = df_filtrado[df_filtrado['fecha_inicio'] >= filter_start_dt]
                filter_applied = True
            except ValueError:
                error_div = html.Div("Invalid start date format. Use YYYY-MM-DD",
                                   style={'color': 'red'})
                return create_empty_map(experimento), error_div, html.Div("")

        if filtro_fin:
            try:
                filter_end_dt = pd.to_datetime(filtro_fin)
                df_filtrado = df_filtrado[df_filtrado['fecha_fin'] <= filter_end_dt]
                filter_applied = True
            except ValueError:
                error_div = html.Div("Invalid end date format. Use YYYY-MM-DD",
                                   style={'color': 'red'})
                return create_empty_map(experimento), error_div, html.Div("")

        if filter_applied:
            map_title = f"{experimento} ({filtro_inicio} to {filtro_fin})"
            info_text = f"Filtered data: {len(df_filtrado)} of {len(df_completo)} sequences"
        else:
            map_title = f"{experimento}"
            info_text = f"Complete data: {len(df_completo)} sequences"

    if df_filtrado.empty:
        # Filtered data is empty
        if filter_applied:
            message = f"No bad stations for {experimento} in the period {filtro_inicio} to {filtro_fin}"
        else:
            message = f"No bad stations for {experimento}"

        # Add temporal coverage information
        date_min = df_completo['fecha_inicio'].min() if not df_completo.empty else 'N/A'
        date_max = df_completo['fecha_fin'].max() if not df_completo.empty else 'N/A'
        message += f"<br>Available temporal coverage: {date_min} to {date_max}"

        fig_empty = create_empty_map(experimento, message)

        stats = html.Div([
            html.H4("No results", style={'color': '#f39c12'}),
            html.P("No bad stations with the applied filters"),
            html.P(f"Available period: {date_min} to {date_max}")
        ])

        info = html.Div([
            html.H4("Cumulative Database", style={'color': '#2c3e50'}),
            html.P(f"Experiment: {experimento}"),
            html.P(info_text),
            html.P(f"Temporal coverage: {date_min} to {date_max}")
        ])

        return fig_empty, stats, info

    # Create a dictionary with all periods per station, grouped by obname
    periods_per_station = {}
    for _, row in df_filtrado.iterrows():
        statid = row['statid']
        obname = row['obname']

        if statid not in periods_per_station:
            periods_per_station[statid] = {}

        if obname not in periods_per_station[statid]:
            periods_per_station[statid][obname] = []

        period_info = {
            'fecha_inicio': row['fecha_inicio'],
            'fecha_fin': row['fecha_fin'],
            'varname': row['varname'],
            'level': row['level'],
            'duracion_dias': row['duracion_dias'],
            'num_registros': row['num_registros']
        }
        periods_per_station[statid][obname].append(period_info)

    # Group by statid for the map (one point per statid)
    grouped = (
        df_filtrado.groupby(['statid', 'latitude', 'longitude'])
        .agg({
            'duracion_dias': 'sum',
            'num_registros': 'sum',
            'obname': lambda x: ', '.join(sorted(set(x)))  # Show all obnames
        })
        .reset_index()
    )
    # Avoid 0-day points disappearing
    grouped['duracion_dias_plot'] = grouped['duracion_dias'].apply(lambda x: x if x > 0 else 0.1)

    def format_popup(row):
        """Formats the information for the map popup showing ALL periods grouped by obname"""
        statid = row['statid']
        obnames = row['obname'].split(', ')

        if statid not in periods_per_station:
            return f"<b>ID: {statid}</b><br>No periods registered"

        # Build HTML for the popup
        popup_html = f"<b>ID: {statid}</b><br>"
        popup_html += f"<b>Observation types: {', '.join(obnames)}</b><br><br>"

        # For each obname, show its periods
        for obname in obnames:
            if obname in periods_per_station[statid]:
                periods = periods_per_station[statid][obname]
                # Sort periods by start date
                sorted_periods = sorted(periods, key=lambda x: x['fecha_inicio'])

                popup_html += f"<b>{obname}:</b><br>"

                # Build the list of periods for this obname
                periods_html = []
                for i, period in enumerate(sorted_periods, 1):
                    period_str = (
                        f"{i}. {period['fecha_inicio'].strftime('%Y-%m-%d')} to "
                        f"{period['fecha_fin'].strftime('%Y-%m-%d')} | "
                        f"Var: {period['varname']} | Level: {period['level']} | "
                        f"Duration: {period['duracion_dias']} days"
                    )
                    periods_html.append(period_str)

                if periods_html:
                    popup_html += "<br>".join(periods_html) + "<br><br>"
                else:
                    popup_html += "No periods registered<br><br>"

        popup_html += f"<b>Total duration:</b> {int(row.get('duracion_dias', 0))} days"

        return popup_html

    grouped["popup"] = grouped.apply(format_popup, axis=1)

    # Create map with scatter_map
    fig_mapa = px.scatter_map(
        grouped,
        lat='latitude',
        lon='longitude',
        hover_name='statid',
        hover_data={'popup': True},
        color='obname',  # Color by observation types
        size='duracion_dias_plot',
        size_max=25,
        title=map_title,
        zoom=2,
        height=700
    )

    fig_mapa.update_traces(
        hovertemplate="%{customdata[0]}<extra></extra>",
        marker=dict(sizemin=5)
    )

    # Configure map layout for scatter_map
    fig_mapa.update_layout(
        margin={"r": 0, "t": 50, "l": 0, "b": 0}
    )

    # Statistics
    total_stations = df_filtrado['statid'].nunique()
    total_sequences = len(df_filtrado)
    obs_types = df_filtrado['obname'].nunique()
    total_periods = sum(len(periods) for statid_data in periods_per_station.values()
                        for periods in statid_data.values())

    stats = html.Div([
        html.P(f"Total anomalous sequences: {total_sequences}"),
        html.P(f"Observations with anomalies: {total_stations}"),
        html.P(f"Observation types affected: {obs_types}"),
        html.P(f"Total anomalous periods: {total_periods}"),
        html.P(f"Period: {df_filtrado['fecha_inicio'].min().strftime('%Y-%m-%d')} to {df_filtrado['fecha_fin'].max().strftime('%Y-%m-%d')}")
    ])

    info = html.Div([
        html.H4("Cumulative Database", style={'color': '#2c3e50'}),
        html.P(f"Experiment: {experimento}"),
        html.P(f"Fixed parameters: 4×std | 30 days minimum"),
        html.P(info_text),
        html.P(f"Last update: {pd.to_datetime(df_completo['fecha_analisis'].iloc[-1]) if 'fecha_analisis' in df_completo.columns and not df_completo.empty else 'N/A'}")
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
def show_temporal_chart(click_data, experimento, filtro_inicio, filtro_fin):
    """Shows the temporal fg_dep chart when clicking on a map point. """

    if click_data is None:
        return go.Figure(), {'display': 'none'}, ""

    statid = click_data['points'][0]['hovertext']

    # Load detailed fg_dep data
    df_detalle = load_fg_dep_detail(experimento)
    if df_detalle.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No detailed fg_dep data for {statid}")
        return fig, {'display': 'block'}, html.H4(f"Temporal Evolution - {statid}")

    # Filter data for the selected station
    df_estacion = df_detalle[df_detalle['statid'] == statid].copy()
    if df_estacion.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No fg_dep data for {statid}")
        return fig, {'display': 'block'}, html.H4(f"Temporal Evolution - {statid}")

    # Apply global date filters (dashboard inputs)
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
        fig.update_layout(title=f"No fg_dep data for {statid} in the selected period")
        return fig, {'display': 'block'}, html.H4(f"Temporal Evolution - {statid}")

    # Load cumulative data to get >30 day sequences that appear in the popup
    df_acum = load_data(experimento)
    if df_acum.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No cumulative sequence information (>30 days) for {statid}")
        return fig, {'display': 'block'}, html.H4(f"Temporal Evolution - {statid}")

    # Filter the long periods (>30 days) of the selected station
    df_periodos = df_acum[(df_acum['statid'] == statid) & (df_acum['duracion_dias'] >= 30)].copy()

    if df_periodos.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No >30 day sequences for {statid}")
        return fig, {'display': 'block'}, html.H4(f"Temporal Evolution - {statid}")

    # Filter df_estacion ONLY in intervals corresponding to >30d periods
    masks = []
    for _, row in df_periodos.iterrows():
        start = row['fecha_inicio']
        end = row['fecha_fin']
        masks.append((df_estacion['DTG'] >= start) & (df_estacion['DTG'] <= end))

    if len(masks) == 0:
        fig = go.Figure()
        fig.update_layout(title=f"No data in >30 day periods for {statid}")
        return fig, {'display': 'block'}, html.H4(f"Temporal Evolution - {statid}")

    # Combine all masks with OR
    try:
        total_mask = np.logical_or.reduce(masks)
    except Exception:
        # Fallback in rare case
        total_mask = masks[0]
        for m in masks[1:]:
            total_mask = total_mask | m

    df_estacion = df_estacion[total_mask].copy()

    if df_estacion.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No observations in >30 day periods for {statid}")
        return fig, {'display': 'block'}, html.H4(f"Temporal Evolution - {statid}")

    # Filter only bad observations (outside ±4σ limits)
    df_estacion['es_mala'] = (
        (df_estacion['fg_dep'] > df_estacion['mean_fg_dep_group'] + 4 * df_estacion['std_fg_dep_group']) |
        (df_estacion['fg_dep'] < df_estacion['mean_fg_dep_group'] - 4 * df_estacion['std_fg_dep_group'])
    )

    # Filter only bad observations
    df_malas = df_estacion[df_estacion['es_mala']].copy()

    if df_malas.empty:
        fig = go.Figure()
        fig.update_layout(title=f"No bad observations for {statid} within >30 day sequences")
        return fig, {'display': 'block'}, html.H4(f"Temporal Evolution - {statid} (Only Bad Observations)")

    # OPTIMIZATION: Limit number of points if too many records
    if len(df_malas) > 10000:
        df_malas = df_malas.sort_values('DTG')
        sample_rate = max(1, len(df_malas) // 5000)
        df_malas = df_malas.iloc[::sample_rate].copy()

    # Create combined column that includes level
    df_malas['serie'] = df_malas['obname'] + ' - ' + df_malas['varname'] + ' - Level ' + df_malas['level'].astype(str)

    # Calculate average stats for the legend
    avg_stats_per_series = {}
    for serie in df_malas['serie'].unique():
        df_serie = df_malas[df_malas['serie'] == serie]
        if len(df_serie) > 0:
            mean_avg = df_serie['mean_fg_dep_group'].mean()
            std_avg = df_serie['std_fg_dep_group'].mean()
            avg_stats_per_series[serie] = {'mean': mean_avg, 'std': std_avg}
        else:
            avg_stats_per_series[serie] = {'mean': np.nan, 'std': np.nan}

    # Legend with average ±4std+mean values
    mapping = {}
    for serie in df_malas['serie'].unique():
        vals = avg_stats_per_series.get(serie, {'std': np.nan, 'mean': np.nan})
        if not np.isnan(vals['std']) and not np.isnan(vals['mean']):
            upper_limit_avg = vals['mean'] + 4 * vals['std']
            lower_limit_avg = vals['mean'] - 4 * vals['std']
            label = f"{serie} [{lower_limit_avg:.2f}, {upper_limit_avg:.2f}]"
        else:
            label = f"{serie} (μ±4σ: N/A)"
        mapping[serie] = label

    # Create title with period information
    if filtro_inicio and filtro_fin:
        chart_title = f'Bad Observations - {statid} (Period: {filtro_inicio} to {filtro_fin})'
    elif filtro_inicio:
        chart_title = f'Bad Observations - {statid} (From: {filtro_inicio})'
    elif filtro_fin:
        chart_title = f'Bad Observations - {statid} (Until: {filtro_fin})'
    else:
        chart_title = f'Bad Observations - {statid}'

    fig = go.Figure()

    # All series with continuous line
    for serie in df_malas['serie'].unique():
        df_serie = df_malas[df_malas['serie'] == serie].sort_values('DTG')
        if df_serie.empty:
            continue

        current_label = mapping[serie]

        # Include threshold information in the hover
        fig.add_trace(go.Scatter(
            x=df_serie['DTG'],
            y=df_serie['fg_dep'],
            mode='lines+markers',
            name=current_label,
            marker=dict(size=5),
            line=dict(width=2),
            hovertemplate=(
                f"<b>{serie}</b><br>"
                "Date: %{x|%Y-%m-%d %H:%M}<br>"
                "fg_dep: %{y:.3f}<br>"
                "Threshold (±4σ): [%{customdata[0]:.3f}, %{customdata[1]:.3f}]<br>"
                "<extra></extra>"
            ),
            customdata=np.column_stack((
                df_serie['mean_fg_dep_group'] - 4 * df_serie['std_fg_dep_group'],
                df_serie['mean_fg_dep_group'] + 4 * df_serie['std_fg_dep_group']
            ))
        ))

    # Configure layout with a single Y-axis
    layout_config = {
        'title': chart_title,
        'xaxis': {'title': 'Date'},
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

    # Apply layout and legend behavior
    fig.update_layout(
        **layout_config,
        legend_itemclick="toggleothers",
        legend_itemdoubleclick="toggle"
    )

    title_html = html.H4(chart_title, style={'color': '#2c3e50', 'marginBottom': '10px'})
    return fig, {'display': 'block'}, title_html


# ============================================================
# MAIN
# ============================================================

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=9011)  #8020)
