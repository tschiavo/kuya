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
| **IPEDS** (NCES) | ✅ bronze + silver | Institution master / UNITID backbone (~6,100 institutions; control/sector/Carnegie/location) |
| **EADA** (U.S. Dept. of Education) | ✅ bronze + silver | Broad spine: participation, by-sport/by-gender operating detail, coaching pay, top-line revenue/expense; ~2,037 institutions, 2000-01 → 2024-25, public domain |
| **NCAA AUP PDFs** (university disclosures) | ✅ document store + extractor | Deepest line-item × sport detail; canonical facts with reconciliation QA |
| **Knight-Newhouse** | ✅ loader + crosswalk (manual) | MFRS revenue/expense line-item composition; **raw data registration-gated & non-commercial-licensed — manual export only, not auto-fetched** |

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

### Other sources

```bash
# IPEDS institution master
python -m kuya.sources.ipeds.fetch --year 2023
python -m kuya.process.ipeds.normalize --year 2023

# NCAA AUP report PDFs (document store + canonical facts, with reconciliation QA)
python -m kuya.sources.ncaa_aup.resolve "Stephen F Austin"   # name -> IPEDS unitid
python -m kuya.sources.ncaa_aup.fetch          # seed registry (e.g. UTSA FY2024)
python -m kuya.process.ncaa_aup.extract        # -> silver facts; prints reconciled N/M
python -m kuya.process.ncaa_aup.diagnose       # triage failures (unmapped rows + gaps)
python -m kuya.process.ncaa_aup.coverage       # coverage vs. public D-I universe

# Knight-Newhouse (register & export manually first — license-gated)
python -m kuya.sources.knight_newhouse.load path/to/export.csv
python -m kuya.process.knight_newhouse.normalize path/to/export.csv
```

Join key across sources: **`unitid`** (IPEDS UNITID). Filter to Division I via
EADA `ClassificationCode`.

To add more AUP reports (find URL → resolve unitid → fetch → extract → diagnose
→ crosswalk → gold), follow **[docs/ncaa_aup_runbook.md](docs/ncaa_aup_runbook.md)**.
