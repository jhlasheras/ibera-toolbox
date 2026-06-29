"""Module providing useful functions for python"""

import json
import yaml
import subprocess
import logging
import socket
from copy import deepcopy
from glob import glob
from pathlib import Path
import pandas as pd
import unicodedata
import re

def read_yaml(file_yaml):
    """
    Load data from YAML file

    Args:
        file_yaml (str): Filename of the YAML file

    """
    with open(file_yaml) as f:
        data = yaml.safe_load(f)
    return data



def read_json(file_json):
    """
    Load data from JSON file

    Args:
        file_json (str): Filename of the JSON file

    """
    with open(file_json, 'r', encoding='utf-8') as file:
        data = json.load(file)
    return data


def detect_runtime_environment():
    """Return the runtime environment name based on the hostname."""
    host = socket.gethostname().lower()
    aemet_hosts = ["lgn", "noreste", "cirrus"]

    if any(name in host for name in aemet_hosts):
        return "aemet"

    return "ecmwf"


def _deep_update(base, override):
    """Recursively update nested dictionaries."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value
    return base


def load_config(config_file):
    """Load a JSON config and overlay *_ecmwf.json when running at ECMWF."""
    config_file = Path(config_file)
    config = read_json(config_file)

    if detect_runtime_environment() != "ecmwf":
        return config

    override_file = config_file.with_name(f"{config_file.stem}_ecmwf{config_file.suffix}")
    if not override_file.exists():
        return config

    return _deep_update(deepcopy(config), read_json(override_file))


def load_obs_config(config_file=None):
    """Load observation config and overlay ECMWF path overrides when needed."""
    if config_file is None:
        config_file = Path(__file__).resolve().parents[2] / "config" / "config_obs.json"
    return load_config(config_file)


def load_paths_config(config_file=None):
    """Load paths config and overlay ECMWF path overrides when needed."""
    if config_file is None:
        config_file = Path(__file__).resolve().parents[2] / "config" / "config_paths.json"
    return load_config(config_file)


def exec_bash(command_line):
    """
    Execute a bash command line from python
    
    Args:
        command_line (str): Command line to run

    """
    subprocess.run(command_line.split(" "), check=True)


def unpack_targz(file_name, path_unpack="."):
    """
    Unpacks the contents of a compressed tar.gz archive into a specified 
    directory.

    Args:
        file_name (str): Name of the file to be decompressed
        path_unpack (str): Directory where to store the content of the file. 
            Default is '.' (current directory)

    """
    exec_bash(f"tar -xzf {file_name} -C {path_unpack}")
    print(f"INFO: file '{file_name}' unpacked into '{path_unpack}' directory")


def list_sorted_dir(string_chain):
    """
    Returns an alphabetical list of files that appear when executing in bash: 
    ls <string_chain>.

    Args:
        string_chain (str): string to do "ls" to

    """
    files = glob(string_chain)
    files.sort()
    return files


def lon_deg_standar(lon_old):
    """Convert longitude ranging from 0 to 360 into standard longitude.

    Args:
        lon_old (float): longitude value ranging from 0 to 360
    """
    if lon_old > 180.:
        lon_new = lon_old - 360.
    else:
        lon_new = lon_old
    return lon_new


def configure_logging(namefile):
    """Initialize logging for prints"""
    logging.basicConfig(
        filename=namefile,
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
def normalize_names(text):
    """Normalize station names: uppercase, remove accents/special characters."""
    if pd.isna(text):
        return ""
    text = text.upper()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^A-Z0-9 ]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text



