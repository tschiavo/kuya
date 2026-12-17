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
    if tok in ("$", "-"):
        return True
    t = tok.lstrip("$")  # some templates glue '$' to the number ("$174,485,648")
    return bool(NUM_RE.match(t)) and any(c.isdigit() for c in t)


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


_FRAG_RE = re.compile(r"^\(?-?[\d,.]*\)?$")


def _is_frag(tok: str) -> bool:
    """A numeric fragment (no '$'): digits/commas/parens/dot."""
    return bool(_FRAG_RE.match(tok)) and any(c.isdigit() for c in tok)


def _reassemble(row: list[dict], gap: float = 2.5) -> list[dict]:
    """Merge numeric fragments pdfplumber split apart (e.g. '1' + '9,226,511'
    whose boxes touch) back into one token, so '$ 1 9,226,511' -> 19,226,511.
    Also drop bare '$' currency markers and stitch a lone '(' onto the number
    that follows it, so a negative printed as '$ ( 998,201)' is recovered as the
    single value '(998,201)' instead of leaking digits into the row label."""
    row = [w for w in row if w["text"] != "$"]
    out: list[dict] = []
    for w in row:
        t = w["text"]
        if out and out[-1]["text"] == "(":
            out[-1] = {**out[-1], "text": "(" + t, "x1": w["x1"]}
        elif out and _is_frag(t) and _is_frag(out[-1]["text"]) \
                and w["x0"] - out[-1]["x1"] < gap:
            out[-1] = {**out[-1], "text": out[-1]["text"] + t, "x1": w["x1"]}
        else:
            out.append(dict(w))
    return out


# Section prefixes (case-insensitive, on the RAW label): "operating revenues",
# "revenues:", "operating expenses", "expenditures" — possibly glued to item 1.
_SEC_RE = [
    ("revenue", re.compile(r"^(operating\s+)?revenues?\b[:\s]*", re.I)),
    ("expense", re.compile(r"^(operating\s+)?(expenses|expenditures)\b[:\s]*", re.I)),
]


def _section_and_item(raw_label: str) -> tuple[str | None, str]:
    """From the RAW (original-case) label, detect/strip a section word and a
    line number; return (section_or_None, normalized_item_label)."""
    sec = None
    for s, rx in _SEC_RE:
        m = rx.match(raw_label)
        if m:
            sec, raw_label = s, raw_label[m.end():]
            break
    m = re.match(r"^\d+", raw_label)                        # leading line number
    if m:
        raw_label = raw_label[m.end():]
        # only AFTER a line number is a lone uppercase letter a sub-item marker
        # ("6AIndirect" -> "Indirect"). Require the next char to be Upper+lower so
        # we strip the "A" of "AIndirect" but never the "N" of an all-caps word
        # like "NCAA" (which would wrongly yield "CAA Distributions").
        raw_label = re.sub(r"^[A-Z](?=[A-Z][a-z])", "", raw_label)
    return sec, norm(raw_label.strip())


def _is_schedule_page(text: str) -> bool:
    """A schedule page carries a totals line plus statement line items. Revenue
    and expense halves may sit on separate pages, so accept either half's
    signature line item (not just the revenue-only 'ticket sales')."""
    tl = text.lower()
    has_totals = re.search(r"total\s+(operating\s+)?(revenue|expenditure|expense)", tl)
    has_items = ("ticket sales" in tl) or ("athletic student aid" in tl)
    return bool(has_totals and has_items)


