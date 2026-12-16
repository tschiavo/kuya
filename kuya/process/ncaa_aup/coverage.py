"""NCAA AUP coverage report.

Answers "how many Division I schools do we have line-item data for, and how much
of it reconciles?" against the public D-I universe (EADA classification joined
to the IPEDS control flag). Reads the reconcile flag straight from the silver
facts, so it reflects the last extract without re-running it.

Usage:
    python -m kuya.process.ncaa_aup.coverage
"""

from __future__ import annotations

import glob

import duckdb
import pandas as pd

from kuya.config import GOLD_DIR, SILVER_DIR

DI = ("NCAA Division I-FBS", "NCAA Division I-FCS", "NCAA Division I without football")


def _aup_unitids() -> tuple[set[int], set[int]]:
    """(any_data, reconciled) unitid sets from silver AUP facts."""
    files = glob.glob(str(SILVER_DIR / "ncaa_aup" / "facts" / "**" / "*.parquet"), recursive=True)
    any_data: set[int] = set()
    reconciled: set[int] = set()
    for f in files:
        df = pd.read_parquet(f, columns=["unitid", "reconciled"])
        if df.empty:
            continue
        u = int(df["unitid"].iloc[0])
        any_data.add(u)
        if bool(df["reconciled"].iloc[0]):
            reconciled.add(u)
    return any_data, reconciled


def main() -> None:
    any_data, reconciled = _aup_unitids()

    db = GOLD_DIR / "kuya.duckdb"
    if not db.exists():
        raise SystemExit(f"gold DB not found at {db}; run `python -m kuya.gold.build` first.")
    con = duckdb.connect(str(db), read_only=True)
    uni = con.execute(
        """
        WITH latest AS (
          SELECT d.unitid, d.control_label,
                 row_number() OVER (PARTITION BY d.unitid ORDER BY e.survey_year DESC) rn
          FROM fact_eada_institution_year e JOIN dim_institution d USING(unitid)
          WHERE e.classification_name IN ?
        )
        SELECT unitid, control_label FROM latest WHERE rn = 1
        """,
        [list(DI)],
    ).df()
    con.close()

    di = set(uni["unitid"])
    pub = set(uni[uni["control_label"].str.contains("Public", case=False, na=False)]["unitid"])

    def pct(n, d):
        return f"{n} / {d}  ({100 * n / d:.1f}%)" if d else f"{n} / 0"

    print("=== NCAA AUP coverage ===")
    print(f"  Division I universe:          {len(di)}  ({len(pub)} public)")
    print(f"  any line-item data (all D-I): {pct(len(any_data & di), len(di))}")
    print(f"  reconciled      (all D-I):    {pct(len(reconciled & di), len(di))}")
    print(f"  any line-item data (public):  {pct(len(any_data & pub), len(pub))}")
    print(f"  reconciled      (public):     {pct(len(reconciled & pub), len(pub))}")
    non_di = (any_data - di)
    if non_di:
        print(f"  (note: {len(non_di)} unitid(s) with data fall outside the D-I filter)")


if __name__ == "__main__":
    main()
