#!/usr/bin/env python3

import sys
import os
from datetime import datetime
import cdsapi

# --- Cliente CDS
c = cdsapi.Client()

def get_era_sfc_boundary_file(date, out_path, HH):
    datestr = datetime.strptime(date, '%Y%m%d').strftime('%Y-%m-%d')
    product = 'reanalysis-era5-complete'
    request = {
        'date': datestr, 
        'levtype': 'sfc',
        'type': 'an',
        'param': '139/141/170/172/183/198/235/236/32/33/39/40/41/42/31/34/43',
        'stream': 'oper',
        'step': '000',
        'time': HH.zfill(2),
        'area': '14.0/-15.3/-13.6/15.6',
        'grid': '0.30/0.30',  
        'rotation': '-53.0/-8.0',
    }
    
    os.makedirs(f"{out_path}/{HH.zfill(2)}/", exist_ok=True)
    output_filename = f"{out_path}/{HH.zfill(2)}/fc{date}_{HH.zfill(2)}+000_sfc"
    c.retrieve(product, request, output_filename)
    print(f"✅ Downloaded ERA5 surface fields for {date} {HH.zfill(2)} saved as {output_filename}")
    return output_filename


def get_era_ml_boundary_file(date, out_path, HH):
    datestr = datetime.strptime(date, '%Y%m%d').strftime('%Y-%m-%d')
    product = 'reanalysis-era5-complete'
    request = {
        'date': datestr,
        'levelist': '1/to/137',
        'levtype': 'ml',
        'number': '-1',
        'param': '130/131/132/133/129/152',
        'stream': 'oper',
        'step': '000',
        'time': HH.zfill(2),
        'type': 'an',
        'area': '14.0/-15.3/-13.6/15.6',
        'grid': '0.30/0.30',
        'rotation': '-53.0/-8.0',
    }
    
    os.makedirs(f"{out_path}/{HH.zfill(2)}/", exist_ok=True)
    output_filename = f"{out_path}/{HH.zfill(2)}/fc{date}_{HH.zfill(2)}+000_ml"
    c.retrieve(product, request, output_filename)
    print(f"✅ Downloaded ERA5 ML fields for {date} {HH.zfill(2)} saved as {output_filename}")
    return output_filename


def get_era_boundary_file(date, out_path, HH):
    file_ml = get_era_ml_boundary_file(date, out_path, HH)
    file_sfc = get_era_sfc_boundary_file(date, out_path, HH)
    # Concatenate
    output_filename = f"{out_path}/{HH.zfill(2)}/fc{date}_{HH.zfill(2)}+000"
    with open(output_filename, 'wb') as outfile:
        for fname in [file_ml, file_sfc]:
            with open(fname, 'rb') as infile:
                outfile.write(infile.read())
    print(f"🟣 Boundary file created: {output_filename}")
    os.remove(file_ml)
    os.remove(file_sfc)
    print(f"🗑️ Removed temporary files: {file_ml}, {file_sfc}")



