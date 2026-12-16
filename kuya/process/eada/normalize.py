"""EADA silver normalization.

Reads an EADA bronze zip (never mutating it) and writes analysis-ready Parquet:

  silver/eada/institution_year/survey_year=<Y>/data.parquet   (one row / institution)
  silver/eada/sport_year/survey_year=<Y>/data.parquet         (one row / sport / institution)
  silver/eada/institutions/survey_year=<Y>/data.parquet       (derived institution dimension)

Source column names are preserved (so the EADA codebooks remain the key), with a
few provenance columns added: source, survey_year, academic_year, ingested_at.
`unitid` is the join key to IPEDS and across sources.

Usage:
    python -m kuya.process.eada.normalize              # latest year in the manifest
    python -m kuya.process.eada.normalize --year 2025
    python -m kuya.process.eada.normalize --all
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
from kuya.process.eada.legacy import LEGACY_YEARS, normalize_legacy_year

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

SOURCE = "eada"
BRONZE_EADA = BRONZE_DIR / SOURCE
SILVER_EADA = SILVER_DIR / SOURCE
MANIFEST = BRONZE_EADA / "manifest.json"

# Institution-descriptor columns used to derive the institution dimension.
DIM_COLS = [
    "unitid", "OPEID", "institution_name", "city_txt", "state_cd", "zip_text",
    "ClassificationCode", "classification_name", "sector_cd", "sector_name",
    "EFMaleCount", "EFFemaleCount", "EFTotalCount",
]


def _load_manifest() -> dict:
    if not MANIFEST.exists():
        raise FileNotFoundError(
            f"No bronze manifest at {MANIFEST}. Run `python -m kuya.sources.eada.fetch` first."
        )
    return json.loads(MANIFEST.read_text())


def _member(zf: zipfile.ZipFile, needle: str) -> str | None:
    """Find the spreadsheet member whose base name contains `needle`.

    Prefers modern .xlsx (2012-13+) but falls back to legacy .xls (2005-06
    through 2011-12), which carry the same column schema on their first sheet.
    """
    candidates = [n for n in zf.namelist() if needle in n.split("/")[-1].lower()]
    for ext in (".xlsx", ".xls"):
        for n in candidates:
            if n.split("/")[-1].lower().endswith(ext):
                return n
    return None


def _read_table(zf: zipfile.ZipFile, member: str) -> pd.DataFrame:
    engine = "openpyxl" if member.lower().endswith(".xlsx") else "xlrd"
    return pd.read_excel(io.BytesIO(zf.read(member)), engine=engine)


def _write_partition(df: pd.DataFrame, table: str, year: int) -> int:
    out_dir = SILVER_EADA / table / f"survey_year={year}"
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_dir / "data.parquet", engine="pyarrow", index=False)
    return len(df)


def normalize_year(year: int) -> dict:
    manifest = _load_manifest()
    entry = next((v for v in manifest.values() if int(v["year"]) == year), None)
    if entry is None:
        raise ValueError(f"Year {year} not in bronze manifest; fetch it first.")

    zip_path = BRONZE_EADA / entry["file_name"]
    academic_year = entry.get("academic_year", f"{year - 1}-{year}")
    ingested_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    logger.info(f"Normalizing {zip_path.name}  (survey_year={year}, {academic_year})")

    with zipfile.ZipFile(zip_path) as zf:
        inst_name = _member(zf, "instlevel")
        sport_name = _member(zf, "schools")
        if not inst_name or not sport_name:
            raise ValueError(
                f"Expected instLevel.xlsx and schools.xlsx in {zip_path.name}; "
                f"found {[n for n in zf.namelist() if n.lower().endswith('.xlsx')]}"
            )
        inst = _read_table(zf, inst_name)
        sport = _read_table(zf, sport_name)

    prov = dict(source=SOURCE, survey_year=year, academic_year=academic_year,
                ingested_at=ingested_at)
    inst = inst.assign(**prov)
    sport = sport.assign(**prov)

    n_inst = _write_partition(inst, "institution_year", year)
    n_sport = _write_partition(sport, "sport_year", year)

    dim_cols = [c for c in DIM_COLS if c in inst.columns]
    dim = inst[dim_cols].drop_duplicates(subset=["unitid"]).copy()
    dim["survey_year"] = year
    n_dim = _write_partition(dim, "institutions", year)

    logger.info(f"  institution_year: {n_inst:,} rows × {inst.shape[1]} cols")
    logger.info(f"  sport_year:       {n_sport:,} rows × {sport.shape[1]} cols")
    logger.info(f"  institutions dim: {n_dim:,} rows")
    return {"year": year, "institution_year": n_inst, "sport_year": n_sport,
            "institutions": n_dim}


def normalize(years: list[int] | None = None) -> list[dict]:
    manifest = _load_manifest()
    have = sorted(int(v["year"]) for v in manifest.values())
    if years is None:
        years = [have[-1]]
    results, failed = [], []
    for y in years:
        if y not in have:
            logger.warning(f"  ⚠ year {y} not in bronze (have {have}); skipping")
            continue
        try:
            if y in LEGACY_YEARS:
                results.append(normalize_legacy_year(y))
            else:
                results.append(normalize_year(y))
        except Exception as e:  # noqa: BLE001 - one bad year must not abort the rest
            logger.warning(f"  ⚠ year {y} skipped: {e}")
            failed.append(y)
    if failed:
        logger.warning(
            f"Skipped {len(failed)} year(s) with an unsupported layout: {failed}. "
            "These predate the standardized EADA schema and need a dedicated parser."
        )
    return results


def main() -> None:
    p = argparse.ArgumentParser(description="Normalize EADA bronze -> silver parquet")
    p.add_argument("--year", type=int, action="append", help="Survey end-year (repeatable)")
    p.add_argument("--all", action="store_true", help="Normalize all years in the manifest")
    args = p.parse_args()

    if args.all:
        years = sorted(int(v["year"]) for v in _load_manifest().values())
    elif args.year:
        years = args.year
    else:
        years = None
    normalize(years=years)


if __name__ == "__main__":
    main()
