#Common functions to be called in other files

from IMPORTS import *
from CONFIG import CLEAN_DATA_DIR, JOIN_LIST,MAX_GAP_MONTHS
from Data_Cleaner import build


#Create a LazyFrame of the master.parquet
def Lazy_read(max_gap = MAX_GAP_MONTHS)-> pl.lazyframe.frame.LazyFrame:
    if not File_exist(file_name=CLEAN_DATA_DIR/f"master_{max_gap}.parquet"):
        build()
    lr = pl.scan_parquet(CLEAN_DATA_DIR/f"master_{max_gap}.parquet")
    return lr


#checks if file exists.
def File_exist(file_name:pathlib.Path) -> bool:
    return file_name.exists()

if __name__ == "__main__":
    print(Lazy_read())
    print(Lazy_read().select("DATE", "LPERMNO").collect())