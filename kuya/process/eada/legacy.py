"""EADA legacy-year normalization (survey years 2003, 2004, 2005).

The three earliest EADA releases (academic 2002-03, 2003-04, 2004-05) predate
the standardized schema that :mod:`kuya.process.eada.normalize` handles. They
ship legacy ``.xls`` workbooks whose data columns are positional codes
(``A4``, ``b4`` …) documented only in companion codebook/dictionary sheets, and
the code→meaning mapping is *not* stable across the three files. This module
maps each file to the modern EADA silver column names so all years stack in one
comparable schema (same three tables, same ``unitid`` IPEDS join key).

Two legacy schemes, reverse-engineered from the embedded codebooks:

* **alpha** (2003, 2004): men/women/total only, no Coed breakdown. Participation
  is split across up to four teams per sport and is summed. 2003 carries no
  institution-level revenue/expense at all, so institution totals are aggregated
  from the per-sport rows. 2004's institution file inserts an ``AIDTOTAL`` column
  that shifts its A-codes by one relative to 2003, so it gets its own map.
* **beta** (2005): already Men/Women/Coed/Total with modern descriptor column
  names; essentially the modern data model under coded value columns.

Coverage is intentionally partial: descriptors, enrollment, student aid,
recruiting, coaching salaries/counts, participation, per-sport operating
expense, the sport-level coaching matrices, and revenue/expense (by gender and
grand totals). Institution-level coaching headcount matrices and a few
per-team aggregate columns that have no clean single modern equivalent are left
null. Unmapped modern columns are present but null so the parquet schema matches
the modern partitions exactly.
"""

from __future__ import annotations

import io
import logging
import zipfile
from datetime import datetime, timezone

import pandas as pd

from kuya.config import BRONZE_DIR, SILVER_DIR

logger = logging.getLogger(__name__)

SOURCE = "eada"
BRONZE_EADA = BRONZE_DIR / SOURCE
SILVER_EADA = SILVER_DIR / SOURCE

LEGACY_YEARS = (2003, 2004, 2005, 2006)

# ClassificationCode -> name and sector_cd -> name, taken from the modern silver
# so legacy years label consistently with 2006+.
CLASS_NAMES = {
    1: "NCAA Division I-FBS", 2: "NCAA Division I-FCS",
    3: "NCAA Division I without football", 4: "NCAA Division II with football",
    5: "NCAA Division II without football", 6: "NCAA Division III with football",
    7: "NCAA Division III without football", 8: "Other", 9: "NAIA Division I",
    10: "NAIA Division II", 11: "NAIA Division III", 12: "NJCAA Division I",
    13: "NJCAA Division II", 14: "NJCAA Division III", 15: "NCCAA Division I",
    16: "NCCAA Division II", 17: "CCCAA", 18: "Independent", 19: "NWAC",
    20: "USCAA",
}
SECTOR_NAMES = {
    1: "Public, 4-year or above", 2: "Private nonprofit, 4-year or above",
    3: "Private for-profit, 4-year or above", 4: "Public, 2-year",
    5: "Private nonprofit, 2-year", 99: "Sector Unknown",
}
SPORT_NAMES = {
    1: "Baseball", 2: "Basketball",
    3: "Track and Field and Cross Country (combined)", 4: "Diving",
    5: "Fencing", 6: "Field Hockey", 7: "Football", 8: "Golf", 9: "Gymnastics",
    10: "Ice Hockey", 11: "Lacrosse", 12: "Rifle", 13: "Rowing", 14: "Skiing",
    15: "Soccer", 16: "Softball", 17: "Squash",
    18: "Swimming and Diving (combined)", 19: "Swimming",
    20: "Synchronized Swimming", 22: "Tennis", 23: "Track and Field (Indoor)",
    24: "Track and Field (Outdoor)", 25: "Cross Country", 26: "Volleyball",
    27: "Water Polo", 28: "Wrestling", 29: "Other Sports", 30: "Archery",
    31: "Badminton", 32: "Beach Volleyball", 33: "Bowling", 34: "Equestrian",
    35: "Rodeo", 36: "Sailing", 37: "Table Tennis", 38: "Weight Lifting",
}

