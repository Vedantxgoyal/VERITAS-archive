"""One-off: convert the farr R data files to CSV so the rest of the pipeline needs only pandas.

Requires `pip install pyreadr rdata`. aaer_dates holds non-UTF-8 text, which pyreadr cannot read,
so it goes through rdata with Latin-1 forced.
"""

import warnings

import pandas as pd
import pyreadr
import rdata
from common import FARR_CSV, RAW_AAER

warnings.filterwarnings("ignore")


def main() -> None:
    FARR_CSV.mkdir(parents=True, exist_ok=True)
    farr = RAW_AAER / "farr"

    link = pyreadr.read_r(farr / "gvkey_ciks.rda")["gvkey_ciks"]
    link.to_csv(FARR_CSV / "gvkey_ciks.csv", index=False)

    firm_year = pyreadr.read_r(farr / "aaer_firm_year.rda")["aaer_firm_year"]
    firm_year.to_csv(FARR_CSV / "aaer_firm_year.csv", index=False)

    dates = next(
        iter(
            rdata.read_rda(
                farr / "aaer_dates.RData", default_encoding="latin-1", force_default_encoding=True
            ).values()
        )
    ).copy()
    dates["aaer_date"] = pd.to_datetime(dates["aaer_date"], unit="D", origin="1970-01-01")
    dates.to_csv(FARR_CSV / "aaer_dates.csv", index=False)

    print(f"gvkey_ciks {len(link)} | aaer_firm_year {len(firm_year)} | aaer_dates {len(dates)}")


if __name__ == "__main__":
    main()
