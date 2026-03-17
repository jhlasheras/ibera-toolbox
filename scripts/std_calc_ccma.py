#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generador de DataFrame acumulativo de estaciones malas.

Script unificado para procesar distintos streams IBERA a partir de los ficheros
ccma.db, con posibilidad de excluir determinados tipos de observación.
"""

import argparse
import gc
import glob
import os
import sqlite3
import warnings
from datetime import datetime

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=FutureWarning)


class Config:
    def __init__(
        self,
        input_stream,
        output_stream,
        base_dir,
        output_file,
        historical_file,
        detalle_file,
        last_date_file,
        exclude_obnames=(),
        exclude_satellite=True,
        std_multiplier=3.0,
        min_duration_days=30,
        description_suffix="",
    ):
        self.input_stream = input_stream
        self.output_stream = output_stream
        self.base_dir = base_dir
        self.output_file = output_file
        self.historical_file = historical_file
        self.detalle_file = detalle_file
        self.last_date_file = last_date_file
        self.exclude_obnames = exclude_obnames
        self.exclude_satellite = exclude_satellite
        self.std_multiplier = std_multiplier
        self.min_duration_days = min_duration_days
        self.description_suffix = description_suffix


def build_config(
    input_stream,
    output_stream=None,
    exclude_obnames=None,
    exclude_satellite=True,
    std_multiplier=4.0,
    min_duration_days=30,
):
    input_stream = input_stream.upper()
    output_stream = (output_stream or input_stream).upper()
    default_excludes = ["iasi"]
    excludes = tuple(
        sorted({name.strip().lower() for name in (default_excludes + list(exclude_obnames or [])) if name and name.strip()})
    )

    suffix_parts = []
    if excludes:
        suffix_parts.append("excluye: {0}".format(", ".join(excludes)))
    if exclude_satellite:
        suffix_parts.append("sin satelite")
    if std_multiplier != 4.0:
        suffix_parts.append("std x {0}".format(std_multiplier))
    if min_duration_days != 30:
        suffix_parts.append("min {0} dias".format(min_duration_days))
    suffix = ""
    if suffix_parts:
        suffix = " - " + " | ".join(suffix_parts)

    return Config(
        input_stream=input_stream,
        output_stream=output_stream,
        base_dir=f"/MASIVO/pharmonie/ibera_obsmon/{input_stream}/extract/ccma/",
        output_file=f"/MASIVO/pno/fg_dep_analysis/{output_stream}/estaciones_malas_acumulativo.pkl",
        historical_file=f"/MASIVO/pno/fg_dep_analysis/{output_stream}/estaciones_malas_historico.csv",
        detalle_file=f"/MASIVO/pno/fg_dep_analysis/{output_stream}/detalle_estaciones_malas.pkl",
        last_date_file=f"/MASIVO/pno/fg_dep_analysis/{output_stream}/ultima_fecha_analizada.txt",
        exclude_obnames=excludes,
        exclude_satellite=exclude_satellite,
        std_multiplier=std_multiplier,
        min_duration_days=min_duration_days,
        description_suffix=suffix,
    )


PRESET_CONFIGS = {
    "ibera1": build_config("IBERA1"),
    "ibera2": build_config("IBERA2"),
    "ibera3": build_config("IBERA3"),
    "ibera4": build_config("IBERA4"),
    "ibera3_siniasi": build_config("IBERA3"),
}


try:
    pd.options.mode.copy_on_write = True
except Exception:
    pass


def obtener_ultima_fecha_analizada(config):
    try:
        if os.path.exists(config.last_date_file):
            with open(config.last_date_file, "r") as f:
                fecha_str = f.read().strip()
                return datetime.strptime(fecha_str, "%Y%m%d%H")
        return None
    except Exception as e:
        print(f"Error leyendo última fecha analizada: {e}")
        return None


def guardar_ultima_fecha_analizada(config, fecha):
    try:
        os.makedirs(os.path.dirname(config.last_date_file), exist_ok=True)
        with open(config.last_date_file, "w") as f:
            f.write(fecha.strftime("%Y%m%d%H"))
        print(f"Última fecha analizada guardada: {fecha.strftime('%Y%m%d%H')}")
    except Exception as e:
        print(f"Error guardando última fecha analizada: {e}")


def obtener_archivos_desde_fecha(base_dir, fecha_inicio=None, max_archivos=None):
    pattern = os.path.join(base_dir, "*/ccma.db")
    all_files = sorted(glob.glob(pattern))

    if not all_files:
        raise FileNotFoundError(f"No se encontraron ccma.db bajo: {base_dir}")

    archivos_filtrados = []

    for archivo in all_files:
        try:
            if fecha_inicio is not None:
                dir_name = os.path.basename(os.path.dirname(archivo))
                if len(dir_name) == 10 and dir_name.isdigit():
                    archivo_fecha = datetime.strptime(dir_name, "%Y%m%d%H")
                    if archivo_fecha < fecha_inicio:
                        continue

            archivos_filtrados.append(archivo)

            if max_archivos is not None and len(archivos_filtrados) >= max_archivos:
                break

        except Exception as e:
            print(f"Error procesando fecha del archivo {archivo}: {e}")
            archivos_filtrados.append(archivo)

    return archivos_filtrados


def obtener_fecha_maxima_archivos(archivos):
    fechas = []
    for archivo in archivos:
        try:
            dir_name = os.path.basename(os.path.dirname(archivo))
            if len(dir_name) == 10 and dir_name.isdigit():
                fechas.append(datetime.strptime(dir_name, "%Y%m%d%H"))
        except Exception:
            continue
    return max(fechas) if fechas else None


def _read_one_db_station_sat_optimized(config, db_path, chunksize=200000):
    try:
        with sqlite3.connect(db_path, timeout=30.0) as con:
            try:
                con.execute("PRAGMA journal_mode=WAL;")
                con.execute("PRAGMA synchronous=OFF;")
                con.execute("PRAGMA temp_store=MEMORY;")
                con.execute("PRAGMA mmap_size=30000000000;")
            except Exception:
                pass

            con.text_factory = lambda b: b.decode(errors="ignore")

            where_clauses = [
                "fg_dep IS NOT NULL",
                "statid IS NOT NULL",
            ]
            if config.exclude_obnames:
                quoted = ", ".join(f"'{name}'" for name in config.exclude_obnames)
                where_clauses.append(f"LOWER(obname) NOT IN ({quoted})")
            if config.exclude_satellite:
                where_clauses.append("statid NOT LIKE '%@%'")

            q = f"""
                SELECT DTG, obname, statid, varname, level, fg_dep, latitude, longitude
                FROM usage
                WHERE {' AND '.join(where_clauses)}
            """

            chunk_list = []
            for chunk in pd.read_sql_query(q, con, chunksize=chunksize):
                if chunk.empty:
                    continue

                for c in ["DTG", "obname", "statid", "varname", "level", "fg_dep", "latitude", "longitude"]:
                    if c not in chunk.columns:
                        chunk[c] = np.nan

                dtg_str = chunk["DTG"].astype(str).str.slice(0, 10)
                chunk["DTG"] = pd.to_datetime(dtg_str, format="%Y%m%d%H", errors="coerce")

                try:
                    chunk["statid"] = chunk["statid"].astype("category")
                    chunk["obname"] = chunk["obname"].astype("category")
                    chunk["varname"] = chunk["varname"].astype("category")
                except Exception:
                    pass

                try:
                    chunk["level"] = pd.to_numeric(chunk["level"], errors="coerce").astype("Int32")
                except Exception:
                    pass

                for col in ["fg_dep", "latitude", "longitude"]:
                    if col in chunk.columns:
                        try:
                            chunk[col] = pd.to_numeric(chunk[col], errors="coerce").astype("float32")
                        except Exception:
                            pass

                chunk = chunk.dropna(subset=["DTG", "statid"])
                if not chunk.empty:
                    chunk_list.append(chunk)

            if not chunk_list:
                return pd.DataFrame()

            df = pd.concat(chunk_list, ignore_index=True, copy=False)
            df["DTG"] = pd.to_datetime(df["DTG"], errors="coerce")
            return df.dropna(subset=["DTG", "statid"])
    except Exception as e:
        print(f"Error leyendo {db_path}: {e}")
        return pd.DataFrame()


def obtener_fecha_desde_path(db_path: str):
    try:
        dir_name = os.path.basename(os.path.dirname(db_path))
        if len(dir_name) == 10 and dir_name.isdigit():
            return datetime.strptime(dir_name, "%Y%m%d%H")
    except Exception:
        pass
    return None


def procesar_archivo_individual(config, db_path):
    try:
        print(f"  Procesando: {os.path.basename(os.path.dirname(db_path))}")
        df = _read_one_db_station_sat_optimized(config, db_path)
        if df.empty:
            return pd.DataFrame()

        df["DTG"] = pd.to_datetime(df["DTG"], errors="coerce")
        df = df.dropna(subset=["DTG", "statid"])
        if df.empty:
            return pd.DataFrame()

        group_stats = (
            df.groupby(["DTG", "obname", "level", "varname"], observed=True)["fg_dep"]
            .agg(["mean", "std", "count"])
            .reset_index()
            .rename(
                columns={
                    "mean": "mean_fg_dep_group",
                    "std": "std_fg_dep_group",
                    "count": "count_fg_dep_group",
                }
            )
        )

        group_stats = group_stats[group_stats["count_fg_dep_group"] >= 5].drop(columns=["count_fg_dep_group"])
        df = df.merge(group_stats, on=["DTG", "obname", "level", "varname"], how="left")

        df["upper_limit"] = df["mean_fg_dep_group"] + config.std_multiplier * df["std_fg_dep_group"]
        df["lower_limit"] = df["mean_fg_dep_group"] - config.std_multiplier * df["std_fg_dep_group"]
        df["is_bad"] = (df["fg_dep"] > df["upper_limit"]) | (df["fg_dep"] < df["lower_limit"])
        df["archivo_fecha"] = obtener_fecha_desde_path(db_path)
        df["procesado_en"] = datetime.now()

        print(f"    ✓ Observaciones: {len(df)}, Malas: {int(df['is_bad'].sum())}")
        return df
    except Exception as e:
        print(f"Error procesando archivo {db_path}: {e}")
        return pd.DataFrame()
    finally:
        gc.collect()


def evaluar_secuencias_temporales(df_completo, min_duration_days=30):
    if df_completo.empty:
        return pd.DataFrame()

    print("Evaluando secuencias temporales sobre todos los datos...")

    cols_needed = ["statid", "obname", "level", "varname", "DTG", "is_bad", "latitude", "longitude"]
    df_completo = df_completo[[c for c in cols_needed if c in df_completo.columns]].copy()

    df_bad_only = df_completo[df_completo["is_bad"] == True].copy()
    if df_bad_only.empty:
        return pd.DataFrame()

    print(f"  Observaciones malas para análisis temporal: {len(df_bad_only)}")

    resultados = []

    for (statid, obname, level, varname), group in df_bad_only.groupby(
        ["statid", "obname", "level", "varname"], observed=True
    ):
        group = group.sort_values("DTG", kind="mergesort").reset_index(drop=True)
        if len(group) < 2:
            continue

        group["diff_days"] = group["DTG"].diff().dt.total_seconds() / (24 * 3600)
        group["break"] = (group["diff_days"] > 3) | (group["diff_days"].isna())
        group["seq_id"] = group["break"].cumsum()

        secuencias_iniciales = []
        for _, seq in group.groupby("seq_id", observed=True):
            if len(seq) < 2:
                continue
            inicio, fin = seq["DTG"].min(), seq["DTG"].max()
            secuencias_iniciales.append(
                {
                    "inicio": inicio,
                    "fin": fin,
                    "duracion": (fin - inicio).days,
                    "num_registros": len(seq),
                }
            )

        secuencias_finales, actual = [], None
        for seq in secuencias_iniciales:
            if actual is None:
                actual = seq.copy()
            else:
                gap = (seq["inicio"] - actual["fin"]).days
                if gap <= 3:
                    actual["fin"] = seq["fin"]
                    actual["duracion"] = (actual["fin"] - actual["inicio"]).days
                    actual["num_registros"] += seq["num_registros"]
                else:
                    if actual["duracion"] >= min_duration_days:
                        secuencias_finales.append(actual)
                    actual = seq.copy()
        if actual and actual["duracion"] >= min_duration_days:
            secuencias_finales.append(actual)

        for seq in secuencias_finales:
            primera_obs = group.iloc[0]
            tipo = "Satélite" if "@" in str(statid) else "Estación"

            resultados.append(
                {
                    "statid": str(statid),
                    "obname": obname,
                    "level": str(level),
                    "varname": varname,
                    "fecha_inicio": seq["inicio"],
                    "fecha_fin": seq["fin"],
                    "duracion_dias": int(seq["duracion"]),
                    "latitude": primera_obs.get("latitude", np.nan),
                    "longitude": primera_obs.get("longitude", np.nan),
                    "periodo": f"{seq['inicio'].strftime('%Y-%m-%d')} a {seq['fin'].strftime('%Y-%m-%d')}",
                    "num_registros": int(seq["num_registros"]),
                    "tipo": tipo,
                    "is_bad": True,
                    "fecha_analisis": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
            )

    df_resultados = pd.DataFrame(resultados)
    print(f"  Secuencias temporales identificadas: {len(df_resultados)}")
    return df_resultados


def procesar_archivos_nuevos(config, max_archivos=None):
    ultima_fecha = obtener_ultima_fecha_analizada(config)

    if ultima_fecha:
        print(f"Última fecha analizada: {ultima_fecha.strftime('%Y%m%d%H')}")
        print("Buscando archivos desde esa fecha...")
    else:
        print("No se encontró última fecha analizada. Procesando todos los archivos...")

    archivos_a_procesar = obtener_archivos_desde_fecha(config.base_dir, ultima_fecha, max_archivos)

    if not archivos_a_procesar:
        print("No hay archivos nuevos para procesar.")
        if os.path.exists(config.output_file):
            return pd.read_pickle(config.output_file)
        return pd.DataFrame()

    print(f"Encontrados {len(archivos_a_procesar)} archivos ccma.db para procesar")
    if max_archivos:
        print(f"(Límite: {max_archivos} archivos)")

    if os.path.exists(config.detalle_file):
        df_existente_detalle = pd.read_pickle(config.detalle_file)
        if "is_bad" in df_existente_detalle.columns:
            # El análisis temporal solo necesita observaciones marcadas como malas.
            # Si existe un detalle histórico antiguo con todas las observaciones,
            # lo reducimos aquí para evitar crecer sin límite en memoria.
            df_existente_detalle = df_existente_detalle[df_existente_detalle["is_bad"] == True].copy()
        print(f"Datos existentes cargados: {len(df_existente_detalle)} observaciones")
    else:
        df_existente_detalle = pd.DataFrame()
        print("No hay datos existentes de detalle")

    datos_nuevos = []
    print("Procesando archivos secuencialmente")

    for i, archivo in enumerate(archivos_a_procesar, 1):
        print(f"[{i}/{len(archivos_a_procesar)}]", end="")
        dfp = procesar_archivo_individual(config, archivo)
        if isinstance(dfp, pd.DataFrame) and not dfp.empty:
            if "is_bad" in dfp.columns:
                dfp = dfp[dfp["is_bad"] == True].copy()
            if not dfp.empty:
                datos_nuevos.append(dfp)

    if datos_nuevos:
        df_nuevos_combinados = pd.concat(datos_nuevos, ignore_index=True, copy=False)
        print(f"Datos nuevos procesados: {len(df_nuevos_combinados)} observaciones malas")

        if not df_existente_detalle.empty:
            df_todos_detalle = pd.concat([df_existente_detalle, df_nuevos_combinados], ignore_index=True, copy=False)
            print(f"Total de observaciones malas combinadas: {len(df_todos_detalle)}")
        else:
            df_todos_detalle = df_nuevos_combinados
    else:
        print("No se procesaron datos nuevos")
        df_todos_detalle = df_existente_detalle

    fecha_maxima = obtener_fecha_maxima_archivos(archivos_a_procesar)
    if fecha_maxima:
        guardar_ultima_fecha_analizada(config, fecha_maxima)
        print(f"Fecha analizada actualizada: {fecha_maxima.strftime('%Y%m%d%H')}")

    if not df_todos_detalle.empty:
        print(f"\nEvaluando secuencias sobre {len(df_todos_detalle)} observaciones malas totales...")
        df_secuencias = evaluar_secuencias_temporales(df_todos_detalle, min_duration_days=config.min_duration_days)

        try:
            df_todos_detalle.to_pickle(config.detalle_file, protocol=4)
        except Exception:
            df_todos_detalle.to_pickle(config.detalle_file)
        print(f"Detalle de observaciones guardado: {config.detalle_file} ({len(df_todos_detalle)} registros)")

        gc.collect()
        return df_secuencias

    print("No hay datos para evaluar secuencias temporales")
    return pd.DataFrame()


def run(config, reset_date=False, reprocess_all=False, max_archivos=None):
    if reset_date and os.path.exists(config.last_date_file):
        os.remove(config.last_date_file)
        print("Control de fecha reiniciado.")

    if reprocess_all:
        print("Modo reprocesamiento completo activado...")
        for archivo in [config.output_file, config.detalle_file, config.historical_file, config.last_date_file]:
            if os.path.exists(archivo):
                os.remove(archivo)
                print(f"Eliminado: {archivo}")

    os.makedirs(os.path.dirname(config.output_file), exist_ok=True)

    print("=" * 60)
    print(f"PROCESAMIENTO INCREMENTAL (VERSIÓN OPTIMIZADA{config.description_suffix})")
    print("=" * 60)

    df_final = procesar_archivos_nuevos(config, max_archivos=max_archivos)

    if df_final.empty:
        print("\nNo se encontraron secuencias malas")
        if not os.path.exists(config.output_file):
            pd.DataFrame().to_pickle(config.output_file)
    else:
        try:
            df_final.to_pickle(config.output_file, protocol=4)
        except Exception:
            df_final.to_pickle(config.output_file)
        df_final.to_csv(config.historical_file, index=False, escapechar="\\", quoting=1)

        print(f"\nDataFrame principal guardado: {config.output_file}")
        print(f"CSV histórico guardado: {config.historical_file}")
        print(f"• Secuencias malas: {len(df_final)}")
        try:
            unique_est = df_final["statid"].nunique()
        except Exception:
            unique_est = "N/A"
        print(f"• Estaciones únicas: {unique_est}")
        print(f"• Actualización: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    print("\nCOMPLETADO")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Generar/Actualizar DataFrame acumulativo de estaciones malas")
    parser.add_argument("--preset", choices=sorted(PRESET_CONFIGS.keys()), help="Configuración predefinida a ejecutar")
    parser.add_argument("--input-stream", help="Stream de entrada, por ejemplo IBERA3")
    parser.add_argument("--output-stream", help="Stream de salida, por ejemplo IBERA4")
    parser.add_argument(
        "--exclude-obname",
        action="append",
        default=[],
        help="Nombre de observación a excluir. Puede repetirse.",
    )
    parser.add_argument(
        "--include-satellite",
        action="store_true",
        help="Incluir observaciones de satélite (por defecto se excluyen).",
    )
    parser.add_argument("--std-multiplier", type=float, default=4.0, help="Multiplicador de la desviación estándar para marcar observaciones malas")
    parser.add_argument("--min-duration-days", type=int, default=30, help="Duración mínima en días para confirmar una secuencia mala")
    parser.add_argument("--reset_date", action="store_true", help="Reiniciar el control de fecha y procesar todos los archivos")
    parser.add_argument("--reprocess_all", action="store_true", help="Eliminar datos existentes y reprocesar todo desde cero")
    parser.add_argument("--max_archivos", type=int, default=None, help="Número máximo de archivos a procesar")
    args = parser.parse_args(argv)

    if args.preset:
        preset_config = PRESET_CONFIGS[args.preset]
        if args.input_stream or args.output_stream:
            parser.error("--preset no se puede combinar con --input-stream/--output-stream")
        extra_excludes = list(preset_config.exclude_obnames)
        extra_excludes.extend(args.exclude_obname)
        config = build_config(
            preset_config.input_stream,
            output_stream=preset_config.output_stream,
            exclude_obnames=extra_excludes,
            exclude_satellite=not args.include_satellite,
            std_multiplier=args.std_multiplier,
            min_duration_days=args.min_duration_days,
        )
    else:
        if not args.input_stream:
            parser.error("Debes indicar --preset o al menos --input-stream")
        config = build_config(
            args.input_stream,
            args.output_stream,
            args.exclude_obname,
            exclude_satellite=not args.include_satellite,
            std_multiplier=args.std_multiplier,
            min_duration_days=args.min_duration_days,
        )

    return args, config


def main(argv=None):
    args, config = parse_args(argv)
    run(config, reset_date=args.reset_date, reprocess_all=args.reprocess_all, max_archivos=args.max_archivos)


if __name__ == "__main__":
    main()
