
import pandas as pd
from pathlib import Path

folder = Path("dataset/jlpt_kaggle/sentences")

files = ["train.csv", "dev.csv", "test.csv", "raw.csv"]

for filename in files:
    path = folder / filename

    print("\n" + "=" * 55)
    print("FILE:", filename)

    # train.csv has no proper header row
    if filename == "train.csv":
        reader = pd.read_csv(
            path,
            header=None,
            names=["index", "eng", "jp"],
            usecols=[1, 2],
            encoding="utf-8",
            chunksize=100000
        )
    else:
        reader = pd.read_csv(
            path,
            usecols=["eng", "jp"],
            encoding="utf-8",
            chunksize=100000
        )

    total_rows = 0
    first_rows = None
    last_rows = None

    for chunk in reader:
        chunk = chunk.dropna(subset=["eng", "jp"])

        if first_rows is None:
            first_rows = chunk.head(3)

        last_rows = chunk.tail(3)
        total_rows += len(chunk)

    print("Total valid sentence pairs:", total_rows)

    print("\nFirst 3 pairs:")
    if first_rows is not None:
        print(first_rows.to_string(index=False))

    print("\nLast 3 pairs:")
    if last_rows is not None:
        print(last_rows.to_string(index=False))

print("\n========== INSPECTION FINISHED ==========")