# Descriptor renames. Handles both the alpha scheme's uppercase legacy names and
# the beta scheme's already-modern descriptor names (case-insensitive match in
# _apply means only the names actually present in a given file are used).
_DESC = {
    # alpha (uppercase, pre-standardized)
    "UNITID": "unitid", "INSTNM": "institution_name", "ADDRESS": "addr1_txt",
    "CITY": "city_txt", "STATE": "state_cd", "ZIP": "zip_text",
    "CLSCODE": "ClassificationCode", "CLSOTHER": "ClassificationOther",
    "SECTOR_CD": "sector_cd",
    "EFRACE15": "EFMaleCount", "EFRACE16": "EFFemaleCount",
    "EFRACE18": "EFTotalCount", "EFRACE24": "EFTotalCount",
    # beta (already modern-named descriptors)
    "institution_name": "institution_name", "addr1_txt": "addr1_txt",
    "addr2_txt": "addr2_txt", "city_txt": "city_txt", "state_cd": "state_cd",
    "zip_text": "zip_text", "ClassificationCode": "ClassificationCode",
    "ClassificationOther": "ClassificationOther", "EFMaleCount": "EFMaleCount",
    "EFFemaleCount": "EFFemaleCount", "EFTotalCount": "EFTotalCount",
}

# ---- Institution-level value maps (legacy code -> modern column) -------------
_INST_2003 = {
    "A4": "STUDENTAID_MEN", "A5": "STUDENTAID_WOMEN", "A6": "STUDENTAID_TOTAL",
    "A7": "STUAID_MEN_RATIO", "A8": "STUAID_WOMEN_RATIO",
    "A9": "RECRUITEXP_MEN", "A10": "RECRUITEXP_WOMEN", "A11": "RECRUITEXP_TOTAL",
    "A12": "HDCOACH_SALARY_MEN", "A13": "HDCOACH_SALARY_WOMEN",
    "A14": "NUM_HDCOACH_MEN", "A15": "NUM_HDCOACH_WOMEN",
    "A16": "HDCOACH_SAL_FTE_MEN", "A17": "HDCOACH_SAL_FTE_WOMN",
    "A18": "FTE_HDCOACH_MEN", "A19": "FTE_HDCOACH_WOMEN",
    "A20": "ASCOACH_SALARY_MEN", "A21": "ASCOACH_SALARY_WOMEN",
    "A22": "NUM_ASCOACH_MEN", "A23": "NUM_ASCOACH_WOMEN",
    "A24": "ASCOACH_SAL_FTE_MEN", "A25": "ASCOACH_SAL_FTE_WOMN",
    "A26": "FTE_ASCOACH_MEN", "A27": "FTE_ASCOACH_WOMEN",
}
_INST_2004 = {
    "A4": "STUDENTAID_MEN", "A5": "STUDENTAID_WOMEN", "AIDTOTAL": "STUDENTAID_TOTAL",
    "A6": "STUAID_MEN_RATIO", "A7": "STUAID_WOMEN_RATIO",
    "A8": "RECRUITEXP_MEN", "A9": "RECRUITEXP_WOMEN", "A10": "RECRUITEXP_TOTAL",
    "A11": "HDCOACH_SALARY_MEN", "A12": "HDCOACH_SALARY_WOMEN",
    "A13": "NUM_HDCOACH_MEN", "A14": "NUM_HDCOACH_WOMEN",
    "A15": "HDCOACH_SAL_FTE_MEN", "A16": "HDCOACH_SAL_FTE_WOMN",
    "A17": "FTE_HDCOACH_MEN", "A18": "FTE_HDCOACH_WOMEN",
    "A19": "ASCOACH_SALARY_MEN", "A20": "ASCOACH_SALARY_WOMEN",
    "A21": "NUM_ASCOACH_MEN", "A22": "NUM_ASCOACH_WOMEN",
    "A23": "ASCOACH_SAL_FTE_MEN", "A24": "ASCOACH_SAL_FTE_WOMN",
    "A25": "FTE_ASCOACH_MEN", "A26": "FTE_ASCOACH_WOMEN",
    "RVMT": "IL_REVENUE_MENALL", "RVWT": "IL_REVENUE_WOMENALL",
    "RVT": "IL_TOTAL_REVENUE_ALL", "RVNOSPT": "TOT_REVENUE_ALL_NOTALLOC",
    "RVGRDT": "GRND_TOTAL_REVENUE",
    "EXPMT": "IL_EXPENSE_MENALL", "EXPWT": "IL_EXPENSE_WOMENALL",
    "EXPT": "IL_TOTAL_EXPENSE_ALL", "EXPNOSPT": "TOT_EXPENSE_ALL_NOTALLOC",
    "EXPGRDT": "GRND_TOTAL_EXPENSE",
    "UNDUPMEN": "UNDUP_CT_PARTIC_MEN", "UNDUPWOMEN": "UNDUP_CT_PARTIC_WOMEN",
}
_INST_2005 = {
    "unitid": "unitid", "institution_name": "institution_name",
    "addr1_txt": "addr1_txt", "addr2_txt": "addr2_txt", "city_txt": "city_txt",
    "state_cd": "state_cd", "zip_text": "zip_text",
    "ClassificationCode": "ClassificationCode",
    "ClassificationOther": "ClassificationOther",
    "EFRACE15": "EFMaleCount", "EFRACE16": "EFFemaleCount",
    "EFRACE24": "EFTotalCount",
    "A4": "STUDENTAID_MEN", "A5": "STUDENTAID_WOMEN", "A6": "STUDENTAID_COED",
    "A7": "STUDENTAID_TOTAL", "A8": "STUAID_MEN_RATIO", "A9": "STUAID_WOMEN_RATIO",
    "A10": "STUAID_COED_RATIO",
    "A11": "RECRUITEXP_MEN", "A12": "RECRUITEXP_WOMEN", "A13": "RECRUITEXP_TOTAL",
    "A14": "HDCOACH_SALARY_MEN", "A15": "HDCOACH_SALARY_WOMEN",
    "A16": "HDCOACH_SALARY_COED", "A17": "NUM_HDCOACH_MEN",
    "A18": "NUM_HDCOACH_WOMEN", "A19": "NUM_HDCOACH_COED",
    "A20": "HDCOACH_SAL_FTE_MEN", "A21": "HDCOACH_SAL_FTE_WOMN",
    "A22": "HDCOACH_SAL_FTE_COED", "A23": "FTE_HDCOACH_MEN",
    "A24": "FTE_HDCOACH_WOMEN", "A25": "FTE_HDCOACH_COED",
    "A26": "ASCOACH_SALARY_MEN", "A27": "ASCOACH_SALARY_WOMEN",
    "A28": "ASCOACH_SALARY_COED", "A29": "NUM_ASCOACH_MEN",
    "A30": "NUM_ASCOACH_WOMEN", "A31": "NUM_ASCOACH_COED",
    "A32": "ASCOACH_SAL_FTE_MEN", "A33": "ASCOACH_SAL_FTE_WOMN",
    "A34": "ASCOACH_SAL_FTE_COED", "A35": "FTE_ASCOACH_MEN",
    "A36": "FTE_ASCOACH_WOMEN", "A37": "FTE_ASCOACH_COED",
    "b4": "IL_PARTIC_MEN", "b5": "IL_PARTIC_WOMEN", "b6": "IL_PARTIC_COED_MEN",
    "b7": "IL_PARTIC_COED_WOMEN", "b8": "IL_SUM_PARTIC_MEN",
    "b9": "IL_SUM_PARTIC_WOMEN",
    "b10": "IL_OPEXPPERPART_MEN", "b11": "IL_OPEXPPERTEAM_MEN",
    "b12": "IL_OPEXPPERPART_WOMEN", "b13": "IL_OPEXPPERTEAM_WOMEN",
    "b14": "IL_TOTAL_OPEXP_MENWOMEN", "b24": "IL_TOTAL_OPEXP_INCLCOED",
    "c8": "UNDUP_CT_PARTIC_MEN", "c9": "UNDUP_CT_PARTIC_WOMEN",
    "c105": "TOT_REVENUE_ALL_NOTALLOC", "c114": "TOT_EXPENSE_ALL_NOTALLOC",
    "d105": "GRND_TOTAL_REVENUE", "d114": "GRND_TOTAL_EXPENSE",
}

