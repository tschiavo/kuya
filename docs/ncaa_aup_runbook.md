# NCAA AUP — add-a-school runbook

How to add more NCAA Agreed-Upon-Procedures (AUP) reports to Kuya and get them
reconciling. Every step is a re-runnable command; nothing here is a one-off.

The pipeline for this source is:

```
registry (REPORTS)  →  fetch (bronze + document store)  →  extract (silver facts + QA)
      →  diagnose (triage failures)  →  crosswalk edits  →  re-extract  →  gold build
```

## 0. What reconciles, and what does not

The extractor reads **two** report layouts, auto-detected per document:

1. **Audit-firm "Statement / Schedule of Revenues and Expenses"** — a single
   table of ~40 named NCAA line items (rows) × a Total column (and, when
   present, the six sport columns). Published by state Auditors (e.g. Virginia
   APA) and audit firms (Baker Tilly, BDO, CLA, Cherry Bekaert, Forvis). Mapped
   by **label** via `dimensions/crosswalks/ncaa_aup_to_canonical.csv`.

2. **NCAA Membership Financial Reporting System (MFRS) export** — the system's
   own output, with a numbered "Revenue/Expense Summary" (categories 1-19
   revenue, 20-44 expense) and a "Reporting Institution … Reporting Year (FY)…"
   header. Mapped by **category ID** via
   `dimensions/crosswalks/ncaa_mfrs_id_to_canonical.csv` (IDs are a stable
   taxonomy, so no label matching). `is_mfrs_export()` detects it and
   `extract_doc` routes to `_parse_mfrs`. (UNM is the current example.)

Still unreadable without more work: **scanned/image PDFs** (need OCR) and PDFs
whose Statement table pdfplumber linearizes wrongly (columnar text read out of
order — e.g. Missouri State, Central Connecticut; these show as `no_rows` or a
tiny row count and are kept only as provenance).

The join key everywhere is the IPEDS **`unitid`**.

## 1. Find the report URL

A direct, public `.pdf` of the AUP (not a login page, not a landing page).
Usually on a university **controller / financial-reporting** page or a **state
auditor** portal, not the athletics site. Prefer the combined-Schedule template
(see §0). Avoid license-gated databases (Knight-Newhouse) and sources that are
unreachable here (ohioauditor.gov, lla.la.gov).

## 2. Resolve the unitid

Never hand-key it — look it up against the IPEDS master:

```bash
python -m kuya.sources.ncaa_aup.resolve "Stephen F Austin"
python -m kuya.sources.ncaa_aup.resolve "Texas State" --state TX
```

## 3. Add to the registry

Append a dict to `REPORTS` in `kuya/sources/ncaa_aup/__init__.py`, grouped with
the comment block for its source/template. `fiscal_year` is the FY **end** year
(Texas/UT System end Aug 31; most others June 30):

```python
{"unitid": 228431, "fiscal_year": 2024, "institution_name": "Stephen F Austin State University", "doc_type": _D,
 "url": "https://.../sfa-ncaa-agreed-upon-procedures-report.pdf"},
```

## 4. Fetch (bronze + document store)

Either run the whole registry (dedupes by content hash — safe to re-run) or
fetch a single new URL without editing the registry first:

```bash
python -m kuya.sources.ncaa_aup.fetch                                   # all registry reports
python -m kuya.sources.ncaa_aup.fetch --url <pdf_url> --unitid 228431 --year 2024 --name "Stephen F Austin State University"
```

## 5. Extract + reconcile

```bash
python -m kuya.process.ncaa_aup.extract           # all docs
python -m kuya.process.ncaa_aup.extract --doc-id <id>
```

Each doc runs three gate checks (tolerance $1): revenue items sum to the
revenue total, expense items sum to the expense total, and
revenue − expense = the reported excess/deficiency. Only reports that pass all
three are promoted to gold; the extractor prints `reconciled: N/M`.

## 6. Diagnose failures

When a report fails, don't open the PDF by hand — let the diagnostic show what
didn't map and where the money gap is:

```bash
python -m kuya.process.ncaa_aup.diagnose --doc-id <id>    # one doc
python -m kuya.process.ncaa_aup.diagnose                  # every failing doc
python -m kuya.process.ncaa_aup.diagnose --doc-id <id> --all   # also list mapped rows
```

It prints each **UNMAPPED** value row (normalized label + total + section) and
the revenue/expense/excess gaps. Typical outcomes:

- **An unmapped row's total equals (or sums to) the gap** → it's a label
  variant; add a crosswalk alias (§7) and re-extract. This is the common case.
- **The gap is larger than any unmapped row** → a value row was dropped or a
  label wrapped across lines oddly, or an expense block is mis-sectioned
  (whole side reads as `revenue`). These are structural; leave as a near-miss
  unless the fix is cheap.
- **`no_rows`** → a scanned/image PDF or one whose table pdfplumber garbles
  (§0); not fixable by crosswalk. (MFRS exports are auto-detected and mapped by
  ID, so diagnose reports them separately — there are no labels to triage.)

## 7. Add a crosswalk alias

Edit `dimensions/crosswalks/ncaa_aup_to_canonical.csv` — columns
`section,normalized_label,canonical_code`:

- `section` is `revenue`, `expense`, or `any` (match in any section).
- `normalized_label` is the label **exactly as diagnose prints it** (already
  lowercased, punctuation stripped, whitespace collapsed).
- `canonical_code` is the MFRS code. Reuse an existing code where the line is
  the same concept; introduce a new code only for a genuinely new line item.

Each distinct source line in one report must map to a **distinct** canonical
code, or the dedup step keeps only one. Re-run extract (§5) to confirm.

## 8. Rebuild gold

```bash
python -m kuya.gold.build --sources all
```

Serving views (`v_institution_year_totals`, `v_line_item_rankings`,
`v_extraction_qa`, …) expose only reconciled facts; `v_extraction_qa` shows the
QA status of every doc, reconciled or not.

## 9. Coverage check

```bash
python -m kuya.process.ncaa_aup.coverage
```

Prints reconciled / any-data counts against the public Division I universe.
