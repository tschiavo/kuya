"""NCAA AUP bronze ingestion.

Downloads a university AUP report PDF, stores it in the document store (blob +
provenance index row), and records it in the source manifest. PDFs are
public-record disclosures.

Usage:
    python -m kuya.sources.ncaa_aup.fetch            # all seed-registry reports
    python -m kuya.sources.ncaa_aup.fetch --unitid 228787 --year 2024 \
        --url <pdf_url> --name "Institution"
"""

from __future__ import annotations

import argparse
import logging
import tempfile
from pathlib import Path

import requests

from kuya.documents.store import add_document
from kuya.sources.ncaa_aup import REPORTS

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

SOURCE = "ncaa_aup"
TIMEOUT = 120


def fetch_report(url: str, unitid: int, fiscal_year: int, institution_name: str = "",
                 doc_type: str = "ncaa_aup") -> dict:
    """Download one AUP PDF and register it in the document store."""
    fname = url.rsplit("/", 1)[-1] or f"{unitid}_{fiscal_year}.pdf"
    if not fname.lower().endswith(".pdf"):
        fname += ".pdf"
    logger.info(f"  ↓ {institution_name or unitid} FY{fiscal_year}: {fname}")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp) / fname
        with requests.get(url, stream=True, timeout=TIMEOUT) as r:
            r.raise_for_status()
            with open(tmp_path, "wb") as fh:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    fh.write(chunk)
        rec = add_document(
            tmp_path, unitid=unitid, fiscal_year=fiscal_year, doc_type=doc_type,
            source=SOURCE, source_url=url, institution_name=institution_name,
        )
    logger.info(f"    stored {rec['size_bytes']:,} bytes  doc_id={rec['doc_id']}  → {rec['storage_uri']}")
    return rec


def fetch(reports: list[dict] | None = None) -> list[dict]:
    reports = reports if reports is not None else REPORTS
    logger.info(f"NCAA AUP bronze fetch ({len(reports)} report(s))")
    out = []
    for r in reports:
        try:
            out.append(fetch_report(r["url"], r["unitid"], r["fiscal_year"],
                                    r.get("institution_name", ""), r.get("doc_type", "ncaa_aup")))
        except Exception as e:  # noqa: BLE001
            logger.error(f"    ✗ failed {r.get('institution_name', r.get('unitid'))}: {e}")
    logger.info(f"Done: {len(out)} document(s) in the store.")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Fetch NCAA AUP report PDFs (bronze + document store)")
    p.add_argument("--url")
    p.add_argument("--unitid", type=int)
    p.add_argument("--year", type=int)
    p.add_argument("--name", default="")
    args = p.parse_args()
    if args.url:
        if not (args.unitid and args.year):
            p.error("--url requires --unitid and --year")
        fetch([{ "url": args.url, "unitid": args.unitid, "fiscal_year": args.year,
                 "institution_name": args.name, "doc_type": "ncaa_aup"}])
    else:
        fetch()


if __name__ == "__main__":
    main()
