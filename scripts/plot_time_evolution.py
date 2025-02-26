import pandas as pd
import xarray as xr
import numpy as np
import matplotlib.pyplot as plt
from visualization import create_figure_and_axes

def plot_time(path, fuentes, variable, title, fig_width=20, fig_height=5, save_fig=False):
    """
    Genera un gráfico de barras apiladas con datos de distintas fuentes usando create_figure_and_axes.

    Args:
        path (str): Ruta base donde se encuentran los archivos NetCDF.
        fuentes (list): Lista de fuentes de datos (ej. ["SIAR", "BDAUT", "SEMA"]).
        variable (str): Nombre de la variable a analizar (ej. "pcp24h").
        title (str): Título del gráfico.
        fig_width (int, optional): Ancho de la figura. Default 20.
        fig_height (int, optional): Altura de la figura. Default 5.
        save_fig (bool, optional): Guarda la imagen si es True.

    Returns:
        None
    """
    
    dataframes = []

    for fuente in fuentes:
        # Cargar los datos NetCDF
        dataset = xr.open_dataset(f"{path}/{fuente}/n_records_{variable}_{fuente}.nc")
        
        # Agrupar por año
        dataset_year = dataset.groupby('time.year')

        # Extraer los años
        years = np.array(list(dataset_year.groups.keys()))
        
        # Calcular número de datos por año
        num_data = [dataset_year[i][f"n_records_{variable}"].shape[0] * 
                    dataset_year[i][f"n_records_{variable}"].shape[1] for i in years]

        # Crear DataFrame
        df = pd.DataFrame({"Year": years, fuente: num_data})
        dataframes.append(df)
        
        #Cierre del dataset
        dataset.close() 

    # Combinar todos los DataFrames
    df_combined = dataframes[0]
    for df in dataframes[1:]:
        df_combined = pd.merge(df_combined, df, on="Year", how="outer")

    # Reemplazar NaN con 0
    df_combined.fillna(0, inplace=True)
    
    # Ordenar por año
    df_combined.sort_values(by="Year", inplace=True)
    df_combined.set_index("Year", inplace=True)

    # Crear la figura usando visualization.py
    fig, axes = create_figure_and_axes(
        fig_width=fig_width, 
        fig_height=fig_height, 
        title=title,
        ncols=1, 
        nrows=1
    )

    ax = axes[0][0]  # Extraer el primer eje

    # Graficar barras apiladas
    df_combined.plot(kind="bar", stacked=True, colormap="coolwarm", ax=ax)

    # Etiquetas y formato
    ax.set_ylabel('Number of data (sum)', fontsize=15)
    ax.set_xlabel('Year', fontsize=15)

    # Ajuste de leyenda
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles, labels, title="", prop={'size': 15})

    # Guardar la figura si es necesario
    if save_fig:
        fig.savefig(f"{path}{variable}_num.jpg", format='jpg', dpi=400, facecolor='white', bbox_inches='tight')

    # Mostrar el gráfico
    plt.show()
    plt.close(fig)
    
    return (df_combined)
