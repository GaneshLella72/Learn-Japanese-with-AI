
import pandas as pd
from pathlib import Path

folder = Path("dataset/jlpt_kaggle/vocabulary")

files = sorted(folder.glob("vocab-*.csv"))

for file in files:

    print("\n" + "=" * 60)
    print("FILE:", file.name)
    print("=" * 60)

    try:
        df = pd.read_csv(file, encoding="utf-8", nrows=5)

        print("\nColumns:")
        print(list(df.columns))

        print("\nFirst 5 records:")
        print(df.to_string(index=False))

    except UnicodeDecodeError:
        df = pd.read_csv(file, encoding="utf-8-sig", nrows=5)

        print("\nColumns:")
        print(list(df.columns))

        print("\nFirst 5 records:")
        print(df.to_string(index=False))

    except Exception as error:
        print("Error:", error)

print("\nVOCABULARY INSPECTION COMPLETED")
