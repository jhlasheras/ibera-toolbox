import hashlib

import gridpp
import numpy as np
import xarray as xr
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import Delaunay
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from src.analysis.krigging import transform_to_meters


_GRIDDATA_TRIANGULATION_CACHE = {}


def _dataset_from_output(ds, var_bg, x_bg, y_bg, output, xdim):
    if xdim == 1:
        return xr.Dataset(
            data_vars={var_bg: (ds[var_bg].dims, output)},
            coords={dim: ds[dim] for dim in ds[var_bg].dims},
            attrs=ds.attrs,
        )

    coords = {
        **{dim: ds[dim] for dim in ds[var_bg].dims},
        "longitude": (("y", "x"), ds[x_bg].values),
        "latitude": (("y", "x"), ds[y_bg].values),
    }
    for coord in ("time", "step", "valid_time"):
        if coord in ds:
            coords[coord] = ds[coord]

    return xr.Dataset(
        data_vars={var_bg: (ds[var_bg].dims, output)},
        coords=coords,
        attrs=ds.attrs,
    )


def gridpp_interp(
    ds,
    df,
    max_points=20,
    Lx=10_000,
    Ly=200,
    ratio=0.8,
    structure="Barnes",
    var_bg="tp",
    x_bg="longitude",
    y_bg="latitude",
    var_obs="p24h",
    x_obs="lon",
    y_obs="lat",
    ds_mdt=None,
    L=None,
):
    if L is not None:
        Lx = L

    field = ds[var_bg].values
    x = ds[x_bg]
    y = ds[y_bg]

    if x.ndim == y.ndim == 1:
        xdim = 1
        x, y = np.meshgrid(x, y)
    else:
        xdim = 2
        x = x.values
        y = y.values

    if ds_mdt is None:
        grid = gridpp.Grid(y, x)
        points = gridpp.Points(df[y_obs].values, df[x_obs].values)
    else:
        grid = gridpp.Grid(y, x, ds_mdt["z"].values)
        points = gridpp.Points(df[y_obs].values, df[x_obs].values, df["alt"].values)

    obs = df[var_obs].values.flatten()
    pobs = gridpp.nearest(grid, points, field)
    obs_to_background_variance_ratio = np.full(points.size(), ratio)

    if structure == "Barnes":
        if ds_mdt is None:
            structure_function = gridpp.BarnesStructure(Lx)
        else:
            structure_function = gridpp.BarnesStructure(Lx, Ly)
    elif structure == "Toar":
        if ds_mdt is None:
            structure_function = gridpp.ToarStructure(Lx)
        else:
            structure_function = gridpp.ToarStructure(Lx, Ly)
    else:
        raise ValueError(f"Unsupported GridPP structure: {structure}")

    output = gridpp.optimal_interpolation(
        grid,
        field,
        points,
        obs,
        obs_to_background_variance_ratio,
        pobs,
        structure_function,
        max_points,
    )

    return _dataset_from_output(ds, var_bg, x_bg, y_bg, output, xdim)


def _cached_linear_griddata(lon2d, lat2d, values, lon_points, lat_points):
    points_grid = np.column_stack([lon2d.ravel(), lat2d.ravel()])
    values_grid = values.ravel()
    points_st = np.column_stack([lon_points, lat_points])

    lon_contiguous = np.ascontiguousarray(lon2d)
    lat_contiguous = np.ascontiguousarray(lat2d)
    coord_hash = hashlib.blake2b(digest_size=16)
    coord_hash.update(lon_contiguous.view(np.uint8))
    coord_hash.update(lat_contiguous.view(np.uint8))
    key = (
        lon2d.shape,
        lon_contiguous.dtype.str,
        lat_contiguous.dtype.str,
        coord_hash.digest(),
    )

    triangulation = _GRIDDATA_TRIANGULATION_CACHE.get(key)
    if triangulation is None:
        triangulation = Delaunay(points_grid)
        _GRIDDATA_TRIANGULATION_CACHE[key] = triangulation

    interpolator = LinearNDInterpolator(
        triangulation,
        values_grid,
        fill_value=np.nan,
    )

    return interpolator(points_st)


def validate_analysis(
    df_val,
    da,
    obs_var="pcp24h",
    new_col=None,
    crs_model=None,
    method="linear",
):
    df_val = df_val.copy()

    if da.rio.crs is None:
        if crs_model is None:
            raise ValueError("Necesito que me pases el CRS del modelo (Lambert, etc.)")
        da = da.rio.write_crs(crs_model)

    df_val = transform_to_meters(df_val, crs_out=da.rio.crs)

    if da["latitude"].ndim == da["longitude"].ndim == 2:
        pred_pts = _cached_linear_griddata(
            da["longitude"].values,
            da["latitude"].values,
            da.values,
            df_val["lon"].values,
            df_val["lat"].values,
        )
    else:
        da = da.rename({"longitude": "x", "latitude": "y"})
        da_interp = da.interp(
            x=("points", df_val["x"].values),
            y=("points", df_val["y"].values),
            method=method,
        )
        pred_pts = da_interp.values

    return _build_validation_result(df_val, pred_pts, obs_var, new_col)


def _build_validation_result(df_val, pred_pts, obs_var, new_col):
    obs_pts = df_val[obs_var].values
    mask = np.isfinite(pred_pts) & np.isfinite(obs_pts)

    metrics = {
        "rmse": np.sqrt(mean_squared_error(obs_pts[mask], pred_pts[mask])),
        "mae": mean_absolute_error(obs_pts[mask], pred_pts[mask]),
        "r2": r2_score(obs_pts[mask], pred_pts[mask]),
    }
    if mask.sum() >= 2 and np.std(obs_pts[mask]) > 0 and np.std(pred_pts[mask]) > 0:
        metrics["corr"] = np.corrcoef(obs_pts[mask], pred_pts[mask])[0, 1]
    else:
        metrics["corr"] = np.nan

    if new_col:
        df_val[new_col] = pred_pts

    return df_val, metrics


def get_mdt_orography(path_orography="/ec/res4/hpcperm/esp9013/IBERA_FG/static_fields/oro.grib2"):
    ds_mdt = xr.open_dataset(
        path_orography,
        engine="cfgrib",
        backend_kwargs={"indexpath": ""},
    )
    ds_mdt = ds_mdt.assign(z=ds_mdt["z"] / 9.80665)
    ds_mdt["z"].attrs["units"] = "m"
    return ds_mdt


def safe_ratio_name(ratio):
    return str(ratio).replace(".", "p")
