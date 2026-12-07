#Cleaner of the raw files
from IMPORTS import *
from CONFIG import NON_NEGATIVE_ASSETS, DATES_COL, PARQUET_DIR, PARQUET_NAMES, DELIST_CODES, MAX_GAP_MONTHS, HORIZONS, LAG_MONTH, QUARTERS, JOIN_LIST
from CONFIG import CLEAN_DATA_DIR, CRSP_DELIST_CODES, CRSP_DELIST_ACTIONS, CRSP_PRIORITY_REASONS, DISTRESS_PRIORITY, CRSP_SEVERITY, LINK_PRIMARY, LINK_TYPES, EXIT_FLAGS, MARKER_TOLERANCE_M, CAPS
from STANDARD_NAMES import STANDARD_NAMES
from RATIOS import Compute_Ratios, RATIOS

def Join_Fill_Left(left: pl.DataFrame, right: pl.DataFrame, on: list = JOIN_LIST, how: str = "left") -> pl.DataFrame:
    common = [c for c in left.columns if c in right.columns and c not in on]
    out = left.join(right, on=on, how=how, suffix="_right")
    return (out
            .with_columns([pl.coalesce(c, f"{c}_right").alias(c) for c in common])
            .drop([f"{c}_right" for c in common]))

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

#One row per GVKEY with the CRSP delisting reason and date
#CRSP is per security (PERMNO): decode each security, map it to its GVKEY through the link table, then keep one event per GVKEY
def CRSP_Delist_Events(link_df:pl.DataFrame) -> pl.DataFrame:
    #Only the needed columns (the CRSP file is large); the delisting info sits on the rows where DelActionType is filled
    crsp = (pl.scan_parquet(PARQUET_DIR/PARQUET_NAMES["CRSP"])
            .select("PERMNO", "SecurityEndDt", "DelActionType", "DelReasonType")
            .filter(pl.col("DelActionType") != "N/A")
            .unique(subset="PERMNO", keep="first")
            .collect())
    #Decode: action/reason first, then the action alone (codes not listed, e.g. GEX, stay null)
    key = pl.col("DelActionType") + "/" + pl.col("DelReasonType")
    crsp = crsp.with_columns(
        pl.coalesce(key.replace_strict(CRSP_DELIST_CODES, default=None, return_dtype=pl.String),
                    pl.col("DelActionType").replace_strict(CRSP_DELIST_ACTIONS, default=None, return_dtype=pl.String)).alias("CRSP_REASON"),
        pl.col("SecurityEndDt").str.to_date("%Y-%m-%d").alias("CRSP_END"))
    crsp = crsp.drop_nulls("CRSP_REASON")
    #Link PERMNO -> GVKEY: primary and researched links, delisting inside the link period (compared by month, "E" = still active)
    links = (link_df.filter(pl.col("PRIMARY_LINK").is_in(LINK_PRIMARY) & pl.col("LINK_TYPE").is_in(LINK_TYPES))
             .select("GVKEY", "LPERMNO",
                     pl.col("LINK_START_DATE").str.to_date("%Y-%m-%d").dt.month_start().alias("LINK_START"),
                     pl.when(pl.col("LINK_END_DATE") == "E").then(None).otherwise(pl.col("LINK_END_DATE"))
                       .str.to_date("%Y-%m-%d").dt.month_end().alias("LINK_END")))
    df = crsp.join(links, left_on="PERMNO", right_on="LPERMNO", how="inner")
    df = df.filter((pl.col("CRSP_END") >= pl.col("LINK_START")) & (pl.col("LINK_END").is_null() | (pl.col("CRSP_END") <= pl.col("LINK_END"))))
    #One event per GVKEY: the firm exits when its last security stops; same date -> most severe reason
    severity = pl.col("CRSP_REASON").replace_strict({r: i for i, r in enumerate(CRSP_SEVERITY)}, default=len(CRSP_SEVERITY), return_dtype=pl.Int32)
    df = (df.with_columns(severity.alias("SEVERITY"))
          .sort(["GVKEY", "CRSP_END", "SEVERITY"], descending=[False, True, False])
          .unique(subset="GVKEY", keep="first")
          .select("GVKEY", "CRSP_REASON", pl.col("CRSP_END").dt.month_end().alias("CRSP_DATE")))
    return df

