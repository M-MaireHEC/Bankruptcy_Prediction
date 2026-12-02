#Cleaner of the raw files
from IMPORTS import *
from CONFIG import NON_NEGATIVE_ASSETS, DATES_COL, PARQUET_DIR, PARQUET_NAMES, DELIST_CODES, MAX_GAP_MONTHS, HORIZONS, LAG_MONTH, QUARTERS, JOIN_LIST
from Support_Files.Resources.CONFIG import CLEAN_DATA_DIR
from Tools import Join_Fill_Left
from STANDARD_NAMES import STANDARD_NAMES
from RATIOS import Compute_Ratios, RATIOS

#Rename the columns to said standard
def Standard_Rename(df:pl.DataFrame,standard_names:dict[str:str] = STANDARD_NAMES) -> pl.DataFrame:
    cols = df.columns
    rename_dict = {}
    for col in cols:
        if col.upper() in standard_names:
            rename_dict[col] = standard_names[col.upper()] #OLD NAME : NEW NAME
    df = df.rename(mapping=rename_dict,strict=True)
    return df


#Change Value to null for negative assets
def Correct_Negative(df:pl.DataFrame, non_negative:list = NON_NEGATIVE_ASSETS):
    value_cols = df.columns
    df = df.with_columns([pl.when(pl.col(c) < 0).then(None).otherwise(pl.col(c)).alias(c) for c in non_negative if c in value_cols])
    return df

#remove columns that are fully empty
def Remove_full_empty_cols(df:pl.DataFrame) -> pl.DataFrame:
    return df[[s.name for s in df if not (s.null_count() == df.height)]]

#Ensure the Date Column is a pl.Date
def Cast_Date(df:pl.DataFrame) -> pl.DataFrame:
    df = df.with_columns([pl.col(c).str.to_date("%Y-%m-%d") for c in DATES_COL if c in df.columns])
    return df
#Pre Cleaning the DataFrame
def Pre_clean(name:str) -> pl.DataFrame:
    df = pl.read_parquet(PARQUET_DIR/PARQUET_NAMES[name])
    df = Standard_Rename(df=df,standard_names=STANDARD_NAMES)
    df = Correct_Negative(df=df,non_negative=NON_NEGATIVE_ASSETS)
    df = Cast_Date(df=df)
    df = Remove_full_empty_cols(df=df)
    df = Redating_All(df = df)
    return df

#One row per GVKEY with the deletion reason (all codes) and the deletion date
def Delist_Code_Decryption(df:pl.DataFrame) -> pl.DataFrame:
    #Keep only "GVKEY", "DELETION_REASON", "DELETION_DATE"
    df = df["GVKEY","DELETION_REASON","DELETION_DATE"]
    #Keep only Deletion_Reason exists
    df = df.drop_nulls(pl.col("DELETION_REASON"))
    #Add the reason
    df = df.with_columns(pl.col("DELETION_REASON").replace_strict(DELIST_CODES,default= None, return_dtype=pl.String).alias("DEL_REASON"))
    #Deletion is a company fact (constant per GVKEY): one row per company
    df = df.unique(subset="GVKEY", keep="first")
    return df

#Reorder the entries per GVKEY first then by DATE
def Order_GVKEY_DATE(df:pl.DataFrame) -> pl.DataFrame:
    df = df.sort("GVKEY","DATE",descending=False)
    return df

#One row per GVKEY with the exit timing
#LAST_TRADE: last month with a price | EXIT_DATE: first month without trading
#EXIT_TIMING_OK: the deletion date is at most max_gap months after the last trade (otherwise the stop may be a data gap)
def Exit_Events(ret_df:pl.DataFrame, delist_df:pl.DataFrame, max_gap:int = MAX_GAP_MONTHS) -> pl.DataFrame:
    last_trade = (ret_df.filter(pl.col("PRICE_CLOSE_M").is_not_null())
                  .group_by("GVKEY").agg(pl.col("DATE").max().alias("LAST_TRADE")))
    df = last_trade.join(delist_df, on="GVKEY", how="full", coalesce=True)
    df = df.with_columns(
        pl.col("LAST_TRADE").dt.offset_by("1mo").dt.month_end().alias("EXIT_DATE"),
        pl.col("DELETION_DATE").is_between(pl.col("LAST_TRADE"), pl.col("LAST_TRADE").dt.offset_by(f"{max_gap}mo").dt.month_end())
          .fill_null(False).alias("EXIT_TIMING_OK"))
    return df

