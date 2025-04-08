"""Module providing functions for data extraction from bufr files"""

from datetime import datetime
import numpy as np
import pandas as pd
import xarray as xr
import ast
from eccodes import (
    codes_bufr_new_from_file, codes_keys_iterator_new,
    codes_keys_iterator_next, codes_keys_iterator_get_name, codes_get_size,
    codes_get_array, codes_get, codes_set, codes_keys_iterator_delete,
    codes_release, CODES_MISSING_LONG, CODES_MISSING_DOUBLE,
    HashArrayNoMatchError
)


def get_n_msgs_and_keys_from_bufr(bufr_file):
    """Compute the number of messages and the keys available in the file
    
    Args:
        bufr_file (str): BUFR file
    
    """
    with open(bufr_file, "rb") as f:
        cnt = 0
        keys_avail = []
        while True:
            bufr_msg = codes_bufr_new_from_file(f)
            if bufr_msg is None:
                break

            codes_set(bufr_msg, 'unpack', 1)
            keys = codes_keys_iterator_new(bufr_msg)
            while codes_keys_iterator_next(keys):
                key = codes_keys_iterator_get_name(keys)
                if key not in keys_avail:
                    keys_avail.append(key)

            codes_keys_iterator_delete(keys)
            codes_release(bufr_msg)
            cnt += 1

    return cnt, keys_avail


def read_bufr_test(bufr_file, keys_get):
    """
    Reads BUFR file and return data as a dict with the selected keys

    Args:
        bufr_file (str): BUFR file
        keys_get (list): list with the name of the keys to be extracted

    """
    with open(bufr_file, "rb") as f:
        iterator = 1
        data = {}
        while True:
            bufr_msg = codes_bufr_new_from_file(f)
            if bufr_msg is None:
                break

            codes_set(bufr_msg, 'unpack', 1)
            keys = codes_keys_iterator_new(bufr_msg)
            data[f"msg_{iterator}"] = {}
            n_subsets = {}

            # loop for keys
            while codes_keys_iterator_next(keys):
                key = codes_keys_iterator_get_name(keys)
                # only retrieve data from selected keys
                if key in keys_get:
                    # update number of subset for key
                    if key in n_subsets:
                        n_subsets[key] += 1
                    else:
                        n_subsets[key] = 1
                        data[f"msg_{iterator}"][key] = {}

                    # retrieve data from selected subset
                    subset_number = n_subsets[key]
                    key_to_find = f"#{subset_number}#{key}"
                    try:
                        size = codes_get_size(bufr_msg, key_to_find)
                        if size == 1:
                            # get float/int
                            value = codes_get(bufr_msg, key_to_find)
                            if (
                                value == CODES_MISSING_LONG
                                or value == CODES_MISSING_DOUBLE
                            ):
                                value = np.nan
                            data[f"msg_{iterator}"][key][str(subset_number)] = value
                        elif size > 0:
                            # get array
                            value = np.array(
                                codes_get_array(bufr_msg, key_to_find),
                                dtype=float
                            )
                            value[value == CODES_MISSING_LONG] = np.nan
                            value[value == CODES_MISSING_DOUBLE] = np.nan
                            data[f"msg_{iterator}"][key][str(subset_number)] = value
                        else:
                            print(
                                f"INFO: key '{key}' (subset '{subset_number}'"
                                ") is found but it has not values"
                            )
                    except HashArrayNoMatchError:
                        print(
                            f"INFO: key '{key}' (subset '{subset_number}') "
                            "is found but it can not be readed"
                        )

            # release memory
            codes_keys_iterator_delete(keys)
            codes_release(bufr_msg)
            iterator += 1

    return data


def get_data_from_bufr(bufr_file, keys_get):
    """
    Retrieve data from BUFR file as a pd.DataFrame object

    Args:
        bufr_file (str): BUFR file
        keys_get (list): list with the name of the keys to be extracted

    """
    # get data from bufr
    data_bufr = read_bufr_test(bufr_file, keys_get)

    # initialize dict for pd.DataFrame
    data_df = {}
    data_df["msg"] = []
    for key in keys_get:
        data_df[key] = []

    # fill dict with data
    for msg, data_msg in data_bufr.items():
        data_df["msg"].append(msg)
        for key in keys_get:
            try:
                # keys split into subsets appear as dicts with the subset
                # number as the dict key
                if len(data_msg[key]) > 1:
                    data_df[key].append(data_msg[key])
                else:
                    data_df[key].append(next(iter(data_msg[key].values())))
            except KeyError:
                data_df[key].append(np.nan)
    df = pd.DataFrame(data_df)
    return df.copy()


