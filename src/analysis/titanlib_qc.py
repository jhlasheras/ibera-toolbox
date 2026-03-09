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
from pathlib import Path
import socket

from src.utils.utils import read_json, read_yaml
from src.plotting.visualization import create_figure_and_axes

DTG_FORMAT = "%Y%m%d%H"
TEST_COLOR = {
    "metadata": "black",
    "plaus_range": "tab:red",
    "buddy_event": "violet",
    "buddy_check": "purple",
    "SCT": "brown",
    "SCT_resistant": "tab:orange",
    "SCT_dual": "gold",
    "isolation": "tab:blue",
}


class QCController:
    """Launcher of QC with titanlib."""

    def __init__(
        self, config_qc, var, dtg, db="", path_nc="", config_obs="",
        dataset_nc=None, data=None
    ):
        """Construct Quality control controller class.

        Args:
            config_qc (str): Name of the file containing the parameters for
                the different titanlib tests.
            var (str): Name of the variable to which QC will be applied.
                Possible values are: pcp24h, Tx24h, Tn24h.
            dtg (str): End date of the accumulation period in %Y%m%d%H format.
            db (str): Name of the database from which the information is
                extracted. Optional. Default is "".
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
        self._date_str = dtg
        self.date = datetime.strptime(self._date_str, DTG_FORMAT)
        if data is None and db == "":
            raise ValueError(
                "'db' argument must be set if 'data' argument is None"
            )
        else:
            self._db = db

        if data is not None:
            self._data = data.copy()
            if not self._check_var_in_data():
                raise ValueError(
                    f"var {self._var} not in data. Can not initialize QC"
                )
            if self._db != "" and self._db in list(self._data["DB"].unique()):
                self._data = self._data[self._data["DB"] == self._db].copy()
                print(
                    "WARNING: 'data' and 'db' arguments set. Only using "
                    f"{db} records..."
                )
            else:
                print(
                    f"WARNING: 'data' argument set. Argument 'db': {db} will "
                    "be replaced."
                )
            self._set_attrs_from_data()
        elif dataset_nc is not None:
            self._data = self._build_data_from_nc(dataset_nc)
            dataset_nc.close()
            self._set_attrs_from_data()
        else:
            if path_nc != "":
                file_nc = os.path.join(
                    path_nc, f"data_{self._var}_{self._db}.nc"
                )
            else:
                if config_obs != "":
                    cfg_obs = read_json(config_obs)
                else:
                    config_file = Path(__file__).resolve().parents[2] / "config" / "config_obs.json"
                    cfg_obs = read_json(config_file)
                
                env = self.detect_environment()
                path_nc = cfg_obs["path"]["nc"][env]
                file_nc = os.path.join(
                    path_nc.replace("@subreanalysis@", "IBERA_Land").replace("@bbdd@", self._db),
                    f"data_{self._var}_{self._db}.nc"
                )

            dataset_nc = xr.load_dataset(file_nc)
            self._data = self._build_data_from_nc(dataset_nc)
            dataset_nc.close()

        self.params = read_yaml(self._config_file)
        self._reset_qc()
        self._adapt_dtype_params()
        print("INFO: QualityControl controller initialized successfully")

    def run_qc(self, tests_to_run=None):
        """Execute Titanlib QC

        Args:
            tests_to_run (str | list): Name or list of names of tests to run
        """
        if not self._check_var_in_data():
            print(f"ERROR: var {self._var} not in data. Can not compute QC")
            return
        if tests_to_run is None:
            tests = list(self.params.keys())
        elif isinstance(tests_to_run, list):
            if all(
                isinstance(test, str) and test in self.params
                for test in tests_to_run
            ):
                tests = tests_to_run
            else:
                raise ValueError(
                    f"Wrong test dtype or undefined test in {tests_to_run}"
                )
        elif isinstance(tests_to_run, str):
            tests = [tests_to_run]
        else:
            raise ValueError(
                f"Wrong dtype 'tests_to_run' argument: {type(tests_to_run)}. "
                "Expected list or str"
            )

        print("INFO: Running Titanlib QC...")
        self._reset_qc()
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

        if "plaus_range" in tests:
            self.flags["plaus_range"] = titanlib.range_check(
                values, *self._get_args("plaus_range")
            )
            print("\t plausibility range check")

        if "clim_range" in tests:
            self.flags["plaus_range"] = titanlib.range_check_climatology(
                self.date.replace(tzinfo=timezone.utc).timestamp(),
                *self._get_args("clim_range")
            )
            print("\t climatological range check")

        if "buddy_event" in tests:
            self.flags["buddy_event"] = titanlib.buddy_event_check(
                points, values, *self._get_args("buddy_event")
            )
            print("\t buddy event check")

        if "buddy_check" in tests:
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

        if "SCT" in tests:
            flags_sct, prob, rep = titanlib.sct(
                points, values, *self._get_args("SCT")
            )
            self.flags["SCT"] = flags_sct
            print("\t spatial consistency check")

        if "SCT_resistant" in tests:
            if self._var == "pcp24h":
                values_boxcox = boxcox(values, lmbda=0.5)
                flags_sct_res, _ = titanlib.sct_resistant(
                    points,
                    values_boxcox,
                    np.full(points.size(), 1),
                    np.full(points.size(), 0),
                    *self._get_args("SCT_resistant")
                )
                self.flags["SCT_resistant"] = flags_sct_res
            else:
                flags_sct_res, _ = titanlib.sct_resistant(
                    points,
                    values,
                    np.full(points.size(), 1),
                    np.full(points.size(), 0),
                    *self._get_args("SCT_resistant")
                )
                self.flags["SCT_resistant"] = flags_sct_res
            print("\t spatial consistency resistant check")

        if "SCT_dual" in tests:
            if self._var == "pcp24h":
                values_boxcox = boxcox(values, lmbda=0.5)
                self.flags["SCT_dual"] = titanlib.sct_dual(
                    points,
                    values_boxcox,
                    np.full(points.size(), 1),
                    *self._get_args("SCT_dual")
                )
            else:
                self.flags["SCT_dual"] = titanlib.sct_dual(
                    points,
                    values,
                    np.full(points.size(), 1),
                    *self._get_args("SCT_dual")
                )
            print("\t spatial consistency dual check")

        if "isolation" in tests:
            self.flags["isolation"] = titanlib.isolation_check(
                points, *self._get_args("isolation")
            )
            print("\t isolation check")
        self.qc = self._build_dataframe(stations)
        print("INFO: QC finished!")

    def plot_qc(self, fig_name=None):
        """Plot QC in a figure

        Args:
            fig_name (str): Name and path of the figure to save the plot.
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
        if fig_name:
            fig.savefig(fig_name, dpi=600)
            plt.close(fig)
        else:
            plt.show()

    def get_qc(self):
        """Get results of QC"""
        return self.qc.copy()

    def get_params(self):
        """Get params of QC"""
        return self.params

    def get_input_data(self):
        """Get input data of QC"""
        return self._data.copy()

    def update_var_to_test(self, var):
        """Set var to test

        Args:
            var (str): Name of the variable to which QC will be applied.
                Possible values are: pcp24h, Tx24h, Tn24h.
        """
        var_old = self._var
        self._var = var
        if not self._check_var_in_data():
            print(f"ERROR: var {self._var} not in data. Change 'data' first")
            self._var = var_old
        else:
            self._reset_qc()

    def update_data(self, data):
        """Update data for a new QC

        Args:
            data (pandas.DataFrame): DataFrame object with the information
                formatted in a table with the following columns: ID, lat, lon,
                height, <var>, DB. ID must be the index of the DataFrame.
                Optional. Defaullt is None.
        """
        self._data = data.copy()
        self._set_attrs_from_data()
        if not self._check_var_in_data():
            print(f"WARNING: var {self._var} not in data. Can not compute QC")
        self._reset_qc()

    def update_params(self, new_params):
        """Update test parameters for a new QC

        Args:
            new_params (dict): New parameters to modify config_qc
        """
        for test, prms in new_params.items():
            self.params[test].update(prms)
        self._reset_qc()
        self._adapt_dtype_params()

    def detect_environment(self):
        host = socket.gethostname().lower()

        if host.startswith("ac") or "ecmwf" in host:
            return "ecmwf"

        if host.startswith("lgn") or "noreste" in host:
            return "aemet"

        return "aemet"
    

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

    def _reset_qc(self):
        """Remove attributes for a new QC"""
        self.flags = {}
        self.qc = pd.DataFrame([])

    def _set_attrs_from_data(self):
        """Set db and date arguments from data"""
        self._db = list(self._data["DB"].unique())
        print(f"INFO: Attribute 'db': {self._db} set")

    def _check_var_in_data(self):
        """Check if 'var' is in columns of 'data'"""
        return self._var in self._data.columns.to_list()
    
    def _adapt_dtype_params(self):
        params_to_check = (
            "background_elab_type", "condition", "values_mina", "values_maxa",
            "values_minv", "values_maxv", "eps2", "pos", "neg", "tpos", "tneg",
            "event_thresholds", "test_thresholds"
        )
        params_with_rep_values = (
            "pos", "neg", "eps2", "tpos", "tneg", "event_thresholds",
            "test_thresholds"
        )
        values = self._data[self._var].values.copy()
        if self._var == "pcp24h":
            values = boxcox(values, lmbda=0.5)
        for test in self.params.keys():
            params_to_modif = {}
            for param_name in params_to_check:
                try:
                    param_value = self.params[test][param_name]
                    if (
                        isinstance(param_value, float) or
                        isinstance(param_value, int)
                    ):
                        if param_name in params_with_rep_values:
                            params_to_modif[param_name] = np.full(
                                len(values), param_value
                            )
                        else:
                            params_to_modif[param_name] = values + param_value
                    elif isinstance(param_value, str):
                        params_to_modif[param_name] = getattr(
                            titanlib, param_value
                        )
                    else:
                        continue
                except KeyError:
                    continue
            if params_to_modif:
                self.params[test].update(params_to_modif)

    @staticmethod
    def _assign_color(row, tests, test_color=TEST_COLOR):
        """Asign color to each station based on the QC"""
        for test in tests:
            if row[test] == 1:
                return test_color[test]
        return "tab:green"
