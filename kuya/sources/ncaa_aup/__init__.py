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

    # --- Virginia APA (Auditor of Public Accounts; fiscal year ends June 30) ---
    {"unitid": 232423, "fiscal_year": 2024, "institution_name": "James Madison University", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/7F533345-5149-47EE-961A-52AC1661B972.pdf"},
    {"unitid": 233921, "fiscal_year": 2025, "institution_name": "Virginia Polytechnic Institute and State University", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/48CF3971-CA5E-4EF9-9ACF-593F2DB3DB53.pdf"},
    {"unitid": 234076, "fiscal_year": 2025, "institution_name": "University of Virginia-Main Campus", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/5AF2BCBD-74C8-430A-95FC-8DB4EAF24D77.pdf"},
    {"unitid": 232566, "fiscal_year": 2024, "institution_name": "Longwood University", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/5A97CEF2-8577-4726-B4C1-2BF68BBC0159.pdf"},
    {"unitid": 232982, "fiscal_year": 2024, "institution_name": "Old Dominion University", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/B5F3BE52-0774-44D0-A05D-AB7068552D68.pdf"},
    {"unitid": 233277, "fiscal_year": 2024, "institution_name": "Radford University", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/0F0A7158-3037-407F-8825-988D8CD17AB6.pdf"},
    {"unitid": 234085, "fiscal_year": 2025, "institution_name": "Virginia Military Institute", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/E561DF82-9C3A-402B-8353-219A09A959C5.pdf"},
    {"unitid": 234030, "fiscal_year": 2025, "institution_name": "Virginia Commonwealth University", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/42080F95-E517-47F9-BF1A-12E221B3D788.pdf"},
    {"unitid": 232186, "fiscal_year": 2025, "institution_name": "George Mason University", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/589649CC-8BCF-4D88-88E4-EDE054B0EFAF.pdf"},
    {"unitid": 232937, "fiscal_year": 2025, "institution_name": "Norfolk State University", "doc_type": _D,
     "url": "https://dlasprodpublic.blob.core.windows.net/apa/524D8670-2642-45EE-8E6D-68A29FC25C40.pdf"},
    {"unitid": 231624, "fiscal_year": 2025, "institution_name": "William & Mary", "doc_type": _D,
     "url": "https://www.wm.edu/offices/financialoperations/financialreporting/_documents/2025-wm-ncaa-athletics-report.pdf"},

    # --- Colorado OSA (Office of the State Auditor; fiscal year ends June 30) ---
    {"unitid": 126614, "fiscal_year": 2025, "institution_name": "University of Colorado Boulder", "doc_type": _D,
     "url": "https://content.leg.colorado.gov/sites/default/files/documents/audits/2505f-b-university-of-colorado-boulder-ncaa-aup-fy25-accessible.pdf"},
    {"unitid": 127741, "fiscal_year": 2025, "institution_name": "University of Northern Colorado", "doc_type": _D,
     "url": "https://content.leg.colorado.gov/sites/default/files/documents/audits/2537F-B-university-of-northern-colorado-ncaa-aup-fy-25-accessible.pdf"},

    # --- UT System (Baker Tilly template; fiscal year ends Aug 31) ---
    {"unitid": 227368, "fiscal_year": 2025, "institution_name": "The University of Texas Rio Grande Valley", "doc_type": _D,
     "url": "https://www.utsystem.edu/sites/default/files/documents/ut-system-reports/2026/utrgv-ncaa-agreed-upon-procedures-report/utrgv-ncaa-agreed-upon-procedures-report.pdf"},
    {"unitid": 228431, "fiscal_year": 2024, "institution_name": "Stephen F Austin State University", "doc_type": _D,
     "url": "https://www.utsystem.edu/sites/default/files/documents/ut-system-reports/2025/sfa-ncaa-agreed-upon-procedures-report/sfa-ncaa-agreed-upon-procedures-report.pdf"},

    # --- South Carolina (fiscal year ends June 30) ---
    {"unitid": 218663, "fiscal_year": 2025, "institution_name": "University of South Carolina-Columbia", "doc_type": _D,
     "url": "https://sc.edu/about/offices_and_divisions/controller/documents/usc_columbia_ncaa_aup_report_2025.pdf"},
    {"unitid": 218742, "fiscal_year": 2025, "institution_name": "University of South Carolina-Upstate", "doc_type": _D,
     "url": "https://sc.edu/about/offices_and_divisions/controller/documents/usc_upstate_ncaa_aup_report_2025.pdf"},
    {"unitid": 217864, "fiscal_year": 2025, "institution_name": "Citadel Military College of South Carolina", "doc_type": _D,
     "url": "https://www.citadel.edu/fins/wp-content/uploads/sites/140/2026/01/FY25_NCAA_AUP.pdf"},
    {"unitid": 218724, "fiscal_year": 2025, "institution_name": "Coastal Carolina University", "doc_type": _D,
     "url": "https://www.coastal.edu/media/2024siteassets/contentassets/documents/financeandadministration/reports/athleticsprogramreports/CoastalCarolinaUniversity'sAthleticDepartment2025AUPReport.pdf"},

    # --- Connecticut APA (fiscal year ends June 30) ---
    {"unitid": 128771, "fiscal_year": 2024, "institution_name": "Central Connecticut State University", "doc_type": _D,
     "url": "https://www.ccsu.edu/sites/default/files/2026-01/Central-NCAA_20260127_FY2024.pdf"},
    {"unitid": 129020, "fiscal_year": 2023, "institution_name": "University of Connecticut", "doc_type": _D,
     "url": "https://wp.cga.ct.gov/apa/wp-content/cgacustom/reports/FullReports/University%20of%20Connecticut%20FULL_20250616_FY2022,2023.pdf"},

    # --- Other institutional postings (fiscal year ends June 30) ---
    {"unitid": 179566, "fiscal_year": 2024, "institution_name": "Missouri State University-Springfield", "doc_type": _D,
     "url": "https://www.missouristate.edu/FinancialServices/_Files/MSU-NCAA-AUP-Final-FY24.pdf"},
    {"unitid": 235097, "fiscal_year": 2024, "institution_name": "Eastern Washington University", "doc_type": _D,
     "url": "https://inside.ewu.edu/financialservices/wp-content/uploads/sites/44/2025/02/OOC-Final-Signed-Athletics-AUP-Report-FY24.pdf"},
    {"unitid": 187985, "fiscal_year": 2025, "institution_name": "University of New Mexico-Main Campus", "doc_type": _D,
     "url": "https://athleticscontracts.unm.edu/ncaa-financial-reports/fy25-ncaa-report.pdf"},
    {"unitid": 187985, "fiscal_year": 2024, "institution_name": "University of New Mexico-Main Campus", "doc_type": _D,
     "url": "https://athleticscontracts.unm.edu/ncaa-financial-reports/fy24-ncaa-report.pdf"},

    # --- University of Houston System (fiscal year ends Aug 31) ---
    {"unitid": 225511, "fiscal_year": 2023, "institution_name": "University of Houston", "doc_type": _D,
     "url": "https://uhsystem.edu/offices/internal-audit/_documents/reports-documents/external-reports/fy-2024-external-reports/athletics-external-audit.pdf"},
    {"unitid": 225511, "fiscal_year": 2022, "institution_name": "University of Houston", "doc_type": _D,
     "url": "https://www.uhsystem.edu/offices/internal-audit/_documents/reports-documents/external-reports/fy-2023-external-audit-reports/1.-ncaa.pdf"},

    # (Utah State Auditor FY2018 reports for Utah/Utah State/Weber/Southern
    # Utah/Utah Tech are on reporting.auditor.utah.gov, but that host serves an
    # incomplete TLS chain that the fetcher rejects — omitted rather than
    # disable certificate verification.)

    # --- Other institutional / state postings (fiscal year ends June 30) ---
    {"unitid": 209551, "fiscal_year": 2021, "institution_name": "University of Oregon", "doc_type": _D,
     "url": "https://static.goducks.com/custompages/pages/athlfin/FY2021%20NCAA%20Agreed%20Upon%20Procedures.pdf"},
    {"unitid": 209542, "fiscal_year": 2021, "institution_name": "Oregon State University", "doc_type": _D,
     "url": "https://bid.oregonstate.edu/opportunity/viewFile/48304/Exhibit%20D%202021%20NCAA%20AUP%20Summary%20and%20Final%20Report.pdf"},
    {"unitid": 145637, "fiscal_year": 2023, "institution_name": "University of Illinois Urbana-Champaign", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/fightingillini.com/documents/2024/1/22/FY23_DIA_Audit_Report.pdf"},
    {"unitid": 150136, "fiscal_year": 2017, "institution_name": "Ball State University", "doc_type": _D,
     "url": "https://www.in.gov/sboa/WebReports/B49578.pdf"},
    {"unitid": 133669, "fiscal_year": 2017, "institution_name": "Florida Atlantic University", "doc_type": _D,
     "url": "https://www.fau.edu/controller/general-accounting/documents/fl-atlantic-univ-aup-6-30-17.pdf"},
    {"unitid": 157951, "fiscal_year": 2021, "institution_name": "Western Kentucky University", "doc_type": _D,
     "url": "https://www-prod01.wku.edu/regents/2022/wkuncaa_auditreport_fy21.pdf"},

    # --- AUP embedded in a board-of-trustees/regents packet (the schedule-page
    #     filter isolates the Statement pages within the larger PDF) ---
    {"unitid": 102094, "fiscal_year": 2021, "institution_name": "University of South Alabama", "doc_type": _D,
     "url": "https://www.southalabama.edu/departments/trustees/agendas/2022/03112022agenda.pdf"},
    {"unitid": 220862, "fiscal_year": 2023, "institution_name": "University of Memphis", "doc_type": _D,
     "url": "https://www.memphis.edu/bot/pdfs/march_2024_finance_and_audit_committee_v02.pdf"},
    {"unitid": 157951, "fiscal_year": 2025, "institution_name": "Western Kentucky University", "doc_type": _D,
     "url": "https://www.wku.edu/regents/2026/fbaquarterly02-20-26.pdf"},
    {"unitid": 240453, "fiscal_year": 2025, "institution_name": "University of Wisconsin-Milwaukee", "doc_type": _D,
     "url": "https://www.wisconsin.edu/regents/download/meeting_materials/2026_meeting_materials/Meeting-Book---UW-System-Board-of-Regents-Meeting-(June-4-5,-2026).pdf"},
    {"unitid": 240277, "fiscal_year": 2023, "institution_name": "University of Wisconsin-Green Bay", "doc_type": _D,
     "url": "https://www.wisconsin.edu/regents/download/meeting_materials/2024_meeting_materials/Meeting-Book---Audit-Committee-(December-5,-2024).pdf"},

    # Known-but-unfetchable leads (host WAF returns 403 to automated clients —
    # a browser or a different network should succeed; standalone combined
    # Schedule in each case):
    #   Clemson FY2018, Winthrop FY2013, South Carolina State FY2013 — SC State
    #     Library repo (dc.statelibrary.sc.gov/server/api/core/bitstreams/<uuid>/content)
    #   Oklahoma State-Main FY2021 — adminfinance.okstate.edu/site-files/documents/
    #     financial-statements/2021-athletics-ncaa-aup.pdf

    # --- Other standalone institutional postings ---
    {"unitid": 122755, "fiscal_year": 2020, "institution_name": "San Jose State University", "doc_type": _D,
     "url": "https://storage.googleapis.com/san-jose-state-prod/2023/06/21/xTkZQLOoSIJ7Q8cJoFcc3OHgdLS7E41bvmR1Dui5.pdf"},
    {"unitid": 170976, "fiscal_year": 2015, "institution_name": "University of Michigan-Ann Arbor", "doc_type": _D,
     "url": "https://regents.umich.edu/files/meetings/02-16/2016-02-IX-1.pdf"},

    # --- NSHE Board of Regents annual athletics report (combined Statement
    #     reproduced in the packet; no independent-accountant wrapper) ---
    {"unitid": 182281, "fiscal_year": 2023, "institution_name": "University of Nevada-Las Vegas", "doc_type": _D,
     "url": "https://nshe.nevada.edu/wp-content/uploads/file/BoardOfRegents/Agendas/2024/03-mar-mtgs/supp-mat/BOR20a.pdf"},
    {"unitid": 182290, "fiscal_year": 2023, "institution_name": "University of Nevada-Reno", "doc_type": _D,
     "url": "https://nshe.nevada.edu/wp-content/uploads/file/BoardOfRegents/Agendas/2024/03-mar-mtgs/supp-mat/BOR20b.pdf"},

    # --- Minnesota Board of Regents audit docket (CLA AUP, Exhibit A) ---
    {"unitid": 174066, "fiscal_year": 2024, "institution_name": "University of Minnesota-Twin Cities", "doc_type": _D,
     "url": "https://regents.umn.edu/sites/regents.umn.edu/files/2025-02/docket-aud-feb2025.pdf"},

    # --- Additional years for schools already in the registry ---
    {"unitid": 157085, "fiscal_year": 2024, "institution_name": "University of Kentucky", "doc_type": _D,
     "url": "https://www.uky.edu/trustees/sites/www.uky.edu.trustees/files/FY%202023-24%20Agreed%20Upon%20Procedures.pdf"},
    {"unitid": 157085, "fiscal_year": 2025, "institution_name": "University of Kentucky", "doc_type": _D,
     "url": "https://www.uky.edu/trustees/sites/www.uky.edu.trustees/files/2025%20-%20University%20of%20Kentucky%20NCAA%20.pdf"},
    {"unitid": 217819, "fiscal_year": 2025, "institution_name": "College of Charleston", "doc_type": _D,
     "url": "https://charleston.edu/controller/files/financial-reports/ncaa-2025.pdf"},
    {"unitid": 179566, "fiscal_year": 2025, "institution_name": "Missouri State University-Springfield", "doc_type": _D,
     "url": "https://www.missouristate.edu/FinancialServices/_Files/2025MSU_AUP.pdf"},

    # --- NCAA MFRS per-sport exports (parsed by category ID, not label) ---
    # Sidearm-powered athletics sites serve these from an S3 path; official .edu
    # hosts for the rest. Two are posted off-site via public-records requests
    # (content verified as the institution's own MFRS export): Arkansas State
    # (talkbusiness.net) and Indiana Bloomington (NPR member-station CDN).
    {"unitid": 203517, "fiscal_year": 2024, "institution_name": "Kent State University at Kent", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/kentstatesports.com/documents/2025/7/17/KSU_frs_report-FY24.pdf"},
    {"unitid": 159647, "fiscal_year": 2024, "institution_name": "Louisiana Tech University", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/latechsports.com/documents/2025/3/28/FY24_NCAA_Financial_Report.pdf"},
    {"unitid": 221847, "fiscal_year": 2024, "institution_name": "Tennessee Technological University", "doc_type": _D,
     "url": "https://ouweb.tntech.edu/enrollcomm/pdf/2023-24-NCAA-Financial-Report.pdf"},
    {"unitid": 106458, "fiscal_year": 2023, "institution_name": "Arkansas State University", "doc_type": _D,
     "url": "https://talkbusiness.net/wp-content/uploads/2024/02/NCAA_Revenue_Expense_Report_FY23_Ark_St.pdf"},
    {"unitid": 230764, "fiscal_year": 2025, "institution_name": "University of Utah", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/utahutes.com/documents/2026/1/21/FY25_NCAA_Revenue_and_Expense_Report.pdf"},
    {"unitid": 106397, "fiscal_year": 2025, "institution_name": "University of Arkansas", "doc_type": _D,
     "url": "https://static.arkansasrazorbacks.com/pdf/athletics/ncaa-membership/2024-25.pdf"},
    {"unitid": 106397, "fiscal_year": 2024, "institution_name": "University of Arkansas", "doc_type": _D,
     "url": "https://static.arkansasrazorbacks.com/pdf/athletics/ncaa-membership/2023-24.pdf"},
    {"unitid": 151351, "fiscal_year": 2025, "institution_name": "Indiana University-Bloomington", "doc_type": _D,
     "url": "https://npr.brightspotcdn.com/f8/cd/6f6273e141998c6ff6b63178b250/2025-ncaa-frs-report.pdf"},
    # UGA & Tennessee Tech post the raw MFRS export every year (same host pattern).
    {"unitid": 139959, "fiscal_year": 2025, "institution_name": "University of Georgia", "doc_type": _D,
     "url": "https://georgiadogs.com/documents/download/2026/1/15/2025_NCAA_Financial_Report.pdf"},
    {"unitid": 139959, "fiscal_year": 2023, "institution_name": "University of Georgia", "doc_type": _D,
     "url": "https://georgiadogs.com/documents/download/2024/2/8/2023_Reporting_Year.pdf"},
    {"unitid": 139959, "fiscal_year": 2022, "institution_name": "University of Georgia", "doc_type": _D,
     "url": "https://georgiadogs.com/documents/download/2023/2/8/2021-22_Reporting_Year.pdf"},
    {"unitid": 221847, "fiscal_year": 2023, "institution_name": "Tennessee Technological University", "doc_type": _D,
     "url": "https://www.tntech.edu/enrollcomm/pdf/2022-23_NCAA-Financial-Report.pdf"},
    {"unitid": 221847, "fiscal_year": 2022, "institution_name": "Tennessee Technological University", "doc_type": _D,
     "url": "https://www.tntech.edu/enrollcomm/pdf/NCAA_Financial-Report_2021-22.pdf"},

    # --- Louisiana Legislative Auditor (standalone single-school AUPs) ---
    {"unitid": 159391, "fiscal_year": 2024, "institution_name": "Louisiana State University and Agricultural & Mechanical College", "doc_type": _D,
     "url": "https://app.lla.la.gov/publicreports.nsf/0/44d088a82b87970086258c2e005e30a3/$file/00006d31.pdf"},

    # Ohio Auditor of State AUPs are confirmed but unreachable from this
    # environment (ohioauditor.gov does not resolve here — sandbox AND in-app
    # browser; needs a resolving network/VPN). Exact confirmed URLs are kept as
    # leads in docs/ncaa_aup_runbook.md §10; add them here and fetch from a
    # network that resolves the host.
    # Ohio State posts its MFRS export via news.osu.edu, but those /download/
    # <uuid>/ links rotate and 404. FY2025 mirrored off-site (content = OSU's
    # official "fy25ncaamembershipreportfinal" MFRS export) is directly fetchable:
    {"unitid": 204796, "fiscal_year": 2025, "institution_name": "Ohio State University-Main Campus", "doc_type": _D,
     "url": "https://swimswam.com/wp-content/uploads/2026/02/fy25ncaamembershipreportfinal-1.pdf"},

    # MFRS exports via media FOIA re-hosts (content = each school's official
    # MFRS export; official sites don't post a stable direct PDF):
    {"unitid": 110635, "fiscal_year": 2025, "institution_name": "University of California-Berkeley", "doc_type": _D,
     "url": "https://calmatters.org/wp-content/uploads/2026/12/FY-25-NCAA-MFRS-Report-2.pdf"},
    {"unitid": 237525, "fiscal_year": 2025, "institution_name": "Marshall University", "doc_type": _D,
     "url": "https://swimswam.com/wp-content/uploads/2026/02/httpXMNDPJLE0D1T69vFY25-AUP-NCAA-Report-6.pdf"},

    # Louisiana Legislative Auditor (app.lla.la.gov) — standalone single-school
    # AUPs (audit-firm template, label-mapped). Opaque Domino-hash URLs.
    {"unitid": 160658, "fiscal_year": 2024, "institution_name": "University of Louisiana at Lafayette", "doc_type": _D,
     "url": "https://app.lla.la.gov/publicreports.nsf/0/06f09837e782004786258c1c0062c767/$file/00006a80a.pdf"},
    {"unitid": 159717, "fiscal_year": 2024, "institution_name": "McNeese State University", "doc_type": _D,
     "url": "https://app.lla.la.gov/publicreports.nsf/0/0b0c33dfebe288e386258c2000555caa/$file/00006ae5.pdf"},
    {"unitid": 159966, "fiscal_year": 2024, "institution_name": "Nicholls State University", "doc_type": _D,
     "url": "https://app.lla.la.gov/publicreports.nsf/0/a3fcc04757031d3a86258c1f0060003f/$file/00006ad2.pdf"},
    {"unitid": 160612, "fiscal_year": 2024, "institution_name": "Southeastern Louisiana University", "doc_type": _D,
     "url": "https://app.lla.la.gov/publicreports.nsf/0/82750ea010d3c1a886258c2d005c85b5/$file/00006d03.pdf"},
    {"unitid": 159939, "fiscal_year": 2024, "institution_name": "University of New Orleans", "doc_type": _D,
     "url": "https://app.lla.la.gov/publicreports.nsf/0/374c3f4067e6e73b86258c36006bd3b9/$file/00006e4d.pdf"},
    {"unitid": 160038, "fiscal_year": 2024, "institution_name": "Northwestern State University of Louisiana", "doc_type": _D,
     "url": "https://app.lla.la.gov/publicreports.nsf/0/8c26af452fc341d786258c2100620e57/$file/00006b40a.pdf"},
    {"unitid": 159009, "fiscal_year": 2024, "institution_name": "Grambling State University", "doc_type": _D,
     "url": "https://app.lla.la.gov/publicreports.nsf/0/da9a2e3d8e9355e986258c5f0053f38b/$file/000071bda.pdf"},

    {"unitid": 218654, "fiscal_year": 2025, "institution_name": "University of South Carolina Beaufort", "doc_type": _D,
     "url": "https://coliseum.sc.edu/about/offices_and_divisions/controller/documents/usc_beaufort_ncaa_aup_final_6.30.25.pdf"},

    # --- MFRS exports: Sidearm S3 (bucket key may be a slug, not the domain)
    # and Google Cloud Storage (<site>-prod). Resolve the viewer page's embed
    # src in a browser; blind path-guessing fails (see runbook §0). ---
    {"unitid": 214777, "fiscal_year": 2025, "institution_name": "Pennsylvania State University-Main Campus", "doc_type": _D,
     "url": "https://storage.googleapis.com/gopsusports-prod/2026/02/05/IW8b4ZXbrdkZIDoc9OFKuwsOMrNWoYNqwPs8w3Gl.pdf"},
    {"unitid": 214777, "fiscal_year": 2024, "institution_name": "Pennsylvania State University-Main Campus", "doc_type": _D,
     "url": "https://storage.googleapis.com/gopsusports-prod/2025/01/22/spXguMPvjWwtIY5ZnA5q6EcHy9pDeQWyCp3Ft9VS.pdf"},
    {"unitid": 240444, "fiscal_year": 2025, "institution_name": "University of Wisconsin-Madison", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/uwbadgers.com/documents/2026/1/16/Final_FY25_NCAA_Report.pdf"},
    {"unitid": 240444, "fiscal_year": 2024, "institution_name": "University of Wisconsin-Madison", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/uwbadgers.com/documents/2025/1/16/Final_FY24_NCAA_Report.pdf"},
    {"unitid": 236948, "fiscal_year": 2025, "institution_name": "University of Washington-Seattle Campus", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/washington.sidearmsports.com/documents/2026/1/17/FY25_NCAA_FINAL.pdf"},
    {"unitid": 236939, "fiscal_year": 2025, "institution_name": "Washington State University", "doc_type": _D,
     "url": "https://storage.googleapis.com/wsucougars-com-prod/2026/06/16/auhiHxB2kx2BtxXrFt9wtFSZF3Qy5iQZvEm6GRUf.pdf"},
    {"unitid": 236939, "fiscal_year": 2024, "institution_name": "Washington State University", "doc_type": _D,
     "url": "https://storage.googleapis.com/wsucougars-com-prod/2026/06/16/Cuc0Fgk9kTetNqniRLTB82wGfYj869Gn7e4GcHAw.pdf"},
    {"unitid": 238032, "fiscal_year": 2025, "institution_name": "West Virginia University", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/wvuni.sidearmsports.com/documents/2026/1/16/2025_NCAA__MFRS__Financial__Report.pdf"},
    {"unitid": 155317, "fiscal_year": 2025, "institution_name": "University of Kansas", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/ukansas.sidearmsports.com/documents/2026/1/15/FY_24-25_NCAA_Final_Report.pdf"},
    {"unitid": 155317, "fiscal_year": 2024, "institution_name": "University of Kansas", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/ukansas.sidearmsports.com/documents/2025/1/15/FY_2023-24_NCAA_Financial_Report_final_version.pdf"},
    {"unitid": 155399, "fiscal_year": 2024, "institution_name": "Kansas State University", "doc_type": _D,
     "url": "https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/kstate.sidearmsports.com/documents/2025/4/8/NCAA_FRS_Report_FY24.pdf"},

    # Wyoming & Maine: audit-firm AUP on institutional .edu hosts.
    {"unitid": 240727, "fiscal_year": 2025, "institution_name": "University of Wyoming", "doc_type": _D,
     "url": "https://www.uwyo.edu/budget-finance/_files/budget-and-institutional-planning/docs/budget/university-of-wyoming-intercollegiate-athletics-report-2025.pdf"},
    {"unitid": 161253, "fiscal_year": 2020, "institution_name": "University of Maine", "doc_type": _D,
     "url": "https://www.maine.edu/strategic-procurement/wp-content/uploads/sites/5/2021/04/2020-Agreed-Upon-Procedures.pdf"},
]
