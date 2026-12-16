"""Gold layer — unified, analysis-ready serving tables/views over silver.

Built into a single DuckDB database (data/gold/kuya.duckdb, gitignored) that
serves the four retrieval patterns from the architecture memo:
  1. panel per school over time        -> v_institution_year_totals
  2. cross-section rankings per year    -> v_line_item_rankings
  3. line-item drill-down (sport split) -> fact_line_item
  4. original-document lookup           -> v_documents

Everything hangs off dim_institution (IPEDS UNITID spine). Regenerable from
silver at any time.
"""
