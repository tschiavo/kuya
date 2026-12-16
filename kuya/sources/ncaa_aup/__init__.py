"""NCAA Agreed-Upon-Procedures (AUP) reports — university financial disclosures.

The richest source: the NCAA MFRS "Schedule of Revenues and Expenses" as a
line-item x sport matrix. Collected as public-record PDFs published by each
institution, stored in the document store, and extracted to canonical facts.
"""

# Seed registry of known, publicly posted AUP reports.
# Add entries as {unitid, fiscal_year, institution_name, url, doc_type}.
REPORTS = [
    {
        "unitid": 228787,
        "fiscal_year": 2024,
        "institution_name": "The University of Texas at San Antonio",
        "doc_type": "ncaa_aup",
        "url": (
            "https://www.utsystem.edu/sites/default/files/documents/"
            "ut-system-reports/2025/utsa-ncaa-agreed-upon-procedures-report/"
            "utsa-ncaa-agreed-upon-procedures-report.pdf"
        ),
    },
    # TODO: Appalachian State multi-year reports are linked from
    # https://finops.appstate.edu/budget-office-home/budget-central/ncaa-reports
    # (per-year PDF URLs to be captured).
]
