
import csv
from collections import Counter
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def profile_csv(file_path: Path) -> None:
    """Display structural and data quality information for a CSV file."""

    print("\n" + "=" * 80)
    print(f"DATASET: {file_path.name}")
    print("=" * 80)

    with file_path.open(
        mode="r",
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        reader = csv.reader(csv_file)

        headers = next(reader, [])
        rows = list(reader)

    if not headers:
        print("WARNING: File is empty or has no header.")
        return

    total_rows = len(rows)
    expected_columns = len(headers)

    valid_rows = [
        row for row in rows
        if len(row) == expected_columns
    ]

    malformed_rows = total_rows - len(valid_rows)

    row_counts = Counter(tuple(row) for row in valid_rows)

    duplicate_rows = sum(
        count - 1
        for count in row_counts.values()
        if count > 1
    )

    print(f"Total records: {total_rows}")
    print(f"Total columns: {expected_columns}")
    print(f"Structurally valid rows: {len(valid_rows)}")
    print(f"Malformed rows: {malformed_rows}")
    print(f"Exact duplicate rows: {duplicate_rows}")

    print("\nCOLUMN NAMES:")

    for index, column in enumerate(headers, start=1):
        print(f"  {index:02}. {column}")

    print("\nCOLUMN QUALITY:")

    for index, column in enumerate(headers):
        values = [
            row[index].strip()
            for row in valid_rows
        ]

        non_empty_values = [
            value for value in values if value
        ]

        missing_count = len(values) - len(non_empty_values)
        unique_count = len(set(non_empty_values))

        print(
            f"  {column:<30}"
            f" Missing: {missing_count:<5}"
            f" Unique: {unique_count}"
        )


def main() -> None:
    """Profile all CSV datasets in the project's data directory."""

    csv_files = sorted(DATA_DIR.glob("*.csv"))

    if not csv_files:
        print(f"No CSV files found in {DATA_DIR}")
        return

    print("CLAIMFLOW - DATASET PROFILING REPORT")
    print(f"Datasets discovered: {len(csv_files)}")

    for file_path in csv_files:
        try:
            profile_csv(file_path)
        except (OSError, UnicodeError, csv.Error) as error:
            print(f"ERROR processing {file_path.name}: {error}")

    print("\n" + "=" * 80)
    print("DATASET PROFILING COMPLETE")
    print("=" * 80)


if __name__ == "__main__":
    main()
