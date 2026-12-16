"""IPEDS silver normalization — the institution master (UNITID spine).

Reads the IPEDS HD directory file from bronze and writes a tidy institution
dimension to silver/ipeds/institutions/year=<Y>/data.parquet. Raw IPEDS codes
are preserved and decoded to labels (control, sector, iclevel).

Usage:
    python -m kuya.process.ipeds.normalize
    python -m kuya.process.ipeds.normalize --year 2023
    python -m kuya.process.ipeds.normalize --all
"""

from __future__ import annotations

import argparse
import io
import json
import logging
import zipfile
from datetime import datetime, timezone

import pandas as pd

from kuya.config import BRONZE_DIR, SILVER_DIR

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

SOURCE = "ipeds"
BRONZE_IPEDS = BRONZE_DIR / SOURCE
SILVER_IPEDS = SILVER_DIR / SOURCE
MANIFEST = BRONZE_IPEDS / "manifest.json"

KEEP = [
    "UNITID", "INSTNM", "IALIAS", "ADDR", "CITY", "STABBR", "ZIP", "FIPS",
    "OPEID", "WEBADDR", "ATHURL", "SECTOR", "CONTROL", "ICLEVEL", "C21BASIC",
    "CBSA", "LONGITUD", "LATITUDE", "HBCU", "CYACTIVE",
]

CONTROL = {1: "Public", 2: "Private not-for-profit", 3: "Private for-profit", -3: "Not available"}
ICLEVEL = {1: "Four or more years", 2: "At least 2 but less than 4 years",
           3: "Less than 2 years", -3: "Not available"}
SECTOR = {
    0: "Administrative Unit", 1: "Public 4-year or above",
    2: "Private not-for-profit 4-year or above", 3: "Private for-profit 4-year or above",
    4: "Public 2-year", 5: "Private not-for-profit 2-year", 6: "Private for-profit 2-year",
    7: "Public less-than-2-year", 8: "Private not-for-profit less-than-2-year",
    9: "Private for-profit less-than-2-year", 99: "Sector unknown",
}


def _load_manifest() -> dict:
    if not MANIFEST.exists():
        raise FileNotFoundError(
            f"No bronze manifest at {MANIFEST}. Run `python -m kuya.sources.ipeds.fetch` first."
        )
    return json.loads(MANIFEST.read_text())


def normalize_year(year: int) -> dict:
    manifest = _load_manifest()
    key = f"HD{year}.zip"
    if key not in manifest:
        raise ValueError(f"{key} not in bronze manifest; fetch it first.")
    zip_path = BRONZE_IPEDS / key
    with zipfile.ZipFile(zip_path) as zf:
        csv_name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        df = pd.read_csv(io.BytesIO(zf.read(csv_name)), encoding="utf-8-sig",
                         dtype={"UNITID": "Int64", "OPEID": "string", "ZIP": "string"},
                         low_memory=False)

    cols = [c for c in KEEP if c in df.columns]
    out = df[cols].copy()
    out["control_label"] = out["CONTROL"].map(CONTROL)
    out["sector_label"] = out["SECTOR"].map(SECTOR)
    out["iclevel_label"] = out["ICLEVEL"].map(ICLEVEL)
    out = out.rename(columns={"UNITID": "unitid"})
    out["source"] = SOURCE
    out["directory_year"] = year
    out["ingested_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    out_dir = SILVER_IPEDS / "institutions" / f"year={year}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out.to_parquet(out_dir / "data.parquet", engine="pyarrow", index=False)
    logger.info(f"  institutions: {len(out):,} rows × {out.shape[1]} cols → {out_dir}")
    return {"year": year, "rows": len(out)}


def normalize(years: list[int] | None = None) -> list[dict]:
    manifest = _load_manifest()
    have = sorted({int(v["year"]) for v in manifest.values()})
    if years is None:
        years = [have[-1]]
    results = []
    for y in years:
        if y not in have:
            logger.warning(f"  ⚠ year {y} not in bronze (have {have}); skipping")
            continue
        results.append(normalize_year(y))
    return results


def main() -> None:
    p = argparse.ArgumentParser(description="Normalize IPEDS HD -> silver institution master")
    p.add_argument("--year", type=int, action="append")
    p.add_argument("--all", action="store_true")
    args = p.parse_args()
    if args.all:
        years = sorted({int(v["year"]) for v in _load_manifest().values()})
    else:
        years = args.year or None
    normalize(years=years)


if __name__ == "__main__":
    main()
