import os
import pandas as pd
import numpy as np
import xarray as xr

from dash import Dash, dcc, html, Input, Output, State, callback_context
from dash.exceptions import PreventUpdate
import plotly.express as px
import plotly.graph_objects as go

from src.utils.utils import read_json
from src.plotting.visualization import load_n_hex_colors


# Initialization
VARS_REANALYSIS = {
    "IBERA_Land": ["pcp24h", "Tx24h", "Tn24h"],
    "IBERA": ["T2m", "ws10m", "rh2m", "pcp6h", "mslp"]
}
CONFIG_OBS = read_json("config/config_obs.json")
PATH_NC = CONFIG_OBS["path"]["nc"]
FILEFORMAT = "data_{}_{}.nc"
LIMITS_VARS = {"pcp24h": (0, 40), "Tx24h": (20, 45), "Tn24h": (-5, 20)}
LIMITS_VARS = None
PALETTES_VARS = {
    "pcp24h": load_n_hex_colors("dense"),
    "Tx24h": "Reds",
    "Tn24h": "Blues_r",
    "T2m": "RdBu_r",
    "ws10m": "Greens",
    "rh2m": "Blues",
    "pcp6h": load_n_hex_colors("dense"),
    "mslp": "BuGn_r"
}
VARS_DESCR = {
    "pcp24h": "Total precipitation in 24 h",
    "Tx24h": "Maximum temperature in 24 h",
    "Tn24h": "Minimum temperature in 24 h",
    "T2m": "Air temperature at 2 m",
    "ws10m": "Wind speed at 10 m",
    "rh2m": "Relative humidity at 2 m",
    "pcp6h": "Accumulated precipitation in 6 h",
    "mslp": "Mean sea level pressure"
}
VARS_UNITS = {
    "pcp24h": "mm",
    "Tx24h": "ºC",
    "Tn24h": "ºC",
    "T2m": "ºC",
    "ws10m": "m/s",
    "rh2m": "%",
    "pcp6h": "mm",
    "mslp": "hPa"
}
BBDD = list(CONFIG_OBS["BBDD"].keys())
VARS = list(VARS_DESCR.keys())


def check_file_exists(
    db, var, path_nc=PATH_NC, vars_dict=VARS_REANALYSIS, fileformat=FILEFORMAT
):
    if var in vars_dict["IBERA_Land"]:
        reanalysis = "IBERA_Land"
    else:
        reanalysis = "IBERA"
    path_to_find = path_nc.replace("@subreanalysis@", reanalysis).replace("@bbdd@", db)
    filename = fileformat.format(var, db)
    file_complete = os.path.join(path_to_find, filename)
    if os.path.exists(file_complete):
        return True, file_complete
    else:
        return False, file_complete


# DASHBOARD STYLE
app = Dash(__name__, requests_pathname_prefix="/observations_dashboard/")
server = app.server  # to use with gunicorn

app.layout = html.Div([
    html.H2(
        "Observations Dashboard v.0.2 - IBERA Reanalysis",
        style={'textAlign': 'center'}
    ),

    html.Div([

        html.Div([
            html.Label(
                "Select Database:",
                style={'display': 'block', 'marginBottom': '10px'}
            ),
            dcc.Dropdown(
                id='db-dropdown',
                options=[{"label": db, "value": db} for db in BBDD],
                value=BBDD[0]
            )
        ], style={'width': '30%', 'margin-right': '10px'}),

        html.Div([
            html.Label(
                "Select Variable:",
                style={'display': 'block', 'marginBottom': '10px'}
            ),
            dcc.Dropdown(
                id='var-dropdown',
                options=[{"label": var, "value": var} for var in VARS],
                value=VARS[0]
            )
        ], style={'width': '30%', 'margin-right': '10px'}),

        html.Div([
            html.Label("Select Dates:"),
            html.Div([
                html.Div([
                    html.Label("DTG ini: "),
                    dcc.DatePickerSingle(
                        id='date-picker-ini',
                        display_format='YYYYMMDDHH',
                        date=None
                    )
                ], style={'flex': '1', 'margin-right': '10px'}),
                html.Div([
                    html.Label("DTG end: "),
                    dcc.DatePickerSingle(
                        id='date-picker-end',
                        display_format='YYYYMMDDHH',
                        date=None
                    )
                ], style={'flex': '1'})
            ], style={'display': 'flex', 'margin-top': '10px'})
        ], style={'width': '30%'})
        
    ], style={'display': 'flex', 'marginBottom': '10px'}),

    html.Div([

        html.Div([
            dcc.Loading(
                id="loading-map",
                type="default",
                children=dcc.Graph(id='map-plot', style={'height': '600px'}),
                fullscreen=False
            )
        ], style={'width': '40%'}),

        html.Div([
            dcc.Loading(
                id="loading-timeseries",
                type="default",
                children=dcc.Graph(
                    id='timeseries-plot',
                    style={'height': '560px'},
                    config={'scrollZoom': True}
                )
            )
        ], style={'width': '60%'})

    ], style={'display': 'flex'}),

    html.Div([
        dcc.Store(id='valid-selection', data=True)
    ])
])