#Combine Compustat and CRSP events: one row per GVKEY with DEL_REASON, DEL_SOURCE, COMP_DATE and CRSP_DATE
#Conflict rule: a distress reason (DISTRESS_PRIORITY order) wins from either source; otherwise CRSP wins for CRSP_PRIORITY_REASONS; otherwise Compustat
#Both dates are kept (COMP_DATE, CRSP_DATE): Exit_Events checks the timing against either one
#DEL_SOURCE (source of the reason): BOTH (agree) | COMPUSTAT | CRSP (only one source) | CONFLICT_CRSP / CONFLICT_COMPUSTAT (who won)
def Merge_Delist_Events(compustat_df:pl.DataFrame, crsp_df:pl.DataFrame) -> pl.DataFrame:
    df = (compustat_df.select("GVKEY", pl.col("DEL_REASON").alias("COMP_REASON"), pl.col("DELETION_DATE").alias("COMP_DATE"))
          .join(crsp_df, on="GVKEY", how="full", coalesce=True))
    comp, crsp = pl.col("COMP_REASON"), pl.col("CRSP_REASON")
    #Rank of the distress reasons (lower = stronger); every other reason gets the same, weakest rank
    rank = lambda c: c.replace_strict({r: i for i, r in enumerate(DISTRESS_PRIORITY)}, default=len(DISTRESS_PRIORITY), return_dtype=pl.Int32)
    use_crsp = crsp.is_not_null() & (comp.is_null() | (comp == crsp) | (rank(crsp) < rank(comp))
                                     | ((rank(crsp) == rank(comp)) & crsp.is_in(CRSP_PRIORITY_REASONS)))
    source = (pl.when(comp.is_not_null() & crsp.is_not_null() & (comp == crsp)).then(pl.lit("BOTH"))
              .when(crsp.is_null()).then(pl.lit("COMPUSTAT"))
              .when(comp.is_null()).then(pl.lit("CRSP"))
              .when(use_crsp).then(pl.lit("CONFLICT_CRSP"))
              .otherwise(pl.lit("CONFLICT_COMPUSTAT")))
    df = df.with_columns(
        pl.when(use_crsp).then(crsp).otherwise(comp).alias("DEL_REASON"),
        source.alias("DEL_SOURCE"))
    return df.select("GVKEY", "DEL_REASON", "DEL_SOURCE", "COMP_DATE", "CRSP_DATE")

#Print how the two sources agree (to report the label construction)
def Report_Delist_Sources(events_df:pl.DataFrame) -> None:
    print(events_df.group_by("DEL_SOURCE", "DEL_REASON").len().sort("DEL_SOURCE", "len", descending=[False, True]))

#One row per GVKEY and DATE in the monthly security file: a firm with several share classes (SECURITY_ID) has one row per class
#Keep the firm's primary US issue (PRIMARY_ISSUE_US in the link table); if it has no row that month, the priced class with the lowest SECURITY_ID
def Keep_Primary_Issue(ret_df:pl.DataFrame, link_df:pl.DataFrame) -> pl.DataFrame:
    primary = link_df.select("GVKEY", pl.col("PRIMARY_ISSUE_US").alias("PRIMARY_ID")).unique(subset="GVKEY", keep="first")
    df = ret_df.join(primary, on="GVKEY", how="left")
    df = (df.sort(["GVKEY", "DATE",
                   (pl.col("SECURITY_ID") != pl.col("PRIMARY_ID")).fill_null(True),
                   pl.col("PRICE_CLOSE_M").is_null(),
                   "SECURITY_ID"])
            .unique(subset=["GVKEY", "DATE"], keep="first", maintain_order=True)
            .drop("PRIMARY_ID"))
    return df

