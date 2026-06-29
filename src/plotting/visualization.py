"""Module providing functions for an easier visualization"""

import json
import matplotlib.pyplot as plt
from matplotlib.colors import from_levels_and_colors, to_hex
import cartopy.crs as ccrs
import cartopy.feature as cfeature
from matplotlib.ticker import FuncFormatter
import matplotlib.dates as mdates
import cmocean
import matplotlib.ticker as mticker

from cartopy.mpl.gridliner import LONGITUDE_FORMATTER, LATITUDE_FORMATTER

from src.utils.xarrayutils import mask_country

INCH_TO_CM = 1. / 2.54
MONTH_NAMES_EN= [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
]


def create_figure_and_axes(
    fig_width=14.0, fig_height=14.0, ncols=1, nrows=1, title=None,
    xlabel=None, ylabel=None, font_size=10, projection=None,
    extent=None, draw_admin_levels=False
):
    """
    Create a Matplotlib figure and axes with optional Cartopy projection.

    Args:
        fig_width (float): Width of the figure in cm. Default is 14.
        fig_height (float): Height of the figure in cm. Default is 14.
        ncols (int): Number of columns in the subplot grid. Default is 1.
        nrows (int): Number of rows in the subplot grid. Default is 1.
        title (str): Title of the entire figure. Default is None.
        xlabel (str): Label for x-axis. Default is None
        ylabel (str): Label for y-axis. Default is None
        font_size (int): Font size for title and axis labels. Default is 10.
        projection (str): Projection type ('latlon' or 'lambert').
            Default is None.
        extent (list): Values [x_min, x_max, y_min, y_max] of axis. Default is
            None
        draw_admin_levels (bool): If True, draw administrative bounds on map.
            Default is False.

    Returns:
        Tuple[plt.Figure, plt.Axes]: The created figure and axes object(s).
    """

    # Define the projection if provided
    proj = None
    if projection == "latlon":
        proj = ccrs.PlateCarree()
    elif projection == "lambert":
        proj = ccrs.LambertConformal(
            central_longitude=0.0,
            central_latitude=40.0,
            standard_parallels=(30, 60)
        )

    # Create figure and axes
    fig, axes = plt.subplots(
        nrows=nrows,
        ncols=ncols,
        figsize=(fig_width * INCH_TO_CM, fig_height * INCH_TO_CM),
        subplot_kw={"projection": proj} if proj else {}
    )
    if title:
        fig.suptitle(title, fontsize=font_size, fontweight='bold')

    # Ensure axes is always a 2D array
    if nrows == 1:
        axes = [axes]
    if ncols == 1:
        axes = [[ax] for ax in axes]

    # Format each axis
    if proj is not None or extent is not None:
        for row in range(nrows):
            for col in range(ncols):
                show_left_labs = col == 0
                show_bot_labs = row == (nrows - 1)
                axes[row][col] = format_axis(
                    axes[row][col],
                    xlabel=xlabel,
                    ylabel=ylabel,
                    extent=extent,
                    font_size=font_size,
                    left_label=show_left_labs,
                    bottom_label=show_bot_labs,
                    draw_admin_levels=draw_admin_levels
                )

    return fig, axes


