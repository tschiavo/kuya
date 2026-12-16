"""Conference dimension (standalone tracked dimension).

Athletic conference affiliation is not in EADA, IPEDS HD, or any current Kuya
source, yet nearly every cross-institution question ("Big Ten", "Power Four",
"Ivy League", peer sets) needs it. This module curates a *time-aware* membership
table and writes it to ``dimensions/conferences.csv``.

Membership is time-varying (the 2024-25 realignment moved ~16 schools), so each
row is one stint: ``(unitid, conference, conference_group, start_year,
end_year)`` where the years are EADA ``survey_year`` (academic end year, so the
2024-25 season = 2025) and ``end_year`` empty means "current". Resolve
membership for a given year with :func:`conference_as_of`.

v1 scope is the autonomy / "power" conferences (SEC, Big Ten, ACC, Big 12,
Pac-12) plus the Ivy League, each with correct join/exit years across the
2003-2025 panel. A school's non-power / independent periods are simply absent
(null conference). Notre Dame is recorded as a football Independent. Other
conferences (Group of Five, remaining FCS, etc.) are a future extension.

The spec lives here in code and emits the CSV so the dimension is reproducible
and every unitid is validated (by a name token and against the EADA roster)
before it is written — a mis-keyed unitid fails loudly rather than silently
mislabeling a school.

Usage:
    python -m kuya.process.conferences.build          # build + validate + write
    python -m kuya.process.conferences.build --check  # validate only, no write
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import pandas as pd

from kuya.config import SILVER_DIR

DIMENSIONS = Path(__file__).resolve().parents[3] / "dimensions"
OUT_CSV = DIMENSIONS / "conferences.csv"

POWER = "FBS Power"  # SEC/Big Ten/ACC/Big 12/Pac-12 (Power Five pre-2024, Power Four after)
IVY = "FCS Ivy"
INDEP = "FBS Independent"

# conference -> (group, [(unitid, name_token, start_year, end_year|None), ...])
# Years are EADA survey_year (academic end year). start 2003 = member at/through
# the panel's first year (actual join predates our data). end None = current.
SPEC: dict[str, tuple[str, list[tuple[int, str, int, int | None]]]] = {
    "SEC": (POWER, [
        (100751, "Alabama", 2003, None), (100858, "Auburn", 2003, None),
        (106397, "Arkansas", 2003, None), (134130, "Florida", 2003, None),
        (139959, "Georgia", 2003, None), (157085, "Kentucky", 2003, None),
        (159391, "Louisiana State", 2003, None), (176017, "Mississippi", 2003, None),
        (176080, "Mississippi State", 2003, None), (218663, "South Carolina", 2003, None),
        (221759, "Tennessee", 2003, None), (221999, "Vanderbilt", 2003, None),
        (178396, "Missouri", 2013, None), (228723, "Texas A&M", 2013, None),
        (228778, "Texas at Austin", 2025, None), (207500, "Oklahoma", 2025, None),
    ]),
    "Big Ten": (POWER, [
        (145637, "Illinois", 2003, None), (151351, "Indiana", 2003, None),
        (153658, "Iowa", 2003, None), (170976, "Michigan-Ann Arbor", 2003, None),
        (171100, "Michigan State", 2003, None), (174066, "Minnesota", 2003, None),
        (147767, "Northwestern", 2003, None), (204796, "Ohio State", 2003, None),
        (214777, "Pennsylvania State", 2003, None), (243780, "Purdue", 2003, None),
        (240444, "Wisconsin", 2003, None), (181464, "Nebraska", 2012, None),
        (163286, "Maryland", 2015, None), (186380, "Rutgers", 2015, None),
        (123961, "Southern California", 2025, None), (110662, "Los Angeles", 2025, None),
        (209551, "Oregon", 2025, None), (236948, "Washington-Seattle", 2025, None),
    ]),
    "ACC": (POWER, [
        (217882, "Clemson", 2003, None), (198419, "Duke", 2003, None),
        (134097, "Florida State", 2003, None), (139755, "Georgia Institute", 2003, None),
        (199193, "North Carolina State", 2003, None), (199120, "North Carolina at Chapel Hill", 2003, None),
        (234076, "Virginia-Main", 2003, None), (199847, "Wake Forest", 2003, None),
        (163286, "Maryland", 2003, 2014),
        (135726, "Miami", 2005, None), (233921, "Virginia Polytechnic", 2005, None),
        (164924, "Boston College", 2006, None), (215293, "Pittsburgh", 2014, None),
        (196413, "Syracuse", 2014, None), (157289, "Louisville", 2015, None),
        (110635, "California-Berkeley", 2025, None), (243744, "Stanford", 2025, None),
        (228246, "Southern Methodist", 2025, None),
    ]),
    "Big 12": (POWER, [
        (223232, "Baylor", 2003, None), (153603, "Iowa State", 2003, None),
        (155317, "Kansas", 2003, None), (155399, "Kansas State", 2003, None),
        (207388, "Oklahoma State", 2003, None), (229115, "Texas Tech", 2003, None),
        (207500, "Oklahoma", 2003, 2024), (228778, "Texas at Austin", 2003, 2024),
        (126614, "Colorado Boulder", 2003, 2011), (181464, "Nebraska", 2003, 2011),
        (178396, "Missouri", 2003, 2012), (228723, "Texas A&M", 2003, 2012),
        (228875, "Texas Christian", 2013, None), (238032, "West Virginia", 2013, None),
        (230038, "Brigham Young", 2024, None), (201885, "Cincinnati", 2024, None),
        (225511, "Houston", 2024, None), (132903, "Central Florida", 2024, None),
        (104179, "Arizona", 2025, None), (104151, "Arizona State", 2025, None),
        (126614, "Colorado Boulder", 2025, None), (230764, "Utah", 2025, None),
    ]),
    "Pac-12": (POWER, [
        (104179, "Arizona", 2003, 2024), (104151, "Arizona State", 2003, 2024),
        (110635, "California-Berkeley", 2003, 2024), (209551, "Oregon", 2003, 2024),
        (209542, "Oregon State", 2003, None), (243744, "Stanford", 2003, 2024),
        (110662, "Los Angeles", 2003, 2024), (123961, "Southern California", 2003, 2024),
        (236948, "Washington-Seattle", 2003, 2024), (236939, "Washington State", 2003, None),
        (126614, "Colorado Boulder", 2012, 2024), (230764, "Utah", 2012, 2024),
    ]),
    "Ivy League": (IVY, [
        (217156, "Brown", 2003, None), (190150, "Columbia", 2003, None),
        (190415, "Cornell", 2003, None), (182670, "Dartmouth", 2003, None),
        (166027, "Harvard", 2003, None), (215062, "Pennsylvania", 2003, None),
        (186131, "Princeton", 2003, None), (130794, "Yale", 2003, None),
    ]),
    "Independent": (INDEP, [
        (152080, "Notre Dame", 2003, None),  # football independent (ACC for other sports since 2014)
    ]),
}

PANEL_END = 2025


def _roster() -> dict[int, str]:
    """unitid -> most-recent institution_name from the EADA panel (all years)."""
    import duckdb
    glob = f"{SILVER_DIR}/eada/institution_year/**/*.parquet"
    rows = duckdb.sql(
        f"select unitid, trim(institution_name) nm from ("
        f"  select unitid, institution_name, "
        f"         row_number() over (partition by unitid order by survey_year desc) rn "
        f"  from read_parquet('{glob}', union_by_name=true) where unitid is not null"
        f") where rn = 1"
    ).fetchall()
    return {int(u): n for u, n in rows if n}


def build_rows(validate_roster: bool = True) -> list[dict]:
    roster = _roster() if validate_roster else {}
    names_by_id: dict[int, set[str]] = {}
    if validate_roster:
        import duckdb
        glob = f"{SILVER_DIR}/eada/institution_year/**/*.parquet"
        for u, n in duckdb.sql(
            f"select distinct unitid, trim(institution_name) from "
            f"read_parquet('{glob}', union_by_name=true) where unitid is not null"
        ).fetchall():
            names_by_id.setdefault(int(u), set()).add((n or "").lower())

    rows, periods = [], {}
    for conf, (group, members) in SPEC.items():
        for unitid, token, start, end in members:
            if validate_roster:
                if unitid not in names_by_id:
                    raise ValueError(f"{conf}: unitid {unitid} ({token}) not in EADA roster")
                if not any(token.lower() in nm for nm in names_by_id[unitid]):
                    raise ValueError(
                        f"{conf}: unitid {unitid} name {names_by_id[unitid]} "
                        f"does not contain expected token {token!r}")
            if end is not None and end < start:
                raise ValueError(f"{conf}: {unitid} end {end} < start {start}")
            periods.setdefault(unitid, []).append((start, end if end else PANEL_END, conf))
            rows.append({
                "unitid": unitid,
                "institution_name": roster.get(unitid, token),
                "conference": conf,
                "conference_group": group,
                "start_year": start,
                "end_year": end if end is not None else "",
            })

    # no unitid may be in two conferences in the same year
    for unitid, segs in periods.items():
        segs = sorted(segs)
        for (s1, e1, c1), (s2, e2, c2) in zip(segs, segs[1:]):
            if s2 <= e1:
                raise ValueError(
                    f"unitid {unitid}: overlapping membership {c1}[{s1}-{e1}] & {c2}[{s2}-{e2}]")

    rows.sort(key=lambda r: (r["conference_group"], r["conference"],
                             r["start_year"], r["institution_name"]))
    return rows


def write_csv(rows: list[dict]) -> Path:
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["unitid", "institution_name", "conference",
                                          "conference_group", "start_year", "end_year"])
        w.writeheader()
        w.writerows(rows)
    return OUT_CSV


def load_conferences() -> pd.DataFrame:
    df = pd.read_csv(OUT_CSV)
    df["end_year"] = df["end_year"].astype("Int64")  # blank -> <NA>
    return df


def conference_as_of(year: int) -> pd.DataFrame:
    """Membership in effect for a given EADA survey_year: one row per unitid."""
    df = load_conferences()
    end = df["end_year"].fillna(PANEL_END)
    m = df[(df["start_year"] <= year) & (end >= year)]
    return m[["unitid", "institution_name", "conference", "conference_group"]].reset_index(drop=True)


def main() -> None:
    p = argparse.ArgumentParser(description="Build the conference dimension CSV")
    p.add_argument("--check", action="store_true", help="validate only; do not write")
    args = p.parse_args()
    rows = build_rows(validate_roster=True)
    confs = sorted({r["conference"] for r in rows})
    print(f"Validated {len(rows)} membership stints across {len(confs)} conferences: {confs}")
    if args.check:
        print("--check: not writing")
        return
    path = write_csv(rows)
    print(f"Wrote {path} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