#Reorder the entries per GVKEY first then by DATE
def Order_GVKEY_DATE(df:pl.DataFrame) -> pl.DataFrame:
    df = df.sort("GVKEY","DATE",descending=False)
    return df

#One row per GVKEY with the exit timing
#LAST_TRADE: last month with a price | EXIT_DATE: first month without trading
#EXIT_TIMING_OK: the exit can be dated, i.e. one of the two deletion dates is close to the last trade (otherwise the stop may be a data gap)
#   Compustat date: at most max_gap months after the last trade
#   CRSP date: within max_gap months on either side (the stock can keep trading OTC for a while after the exchange drops it)
#A CRSP-only event more than max_gap months before the last trade is a security leaving the exchange while the firm keeps trading: not a firm exit, so it is removed
def Exit_Events(ret_df:pl.DataFrame, delist_df:pl.DataFrame, max_gap:int = MAX_GAP_MONTHS) -> pl.DataFrame:
    last_trade = (ret_df.filter(pl.col("PRICE_CLOSE_M").is_not_null())
                  .group_by("GVKEY").agg(pl.col("DATE").max().alias("LAST_TRADE")))
    df = last_trade.join(delist_df, on="GVKEY", how="full", coalesce=True)
    lt = pl.col("LAST_TRADE")
    upper = lt.dt.offset_by(f"{max_gap}mo").dt.month_end()
    lower = lt.dt.offset_by(f"-{max_gap}mo").dt.month_end()
    comp_ok = pl.col("COMP_DATE").is_between(lt, upper).fill_null(False)
    crsp_ok = pl.col("CRSP_DATE").is_between(lower, upper).fill_null(False)
    still_trading = (pl.col("DEL_SOURCE") == "CRSP") & (pl.col("CRSP_DATE") < lower).fill_null(False)
    df = df.with_columns(
        lt.dt.offset_by("1mo").dt.month_end().alias("EXIT_DATE"),
        (comp_ok | crsp_ok).alias("EXIT_TIMING_OK"),
        pl.when(still_trading).then(None).otherwise(pl.col("DEL_REASON")).alias("DEL_REASON"))
    return df

#True on the firm's row h months before the reference date ref (a per-GVKEY date, e.g. the firm's last row)
#If that month has no row, the latest earlier row is used, at most MARKER_TOLERANCE_M months earlier (otherwise no row)
def Row_H_Before(h:int, ref:pl.Expr, tolerance:int = MARKER_TOLERANCE_M) -> pl.Expr:
    target = ref.dt.offset_by(f"-{h}mo").dt.month_end()
    anchor = pl.col("DATE").filter(pl.col("DATE") <= target).max().over("GVKEY")
    close_enough = anchor >= target.dt.offset_by(f"-{tolerance}mo").dt.month_end()
    return ((pl.col("DATE") == anchor) & close_enough).fill_null(False)

