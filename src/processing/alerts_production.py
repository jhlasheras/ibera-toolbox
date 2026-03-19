import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

def detectar_anomalias(series, window=24, sigma=3):
    """
    Detecta valores anómalos en una serie temporal basados en desviación de la media móvil.
    """
    roll_mean = series.rolling(window=window, min_periods=1, center=True).mean()
    residuales = series - roll_mean
    std = residuales.std()
    umbral_sup = roll_mean + sigma * std
    umbral_inf = roll_mean - sigma * std
    
    # Separar anomalías positivas y negativas
    anomalias_positivas = series > umbral_sup
    anomalias_negativas = series < umbral_inf
    
    return anomalias_positivas, anomalias_negativas


def agrupar_anomalias(sub, mask_pos, mask_neg, colname, var, tipo):
    """
    Agrupa anomalías consecutivas en intervalos y devuelve lista de dicts.
    Distingue entre anomalías positivas y negativas.
    """
    resultados = []
    
    # Procesar anomalías positivas
    if mask_pos.sum() > 0:
        idx = np.where(mask_pos.values)[0]
        grupos = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
        
        for g in grupos:
            inicio = sub.iloc[g[0]]["dtg"]
            fin = sub.iloc[g[-1]]["dtg"]
            valores = sub.iloc[g][colname].values
            valor_min = valores.min()
            valor_max = valores.max()
            
            if inicio == fin:
                periodo = inicio.strftime("%Y-%m-%d (%HZ)")
            else:
                periodo = f"{inicio.strftime('%Y-%m-%d (%HZ)')} - {fin.strftime('%Y-%m-%d (%HZ)')}"
            
            resultados.append({
                "Variable": var,
                "Tipo": tipo,
                "Tipo Anomalía": "Positiva",
                "Periodo": periodo,
                "Valor Mínimo": valor_min,
                "Valor Máximo": valor_max
            })
    
    # Procesar anomalías negativas
    if mask_neg.sum() > 0:
        idx = np.where(mask_neg.values)[0]
        grupos = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
        
        for g in grupos:
            inicio = sub.iloc[g[0]]["dtg"]
            fin = sub.iloc[g[-1]]["dtg"]
            valores = sub.iloc[g][colname].values
            valor_min = valores.min()
            valor_max = valores.max()
            
            if inicio == fin:
                periodo = inicio.strftime("%Y-%m-%d (%HZ)")
            else:
                periodo = f"{inicio.strftime('%Y-%m-%d (%HZ)')} - {fin.strftime('%Y-%m-%d (%HZ)')}"
            
            resultados.append({
                "Variable": var,
                "Tipo": tipo,
                "Tipo Anomalía": "Negativa",
                "Periodo": periodo,
                "Valor Mínimo": valor_min,
                "Valor Máximo": valor_max
            })
    
    return resultados


