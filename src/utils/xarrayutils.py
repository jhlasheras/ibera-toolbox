def crop_domain(dataset, bounds):
    """
    Descrp.

    Args:
        dataset ():
        bounds (list): 
    """
    lon_min, lon_max, lat_min, lat_max = bounds
    mask_region = (
        (dataset.lat >= lat_min) & (dataset.lat <= lat_max) &
        (dataset.lon >= lon_min) & (dataset.lon <= lon_max)
    )
    data_crop = dataset.where(mask_region, drop=True)
    return data_crop
