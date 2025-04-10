import sys
import os
import shutil
import subprocess
from glob import glob
from datetime import datetime
import pandas as pd

from src.processing.manage_gnss import GpsFile


def exec_bash(command_line):
    subprocess.run(command_line.split(" "), check=True)


def unpack_targz(file, path_unpack="."):
    exec_bash(f"tar -xzf {file} -C {path_unpack}")
    print(f"INFO: file '{file}' unpacked into '{path_unpack}' directory")


def list_sorted_dir(string_chain):
    files = glob(string_chain)
    files.sort()
    return files


def main(path_downloads, yyyymm_ini, yyyymm_end):
    # paths
    path_gps = os.path.join(path_downloads, "GPS_MM")
    path_unpack = os.path.join(path_downloads, "GPS_unpack")
    path_gnss = os.path.join(path_downloads, "obsoul")
    if not os.path.exists(path_gps):
        raise ValueError(f"Path {path_gps} does not exist")
    if not os.path.exists(path_unpack):
        print(f"INFO: Path {path_unpack} does not exist. Making directory")
        os.makedirs(path_unpack)
    if not os.path.exists(path_gnss):
        print(f"INFO: Path {path_gnss} does not exist. Making directory")
        os.makedirs(path_gnss)

    white_list_file = os.path.join(path_downloads, "fort.10")
    
    # dates
    date_ini = datetime.strptime(yyyymm_ini, "%Y%m")
    date_end = datetime.strptime(yyyymm_end, "%Y%m")
    date_end = datetime(date_end.year, date_end.month, 28)
    months = pd.date_range(date_ini, date_end, freq="MS").to_pydatetime()

    # loop for tar files
    for month in months:
        file_to_unpack = month.strftime("GPS_%Y%m.tar.gz")
        try:
            unpack_targz(
                os.path.join(path_gps, str(month.year), file_to_unpack),
                path_unpack
            )
            files_to_proc = list_sorted_dir(
                os.path.join(path_unpack, month.strftime("GPS%Y%m*"))
            )
            n_files = len(files_to_proc)
            if n_files == 0:
                raise ValueError(f"No files GPS%Y%m%d%H to process in {path_gps}")

            iterator = 1
            for filename_gps in files_to_proc:
                print(f"INFO: reading '{filename_gps}' ({iterator}/{n_files})")
                gps_file = GpsFile(filename_gps)
                gps_file.set_white_list(white_list_file)
                filename_gnss = gps_file.to_obsoul(
                    zobserr_default=0.03, save_file=True
                )
                print(f"INFO: moving file to '{path_gnss}'")
                try:
                    shutil.move(filename_gnss, path_gnss)
                except shutil.Error:
                    print(f"INFO: file '{filename_gnss}' already exists in {path_gnss}. Avoid move")
                print(f"INFO: removing intermediate file '{filename_gps}'")
                os.remove(filename_gps)
                iterator += 1
        except FileNotFoundError:
            print(f"INFO: file '{file_to_unpack}' not found in {path_unpack} directory")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
