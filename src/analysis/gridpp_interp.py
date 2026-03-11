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
        xdim = 1
        X, Y = np.meshgrid(X, Y)
    else:
        xdim = 2
        X = X.values
        Y = Y.values
        
    grid = gridpp.Grid(Y, X)
    
    # create some trustworthy observations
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

    if xdim==1:
        ds_out = xr.Dataset(
            data_vars={
                F'{var_bg}': (ds[var_bg].dims, output)
            },
            coords={dim: ds[dim] for dim in ds[var_bg].dims},  # copia lon/lat
            attrs=ds.attrs
        )

    else:
        coords = {
            **{dim: ds[dim] for dim in ds[var_bg].dims},
            "longitude": (("y", "x"), ds[x_bg].values),
            "latitude":  (("y", "x"), ds[y_bg].values),
        }

        if "time" in ds:
            coords["time"] = ds["time"]
        if "step" in ds:
            coords["step"] = ds["step"]
        if "valid_time" in ds:
            coords["valid_time"] = ds["valid_time"]

        ds_out = xr.Dataset(
            data_vars={f"{var_bg}": (ds[var_bg].dims, output)},
            coords=coords,
            attrs=ds.attrs,
        )
    
    return ds_out