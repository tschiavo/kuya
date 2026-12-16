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


def _read_hd(zip_path) -> pd.DataFrame:
    """Read an HD csv, tolerant of older files (lowercase headers, latin-1)."""
    with zipfile.ZipFile(zip_path) as zf:
        csv_name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        raw = zf.read(csv_name)
    df = None
    for enc in ("utf-8-sig", "latin-1"):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding=enc, low_memory=False)
            break
        except UnicodeDecodeError:
            continue
    if df is None:  # last resort: drop undecodable bytes
        df = pd.read_csv(io.BytesIO(raw), encoding="latin-1",
                         encoding_errors="replace", low_memory=False)
    df.columns = [str(c).upper() for c in df.columns]  # early years are lowercase
    return df


def normalize_year(year: int) -> dict:
    manifest = _load_manifest()
    key = f"HD{year}.zip"
    if key not in manifest:
        raise ValueError(f"{key} not in bronze manifest; fetch it first.")
    df = _read_hd(BRONZE_IPEDS / key)

    cols = [c for c in KEEP if c in df.columns]
    out = df[cols].copy()
    out["UNITID"] = pd.to_numeric(out["UNITID"], errors="coerce").astype("Int64")
    for c in ("OPEID", "ZIP"):
        if c in out.columns:
            out[c] = out[c].astype("string")
    # Code→label decodes, each guarded (older files may omit a column).
    for col, mapping, label in (("CONTROL", CONTROL, "control_label"),
                                ("SECTOR", SECTOR, "sector_label"),
                                ("ICLEVEL", ICLEVEL, "iclevel_label")):
        out[label] = pd.to_numeric(out[col], errors="coerce").map(mapping) if col in out.columns else pd.NA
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
