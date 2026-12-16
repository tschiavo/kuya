"""NCAA AUP extraction diagnostics.

Turns a reconciliation failure into a fill-in-the-blank task. For one or more
documents it replays the exact parse that extract.py uses (via
``extract._parse_emitted``) and prints, per doc:

  * every value row that did NOT map to a canonical code, with its label and
    total — these are the crosswalk aliases still to add;
  * the running revenue / expense / excess gaps, so you can see whether an
    unmapped row explains the miss (and on which side);
  * mapped rows too, with ``--all``, to eyeball a mis-mapping.

The label printed for an unmapped row is the normalized label — paste it
straight into dimensions/crosswalks/ncaa_aup_to_canonical.csv under the shown
section with the right canonical_code, then re-run extract.

Usage:
    python -m kuya.process.ncaa_aup.diagnose                 # every failing doc
    python -m kuya.process.ncaa_aup.diagnose --doc-id <id>   # one doc
    python -m kuya.process.ncaa_aup.diagnose --all           # show mapped rows too
"""

from __future__ import annotations

import argparse
import logging

from kuya.documents.store import blob_path, load_index
from kuya.process.ncaa_aup.extract import (
    GATE_CHECKS,
    SOURCE,
    SPORT_COLUMNS,
    _load_crosswalk,
    _parse_emitted,
    extract_doc,
    is_mfrs_export,
    validate,
)

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


def diagnose_doc(row, crosswalk: dict, show_all: bool) -> bool:
    """Print a mapping/gap report for one doc. Returns True if it reconciles."""
    name = row.institution_name or row.unitid
    pdf_path = blob_path(row.storage_uri)

    df = extract_doc(row.storage_uri, int(row.unitid), int(row.fiscal_year), row.doc_id)
    report = validate(df) if not df.empty else {}
    failed = [k for k in GATE_CHECKS if not report.get(k, (0, 0, False))[2]]
    reconciled = bool(report) and not failed

    mark = "✓" if reconciled else "✗"
    mfrs = is_mfrs_export(pdf_path)
    tag = "  [MFRS export — mapped by category ID]" if mfrs else ""
    logger.info(f"\n=== [{mark}] {name} FY{row.fiscal_year}  (doc {row.doc_id}){tag} ===")

    if mfrs:
        # MFRS is ID-mapped, so there is no label-matching to triage; show the
        # mapped facts (and reconciliation below).
        if df.empty:
            logger.info("  no MFRS categories parsed")
        else:
            tot = df[df["column"] == "total"]
            logger.info(f"  {len(tot)} categories mapped")
            if show_all:
                for r in tot.sort_values("amount", ascending=False).itertuples():
                    logger.info(f"    {r.line_item:<34} [{r.line_section:<7}] {r.amount:,.0f}")
    else:
        emitted = _parse_emitted(pdf_path, crosswalk)
        if not emitted:
            logger.info("  no schedule rows parsed — check _is_schedule_page / this is a scan")
            return reconciled
        unmapped = [e for e in emitted if e["code"] is None and e["item"]]
        logger.info(f"  {len(emitted)} value rows parsed, {len(unmapped)} UNMAPPED")
        for e in unmapped:
            total = e["vals"][-1] if e["vals"] else 0.0
            nvals = len(e["vals"])
            logger.info(f"    [{e['section'] or 'any':<7}] {e['item']!r}"
                        f"  total={total:,.0f}  ({nvals} vals)")
        if show_all:
            logger.info("  --- mapped ---")
            for e in emitted:
                if e["code"] is None:
                    continue
                total = e["vals"][-1] if e["vals"] else 0.0
                logger.info(f"    {e['code']:<34} [{e['section'] or 'any':<7}] "
                            f"{e['item']!r}  total={total:,.0f}")

    if report:
        logger.info("  --- reconciliation ---")
        for cname in GATE_CHECKS:
            got, expected, ok = report[cname]
            gap = got - expected
            m = "✓" if ok else "✗"
            logger.info(f"    [{m}] {cname}  {got:,.0f} vs {expected:,.0f}  (gap {gap:+,.0f})")
    return reconciled


def main() -> None:
    p = argparse.ArgumentParser(description="Diagnose NCAA AUP extraction/mapping gaps")
    p.add_argument("--doc-id", help="limit to one document")
    p.add_argument("--all", action="store_true", help="also list mapped rows")
    args = p.parse_args()

    crosswalk = _load_crosswalk()
    idx = load_index()
    idx = idx[idx["source"] == SOURCE]
    if args.doc_id:
        idx = idx[idx["doc_id"] == args.doc_id]
    if idx.empty:
        logger.warning("No matching NCAA AUP documents in the index.")
        return

    results = [(row, diagnose_doc(row, crosswalk, args.all)) for row in idx.itertuples()]
    # When scanning everything, repeat the still-failing list so the next
    # crosswalk target is obvious.
    if not args.doc_id:
        failing = [row for row, ok in results if not ok]
        logger.info(f"\n=== {len(results) - len(failing)}/{len(results)} reconcile; "
                    f"{len(failing)} still failing ===")
        for row in failing:
            logger.info(f"  ✗ {row.institution_name} FY{row.fiscal_year}  (doc {row.doc_id})")


if __name__ == "__main__":
    main()
