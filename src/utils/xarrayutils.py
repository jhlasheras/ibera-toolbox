import geopandas as gpd
from shapely.geometry import Point
import rioxarray
import xarray as xr


def crop_domain(dataset, bounds):
    """
    Descrp.

    Args:
        dataset ():
        bounds (list): 
    """
    lon_min, lon_max, lat_min, lat_max = bounds
    mask_region = (
        (dataset.lat >= lat_min) & (dataset.lat <= lat_max) &
        (dataset.lon >= lon_min) & (dataset.lon <= lon_max)
    )
    data_crop = dataset.where(mask_region, drop=True)
    return data_crop



def mask_country(da, countries=('Spain', 'Portugal')):
    """ Given a DataSet returns another where values outside the 
    selected countries (in the tuple) have been masked"""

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


def wrap_longitudes(da, lon_name="longitude"):
    lon = da[lon_name]
    lon_new = xr.where(lon > 180, lon - 360, lon)
    return da.assign_coords({lon_name: lon_new})



def read_grib(file, var=None, harmonie=False):

    kwargs = {
        "engine": "cfgrib",
        "backend_kwargs": {"indexpath": ""}
    }

    if var is not None:
        kwargs["filter_by_keys"] = {"shortName": var}

    ds = xr.open_dataset(file, **kwargs)

    if harmonie:
        ds = wrap_longitudes(ds)
        ds = ds.rio.write_crs("EPSG:4326")

    return ds

def get_dem_iberia(factor=None):
    """ Loads the DEM generated for Iberian peninsula and south of France.
        This has been generated from Copernicus Database """

    dem_path = '/ec/res4/hpcperm/esp9013/DEM/iberia_90m_iberia.tif'
    da = rioxarray.open_rasterio(dem_path).squeeze("band", drop=True)
    if factor is not None: 
        da = da.coarsen(x=factor).mean().coarsen(y=factor).mean()

    return da
