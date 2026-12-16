"""Resolve an institution name to its IPEDS unitid.

Adding an AUP report to the registry needs the school's IPEDS unitid (the join
key used everywhere in Kuya). Rather than hand-key it, look it up against the
IPEDS institution master (silver). Matches on the official name and IPEDS
aliases, case- and punctuation-insensitively, optionally narrowed by state.

Usage:
    python -m kuya.sources.ncaa_aup.resolve "Stephen F Austin"
    python -m kuya.sources.ncaa_aup.resolve "Texas State" --state TX
"""

from __future__ import annotations

import argparse
import glob
import re

import pandas as pd

from kuya.config import SILVER_DIR


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", str(s).lower())).strip()


def _latest_institutions() -> pd.DataFrame:
    files = sorted(glob.glob(str(SILVER_DIR / "ipeds" / "institutions" / "year=*" / "*.parquet")))
    if not files:
        raise SystemExit("No IPEDS institutions in silver; ingest IPEDS first.")
    df = pd.read_parquet(files[-1], columns=["unitid", "INSTNM", "IALIAS", "STABBR"])
    return df


def resolve(name: str, state: str | None = None, limit: int = 8) -> pd.DataFrame:
    df = _latest_institutions()
    if state:
        df = df[df["STABBR"].str.upper() == state.upper()]
    q = _norm(name)
    inst = df["INSTNM"].map(_norm)
    alias = df["IALIAS"].fillna("").map(_norm)
    exact = df[(inst == q)]
    if len(exact):
        return exact.assign(match="exact")[["unitid", "INSTNM", "STABBR", "match"]]
    contains = df[inst.str.contains(re.escape(q), na=False) | alias.str.contains(re.escape(q), na=False)]
    if len(contains):
        return contains.head(limit).assign(match="contains")[["unitid", "INSTNM", "STABBR", "match"]]
    # token-overlap fallback: rank by shared tokens
    qt = set(q.split())
    score = inst.map(lambda s: len(qt & set(s.split())))
    ranked = df.assign(_score=score).sort_values("_score", ascending=False)
    ranked = ranked[ranked["_score"] > 0].head(limit)
    return ranked.assign(match=ranked["_score"].map(lambda n: f"tokens:{n}"))[
        ["unitid", "INSTNM", "STABBR", "match"]]


def main() -> None:
    p = argparse.ArgumentParser(description="Resolve an institution name to its IPEDS unitid")
    p.add_argument("name")
    p.add_argument("--state", help="two-letter state code to narrow the search")
    p.add_argument("--limit", type=int, default=8)
    args = p.parse_args()
    out = resolve(args.name, args.state, args.limit)
    if out.empty:
        print("no match")
        return
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