def read_bufr_ascat(bufr_file, save_file=False):
    """ Reads BUFR file and create DataFrame with observations"""

    # Initialize a list to store data
    data = []
    
    # Open the BUFR file in binary mode
    with open(bufr_file, "rb") as f:
        cnt = 0
        n_incons = 0
    
        # Loop through all messages in the file
        while True:
            # Get handle for message
            bufr = codes_bufr_new_from_file(f)
            if bufr is None:
                break
    
            # Instruct ecCodes to unpack the data values
            codes_set(bufr, "unpack", 1)
    
            # Get the total number of subsets
            numObs = codes_get(bufr, "numberOfSubsets")
            # print(f"  Number of values: {numObs}")
    
            # Extract date and time for the message
            try:
                typical_year = codes_get(bufr, "typicalYear")
                typical_month = codes_get(bufr, "typicalMonth")
                typical_day = codes_get(bufr, "typicalDay")
                typical_hour = codes_get(bufr, "typicalHour")
                typical_minute = codes_get(bufr, "typicalMinute")
                typical_second = codes_get(bufr, "typicalSecond")
            except Exception as e:
                # print(f"Error extracting date for message {cnt}: {e}")
                typical_year, typical_month, typical_day = None, None, None
                typical_hour, typical_minute, typical_second = None, None, None
    
            # Extract data
            try:
                lat = codes_get_array(bufr, "latitude")
                lon = codes_get_array(bufr, "longitude")
                bscat = codes_get_array(bufr, "/beamIdentifier=2/backscatter")
                wind_speed = codes_get_array(bufr, "#1#windSpeedAt10M")
                wind_dir = codes_get_array(bufr, "#1#windDirectionAt10M")
    
                # Check that all arrays are the same size
                if len(lat) == len(lon) == len(bscat) == len(wind_speed) == len(wind_dir):
                    for i in range(numObs):
                        # Build the observation date
                        if typical_year is not None:
                            obs_date = datetime(
                                typical_year, typical_month, typical_day,
                                typical_hour, typical_minute, typical_second
                            )
                        else:
                            obs_date = None
    
                        data.append({
                            "message": cnt,
                            "latitude": lat[i],
                            "longitude": lon[i],
                            "backscatter": bscat[i],
                            "wind_speed_at_10m": wind_speed[i],
                            "wind_direction_at_10m": wind_dir[i],
                            "date": obs_date
                        })
                else:
                    n_incons += 1
                    # print("Inconsistent array dimensions in message", cnt)
            except Exception as e:
                print(f"Error processing message {cnt}: {e}")
    
            # Release handle
            codes_release(bufr)
            cnt += 1
    
    # Create a Pandas DataFrame from the collected data
    df = pd.DataFrame(data)
    
    # Convert the "date" column to string format (optional, for easier visualization)
    df["date"] = df["date"].astype(str)
    
    # Display the first few rows of the DataFrame
    # print(df.head())
    
    # # Save to CSV (optional)
    if save_file == True:
        df.to_csv(F"{bufr_file.split('/')[-1][:-5]}.csv", index=False)
        print(F"Data saved to {bufr_file.split('/')[-1][:-5]}.csv")

    print(F".....  Reading  {bufr_file}  ....... ")
    print(F"\t Number of messages = {cnt}")
    print(F"\t Inconsintent messages = {n_incons}")

    return df



def read_multi_bufr(bufr_files, output_filename=None):
    """ Reads multiple BUFR files and merge them together in single DataFrame"""
    
    for i, file in enumerate(bufr_files):
        df_file = read_bufr(file)
        if i > 0:
            df = pd.concat([df, df_file]).reset_index(drop=True)
        else:
            df = df_file
    # Save DataFrame        
    if output_filename:
        df.to_csv(F"{output_filename}", index=False)
        print(F"Data saved to {output_filename}")
        
    return df



