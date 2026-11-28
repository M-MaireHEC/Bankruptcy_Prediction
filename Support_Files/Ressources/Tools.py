#Common functions to be called in other files

from CONFIG import *

#Create a LazyFrame of the master.parquet
def Lazy_read()-> pl.lazyframe.frame.LazyFrame:
    lr = pl.scan_parquet(CLEAN_DATA_DIR/"master.parquet")
    return lr


if __name__ == "__main__":
    print(Lazy_read())
    print(Lazy_read().select("DATE", "PERMNO").collect())