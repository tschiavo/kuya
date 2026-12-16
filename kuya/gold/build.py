"""Build the Kuya gold layer (DuckDB) from silver.

Usage:
    python -m kuya.gold.build                       # all ready sources
    python -m kuya.gold.build --sources ipeds,ncaa_aup,knight_newhouse
    python -m kuya.gold.build --sources all         # include eada (only once
                                                    # silver/eada is settled)

EADA is excluded by default because its silver partitions may be mid-rebuild by
a collaborating process; pass it explicitly (or `all`) once it is settled.
"""

from __future__ import annotations

import argparse
import glob
import logging

import duckdb

from kuya.config import (DIMENSIONS_DIR, DOCUMENTS_INDEX, GOLD_DIR, SILVER_DIR)

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

GOLD_DB = GOLD_DIR / "kuya.duckdb"
ALL_SOURCES = ["ipeds", "ncaa_aup", "knight_newhouse", "eada"]


def _glob(rel: str) -> str:
    return str(SILVER_DIR / rel)


def _has(rel: str) -> bool:
    return bool(glob.glob(str(SILVER_DIR / rel), recursive=True))


def build_dim_institution(con: duckdb.DuckDBPyConnection) -> None:
    g = _glob("ipeds/institutions/**/*.parquet")
    if not _has("ipeds/institutions/**/*.parquet"):
        logger.warning("  dim_institution: no IPEDS silver; skipping")
        return
    con.execute(f"""
        CREATE OR REPLACE TABLE dim_institution AS
        WITH ranked AS (
            SELECT *, row_number() OVER (PARTITION BY unitid ORDER BY directory_year DESC) rn
            FROM read_parquet('{g}', union_by_name=true)
        )
        SELECT unitid, INSTNM AS institution_name, STABBR AS state, CITY AS city,
               control_label, sector_label, iclevel_label, C21BASIC AS carnegie_code,
               ATHURL AS athletics_url, LONGITUD AS longitude, LATITUDE AS latitude,
               directory_year
        FROM ranked WHERE rn = 1
    """)
    n = con.sql("SELECT count(*) FROM dim_institution").fetchall()[0][0]
    logger.info(f"  dim_institution: {n:,} rows")


def build_fact_line_item(con: duckdb.DuckDBPyConnection) -> None:
    """Canonical MFRS line items from NCAA AUP (scope = total or sport column)."""
    g = _glob("ncaa_aup/facts/**/*.parquet")
    if not _has("ncaa_aup/facts/**/*.parquet"):
        logger.warning("  fact_line_item: no NCAA AUP silver; skipping")
        return
    tax = DIMENSIONS_DIR / "mfrs_line_items.csv"
    con.execute(f"""
        CREATE OR REPLACE TABLE fact_line_item AS
        SELECT f.unitid, f.fiscal_year, f.source, f.line_item,
               m.category AS line_category, m.label AS line_label,
               f."column" AS scope, f.amount, f.reconciled, f.doc_id
        FROM read_parquet('{g}', union_by_name=true) f
        LEFT JOIN read_csv_auto('{tax}') m ON f.line_item = m.code
    """)
    n = con.sql("SELECT count(*) FROM fact_line_item").fetchall()[0][0]
    logger.info(f"  fact_line_item: {n:,} rows")


def build_fact_kn(con: duckdb.DuckDBPyConnection) -> None:
    g = _glob("knight_newhouse/facts/**/*.parquet")
    if not _has("knight_newhouse/facts/**/*.parquet"):
        logger.warning("  fact_kn_category: no Knight-Newhouse silver; skipping")
        return
    con.execute(f"""
        CREATE OR REPLACE TABLE fact_kn_category AS
        SELECT unitid, fiscal_year, source, kn_field, relationship,
               canonical_codes, amount
        FROM read_parquet('{g}', union_by_name=true)
    """)
    n = con.sql("SELECT count(*) FROM fact_kn_category").fetchall()[0][0]
    logger.info(f"  fact_kn_category: {n:,} rows")


def build_eada(con: duckdb.DuckDBPyConnection) -> None:
    iy = _glob("eada/institution_year/**/*.parquet")
    sy = _glob("eada/sport_year/**/*.parquet")
    if not _has("eada/institution_year/**/*.parquet"):
        logger.warning("  eada: no silver; skipping")
        return
    con.execute(f"""
        CREATE OR REPLACE TABLE fact_eada_institution_year AS
        SELECT * FROM read_parquet('{iy}', union_by_name=true)
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE fact_eada_sport_year AS
        SELECT * FROM read_parquet('{sy}', union_by_name=true)
    """)
    a = con.sql("SELECT count(*) FROM fact_eada_institution_year").fetchall()[0][0]
    b = con.sql("SELECT count(*) FROM fact_eada_sport_year").fetchall()[0][0]
    logger.info(f"  fact_eada_institution_year: {a:,} rows; fact_eada_sport_year: {b:,} rows")


