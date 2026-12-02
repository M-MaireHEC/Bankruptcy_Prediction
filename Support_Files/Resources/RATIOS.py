from IMPORTS import *

#Compute financial ratios
def Compute_Ratios(df:pl.DataFrame) -> pl.DataFrame:
    df = ROA(df = df)
    df = CURRENT_RATIO(df = df)
    df = SOLVENCY_RATIO(df = df)
    df = ROE(df = df)
    df = ASSETS_TURNOVER(df = df)
    df = INVENTORY_TURNOVER(df = df)
    df = GROSS_MARGIN(df = df)
    df = BVPS(df = df)
    df = EPS(df = df)
    df = DPS(df = df)
    return df

RATIOS:Final = ["ROA","CURRENT_RATIO","SOLVENCY_RATIO","ROE","ASSETS_TURNOVER","INVENTORY_TURNOVER","GROSS_MARGIN","BVPS","EPS","DPS"]

#Compute ROA
def ROA(df:pl.DataFrame) -> pl.DataFrame:
    avg_assets = (pl.col("ASSETS").shift(1).over("GVKEY") + pl.col("ASSETS")) / 2
    return df.with_columns(
        pl.when(avg_assets > 0)
        .then(pl.col("NET_INCOME_Q") / avg_assets)
        .otherwise(None)
        .alias("ROA")
    )

#Compute current ratio
def CURRENT_RATIO(df:pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(
        pl.when(pl.col("CURRENT_LIABILITIES") > 0)
        .then(pl.col("CURRENT_ASSETS") / pl.col("CURRENT_LIABILITIES"))
        .otherwise(None)
        .alias("CURRENT_RATIO")
    )

#Compute solvency ratio
def SOLVENCY_RATIO(df:pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(
        pl.when(pl.col("LIABILITIES") > 0)
        .then((pl.col("NET_INCOME_Q") + pl.col("DEPRECIATION_AMORT_Q")) / pl.col("LIABILITIES"))
        .otherwise(None)
        .alias("SOLVENCY_RATIO")
    )
#Compute ROE
def ROE(df:pl.DataFrame) -> pl.DataFrame:
    avg_equity = (pl.col("COMMON_EQUITY").shift(1).over("GVKEY") + pl.col("COMMON_EQUITY")) / 2
    return df.with_columns(
        pl.when(avg_equity != 0)
        .then(pl.col("NET_INCOME_Q") / avg_equity)
        .otherwise(None)
        .alias("ROE")
    )

#Compute Asset turnover
def ASSETS_TURNOVER(df:pl.DataFrame) -> pl.DataFrame:
    avg_assets = (pl.col("ASSETS").shift(1).over("GVKEY") + pl.col("ASSETS")) / 2
    return df.with_columns(pl.when(avg_assets > 0).then(pl.col("SALES_Q")/avg_assets).otherwise(None).alias("ASSETS_TURNOVER"))

#Compute Inventory Turnover
def INVENTORY_TURNOVER(df:pl.DataFrame) -> pl.DataFrame:
    avg_inv = (pl.col("INVENTORY").shift(1).over("GVKEY")+pl.col("INVENTORY")) / 2
    return df.with_columns(pl.when(avg_inv>0).then(pl.col("COGS_Q")/avg_inv).otherwise(None).alias("INVENTORY_TURNOVER"))

#Gross Margin
def GROSS_MARGIN(df:pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(pl.when(pl.col("REVENUE_Q")>0).then((pl.col("REVENUE_Q")-pl.col("COGS_Q"))/pl.col("REVENUE_Q")).otherwise(None).alias("GROSS_MARGIN"))

#Book Value Price per Share
def BVPS(df:pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(pl.when(pl.col("SHARES_OUTSTANDING_M")>0).then(pl.col("TOTAL_EQUITY")/pl.col("SHARES_OUTSTANDING_M")).otherwise(None).alias("BVPS"))

#Earnings per share
def EPS(df:pl.DataFrame) -> pl.DataFrame:
    avg_common_shares = (pl.col("SHARES_OUTSTANDING_M").shift(1).over("GVKEY") + pl.col("SHARES_OUTSTANDING_M")) / 2
    return df.with_columns(pl.when(avg_common_shares > 0).then((pl.col("NET_INCOME_Q")-pl.col("PREFERRED_DIVIDENDS_YTD"))/avg_common_shares).otherwise(None).alias("EPS"))

#Dividends per Share
def DPS(df:pl.DataFrame) -> pl.DataFrame:
    avg_common_shares = (pl.col("SHARES_OUTSTANDING_M").shift(1).over("GVKEY") + pl.col("SHARES_OUTSTANDING_M")) / 2
    return df.with_columns(pl.when(avg_common_shares>0).then(pl.col("DIVIDENDS_CASH_YTD")/avg_common_shares).otherwise(None).alias("DPS"))