"""NCAA AUP extraction (silver).

Parses the "Schedule of Revenues and Expenses" from a university AUP PDF into a
long-form canonical fact table. The schedule is a matrix of ~40 NCAA line items
(rows) x up to 6 sport columns + Total. pdfplumber yields positioned words (the
schedule has no ruled-table lines), which we group into rows and map to the
canonical MFRS taxonomy via dimensions/crosswalks/ncaa_aup_to_canonical.csv.

Reliability over completeness:
- The Total column (rightmost value) is always captured.
- The 6-way sport split is captured when a row yields exactly 7 numeric values.
- Reconciliation invariants are computed as QA (see validate()):
    * sum(sport columns) == total, per row
    * sum(revenue line items) == total_operating_rev
    * sum(expense line items) == total_operating_exp
    * total_operating_rev - total_operating_exp == excess_deficiency

Output: silver/ncaa_aup/facts/unitid=<U>/fiscal_year=<Y>/data.parquet

Usage:
    python -m kuya.process.ncaa_aup.extract                 # every doc in the index
    python -m kuya.process.ncaa_aup.extract --doc-id <id>
"""

from __future__ import annotations

import argparse
import logging
import re
from datetime import datetime, timezone

import pandas as pd

from kuya.config import DIMENSIONS_DIR, SILVER_DIR
from kuya.documents.store import blob_path, load_index, set_extracted_uri

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

SOURCE = "ncaa_aup"
SILVER_AUP = SILVER_DIR / SOURCE
CROSSWALK = DIMENSIONS_DIR / "crosswalks" / "ncaa_aup_to_canonical.csv"
SPORT_COLUMNS = ["football", "mens_basketball", "mens_other",
                 "womens_basketball", "womens_other", "non_program_specific"]
NUM_RE = re.compile(r"^\(?-?[\d,]*\.?\d*\)?$")


