# Data cleaning basics (Pandas)

The project uses these beginner-friendly steps in `cleaning.py`:

1. `read_csv()` loads the raw CSV file.
2. `str.strip()` removes extra spaces from text.
3. `str.upper()` makes IDs consistent.
4. `dropna()` removes rows missing required values.
5. `drop_duplicates()` removes repeated IDs/records.
6. `to_numeric(errors="coerce")` converts number columns and marks invalid text as missing.
7. Conditions check valid score ranges and attendance denominators.
8. `to_csv()` saves the cleaned output for preprocessing and database loading.

Run the cleaner from the project folder:

```powershell
.\.venv\Scripts\python.exe etl\cleaning.py
```

The output is written to `data/processed/` and the issue counts are saved in `data_quality_report.csv`.
