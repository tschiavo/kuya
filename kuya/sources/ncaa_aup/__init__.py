"""NCAA Agreed-Upon-Procedures (AUP) reports — university financial disclosures.

The richest source: the NCAA MFRS "Schedule of Revenues and Expenses" as a
line-item x sport matrix. Collected as public-record PDFs published by each
institution, stored in the document store, and extracted to canonical facts.
"""

# Seed registry of known, publicly posted AUP reports.
# {unitid, fiscal_year, institution_name, url, doc_type}. fiscal_year = the FY
# end year (Texas schools end Aug 31; most others end June 30). UNITIDs were
# resolved against the IPEDS institution master, not hand-keyed.
_D = "ncaa_aup"
REPORTS = [
    # --- Baker Tilly template (UT System; fiscal year ends Aug 31) ---
    {"unitid": 229027, "fiscal_year": 2024, "institution_name": "The University of Texas at San Antonio", "doc_type": _D,
     "url": "https://www.utsystem.edu/sites/default/files/documents/ut-system-reports/2025/utsa-ncaa-agreed-upon-procedures-report/utsa-ncaa-agreed-upon-procedures-report.pdf"},
    {"unitid": 228769, "fiscal_year": 2024, "institution_name": "The University of Texas at Arlington", "doc_type": _D,
     "url": "https://www.utsystem.edu/sites/default/files/documents/ut-system-reports/2025/uta-ncaa-agreed-upon-procedures-report/uta-ncaa-agreed-upon-procedures-report.pdf"},
    {"unitid": 228796, "fiscal_year": 2024, "institution_name": "The University of Texas at El Paso", "doc_type": _D,
     "url": "https://www.utep.edu/audit/u-of-texas-ncaa-aup-fy-2024.pdf"},

    # --- Appalachian State (multi-year, one template) ---
    {"unitid": 197869, "fiscal_year": 2025, "institution_name": "Appalachian State University", "doc_type": _D,
     "url": "https://finops.appstate.edu/sites/default/files/ncaa_aup_2025.pdf"},
    {"unitid": 197869, "fiscal_year": 2024, "institution_name": "Appalachian State University", "doc_type": _D,
     "url": "https://finops.appstate.edu/sites/default/files/asu_aup_2024.pdf"},
    {"unitid": 197869, "fiscal_year": 2023, "institution_name": "Appalachian State University", "doc_type": _D,
     "url": "https://finops.appstate.edu/sites/default/files/fy23agreeduponprocedures.pdf"},
    {"unitid": 197869, "fiscal_year": 2022, "institution_name": "Appalachian State University", "doc_type": _D,
     "url": "https://finops.appstate.edu/sites/default/files/fy22agreeduponprocedures.pdf"},

    # --- Ohio Auditor of State template (fiscal year ends June 30) ---
    {"unitid": 204857, "fiscal_year": 2024, "institution_name": "Ohio University", "doc_type": _D,
     "url": "https://ohioauditor.gov/auditsearch/Reports/2025/Ohio_University_NCAA_2024_Athens_FINAL.pdf"},
    {"unitid": 200800, "fiscal_year": 2024, "institution_name": "University of Akron", "doc_type": _D,
     "url": "https://ohioauditor.gov/auditsearch/Reports/2025/University_of_Akron_NCAA_2024_Summit_FINAL.pdf"},
    {"unitid": 204024, "fiscal_year": 2024, "institution_name": "Miami University", "doc_type": _D,
     "url": "https://miamioh.edu/athletics-recreation/reports/_documents/ncaa-financial-reports/mu-2024-butler-ncaa-aup.pdf"},

    # --- Other templates ---
    {"unitid": 217819, "fiscal_year": 2024, "institution_name": "College of Charleston", "doc_type": _D,
     "url": "https://charleston.edu/controller/files/financial-reports/ncaa-2024.pdf"},
    {"unitid": 126818, "fiscal_year": 2024, "institution_name": "Colorado State University", "doc_type": _D,
     "url": "https://content.leg.colorado.gov/sites/default/files/documents/audits/2416f-b_csu_ncaa_aup_report-accessible.pdf"},
    {"unitid": 157085, "fiscal_year": 2023, "institution_name": "University of Kentucky", "doc_type": _D,
     "url": "https://www.uky.edu/trustees/sites/www.uky.edu.trustees/files/2023%20UK%20NCAA%20AUP%20Report.pdf"},
]
