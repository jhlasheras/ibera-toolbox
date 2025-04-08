
# IBERA

**IBERA** is a collection of tools developed during the IBERA reanalysis project. It includes scripts, reusable functions, and example notebooks for handling, analyzing, and visualizing meteorological data.

---

## 📦 Project Structure

```text
ibera/
│
├── src/               # Reusable Python code organized by purpose
│   ├── processing/    # Data reading and preprocessing (e.g. ERA5)
│   ├── analysis/      # Statistical analysis, validation, etc.
│   ├── plotting/      # Visualization and plotting functions
│   └── utils/         # General-purpose utilities (file I/O, time tools, etc.)
│
├── scripts/           # Executable scripts (with `if __name__ == '__main__'`)
├── notebooks/         # Example notebooks for exploration or demonstration
├── tools/             # Auxiliary scripts (e.g., shell scripts)
├── config/            # Configuration files (e.g., .json, .yaml)
│
├── tests/             # Unit tests for validating functionality
│
├── environment.yml    # Conda environment definition
├── requirements.txt   # (Optional) pip dependencies
└── README.md          # This file

```


## how to get the code

>>>>>>> development
```bash
git clone https://gitlab.aemet.es/Harmonie_AMOD/ibera.git $YOUR_INSTALL_DIR
```


## set up the tool

### virtual environment

<<<<<<< HEAD
In the following commands, it is assumed that you are working on the **ECMWF HPC**.
Create a conda python enviroment using the provided yml file:
```bash
module load conda/23.11.0-0
=======
Create a conda python enviroment using the provided yml file.

If working on the **ECMWF HPC**:
```bash
module load conda/23.11.0-0
```

If working on  **AEMET servers**:
```bash
module load anaconda
```


```bash 
>>>>>>> development
conda env create -f environment.yml
```

To update the environment with following updates use
```bash
conda env update -f environment.yml
<<<<<<< HEAD
```
=======
```
>>>>>>> development
