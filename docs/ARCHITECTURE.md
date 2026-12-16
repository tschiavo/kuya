# Kuya Data Architecture — Source Evaluation & Storage Recommendation

**Author:** Claude (Opus 4.8) · **Date:** 2026-12-16
**Question posed:** Do the NCAA athletic-department financial sources fit EDP's existing modeling/storage, or should we stand up a different kind of storage?

**Verdict (one line):** Build Kuya as a **separate project** that *reuses EDP's proven mechanics* (staged pipeline, Parquet + DuckDB, convention-over-config) but adds the four things EDP structurally lacks — an **institution master**, a **canonical line-item taxonomy with per-source crosswalks**, a **long-form multi-source fact table**, and a **first-class document store**. Do **not** force this into EDP's single-scalar-per-(metric, country, year) model.

> Grounding: I pulled and parsed the UTSA NCAA Agreed-Upon-Procedures (AUP) report and surveyed EADA and Knight-Newhouse directly. Findings below are from those pulls, not memory. I did not retest every link, and some NCAA submissions are not public.

---

## 1. What EDP actually is (and why it matters here)

EDP's unit of observation is a **single scalar `value`** per `(metric, source, country|ticker, period)`, landed as Hive-partitioned Parquet:

```
parquet/timeseries/{category}/{subcategory}/{metric}/source=/country=/year=/data.parquet
```

Its design assumptions:
- One number per cell. No multi-dimensional line-item matrix.
- The entity axis is **country or ticker** — there is no institution/entity master.
- "Same metric, two sources" is handled by a `source=` partition tag, not by reconciliation logic.
- Raw provenance = small public CSVs **tracked in git**. No binary/document layer.

That model is excellent for macro time series. It is the wrong shape for Kuya on four axes at once (entity, schema width, multi-source reconciliation, documents).

## 2. What the NCAA sources actually are

| Source | Grain | Schema richness | Coverage | Access / license | Role |
|---|---|---|---|---|---|
| **EADA** (DoE) | institution-year (`instLevel`, **2,037 rows × 168 cols**) + sport-year (`schools`, **18,045 rows × 129 cols**) | Participation, **by-sport & by-gender** operating expense, student aid, recruiting, head/assistant coach salaries & FTE, and **top-line** revenues/expenses. **No** detailed MFRS revenue composition (ticket sales, media, gifts). | **2,037 institutions**, all divisions (filter to D-I via `ClassificationCode`); academic years **2000-01 → 2024-25** | **Public domain**; `unitid` joins IPEDS; scriptable bulk API (see §6) | Broad spine; authoritative for participation/gender/by-sport |
| **Knight-Newhouse** | institution × fiscal-year | **NCAA MFRS line-item categories** (totals): ticket sales, media rights, donor contributions, student fees, inst/gov support, coaching comp, facilities/debt, NIL (FY25+), etc. | **Public schools only (~230 D-I)**, FY2005–FY2025 | Copyright; **attribution required; non-commercial without written permission**; raw download **registration-gated** | Clean historical line-item panel; validation reference |
| **NCAA MFRS via university AUP PDFs** (e.g., UTSA, App State, UT System) | institution × fiscal-year, **line-item × sport × gender matrix** | **Richest** — full MFRS schedule + notes (debt schedules, endowment, pledges, capital assets) | Per-school; only where the school publishes; templates vary by audit firm | Public-record disclosures (public domain in practice) | Deepest detail; source-of-truth for financials |
| **NCAA Financial Trends / FRS / AUP definitions** | aggregate / reference | Definitions, line-number taxonomy, agreed-upon procedures | n/a | Public | **The canonical taxonomy** (authoritative crosswalk target) |
| **IPEDS** (NCES) | institution dimension | Enrollment, institutional finance, classification, UNITID | All Title IV | Public domain | **Join backbone** / entity master source |

**Key structural facts from the sample pulls:**

