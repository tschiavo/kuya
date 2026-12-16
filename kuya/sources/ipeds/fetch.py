"""IPEDS bronze ingestion.

Downloads the IPEDS institutional directory ("HD") survey files from the NCES
data center and stores them immutably with a hashed manifest. The HD file is
the institution master / UNITID spine that every other Kuya source joins to.

Public, no key required. URL pattern (verified):
  https://nces.ed.gov/ipeds/datacenter/data/HD<YEAR>.zip        -> HD<YEAR>.csv
  https://nces.ed.gov/ipeds/datacenter/data/HD<YEAR>_Dict.zip   -> data dictionary

Usage:
    python -m kuya.sources.ipeds.fetch                 # default year
    python -m kuya.sources.ipeds.fetch --year 2023
    python -m kuya.sources.ipeds.fetch --all           # scan a year range
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from datetime import datetime, timezone

import requests

from kuya.config import BRONZE_DIR

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

BASE = "https://nces.ed.gov/ipeds/datacenter/data/"
SOURCE = "ipeds"
OUT_DIR = BRONZE_DIR / SOURCE
MANIFEST = OUT_DIR / "manifest.json"
TIMEOUT = 120

DEFAULT_YEAR = 2023
SCAN_RANGE = range(2002, 2025)  # used by --all; 404s are skipped


def _sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_manifest() -> dict:
    return json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}


def _save_manifest(m: dict) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(m, indent=2, sort_keys=True))


def _download(url: str, dest) -> bool:
    r = requests.get(url, stream=True, timeout=TIMEOUT)
    if r.status_code == 404:
        return False
    r.raise_for_status()
    with open(dest, "wb") as fh:
        for chunk in r.iter_content(chunk_size=1 << 20):
            fh.write(chunk)
    return True


def download_year(year: int, force: bool = False) -> dict | None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = _load_manifest()
    files = {}
    for suffix in ("", "_Dict"):
        fname = f"HD{year}{suffix}.zip"
        dest = OUT_DIR / fname
        url = BASE + fname
        if dest.exists() and not force and fname in manifest:
            logger.info(f"  = {fname} already present")
            files[fname] = manifest[fname]
            continue
        logger.info(f"  ↓ {fname}")
        if not _download(url, dest):
            if suffix == "":
                logger.warning(f"  ⚠ {fname} not found (404)")
                return None
            logger.warning(f"  ⚠ {fname} not found (dictionary optional)")
            continue
        rec = {
            "file_name": fname, "year": year, "source": SOURCE, "source_url": url,
            "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "size_bytes": dest.stat().st_size, "sha256": _sha256(dest),
        }
        manifest[fname] = rec
        files[fname] = rec
        logger.info(f"    saved {rec['size_bytes']:,} bytes  sha256={rec['sha256'][:12]}…")
    _save_manifest(manifest)
    return files


def fetch(years: list[int] | None = None, force: bool = False) -> list[dict]:
    if years is None:
        years = [DEFAULT_YEAR]
    logger.info(f"IPEDS bronze fetch → {OUT_DIR}")
    out = []
    for y in years:
        res = download_year(y, force=force)
        if res:
            out.append(res)
    logger.info(f"Done: {len(out)} year(s). Manifest: {MANIFEST}")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Fetch IPEDS HD directory files (bronze)")
    p.add_argument("--year", type=int, action="append")
    p.add_argument("--all", action="store_true", help="Scan %d–%d" % (SCAN_RANGE.start, SCAN_RANGE.stop - 1))
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    years = list(SCAN_RANGE) if args.all else (args.year or None)
    fetch(years=years, force=args.force)


if __name__ == "__main__":
    main()
