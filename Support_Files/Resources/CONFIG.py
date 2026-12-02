#Config file for all sharable variables
from IMPORTS import *

#File paths
PROJECT_ROOT:Final = pathlib.Path(__file__).parent.parent.parent
SUPPORT_FILES:Final = PROJECT_ROOT / "Support_Files"
DATA_DIR:Final = SUPPORT_FILES / "Data"
CLEAN_DATA_DIR:Final = DATA_DIR / "Cleaned Data"
RAW_DATA_DIR:Final = DATA_DIR / "Raw Data"
RESOURCES_DIR:Final = SUPPORT_FILES/ "Resources"
PARQUET_DIR:Final = RAW_DATA_DIR/ "Parquet"
RESULTS:Final = SUPPORT_FILES/ "Results"
VISUALIZATIONS:Final = RESULTS/ "Visualizations"
HTML_DIR = VISUALIZATIONS / "HTML"
SVG_DIR = VISUALIZATIONS / "SVG"
PNG_DIR = VISUALIZATIONS / "PNG"

#Lag before the monthly data is available
LAG_MONTH:Final = 3

#Join list
JOIN_LIST:Final = ["GVKEY","DATE"]

#Prediction horizons (months) for the exit labels EXIT_<h>M
HORIZONS:Final = [3, 6, 9,12, 15, 18, 21, 24]
#Max months between the last trade and the deletion date to trust the exit timing
MAX_GAP_MONTHS:Final = 12

file_paths = [PROJECT_ROOT, SUPPORT_FILES, DATA_DIR, CLEAN_DATA_DIR,RAW_DATA_DIR, RESOURCES_DIR, PARQUET_DIR,RESULTS,VISUALIZATIONS,HTML_DIR,SVG_DIR,PNG_DIR]
#ensure the Data path is reachable in any case
def dir_make():
    for path in file_paths:
        path.mkdir(parents=True, exist_ok=True)


dir_make()

PARQUET_NAMES:Final = {
    "Balance Sheet": "Balance_Sheet.parquet",
    "Cash Flow": "Cash_Flow.parquet",
    "CRSP" : "CRSP_STOCKS.parquet",
    "Fama": "Fama_French_Data.parquet",
    "Industry Rations": "FINANCIAL_RATIOS.parquet",
    "Income Statement": "INCOME_STATEMENTS.parquet",
    "Link Table": "LINK_TABLE.parquet",
    "Quarterly": "quarterly_financials.parquet",
    "Short Interest": "SHORT_INTEREST.parquet",
    "Returns": "stock_prices.parquet",
    "Yields": "T10Y2Y",
    "Info":"INFO.parquet",

}

QUARTERS:Final = {
    "Q1": {
            "start": 1,
            "end": 3,
        },
        "Q2": {
            "start": 4,
            "end": 6
        },
        "Q3": {
            "start": 7,
            "end": 9
        },
        "Q4": {
            "start": 10,
            "end": 12
        }
    }



#Adapted from code lists
DELIST_CODES:Final = {
    1: "ACQUISITION",
    2: "BANKRUPTCY",
    3: "LIQUIDATION",
    4: "ACQUIRER",
    5: "MISSMATCH",
    6: "LBO",
    7: "OTHER",
    8: "OTHER",
    9: "PRIVATE",
    10: "OTHER",
}

#CRSP (CIZ format) delisting codes, keyed "DelActionType/DelReasonType"
#GDR = dropped by the exchange, GLI = liquidation, MER = merger | GEX (moved exchange) is not an exit, so it is left out
CRSP_DELIST_CODES:Final = {
    "GDR/BKPY": "BANKRUPTCY",
    "GDR/INSC": "INSUFFICIENT_CAPITAL",
    "GDR/INSF": "INSUFFICIENT_FLOAT",
    "GDR/LP": "LOW_PRICE",
}
#Fallback on the action alone when the reason is not in CRSP_DELIST_CODES
CRSP_DELIST_ACTIONS:Final = {
    "GLI": "LIQUIDATION",
    "MER": "ACQUISITION",
    "GDR": "OTHER",
}
#Distress reasons win any conflict, in this order, whichever source gives them (bankrupt firms are often also merged or dropped)
DISTRESS_PRIORITY:Final = ["BANKRUPTCY", "LIQUIDATION"]
#Other CRSP reasons that win over Compustat when the two disagree (otherwise Compustat is kept)
CRSP_PRIORITY_REASONS:Final = ["BANKRUPTCY", "LIQUIDATION", "ACQUISITION"]
#Compustat-CRSP links kept: primary links only, researched links only
LINK_PRIMARY:Final = ["P", "C"]
LINK_TYPES:Final = ["LU", "LC"]
#Order to pick one CRSP event when a GVKEY has several securities ending the same month (first = kept)
CRSP_SEVERITY:Final = ["BANKRUPTCY", "LIQUIDATION", "INSUFFICIENT_CAPITAL", "INSUFFICIENT_FLOAT", "LOW_PRICE", "OTHER", "ACQUISITION"]

DATES_COL:Final = ["DATE","DELETION_DATE"]

NON_NEGATIVE_ASSETS:Final = ["ASSETS", "CURRENT_ASSETS", "CASH", "INVENTORY", "RECEIVABLES", "PPE_NET"]

#Hyper-parameters

