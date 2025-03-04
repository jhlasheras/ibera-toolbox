import pandas as pd
import xarray as xr
import numpy as np
import matplotlib.pyplot as plt
from visualization import create_figure_and_axes
import matplotlib.dates as mdates
import os

def plot_time(path, fuentes, variable, title, fig_width=20, fig_height=5, save_fig=False):
    """
    Genera un gráfico de barras apiladas con datos de distintas fuentes usando create_figure_and_axes.
    """
    dataframes = []

    for fuente in fuentes:
        dataset = xr.open_dataset(f"{path}/{fuente}/n_records_{variable}_{fuente}.nc")
        dataset_year = dataset.groupby('time.year')
        years = np.array(list(dataset_year.groups.keys()))
        years = years[years >= 1990]  # Filtrar años antes de 1990

        num_data = [getattr(dataset_year[i], f"n_records_{variable}").sum(dim="stations").values.flatten()[0] for i in years]
        df = pd.DataFrame({"Year": years, fuente: num_data})
        dataframes.append(df)
        dataset.close()

    df_combined = dataframes[0]
    for df in dataframes[1:]:
        df_combined = pd.merge(df_combined, df, on="Year", how="outer")
    df_combined.fillna(0, inplace=True)
    df_combined.sort_values(by="Year", inplace=True)
    df_combined.set_index("Year", inplace=True)

    fig, axes = create_figure_and_axes(fig_width=fig_width, fig_height=fig_height, title=title, ncols=1, nrows=1)
    ax = axes[0][0]
    df_combined.plot(kind="bar", stacked=True, colormap="coolwarm", ax=ax)
    ax.set_ylabel('Number of Records (sum)', fontsize=15)
    ax.set_xlabel('Year', fontsize=15)
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles, labels, title="", prop={'size': 15})

    if save_fig:
        fig.savefig(f"{path}figures/{variable}_bar.jpg", format='jpg', dpi=400, facecolor='white', bbox_inches='tight')

    plt.show()
    plt.close(fig)
    return df_combined


def plot_time_month(path, fuentes, variable, title, fig_width=20, fig_height=5, save_fig=False):
    """
    Genera gráficos de líneas mostrando la evolución mensual del número de observaciones.
    """
    decadal_data = {}

    for fuente in fuentes:
        dataset = xr.open_dataset(f"{path}/{fuente}/n_records_{variable}_{fuente}.nc")
        time = dataset.time.values
        data = getattr(dataset, f"n_records_{variable}").sum(dim="stations").values
        years = np.array([t.astype('datetime64[Y]').astype(int) + 1970 for t in time])
        mask = years >= 1990  # Filtrar datos antes de 1990
        time, data, years = time[mask], data[mask], years[mask]
        decades = (years // 10) * 10

        for decade in np.unique(decades):
            mask = decades == decade
            if decade not in decadal_data:
                decadal_data[decade] = {}
            decadal_data[decade][fuente] = (time[mask], data[mask])
        dataset.close()

    for decade, fuente_data in decadal_data.items():
        fig, ax = plt.subplots(figsize=(fig_width, fig_height))

        for fuente, (time, data) in fuente_data.items():
            ax.plot(time, data, linestyle="-", marker='o', label=fuente)

        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
        secax = ax.secondary_xaxis("bottom")
        secax.xaxis.set_major_locator(mdates.YearLocator())
        secax.xaxis.set_major_formatter(mdates.DateFormatter("\n%Y"))
        ax.tick_params(axis="x", rotation=0, pad=5)
        secax.tick_params(axis="x", rotation=0, pad=15)
        ax.set_ylabel("Number of Records", fontsize=15)

        years_in_plot = np.array([t.astype('datetime64[Y]').astype(int) + 1970 for t in time])
        start_year = years_in_plot.min()
        ax.set_title(f"{title} {start_year}'s", fontsize=20)
        
        ax.legend()
        ax.grid(True, linestyle="--", alpha=0.6)

        if save_fig:
            filename = f"{path}figures/{title.replace(' ', '_')}_{start_year}.png"
            plt.savefig(filename, dpi=300, bbox_inches='tight')

        plt.show()
        plt.close(fig)