- The UTSA AUP "Schedule of Revenues and Expenses" is a **2-D matrix**: ~40 line items (rows) × {Football, Men's Basketball, Men's Other, Women's Basketball, Women's Other, Non-Program-Specific} (columns) + Total. EDP has no concept for this.
- The AUP line items **are** the NCAA MFRS taxonomy; Knight-Newhouse maps to the same line numbers (e.g., Line 1 Ticket Sales, Line 22 coaching comp, Line 34 facilities debt). So there is **one canonical schema** everything can crosswalk to. EADA is coarser and maps *up* to it.
- The three financial sources **report the same school-year with different granularity and sometimes different totals** → you need a reconciliation/lineage layer, not a `source=` tag.
- They are **complementary, not redundant**: EADA gives breadth + by-sport/by-gender operating detail + coaching pay across ~2,000 schools; MFRS sources (KN, AUP PDFs) give the **revenue/expense line-item composition** EADA lacks. A good model wants both joined on `(unitid, fiscal_year)`.

## 3. Fit assessment

- **Can EDP's Parquet+DuckDB engine physically store a normalized fact table?** Yes — columnar analytics over a long fact table is exactly what it's good at.
- **Do EDP's *conventions* fit?** No. Country/ticker keying, one scalar per metric, no entity master, no taxonomy/crosswalk layer, no document store, and git-tracked raw all break here. Forcing Kuya in would distort EDP and still not give Kuya what it needs.
- **Future proprietary data** (invoices, GLs, contracts, donor records) is **transactional/relational and access-controlled** — categorically not a time-series Parquet-in-git use case.

**Conclusion:** separate project, shared mechanics. Details below.

## 4. Recommended architecture (medallion, entity-centric)

```
                 ┌─────────────────────────── DIMENSIONS (small, version-controlled) ──────────────────────────┐
                 │  institutions (UNITID spine)   line_item_taxonomy (NCAA MFRS)   source_crosswalks   sports  │
                 └───────────────────────────────────────────────────────────────────────────────────────────┘
 EADA (API/CSV) ─┐
 Knight-Newhouse ┤                                                              ┌─> panel per school over time
 Univ AUP PDFs  ─┼─> BRONZE (immutable raw +  ─> SILVER (long-form fact ──> GOLD ┤   cross-section rankings / year
 IPEDS          ─┤     original documents,         star schema, Parquet,   (DuckDB│   line-item drill-down (sport×gender)
 (future: GL,   ─┘     hashed, manifested)         partitioned)            views /└─> original-document retrieval
  invoices, donors)                                                         API)
```

**Bronze — raw landing + document store (first-class).**
- Store every fetched artifact *exactly as received*: EADA CSVs, KN exports, and **original PDFs**, in **object/blob storage** (S3 or a local blob dir; git-LFS at most for small sets) — **not** plain git like EDP does, because this is hundreds of PDFs now and GLs/invoices/donor records later.
- A `documents` table: `(doc_id, unitid, fiscal_year, doc_type, source, source_url, retrieved_at, sha256, storage_uri, extracted_json_uri)`. This is the provenance backbone and satisfies the "preserve original source documents" requirement you flagged as first-class.