# ---- Sport-level coaching matrix (shared modern target order) ----------------
_SPORT_COACH_MODERN = [
    "MEN_FTHEADCOACH_MALE", "MEN_PTHEADCOACH_MALE", "MEN_FTUNIVEMPLOY_MALE",
    "MEN_PTUNIVEMPLOY_MALE", "MEN_FTHEADCOACH_FEM", "MEN_PTHEADCOACH_FEM",
    "MEN_FTUNIVEMPLOY_FEM", "MEN_PTUNIVEMPLOY_FEM", "MEN_TOTAL_HEADCOACH",
    "WOMEN_FTHDCOACH_MALE", "WOMEN_PTHDCOACH_MALE", "WOMEN_FTUNIVEMP_MALE",
    "WOMEN_PTUNIVEMP_MALE", "WOMEN_FTHDCOACH_FEM", "WOMEN_PTHDCOACH_FEM",
    "WOMEN_FTUNIVEMP_FEM", "WOMEN_PTUNIVEMP_FEM", "WOMEN_TOTAL_HDCOACH",
    "MEN_FTASCOACH_MALE", "MEN_PTASCOACH_MALE", "MEN_FTACUNIVEMP_MALE",
    "MEN_PTACUNIVEMP_MALE", "MEN_FTASSTCOACH_FEM", "MEN_PTASSTCOACH_FEM",
    "MEN_FTACUNIVEMP_FEM", "MEN_PTACUNIVEMP_FEM", "MEN_TOTAL_ASSTCOACH",
    "WOMEN_FTASCOACH_MALE", "WOMEN_PTASCOACH_MALE", "WOMEN_FTACUNEMP_MALE",
    "WOMEN_PTACUNEMP_MALE", "WOMEN_FTASTCOACH_FEM", "WOMEN_PTASTCOACH_FEM",
    "WOMN_FTACUNIVEMP_FEM", "WOMN_PTACUNIVEMP_FEM", "WOMEN_TOTAL_ASTCOACH",
]
# alpha: men-head A16..A24, women-head A25..A33, men-asst A34..A42, women-asst A43..A51
_SPORT_ALPHA = {f"A{16 + i}": _SPORT_COACH_MODERN[i] for i in range(36)}
_SPORT_ALPHA.update({
    "A12": "OPEXPPERTEAM_MEN", "A13": "OPEXPPERTEAM_WOMEN",
    "A14": "OPEXPPERPART_MEN", "A15": "OPEXPPERPART_WOMEN",
    "A52": "REV_MEN", "A53": "REV_WOMEN", "A54": "TOTAL_REV_MENWOMEN",
    "A55": "EXP_MEN", "A56": "EXP_WOMEN", "A57": "TOTAL_EXP_MENWOMEN",
})
# beta: men-head A25..A33, women-head A34..A42, men-asst A61..A69, women-asst A70..A78
_SPORT_BETA = {}
for i in range(18):  # men-head + women-head (18 of them) -> A25..A42
    _SPORT_BETA[f"A{25 + i}"] = _SPORT_COACH_MODERN[i]
