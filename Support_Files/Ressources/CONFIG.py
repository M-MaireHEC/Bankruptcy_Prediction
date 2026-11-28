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
RESSOURCES_DIR:Final = SUPPORT_FILES/ "Resources"

file_paths = [PROJECT_ROOT, SUPPORT_FILES, DATA_DIR, CLEAN_DATA_DIR,RAW_DATA_DIR, RESSOURCES_DIR]
#ensure the Data path is reacheable in any case
def dir_make():
    for path in file_paths:
        path.mkdir(parents=True, exist_ok=True)

dir_make()


#Hyper-parameters
