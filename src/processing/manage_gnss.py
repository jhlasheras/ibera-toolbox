"""Module providing the GpsFile class"""

from datetime import datetime, timedelta
import re
import pandas as pd
import numpy as np

from src.utils.utils import lon_deg_standar
from src.utils.dfutils import create_date_column_from_columns, get_values_filter_dataframe


class GpsFile(object):
    """Pre-processed operational EPN file class."""

    def __init__(self, file_gps):
        """Construct GPS file class

        Args:
            file_gps (str): GPS* file generated from the pre-processing of
                operational EUREF GNSS permanent network files

        """
        self.file = file_gps
        self.file_name = file_gps.split("/")[-1]
        self.dateformat = "%Y%m%d%H"
        self.fileformat = f"GPS{self.dateformat}"
        self._check_file_name()
        self.date = self.get_date_from_filename()
        self.columns = [
            "stat_cent", "lat", "lon", "hgt", "year", "month", "day", "hour",
            "min", "sec", "rjul", "ztotdel", "zwetdel", "zstdev", "ziwv",
            "zsigwv", "zpres"
        ]
        self.data = self.read_gps()
        self.stations = list(pd.unique(self.data["stat_cent"]))
        self.white_list = None
        self.data_obsoul = None

    def to_obsoul(
        self, zdts_default=60., zbias_default=0., zobserr_default=0.015,
        obserr_from_white_list=False, save_file=False
    ):
        """Transforms the GPS file into a format suitable for reading with
        Bator

        Args:
            zdts_default (float): Value of zdts in case the white list has
                not been provided. Default is 60.
            zbias_default (float): Value of zbias in case the white list has
                not been provided.Default is 0.
            zobserr_default (float): Value of zobserr in case the white list
                has not been provided or set_obserr=False. Default is 0.015
            obserr_from_white_list (bool): Set to True if zobserr comes from
                the white list. Default is False.
            save_file (bool): Create a file. Default is False

        """
        collect_obserr = []
        n_stations = len(self.stations)

        # Measurements are recorded at H:30 with hourly frequency.
        # Each file contains a 3-hour interval at each station.
        # The measurements with the lowest error are H-1:30.
        # See check_measure_error_by_time.ipynb for further details.
        date_to_get = datetime.strftime(
            self.date - timedelta(minutes=30), self.dateformat
        )
        ymmdd, hmmss = self._split_date_obsoul()
        data_obsoul = {
            "n_cols": [17] * n_stations,
            "type": [1] * n_stations,
            "subtype": [110] * n_stations,
            "lat": [],
            "lon_standard": [],
            "stat_cent": [],
            "date": [ymmdd] * n_stations,
            "HMMSS": [hmmss] * n_stations,
            "hgt": [],
            "lines_to_read": [1] * n_stations,
            "param1": [11111] * n_stations,
            "param2": [0] * n_stations,
            "param3": [128] * n_stations,
            "zdts": [],
            "zobserr": [],
            "ztotdel": [],
            "zbias": [],
        }

        if obserr_from_white_list and self.white_list is None:
            raise ValueError(
                "Attribute 'white_list' can not be None. Run",
                "'set_white_list' method first"
            )

        # get data from gps file
        cols_gps = ["lat", "lon_standard", "stat_cent", "hgt", "ztotdel"]
        for station in self.stations:
            values = get_values_filter_dataframe(
                df=self.data,
                filter_dict={"stat_cent": station, "date_str": date_to_get},
                cols=cols_gps
            )
            if values is None:
                values = [np.nan] * len(cols_gps)
            for col, value in zip(cols_gps, values):
                data_obsoul[col].append(value)

        if self.white_list is not None:
            # repeat procedure for white list data
            cols_white_list = ["zdts", "zbias", "zobserr"]
            for station in self.stations:
                stat_white_list = station[:-4]
                ztds, zbias, zobserr = get_values_filter_dataframe(
                    df=self.white_list,
                    filter_dict={"stat": stat_white_list},
                    cols=cols_white_list
                )
                data_obsoul["zdts"].append(ztds)
                data_obsoul["zbias"].append(zbias)
                collect_obserr.append(zobserr)
        else:
            data_obsoul["zdts"] = [zdts_default] * n_stations
            data_obsoul["zbias"] = [zbias_default] * n_stations

        # zobserr from white list?
        if obserr_from_white_list:
            data_obsoul["zobserr"] = collect_obserr
        else:
            data_obsoul["zobserr"] = [zobserr_default] * n_stations

        self.data_obsoul = pd.DataFrame(data_obsoul)
        self.data_obsoul.dropna(inplace=True)
        self._as_format_obsoul()

        if save_file:
            name_file = self.date.strftime("test_file_gnss_%Y%m%d%H")
            with open(name_file, "w", encoding="utf-8") as f:
                f.write(f"{self.date.strftime('%Y%m%d')} {self.date.hour}\n")
            self.data_obsoul.to_csv(
                name_file,
                index=False,
                sep=' ',
                header=False,
                mode="a",
                encoding="utf-8"
            )
            print(f"INFO: File '{name_file}' created in current directory")
            return name_file
        else:
            return self.data_obsoul.copy()

    def set_white_list(self, white_list):
        """Add white list in class

        Args
            white_list (str): name of the white list file

        """
        df = pd.read_csv(
            white_list,
            sep=r'\s+',
            header=None,
            names=[
                "stat", "lat", "lon", "hgt", "zdts", "zbias", "zstd0",
                "zobserr"
            ]
        )
        self.white_list = df.copy()
        print("INFO: white list added")

    def read_gps(self):
        """Read GPS file and create two useful columns"""
        df = pd.read_csv(
            self.file, sep=r'\s+', header=None, names=self.columns
        )
        df["lon_standard"] = df["lon"].apply(lon_deg_standar)
        df = create_date_column_from_columns(
            df, "date_str", "year", "month", "day", "hour"
        )
        return df.copy()

    def get_date_from_filename(self):
        """Get datetime from file"""
        return datetime.strptime(self.file_name, self.fileformat)

    def _check_file_name(self):
        """Test file name"""
        if not re.fullmatch(r"GPS\d{10}", self.file_name):
            raise ValueError(f"File must be {self.fileformat}")

    def _split_date_obsoul(self):
        """Split date into two strings with the correct obsoul format"""
        date_str = self.date.strftime("%Y%m%d")
        hours = self.date.hour
        mins = self.date.minute
        secs = self.date.second
        hmmss = f"{int(hours)}{'{:02d}'.format(mins)}{'{:02d}'.format(secs)}"
        return date_str, hmmss

    def _as_format_obsoul(self):
        """Set values in the correct formats"""
        df = self.data_obsoul
        df["stat_cent"] = df["stat_cent"].apply(lambda x: f"'{x}'")
        formatters = {
            "lat": "{:.5f}",
            "lon_standard": "{:.5f}",
            "hgt": "{:.1f}",
            "zdts": "{:.1f}",
            "zobserr": "{:.5E}",
            "ztotdel": "{:.5f}",
            "zbias": "{:.0f}"
        }
        for k, v in formatters.items():
            #df[k] = df[k].apply(lambda x: v.format(x)) # pylint warnings
            formatter = v
            df[k] = df[k].apply(formatter.format)