for i in range(18):  # men-asst + women-asst (18) -> A61..A78
    _SPORT_BETA[f"A{61 + i}"] = _SPORT_COACH_MODERN[18 + i]
_SPORT_BETA.update({
    "A4": "PARTIC_MEN", "A5": "PARTIC_WOMEN", "A6": "PARTIC_COED_MEN",
    "A7": "PARTIC_COED_WOMEN", "A8": "SUM_PARTIC_MEN", "A9": "SUM_PARTIC_WOMEN",
    "A10": "OPEXPPERPART_MEN", "A11": "OPEXPPERTEAM_MEN",
    "A12": "OPEXPPERPART_WOMEN", "A13": "OPEXPPERTEAM_WOMEN",
    "A14": "TOTAL_OPEXP_MENWOMEN", "A24": "TOTAL_OPEXP_INCLCOED",
    "A97": "REV_MEN", "A98": "REV_WOMEN", "A99": "TOTAL_REV_MENWOMEN",
    "A100": "REV_COED_MEN", "A101": "REV_COED_WOMEN", "A102": "TOTAL_REV_COED",
    "A103": "REVENUE_MENALL", "A104": "REVENUE_WOMENALL", "A105": "TOTAL_REVENUE_ALL",
    "A106": "EXP_MEN", "A107": "EXP_WOMEN", "A108": "TOTAL_EXP_MENWOMEN",
    "A109": "EXP_COED_MEN", "A110": "EXP_COED_WOMEN", "A111": "TOTAL_EXP_COED",
    "A112": "EXPENSE_MENALL", "A113": "EXPENSE_WOMENALL", "A114": "TOTAL_EXPENSE_ALL",
})


def _member(zf: zipfile.ZipFile, substr: str) -> str:
    for n in zf.namelist():
        base = n.split("/")[-1].lower()
        if base.endswith(".xls") and substr.lower() in base:
            return n
    raise ValueError(f"No .xls member matching {substr!r} in {zf.filename}")


def _read(zf, substr, sheet):
    return pd.read_excel(io.BytesIO(zf.read(_member(zf, substr))),
                         sheet_name=sheet, engine="xlrd")


