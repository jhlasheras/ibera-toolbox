import seaborn as sns
import matplotlib.pyplot as plt
from scipy.stats import pearsonr
import numpy as np
import pandas as pd

def plot_heat_scatter_reg(df, variables, title='', density=True):
    """  """
    vx = list(variables.keys())[0]
    vy = list(variables.keys())[1]
    
    # Calculate correlation
    r, p_value = pearsonr(df[vx], df[vy])


    # Create figure
    fig, ax = plt.subplots(figsize=(8, 6))
    sns.set(style="whitegrid")
    
    
    if density == True:   # Plot density 

        # Create bins
        x_bins = np.arange(df[vx].min(), df[vx].max() + 0.5, 1)
        y_bins = np.arange(df[vy].min(), df[vy].max() + 0.5, 1)
        
        # Binning
        binned = pd.DataFrame({
            'x_bin': pd.cut(df[vx], bins=x_bins),
            'y_bin': pd.cut(df[vy], bins=y_bins)
        })
        
        # Count points per bin
        heatmap_data = binned.value_counts().reset_index(name='count')
        
        # bin center
        heatmap_data['x_center'] = heatmap_data['x_bin'].apply(lambda x: x.mid)
        heatmap_data['y_center'] = heatmap_data['y_bin'].apply(lambda x: x.mid)
    
        # Plot heatmap (density scatter plot)
        sc = ax.scatter(
            heatmap_data['x_center'],
            heatmap_data['y_center'],
            s=10,
            c=heatmap_data['count'],
            cmap='Spectral_r',
            vmax=50,
            alpha=0.6
        )

        # Colorbar
        cbar = plt.colorbar(sc, ax=ax)
        cbar.set_label("obs per point")
        
    else:        # regular scatter plot
        
        sc = ax.scatter(
            df[vx],
            df[vy],
            alpha=0.7,
            edgecolor="w",
            s=30, 
        )
        
    # Línear  regresion (over original dataset)
    sns.regplot(
        data=df,
        x=vx,
        y=vy,
        scatter=False,
        ax=ax,
        color="red"
    )
    
    # y = x
    lims = [
        np.min([df[vx].min(), df[vy].min()]),
        np.max([df[vx].max(), df[vy].max()])
    ]
    ax.plot(lims, lims, '--', color='gray', label='y = x')

    # Equal axis lims
    ax.set_xlim(lims)
    ax.set_ylim(lims)
    ax.set_aspect('equal', adjustable='box')
    
    # Titles and legend 
    ax.set_xlabel(variables[vx])
    ax.set_ylabel(variables[vy])
    ax.set_title(f"{variables[vx]} vs {variables[vy]}\n{title}", fontweight='bold')

    # Agregate r to legend
    ax.plot([], [], color="red", label=f"r = {r:.2f}")
    ax.legend()

    plt.tight_layout()
    plt.show()

    return fig




def equitable_threat_score(obs_bin, mod_bin):
    H  = np.sum((obs_bin == 1) & (mod_bin == 1))
    M  = np.sum((obs_bin == 1) & (mod_bin == 0))
    FA = np.sum((obs_bin == 0) & (mod_bin == 1))
    N  = len(obs_bin)

    Hc = ((H + M) * (H + FA)) / N

    denom = H + M + FA - Hc
    if denom == 0:
        return np.nan
    return (H - Hc) / denom


def calculate_ets_intervals(df, thresholds=[0.2, 1.5, 5, 10, 20, 40, 80, 120]):
    """
    Calcula ETS para intervalos:
      < t0,
      (t0, t1],
      (t1, t2],
      ...
      (t_{n-1}, t_n],
      > t_n
    """
    obs = df["PRECIP"].values
    mod = df["val"].values

    ets_values = []
    interval_labels = []

    # 1) Primer intervalo: obs < t0
    t0 = thresholds[0]
    obs_bin = obs < t0
    mod_bin = mod < t0
    ets_values.append(equitable_threat_score(obs_bin.astype(int),
                                             mod_bin.astype(int)))
    interval_labels.append(f"< {t0}")

    # 2) Intervalos intermedios: (ti, ti+1]
    for low, high in zip(thresholds[:-1], thresholds[1:]):
        obs_bin = (obs > low) & (obs <= high)
        mod_bin = (mod > low) & (mod <= high)
        ets_values.append(equitable_threat_score(obs_bin.astype(int),
                                                 mod_bin.astype(int)))
        interval_labels.append(f"({low}, {high}]")

    # 3) Último intervalo: obs > t_n
    tn = thresholds[-1]
    obs_bin = obs > tn
    mod_bin = mod > tn
    ets_values.append(equitable_threat_score(obs_bin.astype(int),
                                             mod_bin.astype(int)))
    interval_labels.append(f"> {tn}")

    return interval_labels, ets_values


