
# %%

import numpy as np
from sklearn.model_selection import GridSearchCV
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
from sklearn.linear_model import Ridge

from pykrige.rk import Krige
from pykrige.ok import OrdinaryKriging

import xarray as xr
from glob import glob
from datetime import datetime, timedelta

import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature
import pandas as pd

import gstools as gs
from pyproj import Transformer
import rasterio
from rasterio.transform import from_origin
import rioxarray 
import geopandas as gpd
from shapely.geometry import Point
from sklearn.metrics import mean_squared_error, mean_absolute_error



import sys
sys.path.append('/home/esp9013/GIT/ibera/')

from src.plotting.visualization import create_figure_and_axes, create_colormap_from_json

cmap, norm = create_colormap_from_json('/home/esp9013/GIT/colormaps_antonio.json', 'aplicaciones') #'pcp_accum_ecmwf')


# %%

def load_observations(date_obs, bbdd):
    """ Load for a given date_obs (datetime) the stations of the selected Data bases"""

    valid_bbdd = ['BNDC', 'SIAR', 'BDAUT', 'IPMA', 'SNIRH', 'SEMA', 'arraFrance']
    df_all = pd.DataFrame()

    if type(bbdd) == str:
        bbdd = [bbdd]
        
    for i in bbdd:
        if i not in valid_bbdd:
            print(F"Alert!!  {i} not a valid DataBase")
            continue

        file = F'/ec/res4/hpcperm/esp9013/IBERA_Land/summary/{i}/data_pcp24h_{i}.nc'
        ds = xr.open_dataset(file)
        ds = ds.sel(time=F"{date_obs.strftime('%Y-%m-%d')}")

        # Create DataFrame
        df = pd.DataFrame({
            "id": ds["stations"].astype(str).values,   # etiquetas de estación
            "lon": ds["lon"].values.astype(float),     # coords por estación
            "lat": ds["lat"].values.astype(float),
            "alt": ds["alt"].values.astype(float),
            "p24h": ds['pcp24h'].values.flatten().astype(float),
        })

        # Basic tidy-up
        df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=["lon", "lat", "p24h"]).copy()
        df = df[df["p24h"] >= 0]  # precip no negativa

        # If several stations in same lon lat make mean
        df = df.groupby(["lon","lat"], as_index=False).agg({"id":"first","alt":"mean","p24h":"mean"})

        df['bbdd'] = i
        df_all = pd.concat([df_all, df]).reset_index(drop=True)

    return df_all

# %%

def transform_to_meters(df, crs_in=4326, crs_out=3035):
    to_laea = Transformer.from_crs(crs_in, crs_out, always_xy=True)
    x, y = to_laea.transform(df["lon"].values, df["lat"].values)
    df["x"], df["y"] = x, y

    return df

def normalize_pcp(df):
    # transform to normalize distribution
    df["ytrans"] = np.sqrt(df["p24h"].clip(lower=0))
    return df


def adjust_gstools_variogram(df, n_bins=20, model_type='exponential', plot_variogram=False):
    """ Use GS Tools to adjust the variogram. model parameters
      can be used to initialize pyKrige"""
    
    coords = np.vstack([df["x"].values, df["y"].values]).T
    # aprox maximal distance from the bounding box:
    maxdist = np.hypot(coords[:,0].max()-coords[:,0].min(),
                    coords[:,1].max()-coords[:,1].min())
    bin_edges = np.linspace(0, 0.5*maxdist, n_bins)  

    bin_center, gamma = gs.vario_estimate((df["x"].values, df["y"].values), df["ytrans"].values, bin_edges=bin_edges)
    # Ajust the model (try Exponential/Spherical/Matern). Activate nugget.
    if model_type == 'exponential':
        model = gs.Exponential(dim=2)
    model.fit_variogram(bin_center, gamma, nugget=True)

    print(model)  # to see sill, range, nugget

    if plot_variogram == True:
        plot_variogram(bin_center, gamma)

    return model


def plot_variogram(bin_center, gamma):
    plt.plot(bin_center/1000, gamma, "o-")  # eje en km
    plt.xlabel("Distancie (km)")
    plt.ylabel("Semivariance")
    plt.show()


def define_interpolation_grid(df, res=5_000, pad=20_000):
    Xmin, Xmax = df["x"].min(), df["x"].max()
    Ymin, Ymax = df["y"].min(), df["y"].max()

    Xmin -= pad; Xmax += pad
    Ymin -= pad; Ymax += pad

    grid_x = np.arange(Xmin, Xmax + res, res)
    grid_y = np.arange(Ymin, Ymax + res, res)

    return grid_x, grid_y

