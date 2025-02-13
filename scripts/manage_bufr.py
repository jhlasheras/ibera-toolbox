import sys
import traceback
from glob import glob

from eccodes import *
from netCDF4 import Dataset
from datetime import datetime, timedelta
import numpy as np
import xarray as xr

import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature


import pandas as pd
from eccodes import codes_bufr_new_from_file, codes_get_array, codes_get, codes_set, codes_release
from datetime import datetime

def read_bufr(bufr_file, save_file=False):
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