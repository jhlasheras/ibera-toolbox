from dash import Dash, dcc, html, Input, Output, State, ctx
import plotly.express as px
import pandas as pd
import numpy as np


df_portugal = pd.read_csv('../obsmon_ccma_AIBC_mc90_iasi_conv')

# 1️⃣ Asegúrate de que fg_depar no tiene NaNs
df_valid = df_portugal.dropna(subset=['fg_depar'])

# 2️⃣ Calcular BIAS, RMSE y MAE por statid y varno
grouped_stats = df_valid.groupby(['statid', 'varno'])['fg_depar'].agg(
    count='count',
    bias='mean',
    rmse=lambda x: np.sqrt(np.mean(x**2)),
    mae=lambda x: np.mean(np.abs(x))
).reset_index()

# 3️⃣ Obtener coordenadas únicas por estación
station_coords = df_portugal.groupby('statid')[['lat_deg', 'lon_deg']].first().reset_index()

# 4️⃣ Unir coordenadas con estadísticas
grouped_stats_with_coords = grouped_stats.merge(station_coords, on='statid', how='left')

# Umbrales por variable (varno)
thresholds = {
    39: (1.0, 3.0),   # T2m
    58: (0.1, 0.2),   # RH
    1: (999, 999)     # Z no se resalta
}

# Asignar símbolos según RMSE
def classify_point(row):
    t1, t2 = thresholds.get(row['varno'], (None, None))
    if t2 is not None and row['rmse'] > t2:
        return 'star'
    elif t1 is not None and row['rmse'] > t1:
        return 'triangle-up'
    else:
        return 'circle'

grouped_stats_with_coords['symbol'] = grouped_stats_with_coords.apply(classify_point, axis=1)


# === Prepara los datos (ya los tienes listos) ===

# Combinar date y time en datetime
df_portugal['datetime'] = pd.to_datetime(
    df_portugal['date'].astype(str) + df_portugal['time'].astype(str).str.zfill(6),
    format='%Y%m%d%H%M%S'
)

# Diccionario de nombres de variable
var_labels = {1: 'Geopotential (Z)', 39: '2m Temperature (T2m)', 58: '2m Relative Humidity (RH)'}
df_portugal['varname'] = df_portugal['varno'].map(var_labels)
grouped_stats_with_coords['varname'] = grouped_stats_with_coords['varno'].map(var_labels)

# === Crear la app Dash ===
app = Dash(__name__)

app.layout = html.Div([
    html.H2("Observations Dashboard - Portugal", style={'textAlign': 'center'}),

    html.Div([
        html.Label("Select Variable:"),
        dcc.Dropdown(
            id='varname-dropdown',
            options=[{"label": name, "value": name} for name in var_labels.values()],
            value=list(var_labels.values())[0],
            style={'width': '100%'}
        ),
        html.Button("Show Mean", id='mean-button', n_clicks=0, style={'marginTop': '10px'})
    ], style={'width': '100%', 'marginBottom': '10px'}),

    html.Div([

        html.Div([
            dcc.Graph(id='map-plot', style={'height': '600px'})
        ], style={'width': '30%'}),

        html.Div([
            html.Label("Station selected:"),
            html.Div(id='selected-station-label', style={'marginBottom': '10px'}),
            dcc.Graph(id='timeseries-plot', style={'height': '560px'}, config={'scrollZoom': True})
        ], style={'width': '70%'})

    ], style={'display': 'flex'})
])

# === CALLBACK 1: actualizar mapa ===
@app.callback(
    Output('map-plot', 'figure'),
    Input('varname-dropdown', 'value')
)
def update_map(varname):
    df = grouped_stats_with_coords[grouped_stats_with_coords['varname'] == varname]
    fig = px.scatter_geo(
        df,
        lat='lat_deg',
        lon='lon_deg',
        color='rmse',
        symbol='symbol',
        hover_name='statid',
        hover_data={'bias': True, 'mae': True},
        color_continuous_scale='YlOrRd',
        projection='natural earth',
        title=f"RMSE by Station - {varname}"
    )
    fig.update_geos(
        lataxis_range=[36, 43],
        lonaxis_range=[-10.5, -5.5],
        showland=True,
        resolution=50,
        landcolor="lightgray",
        coastlinecolor="black",
        showcoastlines=True
    )
    fig.update_traces(showlegend=False)
    return fig

# === CALLBACK 2: actualizar serie temporal al hacer clic o al pulsar "mean" ===
@app.callback(
    Output('timeseries-plot', 'figure'),
    Output('selected-station-label', 'children'),
    Input('map-plot', 'clickData'),
    Input('varname-dropdown', 'value'),
    Input('mean-button', 'n_clicks')
)
def update_timeseries(clickData, varname, n_clicks):
    df = df_portugal[df_portugal['varname'] == varname]

    # Si se ha pulsado el botón o no hay click en mapa
    triggered_id = ctx.triggered_id
    if triggered_id == 'mean-button' or not clickData or 'points' not in clickData:
        df_stat = df.groupby('datetime')['fg_depar'].mean().reset_index()
        title = f"Mean FG Departure - {varname}"
        label = "mean"
    else:
        statid = clickData['points'][0]['hovertext']
        df_stat = df[df['statid'] == statid]
        title = f"FG Departure - Station {statid} ({varname})"
        label = statid

    fig = px.line(df_stat, x='datetime', y='fg_depar', title=title)
    fig.update_layout(xaxis_title='Datetime', yaxis_title='FG Departure', dragmode='zoom')

    return fig, label


# === Ejecutar la app ===
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=8050)