def norm(s: str) -> str:
    """Lowercase, drop punctuation, collapse whitespace."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.lower())).strip()


def _is_value(tok: str) -> bool:
    if tok == "$":
        return True
    if tok == "-":
        return True
    return bool(NUM_RE.match(tok)) and any(c.isdigit() for c in tok)


def _parse_num(tok: str) -> float:
    if tok == "-":
        return 0.0
    neg = tok.startswith("(") and tok.endswith(")")
    tok = tok.strip("()").replace(",", "").replace("$", "")
    if tok in ("", "-"):
        return 0.0
    val = float(tok)
    return -val if neg else val


def _load_crosswalk() -> dict:
    cw = pd.read_csv(CROSSWALK)
    return {(row.section, row.normalized_label): row.canonical_code for row in cw.itertuples()}


def _group_rows(words: list[dict], tol: float = 3.0) -> list[list[dict]]:
    """Group words into visual rows by their vertical position."""
    rows: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (round(w["top"] / tol), w["x0"])):
        if rows and abs(w["top"] - rows[-1][0]["top"]) <= tol:
            rows[-1].append(w)
        else:
            rows.append([w])
    for r in rows:
        r.sort(key=lambda w: w["x0"])
    return rows


def extract_doc(storage_uri: str, unitid: int, fiscal_year: int, doc_id: str) -> pd.DataFrame:
    import pdfplumber

    crosswalk = _load_crosswalk()
    pdf_path = blob_path(storage_uri)
    records: list[dict] = []
    section = None
    unmatched: list[str] = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = (page.extract_text() or "").lower()
            if "operating revenues" not in text or "total operating" not in text:
                continue
            for row in _group_rows(page.extract_words()):
                toks = [w["text"] for w in row]
                # label = tokens before the first value token
                first_val = next((i for i, t in enumerate(toks) if _is_value(t)), len(toks))
                label = norm(" ".join(toks[:first_val]))
                values = [_parse_num(t) for t in toks if _is_value(t) and t != "$"]

                if label in ("operating revenues",):
                    section = "revenue"
                    continue
                if label in ("operating expenses",):
                    section = "expense"
                    continue
                if not label or not values:
                    continue

                code = crosswalk.get((section, label)) or crosswalk.get(("any", label))
                if code is None:
                    if len(values) >= 3:  # a data-looking row we couldn't map
                        unmatched.append(label)
                    continue

                total = values[-1]
                row_sections = "summary" if code in (
                    "total_operating_rev", "total_operating_exp", "excess_deficiency") else section
                base = dict(unitid=unitid, fiscal_year=fiscal_year, source=SOURCE,
                            line_item=code, line_section=row_sections, doc_id=doc_id)
                records.append({**base, "column": "total", "amount": total})
                if len(values) == len(SPORT_COLUMNS) + 1:
                    for col, val in zip(SPORT_COLUMNS, values[:-1]):
                        records.append({**base, "column": col, "amount": val})

    if unmatched:
        logger.warning(f"    ⚠ {len(unmatched)} unmapped data row(s): {unmatched[:5]}")
    df = pd.DataFrame.from_records(records)
    df["ingested_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return df


def validate(df: pd.DataFrame) -> dict:
    """Reconciliation invariants; returns a report (amounts in dollars)."""
    totals = df[df["column"] == "total"]
    tot = totals.groupby("line_item")["amount"].sum()  # robust to duplicate rows

    def g(code):
        return float(tot.get(code, 0.0))

    rev_items = df[(df["column"] == "total") & (df["line_section"] == "revenue")]["amount"].sum()
    exp_items = df[(df["column"] == "total") & (df["line_section"] == "expense")]["amount"].sum()

    # per-row sport split vs total
    split = df[df["column"].isin(SPORT_COLUMNS)].groupby("line_item")["amount"].sum()
    split_ok = True
    for code, s in split.items():
        if abs(s - g(code)) > 1.0:
            split_ok = False
            break

    checks = {
        "rev_items_sum_vs_total": (round(rev_items, 2), g("total_operating_rev"),
                                   abs(rev_items - g("total_operating_rev")) <= 1.0),
        "exp_items_sum_vs_total": (round(exp_items, 2), g("total_operating_exp"),
                                   abs(exp_items - g("total_operating_exp")) <= 1.0),
        "excess_identity": (round(g("total_operating_rev") - g("total_operating_exp"), 2),
                            g("excess_deficiency"),
                            abs((g("total_operating_rev") - g("total_operating_exp"))
                                - g("excess_deficiency")) <= 1.0),
        "sport_split_rows_match_total": (None, None, bool(split_ok)),
    }
    return checks


# The three money identities gate whether an extraction is trustworthy enough to
# promote into gold. (sport_split is a quality signal, not a gate: many schools
# report a total column only.)
GATE_CHECKS = ("rev_items_sum_vs_total", "exp_items_sum_vs_total", "excess_identity")


def process_doc(row) -> dict | None:
    unitid, fy = int(row.unitid), int(row.fiscal_year)
    name = row.institution_name or unitid
    logger.info(f"Extracting {name} FY{fy}  (doc {row.doc_id})")
    df = extract_doc(row.storage_uri, unitid, fy, row.doc_id)
    if df.empty:
        logger.warning("    ⚠ no schedule rows extracted")
        return {"doc_id": row.doc_id, "unitid": unitid, "fiscal_year": fy,
                "institution_name": name, "rows": 0, "reconciled": False,
                "failed": ["no_rows"]}

    report = validate(df)
    failed = [k for k in GATE_CHECKS if not report[k][2]]
    reconciled = not failed
    df["reconciled"] = reconciled  # per-doc QA flag carried on every row

    out_dir = SILVER_AUP / "facts" / f"unitid={unitid}" / f"fiscal_year={fy}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "data.parquet"
    df.to_parquet(out_path, engine="pyarrow", index=False)
    set_extracted_uri(row.doc_id, str(out_path))

    n_items = df[df["column"] == "total"]["line_item"].nunique()
    n_sport = int((df["column"].isin(SPORT_COLUMNS)).sum())
    logger.info(f"    {len(df)} rows ({n_items} line items, {n_sport} sport cells) → {out_path}")
    for cname, (got, expected, ok) in report.items():
        mark = "✓" if ok else "✗"
        detail = "" if got is None else f"  {got:,.0f} vs {expected:,.0f}"
        logger.info(f"    [{mark}] {cname}{detail}")
    return {"doc_id": row.doc_id, "unitid": unitid, "fiscal_year": fy,
            "institution_name": name, "rows": len(df),
            "reconciled": reconciled, "failed": failed}


def run(doc_id: str | None = None) -> list[dict]:
    idx = load_index()
    idx = idx[idx["source"] == SOURCE]
    if doc_id:
        idx = idx[idx["doc_id"] == doc_id]
    if idx.empty:
        logger.warning("No NCAA AUP documents in the index; fetch first.")
        return []
    results = [r for r in (process_doc(row) for row in idx.itertuples()) if r]

    ok = [r for r in results if r["reconciled"]]
    logger.info("\n=== AUP extraction coverage ===")
    logger.info(f"  reconciled: {len(ok)}/{len(results)} reports")
    for r in sorted(results, key=lambda r: (not r["reconciled"], r["institution_name"])):
        mark = "✓" if r["reconciled"] else "✗"
        why = "" if r["reconciled"] else f"  ({', '.join(r['failed'])})"
        logger.info(f"  [{mark}] {r['institution_name']} FY{r['fiscal_year']}"
                    f"  {r['rows']} rows{why}")
    return results


def main() -> None:
    p = argparse.ArgumentParser(description="Extract NCAA AUP schedule PDFs -> silver facts")
    p.add_argument("--doc-id")
    args = p.parse_args()
    run(doc_id=args.doc_id)


if __name__ == "__main__":
    main()
