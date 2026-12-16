"""Knight-Newhouse College Athletics Financial Database source.

IMPORTANT — access & licensing (why there is a loader, not a fetcher):
- Raw data download requires an online registration form at
  https://www.knightnewhousedata.org/ (gated; no open bulk API).
- The spending data are copyright-protected and "may not be used for commercial
  purposes without first obtaining permission" (Knight Commission / Jodi Upton);
  the database must be credited.
Kuya therefore does NOT auto-fetch or scrape Knight-Newhouse. A user who has
registered and (if applicable) obtained permission exports the data manually and
drops the file into data/bronze/knight_newhouse/, then runs the loader + normalizer.

Coverage: FY2005–FY2025, ~230+ public Division I institutions (public records;
private schools excluded). Provenance: NCAA MFRS reports; academic spending from
IPEDS; participation from EADA (its financials are NOT used here).
"""
