"""Module providing useful functions for working with pandas.DataFrames"""

import pandas as pd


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

