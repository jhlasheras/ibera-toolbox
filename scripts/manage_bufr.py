"""Module providing functions for data extraction from bufr files"""

from datetime import datetime
import numpy as np
import pandas as pd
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