def format_axis(
    ax,
    title=None,
    xlabel=None,
    ylabel=None,
    extent=None,
    font_size=10,
    left_label=True,
    bottom_label=True,
    draw_admin_levels=False
):
    """
    Format axis with some map features or axis params.

    Args:
        ax (plt.Axes): The axis to format.
        title (str): Title of the plot. Default is None.
        xlabel (str): Label for x-axis. Default is None
        ylabel (str): Label for y-axis. Default is None
        extent (Tuple): Geographic/axis extent (xmin, xmax, ymin, ymax).
            Default is None.
        font_size (int): Font size for title of axis. Default is 10.
        left_label (bool): Show left label. Default is True.
        bottom_label (bool): Show bottom label. Default is True.
        draw_admin_levels (bool): If True, draw administrative bounds on map.
            Default is False.

    """
    if title:
        ax.set_title(title, fontsize=font_size)

    if getattr(ax, 'projection', None) is not None:
        if isinstance(ax.projection, ccrs.Projection):
            ax.add_feature(cfeature.COASTLINE, linewidth=0.3)
            ax.add_feature(cfeature.BORDERS, linewidth=0.3)
            ax.add_feature(cfeature.LAND, facecolor='#D9D9D9')
            if draw_admin_levels:
                ax.add_feature(
                    cfeature.NaturalEarthFeature(
                        'cultural', 'admin_1_states_provinces_lines', '10m'
                    ),
                    linewidth=0.15,
                    edgecolor="black",
                    facecolor="none"
                )

            gridlines = ax.gridlines(
                draw_labels=True,
                x_inline=False,
                y_inline=False,
                linestyle=":",
                alpha=0.7
            )
            gridlines.top_labels = False
            gridlines.right_labels = False
            gridlines.left_labels = left_label
            gridlines.bottom_labels = bottom_label
            gridlines.xlabel_style = {"size": font_size, "rotation": 0}
            gridlines.ylabel_style = {"size": font_size, "rotation": 0}

        if extent is not None:
            ax.set_extent(extent, crs=ccrs.PlateCarree())

    else:
        ax.grid(True, which='both', linestyle=':', linewidth=0.8, alpha=0.7)
        ax.tick_params(
            axis='both', which='major', labelsize=font_size, direction='in'
        )
        if bottom_label:
            ax.set_xlabel(xlabel, size=font_size)
        if left_label:
            ax.set_ylabel(ylabel, size=font_size)
        if extent is not None:
            x_min, x_max, y_min, y_max = extent
            if x_min is not None and x_max is not None:
                ax.set_xlim(x_min, x_max)
            if y_min is not None and y_max is not None:
                ax.set_ylim(y_min, y_max)

    return ax


def english_month_formatter():
    """Descrp."""
    def _formatter(x, pos):
        date = mdates.num2date(x)
        return MONTH_NAMES_EN[date.month - 1]
    return FuncFormatter(_formatter)


def create_colormap_from_json(file_json, name):
    """
    Create a Matplotlib colormap using from_levels_and_colors, ensuring
    discrete intervals.

    Args:
        file_json (str): JSON file with custom palettes.
        name (str): Name of the colormap.

    """
    breaks, colors, extend = load_palette_attrs_from_json(file_json, name)
    cmap = from_levels_and_colors(breaks, colors, extend=extend)
    return cmap


def load_palette_attrs_from_json(file_json, name):
    """
    Load a specific color palette from a JSON file.

    Parameters:
        file_json (str): Path to the JSON file.
        name (str): Name of the palette to load.

    """
    with open(file_json, 'r', encoding='utf-8') as file:
        data = json.load(file)

    if name not in data:
        raise ValueError(f"Palette '{name}' not found in '{file_json}'.")

    palette = data[name]
    breaks = palette["breaks"]
    colors = [tuple(color) for color in palette["colors"]]
    extend = palette["extend"]
    return breaks, colors, extend


def load_n_hex_colors(palette_name, n=256):
    """
    Returns a list of hex colours from a palette name.

    Args:
        palette_name (str): Name of the palette.
        n (int): number of colours to discretise the palette. Default is 256.
    """
    if palette_name == "dense":
        cmap = cmocean.cm.dense
        return [to_hex(cmap(i)) for i in range(n)]
    else:
        raise ValueError(f"Palette '{palette_name}' not found. Try 'dense'")



