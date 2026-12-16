"""Kuya configuration — central paths, layers, and settings.

Pattern adopted from EDP (central paths + .env + ensure-dirs), but organized
around a medallion/entity-centric lake rather than a single-scalar timeseries
store.

Layers
------
- BRONZE   : original source artifacts, exactly as fetched (zips, xlsx, PDFs).
             Immutable, hashed, manifested. Kept out of git (object storage /
             git-LFS is the intended home); manifests ARE tracked.
- SILVER   : normalized, analysis-ready Parquet (long-form fact tables +
             derived institution-year / sport-year tables). Regenerable.
- DOCUMENTS: the document store — original binaries under blobs/, plus a
             tracked index linking (unitid, fiscal_year, doc_type) -> blob.
- DIMENSIONS: small, version-controlled reference tables (institution master,
             NCAA MFRS line-item taxonomy, per-source crosswalks). Tracked.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# config.py lives in kuya/, so project root is one level up.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Data lake
DATA_DIR = PROJECT_ROOT / "data"
BRONZE_DIR = DATA_DIR / "bronze"          # raw source artifacts (immutable)
SILVER_DIR = DATA_DIR / "silver"          # normalized parquet
GOLD_DIR = DATA_DIR / "gold"              # serving views / exports (optional)

# Document store
DOCUMENTS_DIR = DATA_DIR / "documents"
DOCUMENT_BLOBS_DIR = DOCUMENTS_DIR / "blobs"   # original binaries (gitignored)
DOCUMENTS_INDEX = DOCUMENTS_DIR / "documents.csv"  # provenance index (tracked)

# Version-controlled reference data (the spine EDP lacks)
DIMENSIONS_DIR = PROJECT_ROOT / "dimensions"

# Ensure the regenerable lake dirs exist (dimensions/ is authored, not created).
for directory in (BRONZE_DIR, SILVER_DIR, GOLD_DIR, DOCUMENT_BLOBS_DIR):
    directory.mkdir(parents=True, exist_ok=True)


def get_env(name: str, required: bool = False, default: str = "") -> str:
    """Fetch a secret/config value from the environment.

    No current source (EADA, IPEDS, university AUP PDFs) needs a key; this is
    here for future gated sources (e.g. a provider API token).
    """
    value = os.getenv(name, default)
    if required and not value:
        raise ValueError(f"{name} not found. Set it in .env or export {name}=...")
    return value
