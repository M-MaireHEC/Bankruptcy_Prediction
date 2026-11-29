#Config file for all sharable variables
import pathlib
from typing import Final
import vortex as vx
import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq

#File paths
PROJECT_ROOT:Final = pathlib.Path(__file__).parent.parent.parent
SUPPORT_FILES:Final = PROJECT_ROOT / "Support_Files"
DATA_DIR:Final = SUPPORT_FILES / "Data"
CLEAN_DATA_DIR:Final = DATA_DIR / "Cleaned Data"
RAW_DATA_DIR:Final = DATA_DIR / "Raw Data"
RESOURCES_DIR:Final = SUPPORT_FILES/ "Resources"
PARQUET_DIR:Final = RAW_DATA_DIR/ "Parquet"

#Lag before the monthly data is available
LAG_MONTH:Final = 3

#Join list
JOIN_LIST:Final = ["GVKEY","DATE"]

#Prediction horizons (months) for the exit labels EXIT_<h>M
HORIZONS:Final = [3, 6, 9,12, 15, 18, 21, 24]
#Max months between the last trade and the deletion date to trust the exit timing
MAX_GAP_MONTHS:Final = 12

file_paths = [PROJECT_ROOT, SUPPORT_FILES, DATA_DIR, CLEAN_DATA_DIR,RAW_DATA_DIR, RESOURCES_DIR, PARQUET_DIR]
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
    2: "BRANKRUPTCY",
    3: "LIQUIDATION",
    4: "ACQUIRER",
    5: "MISSMATCH",
    6: "LBO",
    7: "OTHER",
    8: "OTHER",
    9: "PRIVATE",
    10: "OTHER",
}

DATES_COL:Final = ["DATE","DELETION_DATE"]

NON_NEGATIVE_ASSETS:Final = ["ASSETS", "CURRENT_ASSETS", "CASH", "INVENTORY", "RECEIVABLES", "PPE_NET"]

#Hyper-parameters