def df_to_dataset(df, varnames):
    """
    Converts a dataframe with variables of type dict (key->list) and list/array into an xarray.Dataset
    
    Parameters
    ----------
    df : pd.DataFrame
        Input dataframe.
        
    varnames : list of str
        List of variable names to process (can be dict or list/array).
        
    Returns
    -------
    ds : xr.Dataset
        xarray Dataset with structured variables.
    """
    
    # base dimensions
    n_times = len(df)
    n_points = len(df['longitude'].iloc[0])  # assume all lists have the same length
    
    # Automatically detect keys if dict variables exist
    first_dict_var = next((var for var in varnames if isinstance(df[var].iloc[0], dict) or (isinstance(df[var].iloc[0], str) and '{' in df[var].iloc[0])), None)
    if first_dict_var:
        # Convert string to dict if necessary
        if isinstance(df[first_dict_var].iloc[0], str):
            df[first_dict_var] = df[first_dict_var].apply(eval)  # use eval carefully if data is trusted
        all_keys = sorted([int(k) for k in df[first_dict_var].iloc[0].keys()])
        n_keys = len(all_keys)
    else:
        all_keys = None
        n_keys = None

    data_vars = {}
    
    #  Process variables
    for var in varnames:
        sample = df[var].iloc[0]

        # dict (or string representing a dict)
        if isinstance(sample, dict) or (isinstance(sample, str) and '{' in sample):
            if isinstance(sample, str):
                df[var] = df[var].apply(eval)
            arr = np.zeros((n_times, n_keys, n_points))
            for i, d in enumerate(df[var]):
                for j, k in enumerate(all_keys):
                    arr[i, j, :] = d[str(k)]
            data_vars[var] = (['time', 'channel', 'point'], arr)
        
        # list or np.ndarray
        elif isinstance(sample, (list, np.ndarray)):
            arr = np.stack(df[var].to_list())
            data_vars[var] = (['time', 'point'], arr)
        
        else:
            print(f"⚠ Variable {var} not recognized as dict, list, or array. Ignored.")
    
    # Longitude & Latitude
    lon_array = np.stack(df['longitude'].to_list())
    lat_array = np.stack(df['latitude'].to_list())
    data_vars['longitude'] = (['time', 'point'], lon_array)
    data_vars['latitude'] = (['time', 'point'], lat_array)

    # Time coordinate
    time = pd.to_datetime(df[['year', 'month', 'day', 'hour']])
    
    # Create Dataset
    coords = {'time': time, 'point': np.arange(n_points)}
    if all_keys is not None:
        coords['channel'] = all_keys

    ds = xr.Dataset(data_vars, coords=coords)
    
    return ds




def df_to_dataset_geo(df, varnames):
    """
    Converts a dataframe of geostationary satellite messages into a Dataset:
    - longitude(time, y)
    - latitude(time, y)
    - var(time, channel, y)
    
    Parameters
    ----------
    df : pd.DataFrame
        DataFrame with satellite data.
    varnames : list of str
        Variables to process (dictionaries with channels as keys)
    
    Returns
    -------
    ds : xr.Dataset
    """
    
    n_times = len(df)

    # Detect keys
    first_var = varnames[0]
    if isinstance(df[first_var].iloc[0], str):
        df[first_var] = df[first_var].apply(ast.literal_eval)
    keys = sorted([int(k) for k in df[first_var].iloc[0].keys()])
    n_keys = len(keys)

    # --- Prepare lon/lat ---
    lon = [np.array(df['longitude'].iloc[i]) for i in range(n_times)]
    lat = [np.array(df['latitude'].iloc[i]) for i in range(n_times)]

    # Max number of points (only needed for padding, optional)
    n_y = max(len(l) for l in lat)

    # Allocate lon/lat array with variable-length support
    lon_array = np.full((n_times, n_y), np.nan)
    lat_array = np.full((n_times, n_y), np.nan)
    
    for i in range(n_times):
        lon_array[i, :len(lon[i])] = lon[i]
        lat_array[i, :len(lat[i])] = lat[i]

    data_vars = {
        'longitude': (['time', 'y'], lon_array),
        'latitude': (['time', 'y'], lat_array)
    }

    # --- Process variables ---
    for var in varnames:
        if isinstance(df[var].iloc[0], str):
            df[var] = df[var].apply(ast.literal_eval)

        var_array = np.full((n_times, n_keys, n_y), np.nan)

        for i in range(n_times):
            n_points = len(lat[i])
            for j, k in enumerate(keys):
                val = df[var].iloc[i].get(str(k), np.nan)
                if isinstance(val, (list, np.ndarray)):
                    val_array = np.array(val)
                    if val_array.size != n_points:
                        raise ValueError(f"Variable '{var}' at time={i} key={k} has {val_array.size} points, expected {n_points}")
                    var_array[i, j, :n_points] = val_array
                elif np.isnan(val):
                    var_array[i, j, :n_points] = np.full(n_points, np.nan)
                else:
                    raise ValueError(f"Unsupported value in variable '{var}' at time={i} key={k}: {val}")

        data_vars[var] = (['time', 'channel', 'y'], var_array)

    # --- Time ---
    time_cols = ['year', 'month', 'day', 'hour']
    if 'minute' in df.columns:
        time_cols.append('minute')
    time = pd.to_datetime(df[time_cols])

    ds = xr.Dataset(
        data_vars,
        coords={
            'time': time,
            'channel': keys,
            'y': np.arange(n_y)
        }
    )

    return ds


