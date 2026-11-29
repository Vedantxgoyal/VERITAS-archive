"""Build ml/data/processed/demo/peers.csv.gz: research financial features by firm-year for peer comparison.

Reads only the identifier, year and financial columns of the Bao et al. file (no labels). The output
stays out of Git because it is derived from third-party data.

    python make_peers.py
"""

import sys
from pathlib import Path

MODELING = Path(__file__).resolve().parents[1] / "modeling"
sys.path.insert(0, str(MODELING))
sys.path.insert(0, str(MODELING.parent / "dataset"))
import financial_features as ff  # noqa: E402
from common import FIRST_FYEAR, PROCESSED  # noqa: E402

OUT = PROCESSED / "demo" / "peers.csv.gz"


def main() -> None:
    features = ff.build_features(ff.load_panel())
    features = features[(features.fyear >= FIRST_FYEAR) & features.log_at.notna()]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    features.to_csv(OUT, index=False, float_format="%.6g")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB): {len(features):,} firm-years, "
          f"FY{features.fyear.min()}-{features.fyear.max()}")


if __name__ == "__main__":
    main()