#Add one label per horizon: EXIT_<h>M = deletion reason if the firm stops trading within h months after DATE
#null = no exit within h | "UNKNOWN" = the firm is delisted but its timing can't be trusted, so the label is unknown (exclude from training)
#EXIT_FLAG = deletion reason on the firm's last row only | EXIT_LAG_M = months from that row to the exit
def Add_Exit_Labels(df:pl.DataFrame, events_df:pl.DataFrame, horizons:list = HORIZONS) -> pl.DataFrame:
    #Company-level join: GVKEY only, no DATE
    df = df.join(events_df, on="GVKEY", how="left")
    #Keep the firm in the universe until its last trade
    df = df.filter(pl.col("LAST_TRADE").is_null() | (pl.col("DATE") <= pl.col("LAST_TRADE")))
    delisted = pl.col("DEL_REASON").is_not_null()
    timing_ok = pl.col("EXIT_TIMING_OK").fill_null(False)
    labels = []
    for h in horizons:
        #month_end after the offset: e.g. 30 Sep + 3mo = 30 Dec, which would miss an exit on 31 Dec
        in_window = (pl.col("EXIT_DATE") > pl.col("DATE")) & (pl.col("EXIT_DATE") <= pl.col("DATE").dt.offset_by(f"{h}mo").dt.month_end())
        labels.append(pl.when(delisted & timing_ok & in_window).then(pl.col("DEL_REASON"))
                        .when(delisted & ~timing_ok & in_window.fill_null(True)).then(pl.lit("UNKNOWN"))
                        .otherwise(None).alias(f"EXIT_{h}M"))
    #Event flag only on the firm's last row before it stops trading (reason, or "UNKNOWN" if the timing can't be trusted)
    is_last = pl.col("DATE") == pl.col("DATE").max().over("GVKEY")
    labels.append(pl.when(delisted & is_last & timing_ok).then(pl.col("DEL_REASON"))
                    .when(delisted & is_last & ~timing_ok).then(pl.lit("UNKNOWN"))
                    .otherwise(None).alias("EXIT_FLAG"))
    #Months between that last row and the exit (how far ahead the last information is)
    months = lambda c: pl.col(c).dt.year().cast(pl.Int32) * 12 + pl.col(c).dt.month().cast(pl.Int32)
    labels.append(pl.when(delisted & is_last & timing_ok).then(months("EXIT_DATE") - months("DATE"))
                    .otherwise(None).alias("EXIT_LAG_M"))
    df = df.with_columns(labels)
    #Drop the future information so it can't leak into the features
    df = df.drop("DELETION_REASON", "DEL_REASON", "DELETION_DATE", "LAST_TRADE", "EXIT_DATE", "EXIT_TIMING_OK")
    return df

#Apply the lag recommended by Fama-French on availability of information
#Works by applying lag then convert to a bucket of quarters to then revert back to the end date of quarter. It pulls all dates to a similar lagged date
def Redating_Quarterlies(df:pl.DataFrame) -> pl.DataFrame:
    #Getting the month of the Date adding first the lag
    df = df.with_columns((pl.col("DATE").dt.offset_by(f"{LAG_MONTH}mo")).dt.month().alias("MONTH"))
    #Getting year
    df = df.with_columns((pl.col("DATE").dt.offset_by(f"{LAG_MONTH}mo")).dt.year().alias("YEAR"))
    #Apply what quarter it belongs to
    expr = None
    for q, b in QUARTERS.items():
        cond = pl.col("MONTH").is_between(b["start"], b["end"], closed="both")
        expr = pl.when(cond).then(pl.lit(b["end"])) if expr is None else expr.when(cond).then(pl.lit(b["end"]))
    df = df.with_columns(expr.otherwise(None).alias("QUARTER"))
    #Construct Date
    df = df.rename({"DATE": "DATADATE"})
    df = df.with_columns(pl.date(year=pl.col("YEAR"),month=pl.col("QUARTER"),day=1).dt.month_end().alias("NEW_DATE"))
    #Remove duplicates
    df = (df.sort("GVKEY", "NEW_DATE", "DATADATE", "FISCAL_YEAR")
        .unique(subset=["GVKEY", "NEW_DATE"], keep="last", maintain_order=True)
        .rename({"NEW_DATE": "DATE"}))
    #Remove MONTH, YEAR, QUARTER
    df = df.drop("YEAR","MONTH","QUARTER")

    return df

#Put Month end to the Date to make all consistent
def Redating_All(df:pl.DataFrame) -> pl.DataFrame:
    df = df.with_columns([pl.col(c).dt.month_end() for c in DATES_COL if c in df.columns])
    return df


#Financials DataFrame with RET and Delistings
def build(horizons:list = HORIZONS, max_gap:int = MAX_GAP_MONTHS) -> pl.DataFrame:
    #Get quarterlies
    Quarterly_df = Pre_clean("Quarterly")
    Quarterly_df = Redating_Quarterlies(Quarterly_df)

    #Get Link table
    Link_DF = Pre_clean("Link Table")
    Delist_DF = Delist_Code_Decryption(Link_DF)

    #Get Returns columns
    RET_DF = Pre_clean("Returns")

    #Exit timing per GVKEY (all deletion reasons)
    Events_DF = Exit_Events(ret_df=RET_DF, delist_df=Delist_DF, max_gap=max_gap)

    result = Join_Fill_Left(left=Quarterly_df,right=RET_DF, on=JOIN_LIST)

    #Forward-fill per GVKEY (sorted first: the join does not keep the order)
    result = Order_GVKEY_DATE(df=result)
    result = result.with_columns(pl.all().exclude("GVKEY").forward_fill().over("GVKEY"))

    #Compute Ratios
    result = Compute_Ratios(df=result)


    #Labels last, so they are never forward-filled
    result = Add_Exit_Labels(df=result, events_df=Events_DF, horizons=horizons)

    #save into parquet file
    result.write_parquet(CLEAN_DATA_DIR/f"master_{MAX_GAP_MONTHS}.parquet")

    return result


if __name__ == "__main__":


    df = build()

    print(df.columns)
    print(df[RATIOS])
    for a in RATIOS:
        print(a)
        print(df[a].null_count()/len(df[a])*100)
        print(df[a].null_count())
        print(df[a].describe())



