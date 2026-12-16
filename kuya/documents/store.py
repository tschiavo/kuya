"""Document store.

First-class preservation of original source documents (PDFs now; invoices,
GLs, contracts, donor records later), each linked by provenance to the
structured data.

Layout:
  data/documents/blobs/<source>/<unitid>/<fiscal_year>/<filename>   (gitignored)
  data/documents/documents.csv                                      (tracked index)

The index is the backbone that ties (unitid, fiscal_year, doc_type) to a stored
blob and its sha256. Blobs live in object-storage-style paths; swapping the
local blob dir for S3 later only changes `storage_uri` resolution.
"""

from __future__ import annotations

import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from kuya.config import DOCUMENT_BLOBS_DIR, DOCUMENTS_INDEX

INDEX_COLUMNS = [
    "doc_id", "unitid", "fiscal_year", "doc_type", "institution_name",
    "source", "source_url", "retrieved_at", "sha256", "size_bytes",
    "storage_uri", "extracted_uri",
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_index() -> pd.DataFrame:
    if DOCUMENTS_INDEX.exists():
        return pd.read_csv(DOCUMENTS_INDEX, dtype={"unitid": "Int64", "fiscal_year": "Int64"})
    return pd.DataFrame(columns=INDEX_COLUMNS)


def _save_index(df: pd.DataFrame) -> None:
    DOCUMENTS_INDEX.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(DOCUMENTS_INDEX, index=False)


def add_document(
    local_path: str | Path,
    *,
    unitid: int,
    fiscal_year: int,
    doc_type: str,
    source: str,
    source_url: str = "",
    institution_name: str = "",
    extracted_uri: str = "",
) -> dict:
    """Copy a file into the blob store and upsert its index row (keyed by sha256)."""
    local_path = Path(local_path)
    sha = _sha256(local_path)
    dest_dir = DOCUMENT_BLOBS_DIR / source / str(unitid) / str(fiscal_year)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / local_path.name
    if dest.resolve() != local_path.resolve():
        shutil.copy2(local_path, dest)
    storage_uri = str(dest.relative_to(DOCUMENT_BLOBS_DIR.parent))

    record = {
        "doc_id": sha[:16],
        "unitid": unitid,
        "fiscal_year": fiscal_year,
        "doc_type": doc_type,
        "institution_name": institution_name,
        "source": source,
        "source_url": source_url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": sha,
        "size_bytes": dest.stat().st_size,
        "storage_uri": storage_uri,
        "extracted_uri": extracted_uri,
    }

    idx = load_index()
    idx = idx[idx["doc_id"] != record["doc_id"]]  # replace any prior row for this blob
    idx = pd.concat([idx, pd.DataFrame([record])], ignore_index=True)
    _save_index(idx)
    return record


def set_extracted_uri(doc_id: str, extracted_uri: str) -> None:
    """Record where a document's structured extraction landed."""
    idx = load_index()
    idx["extracted_uri"] = idx["extracted_uri"].astype("object")
    idx.loc[idx["doc_id"] == doc_id, "extracted_uri"] = extracted_uri
    _save_index(idx)


def blob_path(storage_uri: str) -> Path:
    """Resolve an index `storage_uri` to an absolute local path."""
    return DOCUMENT_BLOBS_DIR.parent / storage_uri
