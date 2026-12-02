#Common functions to be called in other files

from IMPORTS import *
from CONFIG import CLEAN_DATA_DIR, JOIN_LIST

#Create a LazyFrame of the master.parquet
def Lazy_read()-> pl.lazyframe.frame.LazyFrame:
    lr = pl.scan_parquet(CLEAN_DATA_DIR/"master.parquet")
    return lr

def Join_Fill_Left(left: pl.DataFrame, right: pl.DataFrame, on: list = JOIN_LIST, how: str = "left") -> pl.DataFrame:
    common = [c for c in left.columns if c in right.columns and c not in on]
    out = left.join(right, on=on, how=how, suffix="_right")
    return (out
            .with_columns([pl.coalesce(c, f"{c}_right").alias(c) for c in common])
            .drop([f"{c}_right" for c in common]))


if __name__ == "__main__":
    print(Lazy_read())
    print(Lazy_read().select("DATE", "PERMNO").collect())