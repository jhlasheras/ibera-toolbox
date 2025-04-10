import pandas as pd

def modify_whitelist(file_white_list):
    # read data
    column_names = [
        "YSTAT", "ZLAT", "ZLON", "ZHEIGHT", "zdts", "zbias", "zstd0",
        "zobserr"
    ]
    df = pd.read_csv(
        file_white_list,
        sep=r'\s+',
        header=None,
        dtype={"YSTAT": str},
        names=column_names
    )

    # append processing center
    df["YSTAT"] = df["YSTAT"].astype(str) + "EPNX"

    # format dataframe
    formatters = {
        "ZLAT": "{:.3f}",
        "ZLON": "{:.3f}",
        "ZHEIGHT": "{:.2f}",
        "zdts": "{:.0f}",
        "zbias": "{:.4f}",
        "zstd0": "{:.4f}",
        "zobserr": "{:.4f}"
    }
    for k, v in formatters.items():
        formatter = v
        df[k] = df[k].apply(formatter.format)

    # save file
    name_file = "list_gpssol"
    df.to_csv(name_file, index=False, sep=' ', header=False)
    return name_file

def main(input_file="fort.10"):
    white_list = input_file
    output_file = modify_whitelist(white_list)
    print(f"INFO: custom white list saved as {output_file}")

if __name__ == "__main__":
    main()
