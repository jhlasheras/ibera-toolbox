import json

def read_json(file_json):
    """
    Load data from JSON file

    Args:
        file_json (str): Filename of the JSON file

    """
    with open(file_json, 'r', encoding='utf-8') as file:
        data = json.load(file)
    return data