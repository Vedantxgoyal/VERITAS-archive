"""Financial features and preprocessing for Baseline 1 (EXPERIMENT_PROTOCOL.md sections 8 and 9).

Point-in-time: a firm-year's features use its own row and the same firm's immediately preceding
fiscal year (fyear - 1) only. A gap year gives missing values, never a skip back. Nothing here
reads a later row (tested by perturbing future rows).

Features (names in FEATURES):
  - the 14 Bao et al. ratios as supplied;
  - each of the 27 raw items other than total assets divided by total assets (the protocol's
    "raw items divided by total assets", applied literally, price and share count included);
  - log total assets;
  - Altman Z components computable from the data (X1, X4) and the Z total with the published
    coefficients (X2 = retained earnings / assets and X5 = sales / assets already appear above,
    X3 is the supplied EBIT ratio);
  - the four Beneish indices computable from the 28 items: DSRI, GMI, SGI, LVGI. The published
    M-Score needs SG&A, net PP&E and operating cash flow, which are not in the data, so no
    M-Score is built.

Preprocessing is fitted on a fit set only (the fit-set guard from split_assignment is mandatory):
1st/99th percentile winsorising, median imputation, a missing indicator for each column missing
in more than 1% of fit rows, and optional standardisation.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dataset"))
from common import RAW_AAER  # noqa: E402
from split_assignment import assert_fit_only  # noqa: E402

RATIOS = ["dch_wc", "ch_rsst", "dch_rec", "dch_inv", "soft_assets", "ch_cs", "ch_cm", "ch_roa",
          "issue", "bm", "dpi", "reoa", "EBIT", "ch_fcf"]
RAW_ITEMS = ["act", "ap", "at", "ceq", "che", "cogs", "csho", "dlc", "dltis", "dltt", "dp", "ib",
             "invt", "ivao", "ivst", "lct", "lt", "ni", "ppegt", "pstk", "re", "rect", "sale",
             "sstk", "txp", "txt", "xint", "prcc_f"]
OVER_ASSETS = [f"{c}_at" for c in RAW_ITEMS if c != "at"]
ALTMAN = ["z_x1", "z_x4", "z_score"]
BENEISH = ["dsri", "gmi", "sgi", "lvgi"]
FEATURES = [*RATIOS, *OVER_ASSETS, "log_at", *ALTMAN, *BENEISH]
MISSING_SHARE = 0.01
WINSOR = (1.0, 99.0)
PANEL_COLUMNS = ["gvkey", "fyear", *RATIOS, *RAW_ITEMS]


def _div(a: pd.Series, b: pd.Series) -> pd.Series:
    out = a / b.where(b != 0)
    return out.replace([np.inf, -np.inf], np.nan)


def _previous_year(panel: pd.DataFrame) -> pd.DataFrame:
    """Values of the same firm's fiscal year fyear - 1, aligned to each row; NaN when absent."""
    prev = panel[["gvkey", "fyear", *RAW_ITEMS]].copy()
    prev["fyear"] = prev.fyear + 1
    prev = prev.rename(columns={c: f"{c}__prev" for c in RAW_ITEMS})
    merged = panel[["gvkey", "fyear"]].merge(prev, on=["gvkey", "fyear"], how="left")
    merged.index = panel.index
    return merged


def build_features(panel: pd.DataFrame) -> pd.DataFrame:
    """Features for every row of `panel` from that row and the firm's fiscal year fyear - 1 only."""
    panel = panel.reset_index(drop=True)
    p = _previous_year(panel)
    at = panel["at"].where(panel["at"] > 0)
    out = pd.DataFrame({"gvkey": panel.gvkey, "fyear": panel.fyear})
    for c in RATIOS:
        out[c] = panel[c].replace([np.inf, -np.inf], np.nan)
    for c in RAW_ITEMS:
        if c != "at":
            out[f"{c}_at"] = _div(panel[c], at)
    out["log_at"] = np.log(at)
    x1 = _div(panel["act"] - panel["lct"], at)
    x2 = _div(panel["re"], at)
    x3 = panel["EBIT"].replace([np.inf, -np.inf], np.nan)
    x4 = _div(panel["prcc_f"] * panel["csho"], panel["lt"].where(panel["lt"] > 0))
    x5 = _div(panel["sale"], at)
    out["z_x1"], out["z_x4"] = x1, x4
    out["z_score"] = 1.2 * x1 + 1.4 * x2 + 3.3 * x3 + 0.6 * x4 + 1.0 * x5

    sale, sale0 = panel["sale"].where(panel["sale"] > 0), p["sale__prev"].where(p["sale__prev"] > 0)
    out["dsri"] = _div(_div(panel["rect"], sale), _div(p["rect__prev"], sale0))
    gm = _div(panel["sale"] - panel["cogs"], sale)
    gm0 = _div(p["sale__prev"] - p["cogs__prev"], sale0)
    out["gmi"] = _div(gm0, gm)
    out["sgi"] = _div(sale, sale0)
    lev = _div(panel["dlc"] + panel["dltt"], at)
    lev0 = _div(p["dlc__prev"] + p["dltt__prev"], p["at__prev"].where(p["at__prev"] > 0))
    out["lvgi"] = _div(lev, lev0)
    return out[["gvkey", "fyear", *FEATURES]]


def load_panel() -> pd.DataFrame:
    panel = pd.read_csv(RAW_AAER / "jarfraud" / "data_FraudDetection_JAR2020.csv", usecols=PANEL_COLUMNS)
    return panel.sort_values(["gvkey", "fyear"]).reset_index(drop=True)


class Preprocessor:
    """Winsorise, impute, flag missingness and (optionally) standardise, fitted on a fit set only."""

    def __init__(self, scale: bool) -> None:
        self.scale = scale
        self.fitted = False

    def fit(self, x: pd.DataFrame, keys: pd.DataFrame | None = None, splits: pd.DataFrame | None = None,
            stage: str | None = None, population: str | None = None, unchecked: bool = False) -> "Preprocessor":
        if not unchecked:
            if keys is None or splits is None or stage is None or population is None:
                raise ValueError("fit needs keys, splits, stage and population (or unchecked=True in tests)")
            assert_fit_only(keys, splits, stage, population)
        self.columns = list(x.columns)
        self.lo = x.quantile(WINSOR[0] / 100)
        self.hi = x.quantile(WINSOR[1] / 100)
        clipped = x.clip(self.lo, self.hi, axis=1)
        self.median = clipped.median()
        self.indicator_columns = [c for c in self.columns if x[c].isna().mean() > MISSING_SHARE]
        filled = clipped.fillna(self.median)
        self.mean = filled.mean()
        self.std = filled.std(ddof=0).replace(0, 1.0)
        self.n_fit = len(x)
        self.fitted = True
        return self

    def transform(self, x: pd.DataFrame) -> np.ndarray:
        if not self.fitted:
            raise RuntimeError("preprocessor is not fitted")
        x = x[self.columns]
        indicators = x[self.indicator_columns].isna().astype(float)
        values = x.clip(self.lo, self.hi, axis=1).fillna(self.median)
        if self.scale:
            values = (values - self.mean) / self.std
        return np.hstack([values.to_numpy(dtype=float), indicators.to_numpy(dtype=float)])

    def feature_names(self) -> list[str]:
        return [*self.columns, *[f"{c}__missing" for c in self.indicator_columns]]

    def summary(self) -> dict:
        return {"fit_rows": self.n_fit, "scaled": self.scale, "indicator_columns": self.indicator_columns,
                "n_features": len(self.columns) + len(self.indicator_columns)}