#Exit labels, positional: EXIT_<h>M is a marker telling which row to take the data from for horizon h
#   EXIT_FLAG = deletion reason on the firm's last trading row (the event), "UNKNOWN" if the timing can't be trusted
#   EXIT_<h>M = the same value, only on the row h months before that last row (see Row_H_Before); null everywhere else
#   EXIT_LAG_M = months from the last row to the exit (first month without trading)
def Add_Exit_Labels(df:pl.DataFrame, events_df:pl.DataFrame, horizons:list = HORIZONS) -> pl.DataFrame:
    #Company-level join: GVKEY only, no DATE
    df = df.join(events_df, on="GVKEY", how="left")
    #Keep the firm in the universe until its last trade
    df = df.filter(pl.col("LAST_TRADE").is_null() | (pl.col("DATE") <= pl.col("LAST_TRADE")))
    delisted = pl.col("DEL_REASON").is_not_null()
    timing_ok = pl.col("EXIT_TIMING_OK").fill_null(False)
    #Reason of the event (same value for every row of the firm), null if the firm is not delisted
    event = (pl.when(delisted & timing_ok).then(pl.col("DEL_REASON"))
               .when(delisted).then(pl.lit("UNKNOWN"))
               .otherwise(None))
    last = pl.col("DATE").max().over("GVKEY")
    labels = [pl.when(Row_H_Before(h, last)).then(event).otherwise(None).alias(f"EXIT_{h}M") for h in horizons]
    labels.append(pl.when(pl.col("DATE") == last).then(event).otherwise(None).alias("EXIT_FLAG"))
    #Months between that last row and the exit (how far ahead the last information is)
    months = lambda c: pl.col(c).dt.year().cast(pl.Int32) * 12 + pl.col(c).dt.month().cast(pl.Int32)
    labels.append(pl.when(delisted & timing_ok & (pl.col("DATE") == last)).then(months("EXIT_DATE") - months("DATE"))
                    .otherwise(None).alias("EXIT_LAG_M"))
    df = df.with_columns(labels)
    #Drop the future information so it can't leak into the features
    df = df.drop("DEL_SOURCE","DEL_REASON", "COMP_DATE", "CRSP_DATE", "LAST_TRADE", "EXIT_DATE", "EXIT_TIMING_OK")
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

def Define_Market_Cap_Quarterlies(df: pl.DataFrame) -> pl.DataFrame:
    mv = pl.coalesce("MARKET_VALUE_Q", pl.col("PRICE_CLOSE_Q") * pl.col("SHARES_OUTSTANDING_Q"))
    expr = None
    for name, b in CAPS.items():
        cond = mv.is_between(b["LOW"], b["HIGH"], closed="left")
        expr = pl.when(cond).then(pl.lit(b["NUM"])) if expr is None else expr.when(cond).then(pl.lit(b["NUM"]))
    return df.with_columns(expr.otherwise(None).alias("CAP"))


#Financials DataFrame with RET and Delistings
def build(horizons:list = HORIZONS, max_gap:int = MAX_GAP_MONTHS) -> pl.DataFrame:
    #Get quarterlies
    Quarterly_df = Pre_clean("Quarterly")
    Quarterly_df = Redating_Quarterlies(Quarterly_df)
    Quarterly_df = Define_Market_Cap_Quarterlies(Quarterly_df)

    #Get Link table
    Link_DF = Pre_clean("Link Table")
    #Delisting events: Compustat (DLRSN) and CRSP (delisting action/reason) combined per GVKEY
    Delist_DF = Merge_Delist_Events(compustat_df=Delist_Code_Decryption(Link_DF), crsp_df=CRSP_Delist_Events(Link_DF))
    Report_Delist_Sources(Delist_DF)

    #Get Returns columns
    RET_DF = Pre_clean("Returns")
    #One share class per firm-month (otherwise firms with several classes appear twice)
    RET_DF = Keep_Primary_Issue(ret_df=RET_DF, link_df=Link_DF)

    #Exit timing per GVKEY (all deletion reasons)
    Events_DF = Exit_Events(ret_df=RET_DF, delist_df=Delist_DF, max_gap=max_gap)

    result = Join_Fill_Left(left=Quarterly_df,right=RET_DF, on=JOIN_LIST)

    #Forward-fill per GVKEY (sorted first: the join does not keep the order)
    result = Order_GVKEY_DATE(df=result)
    result = result.with_columns(pl.all().exclude("GVKEY","^EXIT_.*$").forward_fill().over("GVKEY"))

    #Compute Ratios
    result = Compute_Ratios(df=result)


    #Labels last, so they are never forward-filled
    result = Add_Exit_Labels(df=result, events_df=Events_DF, horizons=horizons)

    #save into parquet file
    result.write_parquet(CLEAN_DATA_DIR/f"master_{max_gap}.parquet")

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


    df2 = Pre_clean("CRSP")
    print(df2.columns)