def _parse_emitted(pdf_path, crosswalk: dict) -> list[dict]:
    """Parse schedule pages into an ordered list of value rows, each
    {item, section, code, vals}. Shared by extract_doc (which turns it into
    facts) and diagnose (which reports what did and didn't map) so both see the
    exact same parse."""
    import pdfplumber

    def lookup(sec, lab):
        return crosswalk.get((sec, lab)) or crosswalk.get(("any", lab))

    # Phase 1: collect (section, item, values) for every row on schedule pages.
    raw_rows: list[dict] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if not _is_schedule_page(text):
                continue
            for raw in _group_rows(page.extract_words()):
                toks = [w["text"] for w in _reassemble(raw)]
                # Values are the trailing run of numeric/$ tokens; the label is
                # everything left of it (so a '-' inside "Less - Transfers" stays
                # in the label instead of truncating it).
                j = len(toks)
                while j > 0 and _is_value(toks[j - 1]):
                    j -= 1
                values = [_parse_num(t) for t in toks[j:] if t != "$"]
                sec, item = _section_and_item(" ".join(toks[:j]))
                raw_rows.append({"sec": sec, "item": item, "vals": values})

    # Phase 2: single pass that maps rows and resolves wrapped line items in
    # BOTH directions, using mapping success to pick the direction:
    #  - a value-less label line is held as `pending` and prepended to the next
    #    value row if that row doesn't map on its own (upward wrap);
    #  - a value-less line is instead appended to the previous emitted row when
    #    that row didn't map and the combination does (downward wrap).
    # This keeps stacked wraps (two adjacent wrapped items) correctly paired.
    section = None
    pending = None
    emitted: list[dict] = []  # value rows, in order, each {item, section, code, vals}
    for r in raw_rows:
        if r["sec"] is not None:
            section = r["sec"]
            if not r["item"]:
                pending = None
                continue
        if not r["vals"]:
            if not r["item"]:
                continue
            # Accumulate consecutive value-less label lines (labels can wrap over
            # several lines). First try to complete the previous row if it is
            # still unmapped (downward wrap); otherwise hold for the next value
            # row (upward wrap).
            pending = f"{pending} {r['item']}".strip() if pending else r["item"]
            if emitted and emitted[-1]["code"] is None:
                combo = f'{emitted[-1]["item"]} {pending}'.strip()
                c = lookup(emitted[-1]["section"], combo)
                if c:
                    emitted[-1]["item"], emitted[-1]["code"] = combo, c
                    pending = None
            continue

        item, sec = r["item"], section
        code = lookup(sec, item)
        if code is None and pending:  # upward wrap: prepend held label
            combo = f"{pending} {item}".strip()
            if lookup(sec, combo):
                code, item = lookup(sec, combo), combo
        pending = None
        emitted.append({"item": item, "section": sec, "code": code, "vals": r["vals"]})
    return emitted


def _load_mfrs_crosswalk() -> dict:
    cw = pd.read_csv(CROSSWALK.parent / "ncaa_mfrs_id_to_canonical.csv", dtype=str)
    return {row.mfrs_id: (row.section, row.canonical_code) for row in cw.itertuples()}


_MFRS_ROW = re.compile(r"^\s*(\d{1,2}[A-Z]?)\s+\S.*?\s(\$\(?-?[\d,]+\)?)(?:\s|$)")
_MFRS_REV_TOTAL = re.compile(r"Total Operating Revenues\s+\$([\d,]+)")
_MFRS_EXP_TOTAL = re.compile(r"Total Operating Expenses\s+\$([\d,]+)")


def _mfrs_amount(tok: str) -> float:
    neg = tok.startswith("$(") or tok.startswith("-")
    tok = tok.replace("$", "").replace(",", "").strip("()").lstrip("-")
    return -float(tok) if (neg and tok) else (float(tok) if tok else 0.0)


def is_mfrs_export(pdf_path) -> bool:
    """True if the PDF is the NCAA Membership Financial Reporting System export
    (numbered Revenue/Expense Summary) rather than an audit-firm Schedule."""
    import pdfplumber

    with pdfplumber.open(pdf_path) as pdf:
        head = " ".join((pdf.pages[i].extract_text() or "") for i in range(min(5, len(pdf.pages))))
    # Some exports extract with spaces stripped ("ReportingInstitution:"), so
    # match against a whitespace-removed copy of the head.
    norm = "".join(head.split())
    return "ReportingInstitution:" in norm and (
        "Revenue/ExpenseSummary" in norm or "IDItemAmount" in norm)


def _parse_mfrs(pdf_path, mfrs_cw: dict, base_kw: dict) -> list[dict] | None:
    """Parse the NCAA Membership Financial Reporting System export (one page per
    category with a numbered 'Revenue/Expense Summary'). Categories carry stable
    MFRS IDs (1-19 revenue, 20-44 expense), so we map by ID, not by label text.
    Returns fact records, or None if this PDF is not an MFRS export."""
    import pdfplumber

    if not is_mfrs_export(pdf_path):
        return None
    with pdfplumber.open(pdf_path) as pdf:
        amount: dict[str, float] = {}         # first (institutional) occurrence per ID
        rev_total = exp_total = None
        for page in pdf.pages:
            for line in (page.extract_text() or "").splitlines():
                m = _MFRS_ROW.match(line)
                if m and m.group(1) not in amount:
                    amount[m.group(1)] = _mfrs_amount(m.group(2))
                if rev_total is None:
                    mr = _MFRS_REV_TOTAL.search(line)
                    if mr:
                        rev_total = float(mr.group(1).replace(",", ""))
                if exp_total is None:
                    me = _MFRS_EXP_TOTAL.search(line)
                    if me:
                        exp_total = float(me.group(1).replace(",", ""))

    # Map IDs to canonical codes and aggregate by (section, code): two IDs can
    # share a code (41B/42B host-expense settlements), which must sum, not clash.
    # Category 12 "Total NCAA" is a roll-up of 12A/12B/12C; most years print the
    # children, but some print only the roll-up. Prefer the children; fall back
    # to 12 only when none are present (so we never double-count).
    twelve_children = any(k in amount for k in ("12A", "12B", "12C"))
    agg: dict[tuple[str, str], float] = {}
    for mid, amt in amount.items():
        if mid not in mfrs_cw:            # non-category rows
            continue
        if mid == "12" and twelve_children:
            continue
        sec, code = mfrs_cw[mid]
        agg[(sec, code)] = agg.get((sec, code), 0.0) + amt
    if not agg:
        return None

    records = [{**base_kw, "line_item": code, "line_section": sec,
                "column": "total", "amount": amt} for (sec, code), amt in agg.items()]
    if rev_total is not None:
        records.append({**base_kw, "line_item": "total_operating_rev",
                        "line_section": "summary", "column": "total", "amount": rev_total})
    if exp_total is not None:
        records.append({**base_kw, "line_item": "total_operating_exp",
                        "line_section": "summary", "column": "total", "amount": exp_total})
    if rev_total is not None and exp_total is not None:
        records.append({**base_kw, "line_item": "excess_deficiency", "line_section": "summary",
                        "column": "total", "amount": rev_total - exp_total})
    return records


