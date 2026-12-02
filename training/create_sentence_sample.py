
import csv
import random
from pathlib import Path

INPUT_FILE = Path("dataset/jlpt_kaggle/sentences/sentences.csv")
OUTPUT_FILE = Path("dataset/jlpt_kaggle/sentences/practice_sample.csv")

SAMPLE_SIZE = 10000
rng = random.Random(42)

reservoir = []
total_rows = 0

print("Creating a random sentence practice sample...")

with open(INPUT_FILE, "r", encoding="utf-8-sig", newline="") as file:
    reader = csv.DictReader(file)

    for row in reader:
        japanese = (row.get("japanese") or "").strip()
        english = (row.get("english") or "").strip()

        if not japanese or not english:
            continue

        total_rows += 1
        sentence = {
            "japanese": japanese,
            "english": english
        }

        if len(reservoir) < SAMPLE_SIZE:
            reservoir.append(sentence)
        else:
            position = rng.randint(1, total_rows)

            if position <= SAMPLE_SIZE:
                reservoir[position - 1] = sentence

        if total_rows % 500000 == 0:
            print("Checked:", total_rows, "sentences")

with open(OUTPUT_FILE, "w", encoding="utf-8-sig", newline="") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=["japanese", "english"]
    )
    writer.writeheader()
    writer.writerows(reservoir)

print("\n========== SAMPLE CREATED ==========")
print("Total sentences checked:", total_rows)
print("Practice sentences saved:", len(reservoir))
print("Output:", OUTPUT_FILE)