**Silver — long-form multi-source fact table (star schema).**
- Grain: `(unitid, fiscal_year, source, line_item_canonical, sport, gender, basis, amount)` plus `amount_as_reported` and `value_type` (actual / allocated / total).
- Keep **both** "as reported" and "canonical" so fidelity is never lost.
- Partition by `source / fiscal_year / division` (the Kuya analogue of EDP's `source/country/year`). DuckDB (already an EDP dependency) over partitioned Parquet is the analytical engine.

**Gold — serving.** DuckDB views / a thin API delivering the four retrieval patterns above, plus document fetch by `(school, year, doc_type)`.

**Dimensions (the spine EDP lacks).**
- `institutions` keyed on **IPEDS UNITID** — the one identifier that joins EADA, IPEDS, and (via a name/UNITID map) KN and the PDFs.
- `line_item_taxonomy` = the NCAA MFRS line items (canonical target).
- `source_crosswalks` = per-source field → canonical line item (EADA buckets aggregate up; KN categories map 1:1; PDF rows map 1:1).

**Future proprietary / transactional data** (invoices, GLs, contracts, donor records): a proper **Postgres** (transactional, row-level access control), ETL'd *into* Silver as a downstream read model. Do not co-mingle with public facts and do not put in Parquet-in-git.

## 5. Normalization & reconciliation

- **Canonical schema = NCAA MFRS line items** — the AUP schedule already is this; KN maps to it; EADA aggregates up to it.
- Build explicit **crosswalk tables** (`source_field → canonical_line_item`) so the mapping is data, auditable and versioned — not code.
- **Source precedence**, configurable, store all: NCAA AUP PDF > Knight-Newhouse > EADA for *financial* line items; EADA authoritative for *participation/gender*. Never overwrite — record precedence so a model can pick.
- **Validation invariants** make this tractable: sum over sport columns = Total column; total revenues − total expenses = reported excess/deficiency. I confirmed these are present and checkable in the UTSA schedule — use them as automated extraction QA gates.

## 6. Extraction feasibility (from the actual pulls)

- **EADA:** trivial — clean tabular, public domain, `unitid` join. **Verified download recipe:** base `https://ope.ed.gov/athletics/api/`; `GET dataFiles/fileList` returns the file index; `GET dataFiles/file?fileName=EADA_<YYYY>-<YYYY>.zip` returns a ~12 MB zip containing `instLevel.xlsx` + `schools.xlsx` (plus SAS/SPSS versions and a Word codebook for each). Loop the years list (`dataFiles/years`) to backfill 2000-01 → 2024-25. One script, done.
- **Knight-Newhouse:** easy once past registration; structured export. **License is the constraint, not the tech.**
- **University AUP PDFs:** feasible but the **real engineering cost**. `pdfplumber` extracts the schedule as positioned text (no ruled-table lines), so columns need **x-coordinate/positional parsing**, not whitespace splits. Templates vary by audit firm (UTSA = Baker Tilly; others differ), so plan for **template-aware or LLM-assisted extraction + the reconciliation invariants above as automatic validation**. The notes pages (debt schedules, endowment, pledges, capital assets) are extra structured facts worth capturing.

## 7. Governance / licensing (decide early)

- **Public / safe for any use:** EADA, IPEDS, university AUP PDFs (public-record disclosures), NCAA definitions.
- **Knight-Newhouse:** copyright; **attribution required; non-commercial without written permission; registration-gated download.** If Kuya is a commercial venture (the proprietary-data roadmap suggests so), treat KN as **reference/validation only** or obtain written permission from the Knight Commission.
- **Coverage ceiling:** private-school financials are essentially unavailable publicly (exempt from public-records requests). EADA gives their *participation* data only. Plan for this gap; proprietary university agreements are how you'd close it.

## 8. Suggested first build (matches "prioritize Knight-Newhouse and EADA, test PDF extraction")

1. Stand up the `institutions` (UNITID) dimension from IPEDS + the MFRS `line_item_taxonomy`.
2. Ingest **EADA** end-to-end (broad spine, zero license risk) → Bronze → Silver.
3. Ingest **Knight-Newhouse** (validation reference; respect license) → crosswalk to canonical.
4. Build the **AUP-PDF extractor** against UTSA + App State (multi-year) with the reconciliation invariants as QA — this de-risks the hardest path early, as suggested.
5. Expose Gold DuckDB views for the four retrieval patterns + document lookup.

---

### Appendix — what I pulled
- UTSA NCAA AUP report (FY ended 2024-08-31), 18 pp, parsed with `pdfplumber`; schedule on p.15, notes pp.16–17.
- EADA bulk Data Files (the `#/datafile/list` product you pointed to): downloaded & opened `EADA_2024-2025.zip` — confirmed `instLevel.xlsx` (2,037 institutions × 168 cols) and `schools.xlsx` (18,045 sport-rows × 129 cols) + codebooks; API recipe in §6.
- Knight-Newhouse site (home / about / about-the-data / faq / reports / terms) — coverage, categories, lineage, licensing.