def extract_doc(storage_uri: str, unitid: int, fiscal_year: int, doc_id: str) -> pd.DataFrame:
    pdf_path = blob_path(storage_uri)
    base_kw = dict(unitid=unitid, fiscal_year=fiscal_year, source=SOURCE, doc_id=doc_id)

    mfrs = _parse_mfrs(pdf_path, _load_mfrs_crosswalk(), base_kw)
    if mfrs is not None:
        df = pd.DataFrame.from_records(mfrs)
        df["ingested_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return df

    crosswalk = _load_crosswalk()
    emitted = _parse_emitted(pdf_path, crosswalk)

    records: list[dict] = []
    unmatched = [e["item"] for e in emitted if e["code"] is None and len(e["vals"]) >= 2 and e["item"]]
    for e in emitted:
        if e["code"] is None:
            continue
        vals, code = e["vals"], e["code"]
        total = vals[-1]
        row_sections = "summary" if code in (
            "total_operating_rev", "total_operating_exp", "excess_deficiency") else e["section"]
        base = dict(unitid=unitid, fiscal_year=fiscal_year, source=SOURCE,
                    line_item=code, line_section=row_sections, doc_id=doc_id)
        records.append({**base, "column": "total", "amount": total})
        # Emit the 6-way sport split only when the six values actually sum to the
        # Total — a self-check that rejects templates with a different column
        # count/order or a second (Grand) total column.
        if len(vals) == len(SPORT_COLUMNS) + 1 and abs(sum(vals[:-1]) - total) <= 1.0:
            for col, val in zip(SPORT_COLUMNS, vals[:-1]):
                records.append({**base, "column": col, "amount": val})

    if unmatched:
        logger.warning(f"    ⚠ {len(unmatched)} unmapped data row(s): {unmatched[:5]}")
    df = pd.DataFrame.from_records(records)
    if not df.empty:
        # Some reports print the statement twice (an auditor exhibit + the
        # management statement). Collapse duplicate cells, keeping the
        # larger-magnitude value so a footnote stray loses to the real figure.
        df["_abs"] = df["amount"].abs()
        df = (df.sort_values("_abs")
                .drop_duplicates(["line_item", "column", "line_section"], keep="last")
                .drop(columns="_abs")
                .reset_index(drop=True))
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

    # excess_identity cross-checks a separately-reported excess/deficiency line
    # against (rev - exp). Some templates (e.g. several Louisiana LLA AUPs) carry
    # no such line; there is then nothing to cross-check, and revenue and expense
    # are each already validated against their own totals (rev_items/exp_items
    # above), so treat the identity as satisfied when the line is genuinely
    # absent. This only relaxes the gate where the fact does not exist — a doc
    # that does report an excess line is still held to the dollar.
    rev_total, exp_total = g("total_operating_rev"), g("total_operating_exp")
    has_excess = "excess_deficiency" in tot.index
    excess_ok = (abs((rev_total - exp_total) - g("excess_deficiency")) <= 1.0
                 if has_excess else True)

    checks = {
        "rev_items_sum_vs_total": (round(rev_items, 2), g("total_operating_rev"),
                                   abs(rev_items - g("total_operating_rev")) <= 1.0),
        "exp_items_sum_vs_total": (round(exp_items, 2), g("total_operating_exp"),
                                   abs(exp_items - g("total_operating_exp")) <= 1.0),
        "excess_identity": (round(rev_total - exp_total, 2),
                            g("excess_deficiency"), excess_ok),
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