def df_to_dataset_iasi(df, avhrr_var='scaledMeanAvhrrRadiance', iasi_var='scaledIasiRadiance',
                       valid_iasi_channels=None):
    """
    Converts IASI-like DataFrame into an xarray.Dataset.

    Parameters
    ----------
    df : pd.DataFrame
        Input dataframe.
    avhrr_var : str
        Name of the AVHRR radiance variable (dict of 42 keys).
    iasi_var : str
        Name of the IASI radiance variable (dict of 8600 keys).
    valid_iasi_channels : list of int
        List of IASI channel numbers to retain.

    Returns
    -------
    ds : xr.Dataset
    """
    import ast

    # Clean time columns
    time_cols = ['year', 'month', 'day', 'hour']
    if 'minute' in df.columns:
        time_cols.append('minute')

    for col in time_cols:
        df[col] = pd.to_numeric(df[col], errors='coerce')

    # Drop invalid rows
    df_clean = df.dropna(subset=time_cols).copy()
    if len(df_clean) < len(df):
        print(f"🧹 Dropped {len(df) - len(df_clean)} rows due to invalid time columns.")

    df = df_clean.reset_index(drop=True)
    n_times = len(df)

    # Detect number of points per time
    n_points = [len(x) for x in df['longitude']]
    n_max_points = max(n_points)

    # Time coordinate
    time = pd.to_datetime(df[time_cols])

    data_vars = {}

    # Handle AVHRR 
    if isinstance(df[avhrr_var].iloc[0], str):
        df[avhrr_var] = df[avhrr_var].apply(ast.literal_eval)
    avhrr_keys = sorted([int(k) for k in df[avhrr_var].iloc[0].keys()])
    avhrr_array = np.full((n_times, len(avhrr_keys), n_max_points), np.nan)

    for i in range(n_times):
        n_p = n_points[i]
        for j, k in enumerate(avhrr_keys):
            val = df[avhrr_var].iloc[i].get(str(k), np.nan)
            if isinstance(val, (list, np.ndarray)):
                arr = np.array(val)
                avhrr_array[i, j, :n_p] = arr
            elif isinstance(val, (int, float)) and val == 0:
                avhrr_array[i, j, :n_p] = np.nan
            else:
                avhrr_array[i, j, :n_p] = np.nan

    data_vars[avhrr_var] = (['time', 'channel_avhrr', 'point'], avhrr_array)

    # Handle IASI 
    if isinstance(df[iasi_var].iloc[0], str):
        df[iasi_var] = df[iasi_var].apply(ast.literal_eval)

    iasi_keys = valid_iasi_channels or []
    iasi_array = np.full((n_times, len(iasi_keys), n_max_points), np.nan)

    for i in range(n_times):
        n_p = n_points[i]
        for j, k in enumerate(iasi_keys):
            val = df[iasi_var].iloc[i].get(str(k), np.nan)
            if isinstance(val, (list, np.ndarray)):
                arr = np.array(val)
                iasi_array[i, j, :n_p] = arr
            else:
                iasi_array[i, j, :n_p] = np.nan

    data_vars[iasi_var] = (['time', 'channel_iasi', 'point'], iasi_array)

    # Handle Lon/Lat 
    lon_array = np.full((n_times, n_max_points), np.nan)
    lat_array = np.full((n_times, n_max_points), np.nan)
    for i in range(n_times):
        lon_array[i, :n_points[i]] = df['longitude'].iloc[i]
        lat_array[i, :n_points[i]] = df['latitude'].iloc[i]

    data_vars['longitude'] = (['time', 'point'], lon_array)
    data_vars['latitude'] = (['time', 'point'], lat_array)

    # Create dataset 
    ds = xr.Dataset(
        data_vars=data_vars,
        coords={
            'time': time,
            'channel_avhrr': avhrr_keys,
            'channel_iasi': iasi_keys,
            'point': np.arange(n_max_points)
        }
    )

    return ds
