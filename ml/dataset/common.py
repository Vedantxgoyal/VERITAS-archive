from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_AAER = ROOT / "ml" / "data" / "raw" / "aaer"
PROCESSED = ROOT / "ml" / "data" / "processed"
FARR_CSV = PROCESSED / "farr"
ELIGIBLE = PROCESSED / "eligible_firm_years.csv.gz"
EDGAR_TEXT = PROCESSED / "edgar_text"

# Compustat only starts linking GVKEYs to CIKs in 1993-08, and the corpus has no usable text before 1994.
FIRST_FYEAR = 1994