def _canon_year_cols(table: str) -> list[str]:
    """Modern silver column order for `table`, used so legacy parquet matches."""
    import pyarrow.parquet as pq
    p = SILVER_EADA / table / "survey_year=2025" / "data.parquet"
    return [c for c in pq.read_schema(p).names
            if c not in ("source", "survey_year", "academic_year", "ingested_at")]


def _num(s: pd.Series) -> pd.Series:
    """Coerce a legacy value column to numeric, treating '.'/'' as missing."""
    return pd.to_numeric(
        s.replace({".": None, "": None}) if s.dtype == object else s,
        errors="coerce",
    )


def _clean_str(s: pd.Series) -> pd.Series:
    return s.map(lambda v: v.strip() if isinstance(v, str) else v)


def _apply(df: pd.DataFrame, colmap: dict, numeric_targets: set) -> pd.DataFrame:
    """Rename legacy columns (case-insensitively) to modern names and coerce."""
    lower = {c.lower(): c for c in df.columns}
    out = pd.DataFrame(index=df.index)
    for legacy, modern in colmap.items():
        src = lower.get(legacy.lower())
        if src is None:
            continue
        col = df[src]
        out[modern] = _num(col) if modern in numeric_targets else _clean_str(col)
    return out


def _finalize(df: pd.DataFrame, table: str, year: int, academic_year: str) -> pd.DataFrame:
    """Add derived descriptor fields, provenance, and the modern column order."""
    if "ClassificationCode" in df:
        df["ClassificationCode"] = _num(df["ClassificationCode"]).astype("Int64")
        df["classification_name"] = df["ClassificationCode"].map(CLASS_NAMES)
    if "sector_cd" in df:
        df["sector_cd"] = _num(df["sector_cd"]).astype("Int64")
        df["sector_name"] = df["sector_cd"].map(SECTOR_NAMES)
    for ef in ("EFMaleCount", "EFFemaleCount", "EFTotalCount"):
        if ef in df:
            df[ef] = _num(df[ef]).astype("Int64")
    if "zip_text" in df:
        df["zip_text"] = df["zip_text"].map(
            lambda v: str(int(v)) if isinstance(v, float) and pd.notna(v) else
            (str(v).strip() if pd.notna(v) else None))
    df["source"] = SOURCE
    df["survey_year"] = year
    df["academic_year"] = academic_year
    df["ingested_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cols = _canon_year_cols(table) + ["source", "survey_year", "academic_year", "ingested_at"]
    return df.reindex(columns=cols)


def _write(df: pd.DataFrame, table: str, year: int) -> int:
    out = SILVER_EADA / table / f"survey_year={year}"
    out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out / "data.parquet", engine="pyarrow", index=False)
    return len(df)