def make_OrdinaryKrigging_pcp(df, variogram_model="exponential",
                              sill=6.0, range=180_000, nugget=0.2, n_points=75):

    variogram_model = variogram_model  # o "spherical" / "gaussian"
    variogram_parameters = {
        "sill":   sill,
        "range":  range, # float(model.len_scale / 5),  # para exponencial: si no cuadra, prueba 3*len_scale
        "nugget": nugget  #float(model.nugget),
    }

    df = normalize_pcp( transform_to_meters(df) )
    
    # Make Ordinary Krigging
    OK = OrdinaryKriging(
        df["x"].values, df["y"].values, df["ytrans"].values,
        variogram_model=variogram_model,
        variogram_parameters=variogram_parameters,
        nlags=12,
        exact_values=True,
        enable_plotting=False,
    )

    grid_x, grid_y = define_interpolation_grid(df)

    # Interpolate to Grid
    zhat, zvar = OK.execute(
        "grid",
        grid_x,
        grid_y,
        n_closest_points=n_points,
        backend="loop"  
    )

    # Invert transformation
    p24h_grid = (zhat.clip(min=0))**2
    #p24h_grid = np.maximum(zhat**2 + zvar, 0.0)

    # Create DataSet
    da = xr.DataArray(
        p24h_grid,
        dims=("y","x"),
        coords={"x": grid_x, "y": grid_y},
        name="p24h_mm"
    )
    da = da.rio.write_crs("EPSG:3035")

    # Reproject to lat/lon WGS84
    da_ll = da.rio.reproject("EPSG:4326")

    return da, da_ll


def validate_krig(df_krig, df_val=None, da=None, ktype="ordinary",
                  variogram_model="exponential",
                  sill=6.0, range=180_000, nugget=0.2, n_points=75):
    
    if da is None:
        if ktype == "ordinary":
            da, da_ll = make_OrdinaryKrigging_pcp(df_krig, variogram_model=variogram_model,
                                    sill=sill, range=range, nugget=nugget, n_points=n_points)
        elif ktype == "regresion":
            da, da_ll = make_RegressionKrigging_pcp(df_krig, variogram_model=variogram_model,
                                    sill=sill, range=range, nugget=nugget, n_points=n_points)    
    else:
        if da.rio.crs != 3035:
            da = da.rio.reproject("EPSG:3035")
        da_ll = da.rio.reproject("EPSG:4326")        
        

    if df_val is None:
        df_val = df_krig.copy()

    df_val = normalize_pcp( transform_to_meters(df_val, crs_out=da.rio.crs) )

    # Interp field to stations (x,y en 3035)
    da_interp = da.interp(
        x=("points", df_val["x"].values),
        y=("points", df_val["y"].values),
        method="linear"
    )
    
    # Observed and predicted values
    pred_pts = da_interp.values
    obs_pts  = df_val["p24h"].values
    
    mask = np.isfinite(pred_pts) & np.isfinite(obs_pts)
    
    # Calculate metrics
    rmse = mean_squared_error(obs_pts[mask], pred_pts[mask])
    mae  = mean_absolute_error(obs_pts[mask], pred_pts[mask])
    r2   = r2_score(obs_pts[mask], pred_pts[mask])

    print(F"nugget = {nugget}   range = {range}")
    print(f"Kriging vs obs in stations: RMSE={rmse:.2f}, MAE={mae:.2f}, R2={r2:.3f}")

    return da_ll


def get_dem_iberia(factor=None):

    dem_path = '/ec/res4/hpcperm/esp9013/DEM/iberia_90m_iberia.tif'
    da = rioxarray.open_rasterio(dem_path).squeeze("band", drop=True)
    if factor is not None: 
        da = da.coarsen(x=factor).mean().coarsen(y=factor).mean()

    return da

def get_dem_at_stations(df, da):

    # DEM in stations (bilinear interp in lon/lat) 
    if not np.all(np.diff(da.x.values) > 0): da = da.sortby("x")
    if not np.all(np.diff(da.y.values) > 0): da = da.sortby("y")

    elev_pt = da.interp(
        x=("points", df["lon"].values),
        y=("points", df["lat"].values),
        method="linear"
    ).values  # (n_estaciones,)

    # Cleaning and standarization
    mask = (np.isfinite(elev_pt) & np.isfinite(df["ytrans"].values) ).flatten()
    x_m = df.loc[mask, "x"].values
    y_m = df.loc[mask, "y"].values
    z_m = df.loc[mask, "ytrans"].values
    e_m = elev_pt.flatten()[mask]

    emean, estd = e_m.mean(), e_m.std()
    Ept = (e_m - emean) / (estd if estd>0 else 1.0)

    # Regression (trend) 
    reg = Ridge(alpha=0.0)  # sube alpha si hay multicolinealidad / ruido
    reg.fit(Ept.reshape(-1,1), z_m)
    trend_pts = reg.predict(Ept.reshape(-1,1))

    # Residuals to Krig
    resid = z_m - trend_pts

    return reg, resid, x_m, y_m, emean, estd



def get_dem_at_grid(df, da, emean, estd):
    """ Get DEM values at Krigging grid.
    df: DataFrame with observations. Grid is generated from them.
    da: DataArray with DEM 
    Egrid: DEM values at Krigging grid """

    grid_x, grid_y = define_interpolation_grid(df)

    GX, GY = np.meshgrid(grid_x, grid_y)
    to_ll = Transformer.from_crs(3035, 4326, always_xy=True)
    lon2d, lat2d = to_ll.transform(GX, GY)

    elev_grid = da.interp(
        x=("points", lon2d.ravel()),
        y=("points", lat2d.ravel()),
        method="linear"
    ).values.reshape(GX.shape)

    Egrid = (elev_grid - emean) / (estd if estd>0 else 1.0) 

    return Egrid



