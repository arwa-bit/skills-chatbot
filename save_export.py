"""Save a table copied from Power BI's DAX query view, and check its numbers.

    python save_export.py skills        (reads what you just copied)
    python save_export.py skills my_file.txt   (or a file you pasted it into)
"""
import re
import sys
from pathlib import Path

import pandas as pd

TABLES = Path(__file__).parent / "tables"
TEXT = {"competence", "competence_a", "competence_b", "category_group", "experience_level"}
# table name: (expected rows, a skill or pair to look up, its expected numbers)
CHECKS = {
    "skills": (5314, {"competence": "Video Editing"},
               {"postings": 1772, "n_rates": 615, "median_rate": 25}),
    "pairs": (832, {"competence_a": "Video Editing", "competence_b": "Video Production"},
              {"postings": 603, "n_rates": 178, "median_rate": 27}),
    "breakdown": (16391, {"competence": "Video Editing"}, {"postings": 1772}),
}
READ = {"sep": "\t", "dtype": str, "keep_default_na": False}


def number(text):
    """'25', '25,5', '25 $' and '10,1 %' all become plain numbers."""
    clean = re.sub(r"[\s$]", "", text).replace(",", ".")
    if clean == "":
        return None
    return float(clean[:-1]) / 100 if clean.endswith("%") else float(clean)


def clean(raw):
    # "DimCompetence[competence]" -> "competence"
    raw = raw.rename(columns=lambda c: re.sub(r".*\[(.*)\]", r"\1", c).strip())
    for column in raw.columns.difference(TEXT):
        raw[column] = raw[column].map(number).astype(float)
    return raw


def problems(name, table):
    rows, where, expected = CHECKS[name]
    missing = (set(where) | set(expected)) - set(table.columns)
    if missing:
        return [f"missing columns {sorted(missing)}: did you copy the right result?"]
    found = [] if len(table) == rows else [f"{len(table)} rows instead of {rows}"]
    match = table
    for column, value in where.items():
        match = match[match[column] == value]
    for column, value in expected.items():
        if match[column].sum() != value:
            found.append(f"{column} is {match[column].sum()} instead of {value}")
    return found


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in CHECKS:
        sys.exit("Usage: python save_export.py skills|pairs|breakdown [file]")
    name = sys.argv[1]
    raw = pd.read_csv(sys.argv[2], **READ) if len(sys.argv) > 2 else pd.read_clipboard(**READ)
    table = clean(raw)
    errors = problems(name, table)
    if errors:
        sys.exit("Not saved. " + "; ".join(errors))
    TABLES.mkdir(exist_ok=True)
    table.to_csv(TABLES / f"{name}.csv", index=False)
    print(f"Saved tables/{name}.csv: {len(table)} rows, and the checked numbers match.")
