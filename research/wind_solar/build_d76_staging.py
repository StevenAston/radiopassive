"""D76 staging generator (approved by Steve 2026-12-02; nothing is written under data/ or pipeline/).

Run from the repository root:  python research/wind_solar/build_d76_staging.py
Reads data/ and the import/-derived constants below; writes build/d76_staging/ only, and prints the
numbers used in research/wind_solar/d76_proposal.md and docs/WIND_SOLAR_SPEC.md v1.2. Standard
library only, deterministic.

Changes (research/wind_solar/d76_proposal.md, DECISIONS D76):
  1. steel_bf_route_share -> steel_hot_metal_ratio = prod_pig_iron / prod_steel (XWL), every year;
     steel (ST) factor rows re-expressed per tonne of hot metal.
  2. prod_pig_iron / prod_steel additions from worldsteel, World Steel in Figures 2026 (2024-25) and
     Steel Statistical Yearbook 2005 (GBR pig iron 1995-2004, for benchmark B2).
  3. u_production_od 2024-25 from BHP reported payable uranium (FY2024 3,603 t; FY2025 3,154 t).
  4. (Q-E) prod_copper_od 2024-25 = Olympic Dam own-ore copper, cathode net of the Prominent Hill /
     Carrapateena concentrate smelted at OD (FY2024 215.7 - 12.6; FY2025 214.0 - 12.0 kt).
  5. (Q-F) u_production AUS 2025 = 5,387 / 5,065 / 5,456 t U (Steve; REQ September 2026, S0865); 2025 XWL and
     KAZ, CAN, NAM, UZB, RUS, NER from REQ Table 8.1 (kt U3O8 x 0.848) so the rest of world stays positive.
  6. IOCG intermediate ore type iocg_intermediate_u (Salobo, Sossego, Ernest Henry, Lumwana): class
     share series, registry rows, vocab; Prominent Hill U-238 1,100 Bq/kg (Habibi Table 1).
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import math
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "d76_staging"

S_WSIF = "S0861"  # worldsteel, World Steel in Figures 2026
S_SSY = "S0862"  # worldsteel, Steel Statistical Yearbook 2005
S_BHP25 = "S0863"  # BHP Annual Report 2025 (FY2023-25 production)
S_BHP26 = "S0864"  # BHP Operational Review for the year ended 30 June 2026
S_REQ = "S0865"  # DISR, Resources and Energy Quarterly September 2026
S_HV = "S0866"  # Hitzman and Valenta 2005, Economic Geology 100:1657-1661
S_VALE = "S0867"  # Vale, Salobo concentrates product specification (2022)
S_TEC = "S0868"  # IAEA-TECDOC-1849 (2018)
S_LUM = "S0869"  # Lumwana Copper Project EIA (2005)

NEW_SOURCES = [
    [S_WSIF, "worldsteel 2026, World Steel in Figures",
     "World Steel Association (2026). World Steel in Figures 2026. worldsteel, Brussels. Read: crude steel by "
     "country 2024-25 and by process 2025 (oxygen / electric / other, pp. 8-10), pig iron by country 2024-25 "
     "(p. 18), direct reduced iron 2021-25 (p. 19). Local copy import/World-Steel-in-Figures-2026.pdf.",
     "https://worldsteel.org/data/", "", "2026", "grey", "5", "open", "unknown",
     "READ (pdftotext -layout of the local PDF, 2026-11-22). 2025 values marked 'e' are worldsteel estimates. "
     "Industry association compilation; type grey (rank 5) as S0421."],
    [S_SSY, "worldsteel 2005, Steel Statistical Yearbook",
     "International Iron and Steel Institute (2005). Steel Statistical Yearbook 2005. IISI Committee on "
     "Economic Studies, Brussels. Table 1 Total production of pig iron 1995-2004; crude steel by country and "
     "by process (oxygen, electric) 1995-2004.",
     "https://worldsteel.org/wp-content/uploads/Steel-Statistical-Yearbook-2005.pdf", "", "2005", "grey", "5",
     "open", "unknown",
     "READ (downloaded 2026-11-22, pdftotext). United Kingdom 1999: pig iron 12,139 kt, crude steel 16,298 kt, "
     "oxygen 12,633 kt (77.5 percent), electric 3,662 kt. Used for GBR prod_pig_iron 1995-2004 (benchmark B2)."],
    [S_BHP25, "BHP Annual Report 2025",
     "BHP Group Limited (2025). Annual Report 2025 (released 19 August 2025). Section 4 Production: Copper "
     "South Australia cathode and payable uranium, years ended 30 June 2023-2025.",
     "", "", "2025", "grey", "5", "open", "unknown",
     "READ (local copy import/250819_bhpannualreport2025.pdf, p. 202 and the Copper South Australia text). "
     "Uranium, payable metal in concentrate (t): FY2025 3,154; FY2024 3,603; FY2023 3,406. Cathode (Olympic Dam "
     "refinery): FY2025 214.0, FY2024 215.7, FY2023 212.5 kt. Concentrate transfers from Prominent Hill and "
     "Carrapateena smelted at Olympic Dam: 12.0 kt Cu contained FY2025, 12.6 kt FY2024 (FY2023 not stated). Unit "
     "of uranium not stated; treated as U3O8 (NUCLEAR_SPEC 14.2)."],
    [S_BHP26, "BHP Operational Review FY2026",
     "BHP Group Limited (2026). Operational Review for the year ended 30 June 2026 (16 July 2026).",
     "", "", "2026", "grey", "5", "open", "unknown",
     "READ (local copy import/260716_BHPOperationalReviewfortheyearended30June2026.pdf). Olympic Dam: payable "
     "uranium FY2026 3,647 t, FY2025 3,154 t; copper cathode (ER and EW) FY2026 221.3, FY2025 214.0 kt; "
     "payable metal in concentrate transferred to Olympic Dam from Prominent Hill/Carrapateena FY2026 9.9, "
     "FY2025 12.0 kt Cu. Own-ore cathode (D76 Q-E): FY2026 211.4, FY2025 202.0 kt."],
    [S_REQ, "DISR Resources and Energy Quarterly Sep 2026",
     "Department of Industry, Science and Resources (2026). Resources and Energy Quarterly, September 2026. "
     "Australian Government, Canberra. Chapter 8 Uranium, Table 8.1 Uranium outlook.",
     "https://www.industry.gov.au/publications/resources-and-energy-quarterly", "", "2026", "agency", "4",
     "open", "unknown",
     "READ (local copy import/resources-and-energy-quarterly-september-2026.pdf, Table 8.1, p. 82). Australia "
     "production (t, U3O8 per D76): 2024-25 5,750; 2025-26 6,196 (4,876 and 5,254 t U at 0.848). Used for the "
     "low bound of u_production AUS 2025 (mean of the two fiscal years)."],
    [S_HV, "Hitzman and Valenta 2005 (U in IOCG)",
     "Hitzman, M.W. and Valenta, R.K. (2005). Uranium in iron oxide-copper-gold (IOCG) systems. Economic "
     "Geology 100(8):1657-1661.",
     "https://doi.org/10.2113/gsecongeo.100.8.1657", "10.2113/gsecongeo.100.8.1657", "2005", "peer_reviewed", "3", "paywalled", "unknown",
     "READ (local copy import/URANIUM-IN-IRON-OXIDE-COPPER-GOLD-IOCG-SYSTEMS.pdf, Table 1). U in ore: Prominent "
     "Hill 103 ppm, Ernest Henry 50, Sossego about 60 (structurally higher Sossego body; Sequeirinho under 10), "
     "Salobo 32-57 (mean of 4 samples 32, one sample 57; Requia and Fontbote 2000), Candelaria 3-5, Manto Verde "
     "3. Used for the iocg_intermediate_u rows (D76) and as a cross-check of Prominent Hill."],
    [S_VALE, "Vale Salobo concentrate specification",
     "Vale S.A. (2022). Salobo Concentrates: product specification (updated October 2022).",
     "https://vale.com/documents/d/guest/salobo-concentrates", "", "2022", "grey", "5", "open", "unknown",
     "READ (research/wind_solar/iocg_uranium.md section 3.2). Copper concentrate 38 percent Cu; U 52 ppm typical, "
     "60 ppm upper limit; Th 4 ppm typical. Consistent with, but not proof of, tens of ppm U in Salobo ore."],
    [S_TEC, "IAEA-TECDOC-1849 (2018)",
     "IAEA (2018). Geological Classification of Uranium Deposits and Description of Selected Examples. "
     "IAEA-TECDOC-1849, Vienna.",
     "https://www-pub.iaea.org/MTCD/Publications/PDF/TE-1849web.pdf", "", "2018", "compilation", "2", "open",
     "unknown",
     "READ (research/wind_solar/iocg_uranium.md section 3.2). Carajas Fe-Cu deposits (Igarape Bahia, Sossego, "
     "Salobo) 30-150 ppm U, not recovered; Lumwana 2006 U resource 12.1 Mt at 0.068 percent U (8,248 t U) in a "
     "copper resource of 922 Mt."],
    [S_LUM, "Lumwana Copper Project EIA 2005",
     "Equinox Copper Ventures / Lumwana Mining Company (2005). Lumwana Copper Project Environmental Impact "
     "Assessment, July 2005 (EIB-hosted copy).",
     "https://www.eib.org/attachments/pipeline/1570_eia_en.pdf", "", "2005", "grey", "5", "open", "unknown",
     "READ (research/wind_solar/iocg_uranium.md section 3.2). Malundwe ore tailings test (Golder BFS): tailings "
     "solids 33 ppm U (408 Bq/kg U-238); Chimiwungo lower; uranium zones over 700 ppm to be stockpiled "
     "separately, not milled. Feasibility test, n not stated."],
]
S0458_NOTE = (" D76 (2026-12-02): Table 1 head assay read [E] from the local copy import/minerals-16-00671.pdf: "
              "U3O8 105 ppm (U 89 ppm, U-238 1,100 Bq/kg), Th 16.6 ppm, Cu 742 ppm; fractions 72-136 ppm U3O8.")

# World Steel in Figures 2026 (t; 'e' = worldsteel estimate). Pig iron p. 18; crude steel pp. 8-10.
WSIF_PIG = {  # country: (2024, 2025, 2025 estimated?)
    "XWL": (1293.4, 1271.2, False), "GBR": (3.0, 1.6, False), "BRA": (26.5, 26.3, False),
    "CAN": (5.8, 5.7, False), "CHN": (851.7, 836.0, False), "DEU": (24.3, 21.9, False),
    "IND": (90.0, 95.6, False), "IRN": (3.6, 3.7, True), "ITA": (2.0, 2.0, True), "JPN": (61.0, 58.5, False),
    "KOR": (44.2, 43.7, False), "MEX": (0.5, 0.5, False), "RUS": (51.2, 50.4, False), "TUR": (10.2, 9.7, False),
    "TWN": (14.9, 9.4, False), "UKR": (7.1, 7.9, False), "USA": (20.5, 21.4, True),
}
WSIF_STEEL = {  # country: (2024, 2025, 2025 estimated?)
    "XWL": (1886.8, 1848.9, True), "GBR": (4.0, 2.6, False), "BRA": (33.9, 33.4, False),
    "CAN": (12.3, 11.5, False), "CHN": (1005.1, 960.8, True), "DEU": (37.3, 34.1, False),
    "IND": (149.4, 164.9, False), "IRN": (31.4, 32.0, True), "ITA": (20.0, 20.7, True), "JPN": (84.0, 80.7, False),
    "KOR": (63.6, 62.2, False), "MEX": (14.3, 13.5, False), "RUS": (71.0, 67.9, True), "TUR": (36.9, 38.1, False),
    "TWN": (19.2, 17.2, False), "UKR": (7.6, 7.4, False), "USA": (79.5, 81.9, True), "VNM": (22.0, 24.7, False),
}
# Steel Statistical Yearbook 2005, Table 1 (kt): United Kingdom pig iron.
SSY_GBR_PIG = {1995: 12236, 1996: 12830, 1997: 13054, 1998: 12746, 1999: 12139, 2000: 10890, 2001: 9870,
               2002: 8561, 2003: 10228, 2004: 10180}
SSY_GBR_STEEL_1999 = 16298  # kt, same yearbook (cross-check of the repository's GBR prod_steel 1999)

# BHP payable uranium (t, treated as U3O8): FY -> calendar year y (FY ending June y), NUCLEAR_SPEC 14.2.
BHP_U = {2024: (3603, S_BHP25, "FY2024, BHP Annual Report 2025 p. 202"),
         2025: (3154, S_BHP26, "FY2025, BHP Operational Review FY2026 (also Annual Report 2025 p. 202)")}
BHP_U_FY2026 = 3647  # outside the 1950-2025 window: recorded in S0864 only (3,093 t U)
U3O8_TO_U = 0.848
ISL_XWL_2020_25 = (0.12, 0.165, 0.22)  # nuclear:1702 (low, central, high)

# Q-E: Olympic Dam own-ore copper = cathode - PH/CP concentrate transferred to OD (kt), where transfers are reported.
OD_CU = {2024: (215.7, 12.6, S_BHP25, "FY2024: cathode 215.7 kt less 12.6 kt Cu contained in Prominent Hill and "
                                      "Carrapateena concentrate smelted at OD (BHP Annual Report 2025)"),
         2025: (214.0, 12.0, f"{S_BHP25};{S_BHP26}", "FY2025: cathode 214.0 kt less 12.0 kt Cu contained in "
                                                     "Prominent Hill and Carrapateena concentrate smelted at OD "
                                                     "(BHP Annual Report 2025; Operational Review FY2026)")}
OD_CU_FY2026 = (221.3, 9.9)  # 211.4 kt own ore; outside the window, recorded in S0864 only

# Q-F: AUS u_production 2025 (t U). Central and high from Steve (calendar 2025: 6,353 t U3O8 mined; 6,434 t U3O8);
# low = mean of REQ Sep 2026 Table 8.1 FY2024-25 5,750 and FY2025-26 6,196 t U3O8.
REQ_FY = (5750, 6196)
AUS_U_2025 = (round((REQ_FY[0] + REQ_FY[1]) / 2 * U3O8_TO_U), round(6353 * U3O8_TO_U), round(6434 * U3O8_TO_U))
# Q-F follow-up (coordinator, 2026-12-02): REQ Sep 2026 Table 8.1 world and country uranium production 2025, kt,
# read as U3O8 (the table says only 'Kt'; Kazakhstan 30.5 kt U3O8 = 25.9 kt U matches its reported 2025 output, and the
# Australian rows of the same table are U3O8). Replaces the extrapolated 2024 carry-forward so that the rest of world is
# non-negative after the AUS change.
REQ_2025_KT = {"XWL": 79.4, "KAZ": 30.5, "CAN": 15.8, "NAM": 10.4, "UZB": 8.3, "RUS": 3.1, "NER": 0.0}

# Source pig-iron/steel ratios (t hot metal per t crude steel) used to re-express the ST rows.
R_W48 = 3.7 / 3.9  # NRPB-W48 Scunthorpe 1999: 3.7e9 kg liquid iron, 3.9e9 kg liquid steel
R_DEFAULT = 0.9  # flagged assumption where a source gives no ratio

# ---- IOCG intermediate ore type (D76) ----
U_PPM_TO_BQKG = 12.35  # Bq/kg U-238 per ppm U
TH_BQKG = (15, 40, 100)  # Th-232 in tailings, assumed as for class A
INTER = {  # member: (U ppm low/central/high, tailings t per t Cu low/central/high, source ids, basis text)
    "Salobo": ((32.0, math.sqrt(32.0 * 57.0), 57.0), (150, 177, 210), (S_HV, S_VALE, S_TEC),
               "Salobo (BRA) 32-57 ppm U (S0866 Table 1, Requia and Fontbote 2000: mean of 4 samples 32, one 57); "
               "central the geometric mean 42.7; concentrate 52 ppm (S0867) consistent"),
    "Sossego": ((10.0, 60.0, 75.0), (90, 110, 130), (S_HV, S_TEC),
                "Sossego (BRA) about 60 ppm U (S0866 Table 1, structurally higher Sossego body); low 10 = the "
                "Sequeirinho body (under 10 ppm, same table), high +25 percent [A]"),
    "Ernest Henry": ((37.5, 50.0, 62.5), (90, 110, 130), (S_HV,),
                     "Ernest Henry (AUS) 50 ppm U (S0866 Table 1; new in D76), bounds +-25 percent [A]"),
    "Lumwana": ((8.7, 33.0, 60.0), (190, 210, 240), (S_LUM, S_TEC),
                "Lumwana (ZMB) tailings solids 33 ppm U (S0869, Malundwe feasibility test); low 8.7 = U resource "
                "8,248 t over 945 Mt (S0868), high 60 for imperfect segregation of the U zones [A]"),
}
# Copper output by member, kt Cu (company-level recollections [A], +-20 percent; Q-E style replace from reports).
def inter_tonnes(y: int) -> dict[str, float]:
    t: dict[str, float] = {}
    if y == 1997:
        t["Ernest Henry"] = 20
    elif 1998 <= y <= 2011:
        t["Ernest Henry"] = 100
    elif 2012 <= y <= 2013:
        t["Ernest Henry"] = 90
    elif y >= 2014:
        t["Ernest Henry"] = 80
    if y == 2004:
        t["Sossego"] = 60
    elif 2005 <= y <= 2011:
        t["Sossego"] = 120
    elif y == 2012:
        t["Sossego"] = 110
    elif 2013 <= y <= 2019:
        t["Sossego"] = 100
    elif y >= 2020:
        t["Sossego"] = 80
    if y == 2008:
        t["Lumwana"] = 60
    elif y >= 2009:
        t["Lumwana"] = 138
    if y == 2012:
        t["Salobo"] = 50
    elif y == 2013:
        t["Salobo"] = 100
    elif 2014 <= y <= 2023:
        t["Salobo"] = 180
    elif y >= 2024:
        t["Salobo"] = 207
    return t


INTER_ERAS = [(1997, 2003), (2004, 2007), (2008, 2011), (2012, 2025)]

# Prominent Hill revision (Habibi et al. 2026 Table 1 head, S0458): U-238 Bq/kg low/central/high.
PH_U_OLD = (800, 1350, 1420)
PH_U_NEW = (900, 1100, 1420)
PH_TT = (80, 95, 110)
CP_U = (2000, 2700, 2950)
CP_TT = (55, 66.3, 80)

S5_GROUPS = ("U238+", "Ra226+", "Pb210+", "Po210", "Th232")  # copper_classes.md section 3 convention


def sf(x: float, n: int = 3) -> float:
    if x == 0:
        return 0.0
    return round(x, -int(math.floor(math.log10(abs(x)))) + (n - 1))


def g(x: float) -> str:
    return f"{x:.6g}"


def raw_lines(p: Path) -> list[str]:
    return p.read_text(encoding="utf-8").splitlines(keepends=True)


def to_line(fields) -> str:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerow(fields)
    return buf.getvalue()


def parse(ln: str) -> list[str]:
    return next(csv.reader([ln]))


# ---------------------------------------------------------------------------------------------
# 2. production rows (appended) and the prod_copper_od Q-E rows (in place)
# ---------------------------------------------------------------------------------------------
def production_rows():
    hdr_note = "D76. worldsteel, World Steel in Figures 2026"
    out = []
    for series, table in (("prod_pig_iron", WSIF_PIG), ("prod_steel", WSIF_STEEL)):
        page = "p. 18 pig iron" if series == "prod_pig_iron" else "pp. 8-10 crude steel"
        for c, (v24, v25, est) in table.items():
            years = [(2025, v25, est)]
            if c == "GBR":
                years.insert(0, (2024, v24, False))
            for y, v, e in years:
                tol = 0.05 if (e or c == "XWL") else 0.03
                t = v * 1e6
                why = ("2025 value marked 'e' (worldsteel estimate)" if e else "reported value")
                if c == "XWL":
                    why = ("world total" + ("; includes worldsteel estimates for several producers" if y == 2025 else ""))
                out.append([series, str(y), c, g(t * (1 - tol)), g(t), g(t * (1 + tol)), "t", "false",
                            "compiled", S_WSIF,
                            f"{hdr_note} ({page}), {v} Mt; {why}; +-{int(tol * 100)} percent. "
                            "Series break: earlier years are USGS DS140 / OWID (S0831, S0807)."])
    for y, kt in SSY_GBR_PIG.items():
        t = kt * 1e3
        out.append(["prod_pig_iron", str(y), "GBR", g(t * 0.97), g(t), g(t * 1.03), "t", "false", "compiled", S_SSY,
                    f"D76. IISI Steel Statistical Yearbook 2005, Table 1 Total production of pig iron, "
                    f"United Kingdom {kt} kt; +-3 percent. For benchmark B2 (GBR hot-metal ratio 1999)."])
    return out


def od_copper_row(r: list[str]) -> list[str]:
    y = int(r[1])
    cath, tr, sid, where = OD_CU[y]
    c = (cath - tr) * 1e3
    r2 = list(r)
    r2[3:6] = [g(c * 0.98), g(c), g(c * 1.02)]
    r2[8] = "compiled"
    r2[9] = sid
    r2[10] = (f"D74(a); D76 Q-E. Olympic Dam own-ore refined copper, BHP fiscal year ending June ascribed to the "
              f"calendar year. Read: {where} = {c / 1e3:.1f} kt; +-2 percent. Own ore only: concentrate from other "
              "mines smelted at OD is not OD tailings.")
    return r2


def load_prod(extra):
    d, src = {}, {}
    for row in csv.DictReader((ROOT / "data/activity/commodity_production.csv").open(encoding="utf-8")):
        if row["series"] in ("prod_pig_iron", "prod_steel", "prod_copper", "prod_copper_od"):
            k = (row["series"], row["country"], int(row["year"]))
            d[k] = float(row["value_central"])
            src[k] = row["source_ids"]
    for r in extra:
        k = (r[0], r[2], int(r[1]))
        if k not in d:
            d[k] = float(r[4])
            src[k] = r[9]
    return d, src


# ---------------------------------------------------------------------------------------------
# 1. hot-metal ratio series and ST factor rows
# ---------------------------------------------------------------------------------------------
def hot_metal_rows(prod, src):
    rows, h = [], {}
    for y in range(1950, 2026):
        p, s = prod[("prod_pig_iron", "XWL", y)], prod[("prod_steel", "XWL", y)]
        v = p / s
        h[y] = v
        ids = sorted(set(src[("prod_pig_iron", "XWL", y)].split(";")) | set(src[("prod_steel", "XWL", y)].split(";")))
        rows.append(["steel_hot_metal_ratio", str(y), "XWL", g(v), g(v), g(v), "1", "false", "compiled",
                     ";".join(ids),
                     f"Hot-metal ratio (D76): world prod_pig_iron / prod_steel at central = {p / 1e6:.6g} / "
                     f"{s / 1e6:.6g} Mt, tonnes of blast-furnace hot metal (pig iron) per tonne of crude steel, "
                     "all routes (integrated BF-BOF, open hearth, and pig iron charged to EAFs and foundries). "
                     "Measured ratio, not a placeholder; low = central = high (exact scalar, WIND_SOLAR_SPEC 13.19). "
                     "Replaces steel_bf_route_share. DRI-EAF and scrap-EAF steel carry no ironmaking residue "
                     "by construction."])
    return rows, h


HEAD_NOTE_OLD = ("Per tonne of BF-BOF crude steel (multiply by the BF-BOF share of steel; EAF scrap route carries "
                 "little ore: OQ-STEEL-1).")
HEAD_NOTE_NEW = ("Per tonne of hot metal (blast-furnace iron, integrated route; driver steel_hot_metal_ratio = "
                 "prod_pig_iron / prod_steel, D76). Scrap-EAF and DRI-EAF steel carry no ironmaking residue here "
                 "(OQ-STEEL-1).")


def st_new_values():
    new = {}
    scun_pb = 6.2e9 / 3.7e6
    ijm_pb = 54e9 / 5.2e6
    uns_pb = 1.0e4 / R_DEFAULT
    tot_c = math.exp((math.log(scun_pb) + math.log(ijm_pb) + math.log(uns_pb)) / 3)
    tot_l, tot_h = scun_pb, 1.5 * uns_pb
    new["commodity:0031"] = (sf(tot_l * 0.60), sf(tot_c * 0.85), sf(tot_h * 0.95), (
        f"non-fuel process (own_residue). {HEAD_NOTE_NEW} Sinter plant + blast furnace stack. Total observed per t "
        f"hot metal: UK Scunthorpe {scun_pb:.4g} (NRPB-W48 Table 3: 6.2e9 Bq/a over 3.7 Mt liquid iron; 3.9 Mt "
        f"steel), IJmuiden {ijm_pb:.4g} (RP-135 Table 15: sinter plant 54 GBq/a over 5.2 Mt primary iron), "
        f"UNSCEAR 2000 1.0e4 per t steel (seed) / 0.9 = {uns_pb:.4g} [ratio 0.9 ASSUMED, flagged]. Total "
        f"low/central/high {tot_l:.3g}/{tot_c:.3g}/{tot_h:.3g} (central geometric mean of three; high 1.5 x the "
        "largest, as before). Own = total x (1 - f_fuel) with f_fuel 0.05/0.15/0.40 (sinter coke breeze and BF "
        "coal); low = total_low x 0.60, high = total_high x 0.95. The removed part is in the coal stream "
        "(coal:0029-0039). REVISION D76: re-expressed from per t BF-BOF steel to per t hot metal; IJmuiden was "
        "already per t iron (the D74 note said steel)."))
    ena_po = 4.0e9 / 3.7e6
    w48_po = 3.96e10 / 3.7e6
    ijm_po = 84e9 / 5.2e6
    uns_po = 1.7e4 / R_DEFAULT
    c_po = math.exp((math.log(w48_po) + math.log(ijm_po) + math.log(uns_po)) / 3)
    h_po = 2.5e4 * (uns_po / 1.7e4)
    new["commodity:0032"] = (sf(ena_po * 0.60), sf(c_po * 0.85), sf(h_po * 0.95), (
        f"non-fuel process (own_residue). {HEAD_NOTE_NEW} Total observed per t hot metal: {ena_po:.3g} (low: ENA "
        f"N3_6.1 Scunthorpe Po-210 4.0e9 Bq/a over 3.7 Mt iron), {w48_po:.4g} (NRPB-W48: 3.96e10 Bq/a over 3.7 Mt "
        f"iron), {ijm_po:.4g} (IJmuiden sinter plant 84 GBq/a over 5.2 Mt primary iron), {uns_po:.4g} (UNSCEAR "
        f"2000 1.7e4 per t steel / 0.9, ASSUMED ratio, flagged): total {ena_po:.3g}/{c_po:.4g}/{h_po:.4g} (central "
        "geometric mean of W48, IJmuiden and UNSCEAR; high scaled with the UNSCEAR value). CONTRADICTION: the two "
        "NRPB documents differ by 10x for Scunthorpe Po-210; the later W48 value is used for the centre. Own = "
        "total x (1 - f_fuel), f_fuel 0.05/0.15/0.40. REVISION D76: per t hot metal."))
    rn_c = 2.4e4 * 1.4 / R_DEFAULT
    new["commodity:0033"] = (sf(rn_c / 2), sf(rn_c), sf(rn_c * 2), (
        f"non-fuel process (own_residue). {HEAD_NOTE_NEW} UNSCEAR 2000 Table 28 typical integrated plant: Rn-222 "
        "180 GBq/a per 7500 kt/a ore = 2.4e4 Bq/t ore x 1.4 t ore per t BF-BOF steel (WSA, S0421) / 0.9 t hot metal "
        "per t steel [ASSUMED, flagged] = 1.56 t ore per t hot metal (cross-check NRPB-W48 Scunthorpe 1999: 6 Mt ore "
        "/ 3.7 Mt iron = 1.62). +-2x judgement. Read from a page image in Task 1.1 (unscear_notes.md); assumes the "
        "throughput is iron ore. REVISION D76: per t hot metal."))
    uk_dust = 5.7e7 / 3.7e6  # kg per t hot metal
    pb_uk = uk_dust * 900
    pb_c = math.sqrt(pb_uk * 16000)
    new["commodity:0054"] = (sf(5000 / R_W48), sf(pb_c), 40000.0, (
        f"non-fuel process (own_residue). {HEAD_NOTE_NEW} BF, sinter and BOS gas-cleaning dust and sludge to "
        f"lagoons and landfill. UK: {uk_dust:.1f} kg per t hot metal (5.7e7 kg/a over 3.7 Mt iron, NRPB-W48; was "
        f"14.6 kg per t steel) x 900 Bq/kg = {pb_uk:.3g}; RP-135: about 2 kt dust per Mt primary iron at 15-25 Bq/g "
        "(IJmuiden) = 3-5e4, UK 8 Bq/g = 1.6e4 (already per t iron). Central = geometric mean of the UK landfill and "
        "RP-135 UK values; low 5,000 [judgement] x 3.9/3.7; high 4.0e4 unchanged (per t iron). Some dust is "
        "recycled to the sinter strand or sold to Zn recovery (Waelz): not modelled (OQ-STEEL-3). REVISION D76: "
        "per t hot metal; only the per-t-steel components converted."))
    po_uk = uk_dust * 290
    new["commodity:0055"] = (sf(1000 / R_W48), sf(po_uk), 15000.0, (
        f"non-fuel process (own_residue). {HEAD_NOTE_NEW} As the Pb-210 dust row: UK landfill 290 Bq/kg x "
        f"{uk_dust:.1f} kg per t hot metal = {po_uk:.3g}; RP-135 'a few Bq/g' BF dust x about 2 kg per t iron "
        "(high, unchanged). Low [judgement] x 3.9/3.7. REVISION D76: per t hot metal."))
    return new, {"scun_pb": scun_pb, "ijm_pb": ijm_pb, "uns_pb": uns_pb, "pb_tot_c": tot_c,
                 "w48_po": w48_po, "ijm_po": ijm_po, "uns_po": uns_po, "po_tot_c": c_po}


MEMBER_RE = re.compile(r"^\[(\S+) member of the (\S+) block, ratio ([0-9.]+):")
PH_OLD_TEXT = ("PH tailings U3O8 121-136 ppm in size fractions = 1,270-1,420 Bq/kg U-238 (S0458; low 800 assumed) "
               "x 80/95/110 t/t;")
PH_NEW_TEXT = ("PH tailings head assay U3O8 105 ppm = U 89 ppm = 1,100 Bq/kg U-238 (S0458 Table 1, D76; low 900, "
               "high 1,420 = finest size fraction; Hitzman and Valenta 2005 give 103 ppm U in ore, S0866) x "
               "80/95/110 t/t;")
GROUPS_U = ["U238+", "U234", "Th230", "Ra226+", "Pb210+", "Po210"]
GROUPS_TH = ["Th232", "Ra228+", "Th228+"]


def ph_block(wp: float, wc: float, ph_u) -> list[float]:
    return [wp * ph_u[k] * PH_TT[k] * 1000 + wc * CP_U[k] * CP_TT[k] * 1000 for k in range(3)]


def intermediate_rows(cols: list[str], first_id: int):
    """Composite iocg_intermediate_u rows (XWL), one block per membership era, Cu-tonnage weights."""
    out, info = [], []
    n = first_id
    for y0, y1 in INTER_ERAS:
        tot = defaultdict(float)
        for y in range(y0, y1 + 1):
            for m, kt in inter_tonnes(y).items():
                tot[m] += kt
        s = sum(tot.values())
        w = {m: tot[m] / s for m in INTER if m in tot}
        u = [sum(w[m] * INTER[m][0][k] * U_PPM_TO_BQKG * INTER[m][1][k] * 1000 for m in w) for k in range(3)]
        tt = [sum(w[m] * INTER[m][1][k] for m in w) for k in range(3)]
        th = [TH_BQKG[k] * tt[k] * 1000 for k in range(3)]
        srcs = sorted({sid for m in w for sid in INTER[m][2]})
        wtxt = ", ".join(f"{m} {w[m]:.2f}" for m in INTER if m in w)
        lead = ("non-fuel process (own_residue). Per tonne of refined Cu, before D6 allocation. CLASS I "
                "iocg_intermediate_u (D76: IOCG and Cu-U ores with tens of ppm U, between class B and class A; "
                f"composite, region XWL). Cu-tonnage weights {wtxt} (era mean of company-level output "
                "recollections [A], +-20 percent). Members, U in ore = tailings (U not recovered): "
                + "; ".join(INTER[m][3] for m in INTER if m in w)
                + f". Tailings t per t Cu: " + ", ".join(f"{m} {INTER[m][1][0]}/{INTER[m][1][1]}/{INTER[m][1][2]}"
                                                         for m in INTER if m in w)
                + ". 1 ppm U = 12.35 Bq/kg U-238. Chain members at the U-238 level. Candelaria (3-5 ppm) and Manto "
                "Verde (3 ppm) stay in porphyry_stratiform (S0866).")
        base = dict(commodity="copper", component="own_residue", tier="impounded", route="",
                    residue_type="metal_tailings", region="XWL", ore_type="iocg_intermediate_u",
                    year_from=str(y0), year_to=str(y1), allocation_variant="default", allocation_rule="alloc:value",
                    unit="Bq/t", below_detection="false", basis="modelled", source_ids=";".join(srcs))
        rows = []
        for gname in GROUPS_U:
            rows.append({**base, "group": gname, "value_low": g(u[0]), "value_central": g(u[1]), "value_high": g(u[2]),
                         "notes": lead if gname == "U238+" else f"[{gname} member of the U238+ block, ratio 1.] " + lead})
        rows.append({**base, "group": "U235+", "value_low": g(u[0] * 0.0461), "value_central": g(u[1] * 0.0461),
                     "value_high": g(u[2] * 0.0461), "notes": "[U235+ member of the U238+ block, ratio 0.0461.] " + lead})
        for gname in GROUPS_TH:
            rows.append({**base, "group": gname, "value_low": g(th[0]), "value_central": g(th[1]), "value_high": g(th[2]),
                         "notes": (f"[{gname} member of the Th232 block, ratio 1.] " if gname != "Th232" else "")
                         + "CLASS I iocg_intermediate_u (D76). Th-232 assumed 15/40/100 Bq/kg x tailings t/t "
                           "(no measurement; as class A)."})
        for r in rows:
            r["factor_id"] = f"commodity:{n:04d}"
            n += 1
            out.append(to_line([r[c] for c in cols]))
        info.append((y0, y1, w, u, th))
    return out, info


def factor_rows():
    lines = raw_lines(ROOT / "data/reference/commodity_factors.csv")
    hdr = parse(lines[0])
    rows = [parse(ln) for ln in lines[1:]]
    ix = {k: i for i, k in enumerate(hdr)}
    old = {r[0]: (float(r[ix["value_low"]]), float(r[ix["value_central"]]), float(r[ix["value_high"]]),
                  r[ix["notes"]]) for r in rows if r[ix["commodity"]] == "steel"}
    explicit, comp = st_new_values()
    out_lines = [lines[0]]
    changes, ph_changes = [], []
    head_new = None
    for ln, r in zip(lines[1:], rows):
        com, ore = r[ix["commodity"]], r[ix["ore_type"]]
        if com == "copper" and ore == "iocg_high_u" and r[ix["group"]] in GROUPS_U + ["U235+"]:
            y0 = r[ix["year_from"]]
            wp, wc = (1.0, 0.0) if y0 == "2009" else (0.61, 0.39)
            ratio = 0.0461 if r[ix["group"]] == "U235+" else 1.0
            o = ph_block(wp, wc, PH_U_OLD)
            assert all(math.isclose(float(r[ix[k]]), o[i] * ratio, rel_tol=1e-5)
                       for i, k in enumerate(("value_low", "value_central", "value_high"))), r[0]
            nv = ph_block(wp, wc, PH_U_NEW)
            r2 = list(r)
            r2[ix["value_low"]], r2[ix["value_central"]], r2[ix["value_high"]] = (g(v * ratio) for v in nv)
            assert PH_OLD_TEXT in r2[ix["notes"]], r[0]
            r2[ix["notes"]] = r2[ix["notes"]].replace(PH_OLD_TEXT, PH_NEW_TEXT)
            r2[ix["source_ids"]] = r2[ix["source_ids"]] + ";" + S_HV
            out_lines.append(to_line(r2))
            ph_changes.append((r[0], y0, r[ix["group"]], tuple(float(r[ix[k]]) for k in ("value_low", "value_central", "value_high")),
                               tuple(v * ratio for v in nv)))
            continue
        if com != "steel":
            out_lines.append(ln)
            continue
        fid = r[0]
        lo, c, hi, notes = old[fid]
        m = MEMBER_RE.match(notes)
        res = r[ix["residue_type"]]
        if fid in explicit:
            nl, nc, nh, nn = explicit[fid]
            kind = "rebuilt"
        elif m is None:  # block head: slag (W48 ratio) or tailings (0.9)
            k = 1 / R_W48 if res == "smelter_slag" else 1 / R_DEFAULT
            nl, nc, nh = sf(lo * k), sf(c * k), sf(hi * k)
            basis = ("NRPB-W48 Scunthorpe own ratio 3.7/3.9 (slag 1.6 Mt over 3.7 Mt iron = 0.43 t slag per t hot "
                     "metal; BF + BOS slag)" if res == "smelter_slag"
                     else "ratio 0.9 t hot metal per t steel ASSUMED, flagged (the 1.4 t ore and the 0.1-1.5 t "
                          "tailings per t steel are per t BF-BOF steel)")
            nn = notes.replace(HEAD_NOTE_OLD, HEAD_NOTE_NEW).replace("Per t steel: slag 0.41 t/t",
                                                                     "Per t steel: slag 0.41 t/t (0.43 per t hot metal)")
            nn += f" REVISION D76: x {k:.4f} to per t hot metal, {basis}."
            head_new = (nl, nc, nh, (lo, c, hi))
            kind = f"x{k:.4f}"
        else:  # member: head x chain ratio
            ratio = float(m.group(3))
            hl, hc, hh, _ = head_new
            nl, nc, nh = sf(hl * ratio, 4), sf(hc * ratio, 4), sf(hh * ratio, 4)
            nn = notes + " REVISION D76: per t hot metal (head x ratio)."
            kind = f"member r={ratio}"
        r2 = list(r)
        r2[ix["value_low"]], r2[ix["value_central"]], r2[ix["value_high"]] = g(nl), g(nc), g(nh)
        r2[ix["notes"]] = nn
        out_lines.append(to_line(r2))
        changes.append((fid, r[ix["group"]], r[ix["tier"]], res or r[ix["route"]], (lo, c, hi), (nl, nc, nh), kind))
    last = max(int(r[0].split(":")[1]) for r in rows)
    inter, info = intermediate_rows(hdr, last + 1)
    out_lines += inter
    return out_lines, changes, comp, ph_changes, info


# ---------------------------------------------------------------------------------------------
# 3. uranium (OD 2024-25 and AUS 2025)
# ---------------------------------------------------------------------------------------------
REQ_REPORT: list = []


def uranium_lines():
    lines = raw_lines(ROOT / "data/activity/uranium.csv")
    rows = [parse(ln) for ln in lines]
    P = {}
    for r in rows[1:]:
        if r[0] == "u_production" and r[2] == "AUS":
            P[int(r[1])] = tuple(float(x) for x in r[3:6])
    P_old_2025 = P[2025]
    P[2025] = tuple(float(x) for x in AUS_U_2025)
    out = [lines[0]]
    report = []
    sl, sc, sh = ISL_XWL_2020_25
    for ln, r in zip(lines[1:], rows[1:]):
        if r[0] == "u_production" and r[1] == "2025" and r[2] in REQ_2025_KT:
            c = r[2]
            kt = REQ_2025_KT[c]
            tu = kt * 1000 * U3O8_TO_U
            tol = 0.05 if c == "XWL" else 0.03
            lo, hi = tu * (1 - tol), tu * (1 + tol)
            if kt == 0:
                hi = 0.05 * 1000 * U3O8_TO_U  # 0.0 kt rounded: below 0.05 kt U3O8
            r2 = list(r)
            r2[3:6] = [g(lo), g(tu), g(hi)]
            r2[8] = "compiled"
            r2[9] = S_REQ
            r2[10] = (f"D76 Q-F follow-up (2026-12-02). DISR Resources and Energy Quarterly September 2026 Table 8.1 "
                      f"(S0865): 2025 production {kt} kt, read as U3O8 (unit printed only as 'Kt'; FLAGGED) x 0.848 = "
                      f"{tu:,.0f} t U; +-{int(tol * 100)} percent" + (" (high = rounding limit 0.05 kt U3O8)" if kt == 0 else "")
                      + f". Was extrapolated (2024 carried forward: {float(r[3]):g} / {float(r[4]):g} / {float(r[5]):g}).")
            out.append(to_line(r2))
            REQ_REPORT.append((c, tuple(float(x) for x in r[3:6]), (lo, tu, hi)))
            continue
        if r[0] == "u_production" and r[2] == "AUS" and r[1] == "2025":
            r2 = list(r)
            r2[3:6] = [g(v) for v in AUS_U_2025]
            r2[8] = "compiled"
            r2[9] = S_REQ
            r2[10] = ("D76 Q-F (Steve, 2026-12-02). Australia calendar 2025, t U. Central 6,353 t U3O8 mined x 0.848 = "
                      f"{AUS_U_2025[1]:,} t U and high 6,434 t U3O8 = {AUS_U_2025[2]:,} t U (figures supplied by Steve; "
                      "primary publication to be recorded, FLAGGED); low = mean of the fiscal years 2024-25 (5,750 t "
                      "U3O8 = 4,876 t U) and 2025-26 (6,196 t U3O8 = 5,254 t U) of DISR Resources and Energy Quarterly "
                      f"September 2026 Table 8.1 (S0865) = {AUS_U_2025[0]:,} t U. Replaces the 2024 carry-forward "
                      "(4,598 t U, extrapolated).")
            out.append(to_line(r2))
            continue
        if r[0] == "u_production_od" and int(r[1]) in BHP_U:
            y = int(r[1])
            t, sid, where = BHP_U[y]
            c = t * U3O8_TO_U
            lo, hi = c * 0.98, c * 1.02
            pl, pc, ph = P[y]
            cap = (pl * (1 - sh), pc * (1 - sc), ph * (1 - sl))
            vals = [min(lo, cap[0]), min(c, cap[1]), min(hi, cap[2])]
            clipped = [i for i, (v, w) in enumerate(zip(vals, (lo, c, hi))) if v != w]
            note = (f"D74(a); D76. Olympic Dam uranium, t U, BHP fiscal year ending June ascribed to the calendar "
                    f"year. Read: BHP payable uranium {t:,} t ({where}) treated as U3O8 x 0.848 = {c:.1f} t U; "
                    "+-2 percent.")
            if clipped:
                note += (" Low bound capped at the AUS conventional low P_l(1 - s_h) = "
                         f"{cap[0]:.2f} t U (NUCLEAR_SPEC 14.2 rule).")
            if y == 2025:
                note += (f" FY2026 (3,647 t, {BHP_U_FY2026 * U3O8_TO_U:.0f} t U) belongs to calendar 2026, outside the "
                         "1950-2025 window (S0864).")
            r2 = list(r)
            r2[3:6] = [g(v) for v in vals]
            r2[8] = "compiled"
            r2[9] = f"S0407;{sid}" if sid == S_BHP25 else f"S0407;{S_BHP25};{sid}"
            r2[10] = note
            out.append(to_line(r2))
            report.append((y, tuple(float(x) for x in r[3:6]), tuple(vals), cap, clipped))
        else:
            out.append(ln)
    return out, report, P_old_2025


# ---------------------------------------------------------------------------------------------
# 4. wind_solar_shares.csv: steel series, intermediate class share, porphyry rebalanced
# ---------------------------------------------------------------------------------------------
def shares_lines(hm_rows, prod, od_new):
    sl = raw_lines(ROOT / "data/activity/wind_solar_shares.csv")
    bf_old, b_old = {}, {}
    out, it = [sl[0]], iter(hm_rows)
    inter_share = {}
    for y in range(1950, 2026):
        tot = sum(inter_tonnes(y).values()) * 1e3
        inter_share[y] = tot / prod[("prod_copper", "XWL", y)]
    od_old = {y: prod.get(("prod_copper_od", "AUS", y), 0.0) for y in range(1950, 2026)}
    for ln in sl[1:]:
        r = parse(ln)
        if r[0] == "steel_bf_route_share":
            bf_old[int(r[1])] = float(r[4])
            out.append(to_line(next(it)))
        elif r[0] == "cu_class_share_porphyry_stratiform":
            y = int(r[1])
            w = prod[("prod_copper", "XWL", y)]
            b = float(r[4])
            b_old[y] = b
            nb = b - inter_share[y] - (od_new.get(y, od_old[y]) - od_old[y]) / w
            r2 = list(r)
            r2[3:6] = [g(nb)] * 3
            r2[10] = r[10].replace("B = 1 - A - OD - C.", "B = 1 - A - OD - C - I (D76: I = iocg_intermediate_u; "
                                                          "OD own-ore copper 2024-25).")
            assert r2[10] != r[10], y
            out.append(to_line(r2))
        elif r[0] == "cu_class_share_cu_co_stratiform":
            out.append(ln)
            y = int(r[1])
            v = inter_share[y]
            t = inter_tonnes(y)
            what = ", ".join(f"{m} {t[m]:g}" for m in INTER if m in t) or "none"
            out.append(to_line(["cu_class_share_iocg_intermediate_u", str(y), "XWL", g(v), g(v), g(v), "1", "false",
                                "modelled", f"S0826;{S_HV}",
                                "D76 copper class share of world mined copper (XWL denominators): class I "
                                "iocg_intermediate_u = (Salobo + Sossego + Ernest Henry + Lumwana copper) / prod_copper "
                                f"XWL. Members this year, kt Cu: {what} (company-level output recollections [A], "
                                "+-20 percent; replace from Vale, Evolution/Glencore and Barrick reports). Not a "
                                "placeholder; exact scalar."]))
        else:
            out.append(ln)
    return out, bf_old, b_old, inter_share


# ---------------------------------------------------------------------------------------------
# impact on the committed stream outputs (multiplicative per bound, steel only)
# ---------------------------------------------------------------------------------------------
def stream_rows(name):
    with gzip.open(ROOT / f"data/streams/{name}.csv.gz", "rt", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def impact(changes, h_new, bf_old):
    fmap = {fid: (o, n) for fid, _, _, _, o, n, _ in changes}
    rows = stream_rows("wind_solar")
    out = {}
    for y in (2010, 2020, 2024):
        tot = [0.0, 0.0, 0.0]
        st_old = [0.0, 0.0, 0.0]
        st_new = [0.0, 0.0, 0.0]
        by = defaultdict(lambda: [0.0, 0.0])
        for r in rows:
            if int(r["year"]) != y or r["allocation_variant"] != "default":
                continue
            v = [float(r["value_low"]), float(r["value_central"]), float(r["value_high"])]
            for i in range(3):
                tot[i] += v[i]
            if r["product"] == "steel":
                o, n = fmap[r["factor_ids"]]
                k = h_new[y] / bf_old[y]
                nv = [v[i] * k * (n[i] / o[i] if o[i] else 0) for i in range(3)]
                for i in range(3):
                    st_old[i] += v[i]
                    st_new[i] += nv[i]
                key = (r["tier"], r["residue_type"] or r["route"])
                by[key][0] += v[1]
                by[key][1] += nv[1]
        out[y] = (tot, st_old, st_new, dict(by))
    return out


# ---------------------------------------------------------------------------------------------
# weighted copper tailings factor (S5, before D6) and Tier 2 T&D copper
# ---------------------------------------------------------------------------------------------
def s5_factor(reg_lines, ore, region, y):
    hdr = parse(reg_lines[0])
    ix = {k: i for i, k in enumerate(hdr)}
    v = [0.0, 0.0, 0.0]
    for ln in reg_lines[1:]:
        r = parse(ln)
        if (r[ix["commodity"]] == "copper" and r[ix["ore_type"]] == ore and r[ix["region"]] == region
                and r[ix["group"]] in S5_GROUPS and r[ix["residue_type"]] == "metal_tailings"
                and int(r[ix["year_from"]]) <= y <= int(r[ix["year_to"]])):
            for i, k in enumerate(("value_low", "value_central", "value_high")):
                v[i] += float(r[ix[k]])
    return v


def shares_from(lines, y):
    d = {}
    for ln in lines[1:]:
        r = parse(ln)
        if r[0].startswith("cu_class_share_") and int(r[1]) == y:
            d[r[0][len("cu_class_share_"):]] = float(r[4])
    return d


def weighted(reg_lines, share_lines, od_t, world, y):
    s = shares_from(share_lines, y)
    s["iocg_olympic_dam"] = od_t / world
    region = {"porphyry_stratiform": "XWL", "iocg_high_u": "AUS", "cu_co_stratiform": "COD",
              "iocg_olympic_dam": "AUS", "iocg_intermediate_u": "XWL"}
    F = [0.0, 0.0, 0.0]
    parts = {}
    for o, sh in s.items():
        f = s5_factor(reg_lines, o, region[o], y)
        parts[o] = (sh, f[1], sh * f[1])
        for i in range(3):
            F[i] += sh * f[i]
    return F, parts, sum(s.values())


def build_vocab():
    v = json.loads((ROOT / "data/reference/vocab.json").read_text(encoding="utf-8"))
    cu = v["ore_types"]["copper"]
    if "iocg_intermediate_u" not in cu:
        cu.insert(cu.index("iocg_high_u") + 1, "iocg_intermediate_u")
    return json.dumps(v, indent=1, ensure_ascii=False) + "\n"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    prod_new = production_rows()
    prod, src = load_prod(prod_new)
    od_new = {y: (OD_CU[y][0] - OD_CU[y][1]) * 1e3 for y in OD_CU}

    # commodity_production.csv: prod_copper_od 2024-25 replaced in place (Q-E); new rows appended.
    pl = raw_lines(ROOT / "data/activity/commodity_production.csv")
    existing = {tuple(parse(ln)[:3]) for ln in pl[1:]}
    add = [r for r in prod_new if (r[0], r[1], r[2]) not in existing]
    dup = [r[:3] for r in prod_new if (r[0], r[1], r[2]) in existing]
    pout = [pl[0]]
    for ln in pl[1:]:
        r = parse(ln)
        if r[0] == "prod_copper_od" and int(r[1]) in OD_CU:
            pout.append(to_line(od_copper_row(r)))
        else:
            pout.append(ln)
    (OUT / "data/activity").mkdir(parents=True, exist_ok=True)
    (OUT / "data/activity/commodity_production.csv").write_text("".join(pout + [to_line(r) for r in add]),
                                                                  encoding="utf-8")

    hm_rows, h = hot_metal_rows(prod, src)
    shl, bf_old, b_old, inter_share = shares_lines(hm_rows, prod, od_new)
    (OUT / "data/activity/wind_solar_shares.csv").write_text("".join(shl), encoding="utf-8")

    fl, changes, comp, ph_changes, inter_info = factor_rows()
    (OUT / "data/reference").mkdir(parents=True, exist_ok=True)
    (OUT / "data/reference/commodity_factors.csv").write_text("".join(fl), encoding="utf-8")
    (OUT / "data/reference/vocab.json").write_text(build_vocab(), encoding="utf-8")

    fil = raw_lines(ROOT / "data/reference/commodity_fuel_inputs.csv")
    fout = [fil[0]]
    for ln in fil[1:]:
        r = parse(ln)
        if r[0] == "steel" and r[1] == "coal":
            r[6:9] = [g(sf(float(x) / R_DEFAULT)) for x in r[6:9]]
            r[12] = ("Coking coal and PCI as coal, per t hot metal (blast-furnace iron; D76: the 0.6/0.8/1.0 t per t "
                     "BF-BOF crude steel of WSA / 0.9 t hot metal per t steel, ASSUMED ratio, flagged). Was draft "
                     "embedded_fuel rows steel U238+/Th232 (D74(d)). Reference only, lifecycle view (D22).")
            ln = to_line(r)
        fout.append(ln)
    (OUT / "data/reference/commodity_fuel_inputs.csv").write_text("".join(fout), encoding="utf-8")

    ul, ureport, P_old_2025 = uranium_lines()
    (OUT / "data/activity/uranium.csv").write_text("".join(ul), encoding="utf-8")

    srcl = raw_lines(ROOT / "data/sources.csv")
    have = {ln.split(",", 1)[0] for ln in srcl}
    clash = [s[0] for s in NEW_SOURCES if s[0] in have]
    if clash:
        raise SystemExit(f"source id clash: {clash}")
    sout = []
    for ln in srcl:
        if ln.startswith("S0458,"):
            r = parse(ln)
            r[-1] = r[-1] + S0458_NOTE
            ln = to_line(r)
        sout.append(ln)
    (OUT / "data/sources.csv").write_text("".join(sout + [to_line(s) for s in NEW_SOURCES]), encoding="utf-8")

    # ---- report ----
    print(f"production rows added: {len(add)}; skipped as existing: {dup}")
    print("prod_copper_od new (t):", od_new, "| FY2026 own ore (kt):", round(OD_CU_FY2026[0] - OD_CU_FY2026[1], 1))
    print("h (XWL):", {y: round(h[y], 4) for y in (1950, 1970, 1982, 1990, 2000, 2010, 2020, 2024, 2025)})
    print("h/bf_old:", {y: round(h[y] / bf_old[y], 3) for y in (1982, 1990, 2010, 2020, 2024, 2025)})
    print("components:", {k: round(v, 1) for k, v in comp.items()})
    for fid, grp, tier, rr, o, n, kind in changes:
        print(f"  {fid} {grp:7s} {tier:10s} {rr:24s} {o} -> {n}  [{kind}]  ratio c {n[1] / o[1]:.3f}")
    imp = impact(changes, h, bf_old)
    for y, (tot, so, sn, by) in imp.items():
        print(f"{y}: stream total default (l/c/h) {[f'{x:.3e}' for x in tot]}; ST old {[f'{x:.3e}' for x in so]} "
              f"-> new {[f'{x:.3e}' for x in sn]}; ST share of stream {so[1] / tot[1]:.3%} -> "
              f"{sn[1] / (tot[1] - so[1] + sn[1]):.3%}; stream change (steel only) {(sn[1] - so[1]) / tot[1]:+.3%}")
        for k, (a, b) in sorted(by.items()):
            print(f"     {k}: {a:.3e} -> {b:.3e} ({b / a - 1:+.1%})")
    t99 = prod[("prod_steel", "GBR", 1999)]
    h_gbr = prod[("prod_pig_iron", "GBR", 1999)] / t99
    h_gbr_ssy = SSY_GBR_PIG[1999] / SSY_GBR_STEEL_1999
    f = {fid: n for fid, _, _, _, _, n, _ in changes}
    fo = {fid: o for fid, _, _, _, o, _, _ in changes}
    for lab, hh in (("GBR (repo prod_pig_iron/prod_steel)", h_gbr), ("GBR (SSY 2005 only)", h_gbr_ssy),
                    ("world 1999", h[1999])):
        pb = t99 * hh * f["commodity:0031"][1]
        po = t99 * hh * f["commodity:0032"][1]
        print(f"B2 {lab}: h={hh:.4f} HM={t99 * hh / 1e6:.3f} Mt; Pb {pb:.3e} ({pb / 2.1e10:.2f}); "
              f"Po {po:.3e} ({po / 1.35e11:.2f}); Pb range {t99 * hh * f['commodity:0031'][0]:.2e}-"
              f"{t99 * hh * f['commodity:0031'][2]:.2e}; Po range {t99 * hh * f['commodity:0032'][0]:.2e}-"
              f"{t99 * hh * f['commodity:0032'][2]:.2e}")
    print(f"B2 old: Pb {t99 * bf_old[1999] * fo['commodity:0031'][1]:.3e} Po {t99 * bf_old[1999] * fo['commodity:0032'][1]:.3e}")
    print(f"u_production AUS 2025: {P_old_2025} -> {AUS_U_2025}")
    for cc, o, n in REQ_REPORT:
        print(f"u_production {cc} 2025: {tuple(round(x) for x in o)} -> {tuple(round(x) for x in n)}")
    u25 = {}
    for ln in ul[1:]:
        r = parse(ln)
        if r[0] == "u_production" and r[1] == "2025":
            u25[r[2]] = float(r[4])
    listed = sum(v for k, v in u25.items() if k != "XWL")
    print(f"2025 XWL {u25['XWL']:.0f}, listed countries {listed:.0f}, rest of world {u25['XWL'] - listed:.0f} t U")
    for y, old, new, cap, clipped in ureport:
        print(f"u_production_od {y}: old {old} -> new {tuple(round(v, 2) for v in new)}; cap {tuple(round(v, 2) for v in cap)}; clipped idx {clipped}; remainder central {cap[1] - new[1]:.1f}")
    # copper
    for fid, y0, grp, o, n in ph_changes:
        if grp == "U238+":
            print(f"PH/CP {fid} {y0}: {tuple(f'{x:.4g}' for x in o)} -> {tuple(f'{x:.4g}' for x in n)}")
    for y0, y1, w, u, th in inter_info:
        print(f"iocg_intermediate_u {y0}-{y1}: weights {{{', '.join(f'{m}: {v:.3f}' for m, v in w.items())}}}; "
              f"U-series head {tuple(f'{x:.3g}' for x in u)}; Th232 {tuple(f'{x:.3g}' for x in th)}; "
              f"S5 {tuple(f'{4 * u[k] + th[k]:.3g}' for k in range(3))}")
    print("class I share:", {y: round(inter_share[y], 5) for y in (1997, 2004, 2008, 2010, 2012, 2020, 2024, 2025)})
    print("class B share old -> new:", {y: (round(b_old[y], 6), round(b_old[y] - inter_share[y] - (od_new.get(y, prod.get(('prod_copper_od', 'AUS', y), 0)) - prod.get(('prod_copper_od', 'AUS', y), 0)) / prod[('prod_copper', 'XWL', y)], 6)) for y in (2010, 2020, 2024, 2025)})
    reg_old = raw_lines(ROOT / "data/reference/commodity_factors.csv")
    sh_old = raw_lines(ROOT / "data/activity/wind_solar_shares.csv")
    for y in (2010, 2020, 2024):
        world = prod[("prod_copper", "XWL", y)]
        od_o = prod.get(("prod_copper_od", "AUS", y), 0.0)
        Fo, po_, so = weighted(reg_old, sh_old, od_o, world, y)
        Fn, pn_, sn_ = weighted(fl, shl, od_new.get(y, od_o), world, y)
        print(f"weighted S5 copper factor {y}: old {tuple(f'{x:.3g}' for x in Fo)} (shares sum {so:.6f}) -> new "
              f"{tuple(f'{x:.3g}' for x in Fn)} (sum {sn_:.6f}); central x{Fn[1] / Fo[1]:.3f}")
        for o in sorted(pn_):
            a = po_.get(o, (0, 0, 0))
            print(f"     {o:22s} share {a[0]:.5f} -> {pn_[o][0]:.5f}; F_c {a[1]:.3g} -> {pn_[o][1]:.3g}; "
                  f"contribution {a[2]:.3g} -> {pn_[o][2]:.3g} ({pn_[o][2] / Fn[1]:.1%})")
        if y == 2024:
            for lab, F in (("old (data)", Fo), ("new", Fn), ("copper_classes.md 4.3", (2.6e7, 4.84e7, 2.0e8))):
                print(f"Tier 2 T&D copper 2024 {lab}: central 3.0 Mt x F x 0.85 = {3.0e6 * F[1] * 0.85:.3g}; "
                      f"low 2.0 Mt x F_l x 0.70 = {2.0e6 * F[0] * 0.70:.3g}; high 4.5 Mt x F_h = {4.5e6 * F[2]:.3g}; "
                      f"BESS 0.1075 Mt x F x 0.85 = {0.1075e6 * F[1] * 0.85:.3g}")


if __name__ == "__main__":
    main()
