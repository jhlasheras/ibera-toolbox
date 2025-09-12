import gridpp
import xarray as xr
import numpy as np
import pandas as pd

def gridpp_interp(ds, df, max_points=20, L=10_000, ratio=0.8, structure='Barnes',
                  var_bg='tp', x_bg='longitude', y_bg='latitude',
                  var_obs='p24h', x_obs='lon', y_obs='lat'):

    # Create a nice background field and define its grid
    field = ds[var_bg].values

    # Define Grid
    X = ds[x_bg]
    Y = ds[y_bg]
    
    if X.ndim == Y.ndim == 1:
        X, Y = np.meshgrid(X, Y)
        
    grid = gridpp.Grid(Y, X)
    
    # # Next, create some trustworthy observations
    points = gridpp.Points(df[y_obs].values, df[x_obs].values)
    obs = df[var_obs].values.flatten()
    pobs = gridpp.nearest(grid, points, field)
    # obs_to_background_variance_ratio = 0.2*np.ones(obs.shape[1])
    obs_to_background_variance_ratio = np.full(points.size(), ratio)
    
    # Run optimal interpolation with a Barnes structure function (10km e-folding distance)
    if structure == 'Barnes':
        structure = gridpp.BarnesStructure(L)
    elif structure == 'Toar':
        structure = gridpp.ToarStructure(L)
    
    output = gridpp.optimal_interpolation(grid, field, points, obs,
                                          obs_to_background_variance_ratio,
                                          pobs, structure, max_points)

    
    ds_out = xr.Dataset(
        data_vars={
            F'{var_bg}_gridpp': (ds[var_bg].dims, output)
        },
        coords={dim: ds[dim] for dim in ds[var_bg].dims},  # copia lon/lat
        attrs=ds.attrs
    )
    
    return ds_out