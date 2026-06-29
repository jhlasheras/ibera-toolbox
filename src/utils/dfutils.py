"""Module providing useful functions for working with pandas.DataFrames"""

import pandas as pd
import geopandas as gpd
from shapely.geometry import Point


def join_date_columns(df, *columns):
    """Returns a pd.Series with the concatenated str values of *columns. 
    One-digit values are zero-filled.

    Args:
        df (pd.DataFrame): df with data
        *columns (str): column names to be selected from df

    """
    new_col = df[list(columns)].apply(
        lambda row: "".join([str(v).zfill(2) for v in row]), axis=1
    )
    return new_col.copy()


def create_date_column_from_columns(df, column_name, *columns):
    """Add a new column in a dataframe with the concatenated date of several 
    columns.

    Args:
        df (pd.DataFrame): df with data
        column_name (str): name of the new column containing the date
        *columns (str): column names to be selected from original df

    """
    df[column_name] = join_date_columns(df, *columns)
    return df.copy()


def create_datetime_column_from_columns(
        df, column_name, *columns, date_format="%Y%m%d%H"
    ):
    """Add a new column in a dataframe with the concatenated datetime of 
    several columns.
    
    Args:
        df (pd.DataFrame): df with data
        column_name (str):  name of the new column containing the datetimes
        *columns (str): column names to be selected from original df
        date_format (str): Dateformat of the concatenated strings. Default is 
            "%Y%m%d%H".

    """
    df = create_date_column_from_columns(df, column_name, *columns)
    df[column_name] = pd.to_datetime(df[column_name], format=date_format)
    return df.copy()


def filter_dataframe(df, filter_dict):
    """Filters the rows of a dataframe whose values match those specified in 
    the filter_dict argument.

    Args:
        df (pd.DataFrame): df with data
        filter_dict (dict): dictionary which is used to filter df. The keys 
            must match the column name of the df and the value must have the 
            type of the corresponding pandas.Series

    """
    df_filter = df.copy()
    for k, v in filter_dict.items():
        df_filter = df_filter[df_filter[k] == v].copy()
    return df_filter.copy()


def get_values_filter_dataframe(df, filter_dict, cols):
    """Returns the values of several columns after filtering df

    Args:
        df (pd.DataFrame): df with data
        filter_dict (dict): dictionary which is used to filter df. The keys 
            must match the column name of the df and the value must have the 
            type of the corresponding pandas.Series
        cols (list | str): columns from which to get the values

    """
    df_filter = filter_dataframe(df, filter_dict)
    values = list(df_filter[cols].values)
    if len(values) == 0:
        return None
    elif len(values) == 1:
        return values[0]
    else:
        return values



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
