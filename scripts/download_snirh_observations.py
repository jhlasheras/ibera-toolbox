import os
import sys
import requests
import pandas as pd
from datetime import datetime, timedelta
from tqdm import tqdm
import io

import geopandas as gpd
from rapidfuzz import process, fuzz
from glob import glob

from src.utils.utils import normalize_names
from src.utils.utils import read_json


def get_snirh_data(year):
    """ Download SNIRH data for selected variables and year """

    # Define allowed variables and their mapped names
    variables = {
        "Precipitacao_horaria": "Precipitacion_horaria"
    }

    links_path = "/home/esp9013/Tools/links_portugal.txt"
    line_limit = None  # Set to an integer to limit number of lines

    year_end = str(int(year) +1)
    # Date range strings and datetime objects
    date_str_ini = f"01/01/{year}"
    date_str_end = f"01/01/{year_end}"
    date_ini = datetime.strptime(date_str_ini, "%d/%m/%Y")
    date_end = datetime.strptime(date_str_end, "%d/%m/%Y")

    #date_api_end = date_end + timedelta(days=2)   # need to set a day more to download 31 december
    #date_str_end_api = date_api_end.strftime("%d/%m/%Y")

    # Read links file
    with open(links_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    lines = lines[1:]  # Skip header
    if line_limit:
        lines = lines[:line_limit]

    summary = []

    for line in tqdm(lines, desc="Processing stations"):
        parts = line.strip().split(",")
        if len(parts) != 3:
            continue

        station, variable, url = parts

        if variable not in variables:
            continue

        mapped_variable = variables[variable]
        output_dir = os.path.join(
            os.getenv("PERM"), f"Portugal_snirh/{mapped_variable}/{year}/"
        )
        os.makedirs(output_dir, exist_ok=True)

        url = url.replace("tmax=dd/mm/aaaa", f"tmax={date_str_end}")
        url = pd.Series(url).str.replace(r"tmin=\d{2}/\d{2}/\d{4}", f"tmin={date_str_ini}", regex=True).iloc[0]

        # url = url.replace("tmax=dd/mm/aaaa", f"tmax=30/12/2024")

        try:
            headers = {"User-Agent": "Mozilla/5.0"}
            r = requests.get(url, headers=headers)
            if r.status_code != 200:
                continue

            try:
                df = pd.read_csv(io.StringIO(r.text), skiprows=4, encoding="latin1", header=None, sep=None, engine='python')
            except Exception as parse_error:
                print(f"CSV read error in {station} - {variable}: {parse_error}")
                continue

            if df.empty or df.shape[1] < 1:
                continue

            df.columns = ["DATE", "VALUE", "FLAG", "EXTRA"][:df.shape[1]]
            df = df[df["DATE"].notna()]
            df["DATE"] = pd.to_datetime(df["DATE"], dayfirst=True, errors='coerce')
            df = df[df["DATE"].notna()]
            df_filtered = df[(df["DATE"] >= date_ini) & (df["DATE"] <= date_end)]

            if not df_filtered.empty:
                csv_name = f"{variable}_{station}_{year}.csv".replace(" ", "_")
                csv_path = os.path.join(output_dir, csv_name)
                df_filtered.to_csv(csv_path, index=False, encoding="utf-8")

                summary.append({
                    "station": station,
                    "variable": variable,
                    "mapped_variable": mapped_variable,
                    "tmin": df_filtered["DATE"].min().strftime("%Y-%m-%d"),
                    "tmax": df_filtered["DATE"].max().strftime("%Y-%m-%d"),
                    "n_values": len(df_filtered)
                })

        except Exception as e:
            print(f"Error in {station} - {variable}: {e}")

    df_summary = pd.DataFrame(summary)
    summary_path = os.path.join(
        os.getenv("PERM"), f"Portugal_snirh/summary_variables_{year}.csv"
    )
    df_summary.to_csv(summary_path, index=False)
    print("Summary saved at:", summary_path)



def make_complete_summary(year, cfg, similarity_threshold=70):
    """Add coordinates from shapefile to summary file using fuzzy name matching if needed."""

    # Paths
    shapefile_path = cfg["path_snirh"]["shapefile"]
    summary_path = f'{cfg["path_snirh"]["output_obs"]}/summary_variables_{year}.csv'.replace("$PERM", os.getenv("PERM"))
    final_summary_path = f'{cfg["path_snirh"]["output_summary"]}/summary_variables_coords_{year}.csv'.replace("$PERM", os.getenv("PERM"))

    # Load shapefile
    gdf = gpd.read_file(shapefile_path)
    print("Original CRS:", gdf.crs)

    # Ensure WGS84
    if gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)

    # Extract coordinates
    gdf["lon"] = gdf.geometry.x
    gdf["lat"] = gdf.geometry.y
    gdf["station"] = gdf["nome"].str.strip().str.upper()
    gdf["normalized_station"] = gdf["station"].apply(normalize_names)

    df_coords = gdf[["codigo", "station", "normalized_station", "lat", "lon", "elevacion"]].dropna()

    # Load station summary
    df_summary = pd.read_csv(summary_path)
    df_summary["station"] = df_summary["station"].str.strip().str.upper()
    df_summary["normalized_station"] = df_summary["station"].apply(normalize_names)

    # Try exact merge first using normalized names
    df_final = df_summary.merge(df_coords, on="normalized_station", how="left", suffixes=('', '_coord'))

    # Find unmatched stations
    missing = df_final[df_final["lat"].isna()].copy()

    if not missing.empty:
        print(f"Trying fuzzy match for {len(missing)} unmatched stations...")

        used_matches = set()
        matched_rows = []

        gdf_names = df_coords["normalized_station"].unique()

        for i, row in missing.iterrows():
            name_to_match = normalize_names(row["station"])
            
            match, score, _ = process.extractOne(
                name_to_match,
                gdf_names,
                scorer=fuzz.ratio
            )

            if score >= similarity_threshold:
                if match in used_matches:
                    print(f" '{match}' was already used for another station. Skipping match with '{row['station']}'.")
                    continue
                else:
                    match_coords = df_coords[df_coords["normalized_station"] == match].iloc[0]
                    row["lat"] = match_coords["lat"]
                    row["lon"] = match_coords["lon"]
                    row["elevacion"] = match_coords["elevacion"]
                    row["codigo"] = match_coords["codigo"]
                    used_matches.add(match)
                    # print(f"Matched '{row['station']}' with '{match}' (score: {score})")
            else:
                print(f"No good match found for '{row['station']}' (score: {score})")

            matched_rows.append(row)

        # Update final DataFrame with matched rows
        df_final.update(pd.DataFrame(matched_rows))

    # Final column selection
    column_names = ['codigo', 'station', 'variable', 'mapped_variable', 'tmin', 'tmax', 'n_values', 'lat', 'lon', 'elevacion']
    df_final = df_final[column_names]

    # Drop duplicated stations (Lousa can't be differenciated)
    print("Dropping from summary (duplicated stations):")
    print(df_final[df_final.duplicated('station', keep=False)])
    df_final = df_final[~df_final.duplicated('station', keep=False)].reset_index(drop=True)
        

    # Save result
    df_final.to_csv(final_summary_path, index=False)
    print(f"Final summary with coordinates saved to:\n{final_summary_path}")