def normalize_legacy_year(year: int) -> dict:
    if year not in LEGACY_YEARS:
        raise ValueError(f"{year} is not a legacy EADA year {LEGACY_YEARS}")
    scheme = "beta" if year in (2005, 2006) else "alpha"
    academic_year = f"{year - 1}-{year}"
    ingested = datetime.now(timezone.utc)
    logger.info(f"Normalizing legacy EADA survey_year={year} ({academic_year}, {scheme})")

    zips = {2003: "EADA 2002-2003.zip", 2004: "EADA 2003-2004.zip",
            2005: "EADA 2004-2005.zip", 2006: "EADA 2005-2006.zip"}
    with zipfile.ZipFile(BRONZE_EADA / zips[year]) as zf:
        if year == 2003:
            inst_raw = _read(zf, "institution file", "EADA 2002-2003")
            sport_raw = _read(zf, "multiple records", "2004 EADA institution--multiple")
        elif year == 2004:
            inst_raw = _read(zf, "2003-2004", "single record file")
            sport_raw = _read(zf, "2003-2004", "multiple record file")
        elif year == 2005:
            # 2004-05 workbooks put a codebook on sheet 0 and data on the named sheet.
            inst_raw = _read(zf, "inst file", "instleveldata")
            sport_raw = _read(zf, "multiple records", "schools")
        else:  # 2006: single data sheet per workbook, modern-named descriptors
            inst_raw = _read(zf, "instleveldata", 0)
            sport_raw = _read(zf, "schools", 0)

    # ---- sport-year ----
    sport_map = _SPORT_BETA if scheme == "beta" else _SPORT_ALPHA
    numeric_sport = set(sport_map.values())
    sport = _apply(sport_raw, {**_DESC, **sport_map}, numeric_sport)
    # sport code + name (A3 is the numeric sport code in every legacy scheme)
    a3 = _num(sport_raw[[c for c in sport_raw.columns if c.lower() == "a3"][0]])
    sport["SPORTSCODE"] = a3.astype("Int64")
    sport["Sports"] = sport["SPORTSCODE"].map(SPORT_NAMES)
    if scheme == "alpha":
        # participation split across up to four teams -> sum per gender
        g = lambda code: _num(sport_raw[[c for c in sport_raw.columns
                                         if c.lower() == code][0]])
        men = g("a4").fillna(0) + g("a6").fillna(0) + g("a8").fillna(0) + g("a10").fillna(0)
        wom = g("a5").fillna(0) + g("a7").fillna(0) + g("a9").fillna(0) + g("a11").fillna(0)
        sport["PARTIC_MEN"] = men
        sport["PARTIC_WOMEN"] = wom
        sport["SUM_PARTIC_MEN"] = men
        sport["SUM_PARTIC_WOMEN"] = wom
        # no coed split -> men/women totals are also the "all" totals
        sport["REVENUE_MENALL"] = sport["REV_MEN"]
        sport["REVENUE_WOMENALL"] = sport["REV_WOMEN"]
        sport["TOTAL_REVENUE_ALL"] = sport["TOTAL_REV_MENWOMEN"]
        sport["EXPENSE_MENALL"] = sport["EXP_MEN"]
        sport["EXPENSE_WOMENALL"] = sport["EXP_WOMEN"]
        sport["TOTAL_EXPENSE_ALL"] = sport["TOTAL_EXP_MENWOMEN"]
    sport = sport.dropna(subset=["unitid"])
    sport["unitid"] = _num(sport["unitid"]).astype("Int64")
    sport_final = _finalize(sport, "sport_year", year, academic_year)

    # ---- institution-year ----
    inst_map = {2003: _INST_2003, 2004: _INST_2004,
                2005: _INST_2005, 2006: _INST_2005}[year]
    numeric_inst = {v for v in inst_map.values()
                    if v not in ("unitid", "institution_name", "addr1_txt",
                                 "addr2_txt", "city_txt", "state_cd", "zip_text",
                                 "ClassificationOther")}
    inst = _apply(inst_raw, {**_DESC, **inst_map}, numeric_inst)
    inst = inst.dropna(subset=["unitid"])
    inst["unitid"] = _num(inst["unitid"]).astype("Int64")

    if year == 2003:
        # 2002-03 institution file lacks revenue/expense; aggregate per-sport rows.
        agg = (sport.groupby("unitid")
               .agg(GRND_TOTAL_REVENUE=("TOTAL_REV_MENWOMEN", "sum"),
                    GRND_TOTAL_EXPENSE=("TOTAL_EXP_MENWOMEN", "sum"),
                    IL_REVENUE_MENALL=("REV_MEN", "sum"),
                    IL_REVENUE_WOMENALL=("REV_WOMEN", "sum"),
                    IL_TOTAL_REVENUE_ALL=("TOTAL_REV_MENWOMEN", "sum"),
                    IL_EXPENSE_MENALL=("EXP_MEN", "sum"),
                    IL_EXPENSE_WOMENALL=("EXP_WOMEN", "sum"),
                    IL_TOTAL_EXPENSE_ALL=("TOTAL_EXP_MENWOMEN", "sum"))
               .reset_index())
        inst = inst.merge(agg, on="unitid", how="left")

    inst_final = _finalize(inst, "institution_year", year, academic_year)

    # ---- institutions dimension ----
    dim_cols = ["unitid", "OPEID", "institution_name", "city_txt", "state_cd",
                "zip_text", "ClassificationCode", "classification_name",
                "sector_cd", "sector_name", "EFMaleCount", "EFFemaleCount",
                "EFTotalCount"]
    dim = (inst_final[[c for c in dim_cols if c in inst_final.columns]]
           .drop_duplicates(subset=["unitid"]).copy())
    dim["survey_year"] = year

    n_i = _write(inst_final, "institution_year", year)
    n_s = _write(sport_final, "sport_year", year)
    n_d = _write(dim, "institutions", year)
    logger.info(f"  institution_year: {n_i:,} rows × {inst_final.shape[1]} cols")
    logger.info(f"  sport_year:       {n_s:,} rows × {sport_final.shape[1]} cols")
    logger.info(f"  institutions dim: {n_d:,} rows")
    return {"year": year, "institution_year": n_i, "sport_year": n_s,
            "institutions": n_d}
