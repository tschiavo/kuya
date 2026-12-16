"""EADA bronze ingestion.

Downloads the U.S. Department of Education's Equity in Athletics (EADA) bulk
data files and stores them immutably with a hashed manifest.

Verified API (no key required), base https://ope.ed.gov/athletics/api/ :
  GET dataFiles/years                      -> [2003, ..., 2025]   (survey end-years)
  GET dataFiles/fileList                   -> [{FileName, LinkName, Description, Year, Format}, ...]
  GET dataFiles/file?fileName=<FileName>   -> the zip bytes

Each recent year's `EADA_<y0>-<y1>.zip` contains:
  instLevel.xlsx  (one row per institution)   + InstlevelDataDoc<year>.doc codebook
  schools.xlsx    (one row per sport/institution) + SchoolsDoc<year>.doc codebook
  (plus .sas7bdat / .sav equivalents)

Usage:
    python -m kuya.sources.eada.fetch                # latest year only
    python -m kuya.sources.eada.fetch --year 2025
    python -m kuya.sources.eada.fetch --all          # every available year
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from datetime import datetime, timezone
from urllib.parse import quote

import requests

from kuya.config import BRONZE_DIR

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

API_BASE = "https://ope.ed.gov/athletics/api/"
SOURCE = "eada"
OUT_DIR = BRONZE_DIR / SOURCE
MANIFEST = OUT_DIR / "manifest.json"
TIMEOUT = 120


def list_years() -> list[int]:
    """Available survey end-years (e.g. 2025 == academic year 2024-25)."""
    r = requests.get(API_BASE + "dataFiles/years", timeout=TIMEOUT)
    r.raise_for_status()
    return sorted(int(y) for y in r.json())


def list_files() -> list[dict]:
    """Full file index from the API."""
    r = requests.get(API_BASE + "dataFiles/fileList", timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _pick_file_for_year(files: list[dict], year: int) -> dict:
    """Choose the primary per-year data file (the two-Excel bundle), not the
    combined SAS/SPSS/Excel mega-zip."""
    candidates = [f for f in files if int(f.get("Year", -1)) == year]
    if not candidates:
        raise ValueError(f"No EADA file listed for year {year}")
    primary = [f for f in candidates if "All_Data_Combined" not in f["FileName"]]
    return (primary or candidates)[0]


def _sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text())
    return {}


def _save_manifest(manifest: dict) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))


def download_year(year: int, files: list[dict] | None = None, force: bool = False) -> dict:
    """Download one year's EADA zip into bronze and record it in the manifest."""
    files = files or list_files()
    entry = _pick_file_for_year(files, year)
    fname = entry["FileName"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUT_DIR / fname
    url = API_BASE + "dataFiles/file?fileName=" + quote(fname)

    manifest = _load_manifest()
    if dest.exists() and not force and fname in manifest:
        logger.info(f"  = {fname} already present (skipping; use --force to re-download)")
        return manifest[fname]

    logger.info(f"  ↓ {fname}")
    with requests.get(url, stream=True, timeout=TIMEOUT) as r:
        r.raise_for_status()
        with open(dest, "wb") as fh:
            for chunk in r.iter_content(chunk_size=1 << 20):
                fh.write(chunk)

    record = {
        "file_name": fname,
        "year": year,
        "academic_year": f"{year - 1}-{year}",
        "link_name": entry.get("LinkName"),
        "description": entry.get("Description"),
        "format": entry.get("Format"),
        "source": SOURCE,
        "source_url": url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "size_bytes": dest.stat().st_size,
        "sha256": _sha256(dest),
    }
    manifest[fname] = record
    _save_manifest(manifest)
    logger.info(f"    saved {record['size_bytes']:,} bytes  sha256={record['sha256'][:12]}…")
    return record


def fetch(years: list[int] | None = None, force: bool = False) -> list[dict]:
    """Fetch the given years (default: latest available year only)."""
    files = list_files()
    available = sorted({int(f["Year"]) for f in files})
    if years is None:
        years = [available[-1]]
    logger.info(f"EADA bronze fetch → {OUT_DIR}")
    records = []
    for y in years:
        if y not in available:
            logger.warning(f"  ⚠ year {y} not available (have {available[0]}–{available[-1]})")
            continue
        records.append(download_year(y, files=files, force=force))
    logger.info(f"Done: {len(records)} file(s). Manifest: {MANIFEST}")
    return records


def main() -> None:
    p = argparse.ArgumentParser(description="Fetch EADA bulk data files (bronze)")
    p.add_argument("--year", type=int, action="append", help="Survey end-year (repeatable)")
    p.add_argument("--all", action="store_true", help="Fetch every available year")
    p.add_argument("--force", action="store_true", help="Re-download even if present")
    args = p.parse_args()

    if args.all:
        years = list_years()
    elif args.year:
        years = args.year
    else:
        years = None
    fetch(years=years, force=args.force)


if __name__ == "__main__":
    main()
