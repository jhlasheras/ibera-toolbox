# IBERA
Collection of tools (scripts and notebooks) developed during the IBERA reanalysis project


## how to get the code
```bash
git clone https://gitlab.aemet.es/Harmonie_AMOD/ibera.git $YOUR_INSTALL_DIR
```


## set up the tool

### virtual environment

In the following commands, it is assumed that you are working on the **ECMWF HPC**.
Create a conda python enviroment using the provided yml file:
```bash
module load conda/23.11.0-0
conda env create -f environment.yml
```

To update the environment with following updates use
```bash
conda env update -f environment.yml
```
