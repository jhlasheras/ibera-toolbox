import pandas as pd
import xarray as xr
import numpy as np
import matplotlib.pyplot as plt
from visualization import create_figure_and_axes
import matplotlib.dates as mdates
import os


def filter_domain(dataset):
    """
    Filtra las observaciones dentro del dominio de lon, lat: [-22., 9.0, 25.5, 47.5]
    """
    lon_min, lon_max = -22, 9.0
    lat_min, lat_max = 25.5, 47.5
    
    mask = (dataset.lon >= lon_min) & (dataset.lon <= lon_max) & \
           (dataset.lat >= lat_min) & (dataset.lat <= lat_max)
    
    return dataset.where(mask, drop=True)

def plot_yearly_cumulative_ts(path, fuentes, variable, fig_width=40, fig_height=10, font_size=10, save_fig=False):
    """
    Genera un gráfico de barras apiladas con datos de distintas fuentes usando create_figure_and_axes.
    """
    dataframes = []

    for fuente in fuentes:
        dataset = xr.open_dataset(f"{path}/{fuente}/n_records_{variable}_{fuente}.nc")
        dataset = filter_domain(dataset)  # Aplicar filtro de dominio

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

    fig, axes = create_figure_and_axes(fig_width=fig_width, fig_height=fig_height, title=variable, ncols=1, nrows=1, font_size=font_size)
    ax = axes[0][0]
    df_combined.plot(kind="bar", stacked=True, colormap="coolwarm", ax=ax)
    ax.set_ylabel('Number of Records (sum)', fontsize=15)
    ax.set_xlabel('Year', fontsize=15)
    ax.grid(axis='y', linestyle='--', alpha=0.7)
    ax.set_title(ax.get_title(), fontsize=26, fontweight='bold')
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles, labels, title="", prop={'size': 13})
    

    if save_fig:
        fig.savefig(f"{path}timeseries/timeseries_{variable}_BarDiagram.png", format='png', dpi=400, facecolor='white', bbox_inches='tight')

    plt.show()
    plt.close(fig)
    return df_combined


def plot_monthly_obs_ts(path, fuentes, variable, fig_width=40, fig_height=10, font_size=12, save_fig=False):
    """
    Genera gráficos de líneas mostrando la evolución mensual del número de observaciones.
    """
    decadal_data = {}

    for fuente in fuentes:
        dataset = xr.open_dataset(f"{path}/{fuente}/n_records_{variable}_{fuente}.nc")
        dataset = filter_domain(dataset)  # Aplicar filtro de dominio

        time = dataset.time.values
        data = getattr(dataset, f"n_records_{variable}").sum(dim="stations").values
        years = np.array([t.astype('datetime64[Y]').astype(int) + 1970 for t in time])
        
        mask = years >= 1990  # Filtrar datos antes de 1990
        time, data, years = time[mask], data[mask], years[mask]

        decades = (years // 10) * 10  # Agrupar en décadas

        for decade in np.unique(decades):
            mask = decades == decade
            if decade not in decadal_data:
                decadal_data[decade] = {"years": [], "fuentes": {}}
            decadal_data[decade]["fuentes"][fuente] = (time[mask], data[mask])
            decadal_data[decade]["years"].extend(years[mask])  # Guardar los años de esta década

        dataset.close()

    for decade, data_dict in decadal_data.items():
        # Obtener el año más bajo dentro de esta década
        if data_dict["years"]:
            start_year = min(data_dict["years"])
        else:
            continue  # Saltar si no hay datos

        # Ajustar al inicio de la década si no termina en 0
        decade_start = (start_year // 10) * 10

        fig, axes = create_figure_and_axes(fig_width=fig_width, fig_height=fig_height, ncols=1, nrows=1, font_size=font_size)
        ax = axes[0][0]  # Acceder al único eje

        for fuente, (time, data) in data_dict["fuentes"].items():
            ax.plot(time, data, linestyle="-", marker='o', markersize=2, label=fuente)

        # Formatear ejes
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))  # Mostrar meses específicos
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))  # Formato de meses
        secax = ax.secondary_xaxis("bottom")  # Eje secundario con años
        secax.xaxis.set_major_locator(mdates.YearLocator())
        secax.xaxis.set_major_formatter(mdates.DateFormatter("\n%Y"))

        ax.tick_params(axis="x", rotation=0, pad=5)
        secax.tick_params(axis="x", rotation=0, pad=15)
        ax.set_ylabel("Number of Records", fontsize=15)

        ax.set_title(f"{variable} {decade_start}'s", fontsize=font_size, fontweight='bold')
        ax.legend()
        ax.grid(True, linestyle="--", alpha=0.6)

        if save_fig:
            filename = f"{path}timeseries/timeseries_{variable}_{decade_start}.png"
            plt.savefig(filename, dpi=400, bbox_inches='tight', facecolor='white')

        plt.show()
        plt.close(fig)
