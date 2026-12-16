"""Knight-Newhouse silver normalization.

Melts a (registered) KN export from wide to long and maps each KN category to
the canonical MFRS taxonomy via dimensions/crosswalks/knight_newhouse_to_canonical.csv.
KN categories are grouped, so `relationship` records whether a value is a direct
1:1 map, an aggregate of several MFRS lines, a subset, a subtotal, or a summary;
`canonical_codes` lists the MFRS line(s) it covers.

Expected input columns: `unitid`, `fiscal_year` (+ optional `institution_name`),
then one column per KN category (header text matching the crosswalk's kn_field,
punctuation/case-insensitive).

Output: silver/knight_newhouse/facts/fiscal_year=<Y>/data.parquet

Usage:
    python -m kuya.process.knight_newhouse.normalize path/to/export.csv
"""

from __future__ import annotations

import argparse
import logging
import re
from datetime import datetime, timezone

import pandas as pd

from kuya.config import DIMENSIONS_DIR, SILVER_DIR

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

SOURCE = "knight_newhouse"
SILVER_KN = SILVER_DIR / SOURCE
CROSSWALK = DIMENSIONS_DIR / "crosswalks" / "knight_newhouse_to_canonical.csv"
ID_COLS = ["unitid", "fiscal_year", "institution_name"]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", str(s).lower())).strip()


def _load_crosswalk() -> dict:
    cw = pd.read_csv(CROSSWALK)
    return {norm(r.kn_field): (r.kn_field, r.relationship, r.canonical_codes)
            for r in cw.itertuples()}


def normalize_file(path: str) -> pd.DataFrame:
    crosswalk = _load_crosswalk()
    df = pd.read_csv(path)
    present_ids = [c for c in ID_COLS if c in df.columns]
    if "unitid" not in present_ids or "fiscal_year" not in present_ids:
        raise ValueError(f"Export must have 'unitid' and 'fiscal_year' columns; got {list(df.columns)}")

    value_cols, unmapped = [], []
    colmap = {}
    for c in df.columns:
        if c in ID_COLS:
            continue
        key = norm(c)
        if key in crosswalk:
            value_cols.append(c)
            colmap[c] = crosswalk[key]
        else:
            unmapped.append(c)
    if unmapped:
        logger.warning(f"  ⚠ {len(unmapped)} column(s) not in KN crosswalk: {unmapped}")
    if not value_cols:
        raise ValueError("No KN category columns matched the crosswalk.")

    long = df.melt(id_vars=present_ids, value_vars=value_cols,
                   var_name="kn_field_raw", value_name="amount")
    long["kn_field"] = long["kn_field_raw"].map(lambda c: colmap[c][0])
    long["relationship"] = long["kn_field_raw"].map(lambda c: colmap[c][1])
    long["canonical_codes"] = long["kn_field_raw"].map(lambda c: colmap[c][2])
    long = long.drop(columns=["kn_field_raw"])
    long["source"] = SOURCE
    long["ingested_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    long["amount"] = pd.to_numeric(long["amount"], errors="coerce")
    return long


def normalize(path: str) -> list[dict]:
    long = normalize_file(path)
    results = []
    for year, part in long.groupby("fiscal_year"):
        out_dir = SILVER_KN / "facts" / f"fiscal_year={int(year)}"
        out_dir.mkdir(parents=True, exist_ok=True)
        part.to_parquet(out_dir / "data.parquet", engine="pyarrow", index=False)
        logger.info(f"  FY{int(year)}: {len(part):,} fact rows → {out_dir}")
        results.append({"fiscal_year": int(year), "rows": len(part)})
    return results


def main() -> None:
    p = argparse.ArgumentParser(description="Normalize a Knight-Newhouse export -> silver facts")
    p.add_argument("path", help="Path to the registered KN export (CSV)")
    args = p.parse_args()
    normalize(args.path)


if __name__ == "__main__":
    main()