def make_RegressionKrigging_pcp(df, da=None, variogram_model="exponential",
                              sill=6.0, range=180_000, nugget=0.2, n_points=75):

    variogram_model = variogram_model  # o "spherical" / "gaussian"
    variogram_parameters = {
        "sill":   sill,
        "range":  range, # float(model.len_scale / 5)
        "nugget": nugget  #float(model.nugget),
    }
    df = normalize_pcp( transform_to_meters(df) )

    if da == None:
        print('Loading DEM... 10X resolution reduction')
        da = get_dem_iberia(factor=10)

    # Get DEM at Sataions and calculate regression, tendency and residuals
    reg, resid, x_m, y_m, emean, estd = get_dem_at_stations(df, da)
    Egrid = get_dem_at_grid(df, da, emean, estd)
    
    # Make Ordinary Krigging of residuals
    OK = OrdinaryKriging(
        x_m, y_m, resid,
        variogram_model=variogram_model,
        variogram_parameters=variogram_parameters,
        nlags=12,
        exact_values=True,
        enable_plotting=False,
    )

    # Generate Interpolation grid from observations
    grid_x, grid_y = define_interpolation_grid(df)

    # Interpolate to Grid
    zhat, zvar = OK.execute(
        "grid",
        grid_x,
        grid_y,
        n_closest_points=n_points,
        backend="loop"  
    )

    assert zhat.shape == Egrid.shape == (len(grid_y), len(grid_x))

    # If no DEM at cell (Egrid NaN), use only resid krig
    mask_valid = np.isfinite(Egrid)
    trend_grid = np.empty_like(Egrid, dtype=float)
    trend_grid[:] = np.nan
    trend_grid[mask_valid] = reg.predict(Egrid[mask_valid].reshape(-1,1)).reshape(-1)

    # Reconstruct and transform with DEM correction
    yhat_grid = trend_grid + zhat

    # E[p] ≈ E[y^2] = (E[y])^2 + Var(y)   con y = sqrt(p)
    p24h_grid = yhat_grid**2 + zvar

    # Create DataSet
    da = xr.DataArray(
        p24h_grid,
        dims=("y","x"),
        coords={"x": grid_x, "y": grid_y},
        name="p24h_mm"
    )
    da = da.rio.write_crs("EPSG:3035")

    # Reproject to lat/lon WGS84
    da_ll = da.rio.reproject("EPSG:4326")
    da_ll.rio.write_crs("EPSG:4326", inplace=True)

    return da, da_ll


def mask_country(da, countries=('Spain', 'Portugal')):
    shp_file = "/perm/esp9013/shapefiles/world-administrative-boundaries/world-administrative-boundaries.shp"

    gdf = gpd.read_file(shp_file)
    # Filtrar los países de interés
    subset = gdf[gdf["name"].isin(countries)]

    # Reproyectar al CRS del raster si es necesario
    if subset.crs != da.rio.crs:
        subset = subset.to_crs(da.rio.crs)

    # Combinar en una única geometría
    geom_union = subset.unary_union

    # Clip al área combinada
    da_masked = da.rio.clip([geom_union], subset.crs, drop=False)

    # # o bien crea máscara booleana en una línea:
    # mask = da.rio.clip(spain.geometry, spain.crs, drop=False).isnull()
    # # dentro de España: ~mask
    # da_masked = da.where(~mask)

    return da_masked




def mask_country_df(df, countries=("Spain", "Portugal"), df_crs=4326,
                    x_col="lon", y_col="lat"):
    """
    Filter a DataFrame of point locations, keeping only those within the
    specified countries.

    Parameters
    ----------
    df : pandas.DataFrame
        Must contain columns with coordinates (x_col, y_col).
    countries : tuple of str
        Names of the countries to keep (must match the 'name' field in the shapefile).
    df_crs : int or str
        EPSG code of the coordinate system of the DataFrame (e.g., 4326 for lon/lat).
    x_col, y_col : str
        Column names for coordinates in the DataFrame.

    Returns
    -------
    pandas.DataFrame
        Filtered DataFrame with the same columns as the original.
    """
    shp_file = "/perm/esp9013/shapefiles/world-administrative-boundaries/world-administrative-boundaries.shp"
    world = gpd.read_file(shp_file)

    # Select countries of interest
    subset = world[world["name"].isin(countries)]

    # Convert df into a GeoDataFrame
    gdf_pts = gpd.GeoDataFrame(
        df.copy(),
        geometry=[Point(xy) for xy in zip(df[x_col], df[y_col])],
        crs=df_crs
    )

    # Ensure both have the same CRS
    if subset.crs != gdf_pts.crs:
        subset = subset.to_crs(gdf_pts.crs)

    # Keep only points within the selected countries
    mask = gdf_pts.within(subset.unary_union)
    return df.loc[mask.values].copy()
