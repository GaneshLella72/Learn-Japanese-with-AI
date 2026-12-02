
import pandas as pd
from pathlib import Path

folder = Path("dataset/jlpt_kaggle/sentences")

train_file = folder / "train.csv"
output_file = folder / "sentences.csv"

CHUNK_SIZE = 100_000
first_chunk = True
total_saved = 0

print("Preparing Japanese-English sentence dataset...")

reader = pd.read_csv(
    train_file,
    header=None,
    names=["row_id", "english", "japanese"],
    usecols=[1, 2],
    encoding="utf-8",
    chunksize=CHUNK_SIZE
)

for chunk in reader:

    # Remove empty sentence pairs
    chunk = chunk.dropna(subset=["english", "japanese"])

    # Standardize text spacing
    chunk["english"] = chunk["english"].astype(str).str.strip()
    chunk["japanese"] = chunk["japanese"].astype(str).str.strip()

    chunk = chunk[
        (chunk["english"] != "") &
        (chunk["japanese"] != "")
    ]

    # Use consistent column order
    chunk = chunk[["japanese", "english"]]

    # Write the first chunk with headers
    chunk.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig",
        mode="w" if first_chunk else "a",
        header=first_chunk
    )

    total_saved += len(chunk)
    first_chunk = False

    print("Processed sentence pairs:", total_saved)

print("\n========== COMPLETED ==========")
print("Output:", output_file)
print("Total saved:", total_saved)

if output_file.exists():
    print("File size (MB):", round(
        output_file.stat().st_size / (1024 * 1024), 2
    ))
