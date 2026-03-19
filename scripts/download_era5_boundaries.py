#!/usr/bin/env python3

import sys
from src.processing.era5_downloader import get_era_boundary_file

def main():
    if len(sys.argv) != 3:
        print("Usage: python download_era5_boundaries.py <datestr YYYYMMDD> <hour HH>")
        sys.exit(1)

    date = sys.argv[1]
    HH = sys.argv[2]
    output_path = f"/ec/res4/scratch/esp9013/sandbox/ECMWF/archive/{date[0:4]}/{date[4:6]}/{date[6:8]}/"

    result = get_era_boundary_file(date, output_path, HH)
    print(f"✅ Boundary file created: {result}")

if __name__ == "__main__":
    main()
