# Kuya

Historical financial & operational data library for **NCAA Division I athletic
departments** — capturing both original source documents and standardized,
machine-readable data, with annual updates.

See **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** for the full source
evaluation and storage design (why Kuya is its own project rather than part of
EDP, the medallion/entity-centric model, normalization & reconciliation, and
licensing/coverage caveats).

## Data lake layers

| Layer | Path | Contents | In git? |
|---|---|---|---|
| **Bronze** | `data/bronze/<source>/` | Original artifacts as fetched (zips, xlsx, PDFs) + `manifest.json` (sha256, provenance) | manifests only |
| **Silver** | `data/silver/<source>/<table>/survey_year=<Y>/` | Normalized, analysis-ready Parquet | no (regenerable) |
| **Documents** | `data/documents/` | Original binaries under `blobs/` + tracked `documents.csv` index | index only |
| **Dimensions** | `dimensions/` | Institution master, NCAA MFRS line-item taxonomy, per-source crosswalks | yes |

## Sources

| Source | Status | Role |
|---|---|---|
| **EADA** (U.S. Dept. of Education) | ✅ ingestion implemented | Broad spine: participation, by-sport/by-gender operating detail, coaching pay, top-line revenue/expense; ~2,037 institutions, 2000-01 → 2024-25, public domain |
| **Knight-Newhouse** | planned | MFRS revenue/expense line-item composition (public schools; license-gated) |
| **NCAA MFRS via university AUP PDFs** | planned | Deepest line-item × sport detail (document extraction) |
| **IPEDS** | planned | Institution dimension / UNITID backbone |

## Quickstart (EADA)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .

# Bronze: download the latest EADA data file (add --all for every year)
python -m kuya.sources.eada.fetch

# Silver: normalize to parquet (institution-year, sport-year, institutions dim)
python -m kuya.process.eada.normalize

# Query
python -c "import duckdb; print(duckdb.sql(\"select count(*) from 'data/silver/eada/institution_year/**/*.parquet'\"))"
```

Join key across sources: **`unitid`** (IPEDS UNITID). Filter to Division I via
EADA `ClassificationCode`.