def build_documents(con: duckdb.DuckDBPyConnection) -> None:
    if not DOCUMENTS_INDEX.exists():
        logger.warning("  v_documents: no documents index; skipping")
        return
    con.execute(f"""
        CREATE OR REPLACE VIEW v_documents AS
        SELECT d.*, i.institution_name AS ipeds_name, i.state
        FROM read_csv_auto('{DOCUMENTS_INDEX}') d
        LEFT JOIN dim_institution i USING (unitid)
    """)
    logger.info("  v_documents: view created")


def build_conferences(con: duckdb.DuckDBPyConnection) -> None:
    """Load the time-aware conference dimension (stints) as a gold table."""
    csv = DIMENSIONS_DIR / "conferences.csv"
    if not csv.exists():
        logger.warning("  dim_conference_membership: no conferences.csv; skipping")
        return
    con.execute(f"""
        CREATE OR REPLACE TABLE dim_conference_membership AS
        SELECT unitid, institution_name, conference, conference_group,
               CAST(start_year AS INTEGER) AS start_year,
               TRY_CAST(end_year AS INTEGER) AS end_year  -- NULL = current
        FROM read_csv_auto('{csv}', header=true)
    """)
    n = con.sql("SELECT count(*) FROM dim_conference_membership").fetchall()[0][0]
    logger.info(f"  dim_conference_membership: {n:,} stints")


def build_serving_views(con: duckdb.DuckDBPyConnection) -> None:
    tables = {r[0] for r in con.sql("SHOW TABLES").fetchall()}

    # Each EADA institution-year tagged with the conference in effect that year
    # (realignment-aware). NULL conference = outside the v1 set (G5/FCS/indep).
    if {"dim_conference_membership", "fact_eada_institution_year"} <= tables:
        con.execute("""
            CREATE OR REPLACE VIEW v_institution_conference AS
            SELECT e.unitid, e.survey_year, i.institution_name, i.state,
                   c.conference, c.conference_group
            FROM (SELECT DISTINCT unitid, survey_year FROM fact_eada_institution_year) e
            LEFT JOIN dim_institution i USING (unitid)
            LEFT JOIN dim_conference_membership c
                   ON c.unitid = e.unitid
                  AND c.start_year <= e.survey_year
                  AND COALESCE(c.end_year, 9999) >= e.survey_year
        """)
        logger.info("  view: v_institution_conference")

    if "fact_line_item" in tables:
        # Extraction QA — one row per report, so coverage/trust is visible.
        con.execute("""
            CREATE OR REPLACE VIEW v_extraction_qa AS
            SELECT f.unitid, i.institution_name, f.fiscal_year, f.source,
                   f.reconciled, count(*) AS fact_rows, any_value(f.doc_id) AS doc_id
            FROM fact_line_item f
            LEFT JOIN dim_institution i USING (unitid)
            GROUP BY 1,2,3,4,5
        """)
        # Panel + rankings surface ONLY reconciled extractions (numbers that tie out).
        con.execute("""
            CREATE OR REPLACE VIEW v_institution_year_totals AS
            SELECT unitid, fiscal_year, source,
                   MAX(amount) FILTER (WHERE line_item='total_operating_rev') AS total_revenue,
                   MAX(amount) FILTER (WHERE line_item='total_operating_exp') AS total_expense,
                   MAX(amount) FILTER (WHERE line_item='excess_deficiency')  AS excess_deficiency
            FROM fact_line_item WHERE scope='total' AND reconciled
            GROUP BY 1,2,3
        """)
        con.execute("""
            CREATE OR REPLACE VIEW v_line_item_rankings AS
            SELECT f.fiscal_year, f.line_item, f.line_label, f.unitid,
                   i.institution_name, i.state, f.amount,
                   rank() OVER (PARTITION BY f.fiscal_year, f.line_item
                                ORDER BY f.amount DESC) AS rnk
            FROM fact_line_item f
            LEFT JOIN dim_institution i USING (unitid)
            WHERE f.scope='total' AND f.reconciled
        """)
        logger.info("  views: v_extraction_qa, v_institution_year_totals, v_line_item_rankings")


def build(sources: list[str]) -> None:
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    logger.info(f"Building gold → {GOLD_DB}  (sources: {', '.join(sources)})")
    con = duckdb.connect(str(GOLD_DB))
    try:
        build_dim_institution(con)  # spine is always built if IPEDS present
        if "ncaa_aup" in sources:
            build_fact_line_item(con)
        if "knight_newhouse" in sources:
            build_fact_kn(con)
        if "eada" in sources:
            build_eada(con)
        build_conferences(con)
        build_documents(con)
        build_serving_views(con)
        logger.info("Gold build complete. Objects:")
        for (name,) in con.sql("SHOW TABLES").fetchall():
            logger.info(f"    {name}")
    finally:
        con.close()


def main() -> None:
    p = argparse.ArgumentParser(description="Build the Kuya gold layer")
    p.add_argument("--sources", default="ipeds,ncaa_aup,knight_newhouse",
                   help="comma list, or 'all'")
    args = p.parse_args()
    sources = ALL_SOURCES if args.sources.strip() == "all" else \
        [s.strip() for s in args.sources.split(",") if s.strip()]
    build(sources)


if __name__ == "__main__":
    main()