def compute_accumulated_precipitation(input_dir, output_base_dir):
    """ Compute accumulated precipitations from hourly observations 
    for SNIRH stations. 
    For day n daily precipitation is calculated by suming the hourly 
    precipitation from 6am day n to 6am day n+1.

      """
    os.makedirs(output_base_dir, exist_ok=True)

    print(F"..... Computing daily accumulated precipitation for obs in \n \t {input_dir}")

    # Find all daily precipitation CSV files
    daily_files = glob(os.path.join(input_dir, "*.csv"))

    for file_path in daily_files:
        df = pd.read_csv(file_path)

        if "DATE" not in df.columns or "VALUE" not in df.columns:
            print(f"Skipping {file_path}, required columns not found.")
            continue

        # Ensure DATE column is datetime
        df["DATE"] = pd.to_datetime(df["DATE"], errors="coerce")
        df = df[df["DATE"].notna()]
        df = df.sort_values("DATE")

        # Assume data is hourly. Assign each record to a "6am-to-6am" day
        df = df.set_index("DATE")
        df["ACUM_DAY"] = (df.index - pd.Timedelta(hours=6)).date

        # Group and sum precipitation values by custom day
        df_daily = df.groupby("ACUM_DAY")["VALUE"].sum().reset_index()
        df_daily.columns = ["DATE", "PRECIP_6to6"]

        # Modify output filename
        file_name = os.path.basename(file_path)
        file_new_name = file_name.replace("horaria", "daily").replace("horária", "daily")
        
        output_path = os.path.join(output_base_dir, file_new_name)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # Save processed file
        df_daily.to_csv(output_path, index=False)
        print(f"Saved: {output_path}")




if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python download_snirh_observations.py <year>")
        sys.exit(1)

    try:
        year = int(sys.argv[1])
        cfg = read_json('config/config_scripts.json')

        get_snirh_data(year)
    #    make_complete_summary(year, cfg)

        # Calculate 6 to 6 precipitation
        input_dir = F'{cfg["path_snirh"]["output_obs"]}/Precipitacion_horaria/{year}'.replace("$PERM", os.getenv("PERM"))
        output_dir = F'{cfg["path_snirh"]["output_obs"]}/Precipitacion_diaria_postproc/{year}'.replace("$PERM", os.getenv("PERM"))
        compute_accumulated_precipitation(input_dir, output_dir)

    except ValueError:
        print("Year must be an integer, e.g., 2016")
        sys.exit(1)