# CALLBACKS
# reset if db | var changes
@app.callback(
    Output("valid-selection", "data"),
    Output("date-picker-ini", "date"),
    Output("date-picker-end", "date"),
    Output('map-plot', 'clickData'),
    Input("db-dropdown", "value"),
    Input('var-dropdown', 'value')
)
def reset(db, var):
    check_bool, _ = check_file_exists(db, var)
    if check_bool:
        return True, None, None, None
    else:
        return False, None, None, None

# scatter map
@app.callback(
    Output('map-plot', 'figure'),
    Input('db-dropdown', 'value'),
    Input('var-dropdown', 'value'),
    Input("date-picker-ini", "date"),
    Input("date-picker-end", "date"),
    State("valid-selection", "data")
)
def update_map(
        db, var, date_ini, date_end, ready, limits=LIMITS_VARS, 
        vars_descr=VARS_DESCR, vars_units=VARS_UNITS, palette=PALETTES_VARS
    ):
    ctx = callback_context
    if not ready:
        return go.Figure()
    _, filename = check_file_exists(db, var)
    ds = xr.open_dataset(filename)
    ds = ds.set_coords(["lat", "lon"])
    if date_ini and date_end and date_end > date_ini:
        ini = pd.to_datetime(date_ini)
        end = pd.to_datetime(date_end)
        data_period = ds[var].sel(time=slice(ini, end))
        data = data_period.mean(dim='time', skipna=True)
        date_pick_ini = pd.to_datetime(data_period['time'].values[0])
        date_pick_end = pd.to_datetime(data_period['time'].values[-1])
        add_title = (
            f"Mean values from {date_pick_ini.strftime('%Y%m%d%H')} to "
            f"{date_pick_end.strftime('%Y%m%d%H')}"
        )
    elif date_ini:
        date = pd.to_datetime(date_ini)
        data = ds[var].sel(time=date, method="nearest")
        date_pick = pd.to_datetime(data['time'].values.item())
        add_title = f"Valid on {date_pick.strftime('%Y%m%d at %H UTC')}"
    else:
        data = ds[var].mean(dim='time', skipna=True)
        add_title = "mean values"

    df = data.to_dataframe(name="value").reset_index()
    ds.close()
    if vars_units[var] == "ºC":
        df["value"] = df["value"] - 273.15
    elif vars_units[var] == "hPa":
        df["value"] = df["value"] * 0.01
    df.dropna(subset=['value'], inplace=True)
    if limits is None:
        limits = {}
        limits[var] = tuple(np.percentile(df["value"].values, (5, 95)))
    fig = px.scatter_geo(
        df,
        lat='lat',
        lon='lon',
        color='value',
        range_color=limits[var],
        color_continuous_scale=palette[var],
        hover_name='stations',
        projection='natural earth',
        title=f"{vars_descr[var]} by station<br>{add_title}"
    )
    fig.update_geos(
        lataxis_range=[25.5, 47.5],
        lonaxis_range=[-22., 9.0],
        showland=True,
        resolution=50,
        landcolor="lightgray",
        coastlinecolor="black",
        showcoastlines=True
    )
    fig.update_coloraxes(
        colorbar_title=f"{var} [{vars_units[var]}]"
    )
    return fig

# timeseries
@app.callback(
    Output('timeseries-plot', 'figure'),
    Input('map-plot', 'clickData'),
    Input('db-dropdown', 'value'),
    Input('var-dropdown', 'value'),
    Input("date-picker-ini", "date"),
    Input("date-picker-end", "date"),
    State("valid-selection", "data")
)
def update_timeseries(
        clickData, db, var, date_ini, date_end, ready, vars_descr=VARS_DESCR,
        vars_units=VARS_UNITS
    ):
    ctx = callback_context
    if not ready:
        return go.Figure()
    try:
        station = clickData['points'][0]['hovertext']
    except TypeError:
        return go.Figure()
    _, filename = check_file_exists(db, var)
    ds = xr.open_dataset(filename)
    if date_ini and date_end and date_end > date_ini:
        ini = pd.to_datetime(date_ini)
        end = pd.to_datetime(date_end)
        ds_select = ds[var].sel(stations=station, time=slice(ini, end))
    elif date_ini:
        ini = pd.to_datetime(date_ini)
        ds_select = ds[var].sel(stations=station, time=slice(ini, None))
    else:
        ds_select = ds[var].sel(stations=station)
    df = ds_select.to_dataframe(name=var).reset_index().dropna()
    ds.close()
    if vars_units[var] == "ºC":
        df[var] = df[var] - 273.15
    elif vars_units[var] == "hPa":
        df[var] = df[var] * 0.01
    fig = px.line(
        df,
        x='time',
        y=var,
        title=f"{vars_descr[var]} time series<br>Station: {station}",
        labels={"time": "Date UTC", var: f"{var} [{vars_units[var]}]"}
    )
    return fig


# === Run app ===
if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=8051)