def plot_map(df=None, ds=None, ax=None, figsize=(8,6), title="Kriging de precipitación 24h",
                mask_sea=True, contour=False, limits=[-10, 5, 35, 45],
                x_var='lon', y_var='lat', varname='p24h'):
    """

    """
    cmap, norm = create_colormap_from_json('/home/esp9013/GIT/colormaps_antonio.json', 'aplicaciones')

    if ax is None:
        fig, ax = plt.subplots(
            figsize=figsize,
            subplot_kw={"projection": ccrs.LambertAzimuthalEqualArea()}
        )

        plot_colorbar = True
    else:
        plot_colorbar = False

    pc = None

    if ds is not None:
        if mask_sea:
            ds = mask_country(ds, ('Spain', 'Portugal', 'France'))

        if contour:
            pc = ax.contourf(
                ds[x_var], ds[y_var], ds.values,  # vmin/vmax opcionales
                cmap=cmap, norm=norm, levels=np.append(norm.boundaries, 270),
                transform=ccrs.PlateCarree()
            )
            cl = ax.contour(
                ds[x_var], ds[y_var], ds.values,
                levels=norm.boundaries[1:], colors='k', linewidths=0.2,
                transform=ccrs.PlateCarree()
            )
            ax.clabel(cl, inline=True, fontsize=4, fmt='%d mm')
        else:
            pc = ax.pcolormesh(
                ds[x_var], ds[y_var], ds.values,
                cmap=cmap, norm=norm,
                transform=ccrs.PlateCarree()
            )

    if df is not None:
        pc = ax.scatter(
            df[x_var], df[y_var], 5, c=df[varname],
            cmap=cmap, norm=norm,
            transform=ccrs.PlateCarree()
        )

    # Features
    ax.coastlines(resolution="10m", linewidth=0.8)
    ax.add_feature(cfeature.BORDERS, linewidth=0.5, linestyle=":")
    ax.add_feature(cfeature.LAND, facecolor="lightgray", alpha=0.3)

    # Gridlines (etiquetas solo en el de la izquierda para no saturar)
    gl = ax.gridlines(draw_labels=True, dms=True, x_inline=False, y_inline=False)
    gl.right_labels = False
    gl.top_labels = False

    # Extensión peninsular
    ax.set_extent(limits, crs=ccrs.PlateCarree())

    ax.set_title(title, fontsize=12, fontweight='bold')

    if plot_colorbar:
        # Colorbar
        cbar = plt.colorbar(pc, ax=ax, shrink=0.7, pad=0.05)
        cbar.set_label("Precipitación 24h (mm)")

    return pc  # devuelve el mappable para colorbar externo




def make_map(limits=[-6, 37, 31.0, 45.5], subplot_dim=None, title=None, continents=False, landres='10m',
             fsize=12, xloc=None, yloc=None, ax=None):
    """ Plot Basemap
            ax, gl = make_map( limits, continents, subplot_dim, landres)
            To plot any data over the map use when plotting  'transform=gl.crs'  """

    if ax is None:
        if subplot_dim==None:
            ax = plt.subplot(111,projection=ccrs.Mercator())

        else:
            if type(subplot_dim)==int:
                subplot_dim = [int(s) for s in str(subplot_dim)]

            ax = plt.subplot(subplot_dim[0], subplot_dim[1], subplot_dim[2], projection=ccrs.Mercator())

    ax.set_extent(limits, crs=ccrs.PlateCarree())

    # configure nice plot
    gl = ax.gridlines(crs=ccrs.PlateCarree(), draw_labels=True, linewidth=0)

    gl.bottom_labels = True
    gl.left_labels = True

    if xloc:
        gl.xlocator = mticker.FixedLocator(xloc)
    if yloc:
        gl.ylocator = mticker.FixedLocator(yloc)

    gl.xformatter = LONGITUDE_FORMATTER
    gl.yformatter = LATITUDE_FORMATTER
    gl.xlabel_style = {'size': fsize}
    gl.ylabel_style = {'size': fsize}

    # Add continents and coastline as a festure
    if continents==True:
        land = cfeature.NaturalEarthFeature('physical', 'land', landres,
                                            edgecolor='face',
                                            facecolor=[0.94,0.94,0.94])#cfeature.COLORS['land'])
        ax.add_feature(land)
        ax.coastlines(resolution=landres)
    else:
        ax.coastlines('10m')

    if title:
        ax.set_title(title, fontsize=fsize, fontweight='bold')


    return ax, gl
