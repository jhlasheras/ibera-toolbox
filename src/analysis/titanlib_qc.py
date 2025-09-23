"""Module providing the QCController class"""

import os
import titanlib
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import xarray as xr
from scipy.stats import boxcox
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
import cartopy.crs as ccrs

from src.utils.utils import read_json, read_yaml
from src.plotting.visualization import create_figure_and_axes

DTG_FORMAT = "%Y%m%d%H"
TEST_COLOR = {
    "metadata": "black",
    "plaus_range": "tab:red",
    "buddy_event": "violet",
    "buddy_check": "purple",
    "isolation": "tab:blue",
}


class QCController:
    """Launcher of QC with titanlib."""

    def __init__(
        self, config_qc, var, db, dtg, path_nc="", config_obs="",
        dataset_nc=None, data=None
    ):
        """Construct Quality control controller class.

        Args:
            config_qc (str): Name of the file containing the parameters for
                the different titanlib tests.
            var (str): Name of the variable to which QC will be applied.
                Possible values are: pcp24h, Tx24h, Tn24h.
            db (str): Name of the database from which the information is
                extracted.
            dtg (str): End date of the accumulation period in %Y%m%d%H format.
            path_nc (str): Path where the netCDF with the observational data
                is located. Optional. Default is "".
            config_obs (str): Name of the configuration file containing the
                paths to the observation files. Optional. Default is "".
            dataset_nc (xarray.Dataset): Object Dataset with the <var> data
                provided by <db> for each station. Optional. Default is None.
            data (pandas.DataFrame): DataFrame object with the information
                formatted in a table with the following columns: ID, lat, lon,
                height, <var>, DB. ID must be the index of the DataFrame.
                Optional. Defaullt is None.
        """
        self._config_file = config_qc
        self._var = var
        self._db = db
        self._date_str = dtg

        self.date = datetime.strptime(self._date_str, DTG_FORMAT)
        if data is not None:
            self._data = data.copy()
        elif dataset_nc is not None:
            self._data = self._build_data_from_nc(dataset_nc)
            dataset_nc.close()
        else:
            if path_nc != "":
                file_nc = os.path.join(
                    path_nc, f"data_{self._var}_{self._db}.nc"
                )
            else:
                if config_obs != "":
                    cfg_obs = read_json(config_obs)
                else:
                    cfg_obs = read_json("config/config_obs.json")
                file_nc = os.path.join(
                    cfg_obs["path"]["nc"].replace("@subreanalysis@", "IBERA_Land").replace("@bbdd@", self._db),
                    f"data_{self._var}_{self._db}.nc"
                )
            dataset_nc = xr.load_dataset(file_nc)
            self._data = self._build_data_from_nc(dataset_nc)
            dataset_nc.close()

        self.params = read_yaml(self._config_file)
        self.flags = {}
        self.qc = pd.DataFrame([])
        print("INFO: QualityControl controller initialized successfully")

    def run_qc(self):
        """Execute Titanlib QC"""
        print("INFO: Running Titanlib QC...")
        stations = self._data.index.values.copy()
        values = self._data[self._var].values.copy()
        lats = self._data["lat"].values.copy()
        lons = self._data["lon"].values.copy()
        elevs = self._data["height"].values.copy()
        points = titanlib.Points(lats, lons, elevs)
        # el primer paso es usar la altura del GMTED
        # segundo paso quitar estaciones no calefactadas (?)
        self.flags["metadata"] = titanlib.metadata_check(
            points, True, True, True, False
        )
        print("\t metadata check")

        if "plaus_range" in self.params:
            self.flags["plaus_range"] = titanlib.range_check(
                values, *self._get_args("plaus_range")
            )
            print("\t plausibility range check")

        if "clim_range" in self.params:
            self.flags["plaus_range"] = titanlib.range_check_climatology(
                self.date.replace(tzinfo=timezone.utc).timestamp(),
                *self._get_args("clim_range")
            )
            print("\t climatological range check")

        if "buddy_event" in self.params:
            self.flags["buddy_event"] = titanlib.buddy_event_check(
                points, values, *self._get_args("buddy_event")
            )
            print("\t buddy event check")

        if "buddy_check" in self.params:
            if self._var == "pcp24h":
                values_boxcox = boxcox(values, lmbda=0.5)
                self.flags["buddy_check"] = titanlib.buddy_check(
                    points,
                    values_boxcox,
                    *self._get_args("buddy_check")
                )
            else:
                self.flags["buddy_check"] = titanlib.buddy_check(
                    points, values, *self._get_args("buddy_check")
                )
            print("\t traditional buddy check")

        if "isolation" in self.params:
            self.flags["isolation"] = titanlib.isolation_check(
                points, *self._get_args("isolation")
            )
            print("\t isolation check")
        self.qc = self._build_dataframe(stations)
        print("INFO: QC finished!")

    def plot_qc(self, fig_name):
        """Plot QC in a figure 

        Args:
            fig_name (str): Name of the figure to save the plot.
        """
        df = self.qc.copy()
        df["color"] = df.apply(
            QCController._assign_color,
            axis=1,
            args=(list(self.flags.keys()),)
        )
        fig, axs = create_figure_and_axes(
            fig_height=10.,
            title="Titan Quality Control",
            font_size=8,
            projection="lambert",
            extent=[-10., 4.5, 35., 45.],
            draw_admin_levels=True
        )
        axs[0][0].set_title(
            f"var: {self._var}; DB: {self._db}; DTG: {self._date_str}",
            fontsize=8
        )
        axs[0][0].scatter(
            df["lon"].values,
            df["lat"].values,
            c=df["color"].values,
            s=6.,
            transform=ccrs.PlateCarree()
        )
        legend_elements = [
            Line2D(
                [0],
                [0],
                marker="o",
                color="w",
                markerfacecolor=TEST_COLOR[test],
                markersize=4,
                label=test
            ) for test in list(self.flags.keys())
        ]
        legend_elements.append(
            Line2D(
                [0],
                [0],
                marker="o",
                color="w",
                markerfacecolor="tab:green",
                markersize=4,
                label="OK"
            )
        )
        axs[0][0].legend(
            handles=legend_elements,
            fontsize=8,
            loc="center left",
            bbox_to_anchor=(1.02, 0.5),
        )
        fig.tight_layout()
        fig.savefig(fig_name, dpi=600)
        plt.close(fig)

    def get_qc(self):
        """Get results of QC"""
        return self.qc.copy()

    def _build_data_from_nc(self, dataset):
        """Create DataFrame for _data attribute from netCDF

        Args:
            dataset (xarray.Dataset): Object Dataset with the <var> data
                provided by <db> for each station.
        """
        df_values = {}
        values_all = dataset[self._var].sel(
            time=self.date,
            method="nearest"
        ).values.copy()
        mask = ~np.isnan(values_all)
        df_values["ID"] = dataset.stations.values[mask].copy()
        df_values["lat"] = dataset.lat.values[mask].copy()
        df_values["lon"] = dataset.lon.values[mask].copy()
        df_values["height"] = dataset.alt.values[mask].copy()
        df_values[self._var] = values_all[mask].copy()
        df_values["DB"] = np.repeat(self._db, len(values_all[mask]))
        df = pd.DataFrame(df_values)
        df.set_index("ID", inplace=True)
        return df.copy()

    def _get_args(self, test):
        """Get the test parameters

        Args:
            test (str): Name of test in config_qc
        """
        args = list(self.params.get(test, {}).values())
        return args

    def _build_dataframe(self, ids):
        """Construct qc attribute from QC flags and _data

        Args:
            ids (list): list with the name of stations
        """
        df = pd.DataFrame(self.flags)
        df["QC"] = df.eq(1).any(axis=1).astype(int)
        df["ID"] = ids
        df.set_index("ID", inplace=True)
        df_all = pd.concat([self._data, df], axis=1)
        return df_all.copy()

    @staticmethod
    def _assign_color(row, tests, test_color=TEST_COLOR):
        """Asign color to each station based on the QC"""
        for test in tests:
            if row[test] == 1:
                return test_color[test]
        return "tab:green"