def plot_obname_rows_norm_alert(df, obname, window="24H", weighted_bias=True, nobs_mode="mean",
                          fill_obs=False, min_periods=1, legend_loc="upper left",
                          sigma=3, anomaly_window=24):
    """
    Gráfico con normalización individual + tabla de estadísticas + tabla de anomalías.
    Devuelve además un DataFrame con las anomalías PUNTO A PUNTO,
    mientras que en la figura se muestran intervalos agrupados.
    """
    d0 = df[df["obname"] == obname].copy()
    if d0.empty:
        print(f"No hay datos para obname={obname}")
        return pd.DataFrame()

    # calcula rolling si falta
    if not {"fg_bias_win","nobs_win"}.issubset(d0.columns):
        d0 = add_running_stats(d0, window=window, weighted_bias=weighted_bias,
                               nobs_mode=nobs_mode, min_periods=min_periods)

    # sólo varnames con alguna observación total
    var_ok = (d0.groupby("varname")["nobs_total_sum"].sum() > 0)
    varlist = sorted(var_ok[var_ok].index.tolist())
    if not varlist:
        print(f"{obname}: sin varnames con observaciones.")
        return pd.DataFrame()

    # Crear figura con tres subplots: gráfico + tabla stats + tabla anomalías
    fig = plt.figure(figsize=(12, 10))  # Aumentado ligeramente para acomodar más columnas
    gs = plt.GridSpec(3, 1, height_ratios=[3, 1, 1.2])  
    
    ax_left = plt.subplot(gs[0])
    ax_right = ax_left.twinx()
    
    colors = plt.cm.Set1(np.linspace(0, 1, len(varlist)))
    color_dict = dict(zip(varlist, colors))
    
    legend_handles = []
    legend_labels = []
    
    stats_data = []
    anomalies_data = []            # agrupadas (para tabla en figura)
    anomalies_data_dataframe = []  # punto a punto (para devolver como DF)
    
    for var in varlist:
        sub = d0[d0["varname"] == var].sort_values("dtg").dropna(subset=["fg_bias_win", "nobs_win"])
        if len(sub) == 0:
            continue
            
        color_var = color_dict[var]
        
        # Estadísticas
        bias_data = sub["fg_bias_win"].values
        nobs_data = sub["nobs_win"].values
        stats_data.append({
            'Variable': var,
            'FG Bias Min': bias_data.min(),
            'FG Bias Max': bias_data.max(), 
            'FG Bias Mean': bias_data.mean(),
            'Nobs Min': nobs_data.min(),
            'Nobs Max': nobs_data.max(),
            'Nobs Mean': nobs_data.mean()
        })
        
        # Normalización
        bias_range = bias_data.max() - bias_data.min() or 1e-10
        nobs_range = nobs_data.max() - nobs_data.min() or 1e-10
        bias_norm = (bias_data - bias_data.min()) / bias_range
        nobs_norm = (nobs_data - nobs_data.min()) / nobs_range
        
        offset = varlist.index(var) * 0.1
        bias_norm += offset
        nobs_norm += offset
        
        # Gráfico
        ln_bias, = ax_left.plot(sub["dtg"], bias_norm, color=color_var, linewidth=2, label=f"bias {var}")
        ln_nobs, = ax_right.plot(sub["dtg"], nobs_norm, linestyle="--", color=color_var, linewidth=1.5, label=f"nobs {var}")
        legend_handles.extend([ln_bias, ln_nobs])
        legend_labels.extend([f"bias {var}", f"nobs {var}"])
        
        # --- ANOMALÍAS ---
        anom_bias_pos, anom_bias_neg = detectar_anomalias(sub["fg_bias_win"], window=anomaly_window, sigma=sigma)
        anom_nobs_pos, anom_nobs_neg = detectar_anomalias(sub["nobs_win"], window=anomaly_window, sigma=sigma)
        
        # Marcar en gráfico (diferentes colores para positivas y negativas)
        ax_left.scatter(sub["dtg"][anom_bias_pos], bias_norm[anom_bias_pos], color="orange", marker="o", s=40, zorder=5, label=f"Anom Bias+ {var}")
        ax_left.scatter(sub["dtg"][anom_bias_neg], bias_norm[anom_bias_neg], color="blue", marker="o", s=40, zorder=5, label=f"Anom Bias- {var}")
        ax_right.scatter(sub["dtg"][anom_nobs_pos], nobs_norm[anom_nobs_pos], color="orange", marker="x", s=40, zorder=5, label=f"Anom Nobs+ {var}")
        ax_right.scatter(sub["dtg"][anom_nobs_neg], nobs_norm[anom_nobs_neg], color="blue", marker="x", s=40, zorder=5, label=f"Anom Nobs- {var}")
        
        # Agrupar anomalías en intervalos (para la tabla de la figura)
        anomalies_data.extend(agrupar_anomalias(sub, anom_bias_pos, anom_bias_neg, "fg_bias_win", var, "Bias"))
        anomalies_data.extend(agrupar_anomalias(sub, anom_nobs_pos, anom_nobs_neg, "nobs_win", var, "Nobs"))
        
        # Guardar todas las anomalías punto a punto (para el DF devuelto)
        for dt, val in sub.loc[anom_bias_pos, ["dtg", "fg_bias_win"]].itertuples(index=False):
            anomalies_data_dataframe.append({
                "Variable": var,
                "Tipo": "Bias",
                "Tipo Anomalía": "Positiva",
                "Periodo": dt.strftime("%Y-%m-%d %H:%M"),
                "Valor": val
            })
        for dt, val in sub.loc[anom_bias_neg, ["dtg", "fg_bias_win"]].itertuples(index=False):
            anomalies_data_dataframe.append({
                "Variable": var,
                "Tipo": "Bias",
                "Tipo Anomalía": "Negativa",
                "Periodo": dt.strftime("%Y-%m-%d %H:%M"),
                "Valor": val
            })
        for dt, val in sub.loc[anom_nobs_pos, ["dtg", "nobs_win"]].itertuples(index=False):
            anomalies_data_dataframe.append({
                "Variable": var,
                "Tipo": "Nobs",
                "Tipo Anomalía": "Positiva",
                "Periodo": dt.strftime("%Y-%m-%d %H:%M"),
                "Valor": val
            })
        for dt, val in sub.loc[anom_nobs_neg, ["dtg", "nobs_win"]].itertuples(index=False):
            anomalies_data_dataframe.append({
                "Variable": var,
                "Tipo": "Nobs",
                "Tipo Anomalía": "Negativa",
                "Periodo": dt.strftime("%Y-%m-%d %H:%M"),
                "Valor": val
            })
    
      # Configuración gráfico
    ax_left.set_ylabel("FG Bias (normalizado)", color="black")
    ax_right.set_ylabel("FG Nobs (normalizado)", color="black")
    ax_left.grid(True, linestyle=":", alpha=0.6)
    ax_left.set_title(f"{obname} · window={window} · nobs={nobs_mode} · weighted_bias={weighted_bias}")
    
    # Primero añadir la leyenda principal
    legend_main = ax_left.legend(legend_handles, legend_labels, loc=legend_loc, ncol=2, frameon=True, fontsize=9)
    ax_left.add_artist(legend_main)  # Esto es crucial para mantener la leyenda
    
    # Luego añadir la leyenda de marcadores de anomalías en esquina inferior derecha
    from matplotlib.lines import Line2D
    marker_legend_elements = [
        Line2D([0], [0], marker='o', color='w', markerfacecolor='orange', markersize=8, label='Anom. FG Bias +'),
        Line2D([0], [0], marker='o', color='w', markerfacecolor='blue', markersize=8, label='Anom. FG Bias -'),
        Line2D([0], [0], marker='x', color='orange', markersize=8, label='Anom. Nobs +'),
        Line2D([0], [0], marker='x', color='blue', markersize=8, label='Anom. Nobs -')
    ]
    
    legend_markers = ax_left.legend(handles=marker_legend_elements, loc='lower right', frameon=True, 
                                   fontsize=8, title_fontsize=9)
    ax_left.add_artist(legend_markers)
    # --- TABLA DE ESTADÍSTICAS ---
    if stats_data:
        ax_table = plt.subplot(gs[1])
        ax_table.axis('off')
        table_data = [
            [s['Variable'], f"{s['FG Bias Min']:.4f}", f"{s['FG Bias Max']:.4f}", f"{s['FG Bias Mean']:.4f}",
             f"{s['Nobs Min']:.0f}", f"{s['Nobs Max']:.0f}", f"{s['Nobs Mean']:.0f}"]
            for s in stats_data
        ]
        cols = ['Variable', 'FG Bias Min', 'FG Bias Max', 'FG Bias Mean', 'Nobs Min', 'Nobs Max', 'Nobs Mean']
        table = ax_table.table(cellText=table_data, colLabels=cols, cellLoc='center', loc='center', bbox=[0.05, 0, 0.9, 0.9])
        table.auto_set_font_size(False); table.set_fontsize(9); table.scale(1, 1.3)
        for i in range(len(cols)):
            table[(0, i)].set_facecolor('#40466e'); table[(0, i)].set_text_props(color='white', weight='bold')
    
    # --- TABLA DE ANOMALÍAS AGRUPADAS ---
    if anomalies_data:
        ax_anom = plt.subplot(gs[2])
        ax_anom.axis('off')
        table_data = []
        for a in anomalies_data:
            if a['Tipo'] == "Bias":
                valor_str = f"{a['Valor Mínimo']:.4f} - {a['Valor Máximo']:.4f}"
            else:
                valor_str = f"{a['Valor Mínimo']:.0f} - {a['Valor Máximo']:.0f}"
            
            table_data.append([
                a['Variable'], 
                a['Tipo'], 
                a['Tipo Anomalía'],
                a['Periodo'], 
                valor_str
            ])
        
        cols = ['Variable', 'Tipo', 'Anomalía', 'Periodo', 'Valor (Min-Max)']
        table = ax_anom.table(cellText=table_data, colLabels=cols, cellLoc='center', loc='center', bbox=[0.05, 0, 1, 1.2])
        table.auto_set_font_size(False); table.set_fontsize(8); table.scale(1, 1.3)
        
        # Colorear filas según tipo de anomalía
        for i in range(len(anomalies_data) + 1):
            for j in range(len(cols)):
                if i == 0:  # Encabezado
                    table[(i, j)].set_facecolor('#40466e')
                    table[(i, j)].set_text_props(color='white', weight='bold')
                else:
                    # Colorear según tipo de anomalía
                    if table_data[i-1][2] == "Positiva":
                        table[(i, j)].set_facecolor('coral')  # Rojo claro para positivas
                    else:
                        table[(i, j)].set_facecolor('powderblue')  # Azul claro para negativas
    
    plt.tight_layout()
    plt.show()
    
    return pd.DataFrame(anomalies_data_dataframe)
