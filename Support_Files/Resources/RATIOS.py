from IMPORTS import *
from CONFIG import ADD_MARKET_CAP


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
    df = FILING_GAP(df = df)
    return df

RATIOS = ["ROA","CURRENT_RATIO","SOLVENCY_RATIO","ROE","ASSETS_TURNOVER","INVENTORY_TURNOVER","GROSS_MARGIN","BVPS","EPS","DPS","FILING_GAP"]
RATIOS_PAPER = ["ROA","CURRENT_RATIO","SOLVENCY_RATIO"]
if ADD_MARKET_CAP:
    RATIOS.append("CAP")
    RATIOS_PAPER.append("CAP")

#Lags of every ratio (Data_Cleaner.Shifter): name suffix -> quarterly rows back (the master frame has one row per quarter)
LAGS_Q = {"3M": 1, "6M": 2, "9M": 3, "12M": 4}
LAG_RATIOS = [f"{r}_{name}" for name in LAGS_Q for r in RATIOS]
#Geometric average monthly total return over the past n months (Data_Cleaner.GEOM_RET)
GEOM_WINDOWS_M = (3, 6, 9, 12)
RETURN_FEATURES = [f"GEOM_RET_{n}M" for n in GEOM_WINDOWS_M]
#Ratios + lags + returns: the LAGS feature set
LAGS_FEATURES = RATIOS + LAG_RATIOS + RETURN_FEATURES
#Market variables (Shumway 2001; Campbell, Hilscher & Szilagyi 2008), not lagged; the paper ratios above stay unchanged
#Monthly file (Data_Cleaner.Market_Vars): excess return over the market, return volatility, relative size, capped log price
EXRET_WINDOWS_M = (3, 12)
SIGMA_WINDOW_M = 12
PRICE_CAP = 15
#Quarterly rows (Compute_Market_Ratios): MTA = market value of equity + total liabilities (market value of total assets)
#   MLEV = liabilities / MTA, NIMTA = net income / MTA, CASHMTA = cash and short-term investments / MTA,
#   MB = market value / adjusted book equity, BOOK_LEV = liabilities / total assets
MARKET_FEATURES = (["MLEV", "NIMTA", "CASHMTA", "MB", "BOOK_LEV", "RSIZE", "PRICE_LOG", f"SIGMA_{SIGMA_WINDOW_M}M"]
                   + [f"EXRET_{n}M" for n in EXRET_WINDOWS_M])
#Every feature column carried into the split files (the feature sets pick from these)
MODEL_FEATURES = LAGS_FEATURES + MARKET_FEATURES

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

#Book Value per Share: common equity (CEQQ) / quarterly shares outstanding (CSHOQ), both in millions
#(TOTAL_EQUITY and the monthly share count are too often missing)
def BVPS(df:pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(pl.when(pl.col("SHARES_OUTSTANDING_Q")>0).then(pl.col("COMMON_EQUITY")/pl.col("SHARES_OUTSTANDING_Q")).otherwise(None).alias("BVPS"))

#Earnings per share: Compustat basic EPS excluding extraordinary items (EPSPXQ), quarterly
#(rebuilding it needed PREFERRED_DIVIDENDS_YTD, which is almost always missing)
def EPS(df:pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(pl.col("EPS_BASIC_EXCL_EXTRA_Q").alias("EPS"))

#Months since the firm's previous quarterly row: 3 = on time, more = skipped quarters (late or missing filings)
#The firm's first row has no previous row and gets 3 (rows must be sorted by GVKEY, DATE, as for the averages above)
def FILING_GAP(df:pl.DataFrame) -> pl.DataFrame:
    months = pl.col("DATE").dt.year().cast(pl.Int32) * 12 + pl.col("DATE").dt.month().cast(pl.Int32)
    return df.with_columns((months - months.shift(1).over("GVKEY")).fill_null(3).alias("FILING_GAP"))

#Dividends per share: Compustat dividends per share by ex-date (DVPSXQ), quarterly
#No dividend is already 0 in the data (nulls are 0.1% of the rows), so DPS needs no filling
#(consistent with the quarterly EPS, unlike the year-to-date cash dividends)
def DPS(df:pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(pl.col("DIVIDEND_PER_SHARE_EX_Q").alias("DPS"))

#Market-value ratios on the quarterly rows (Campbell, Hilscher & Szilagyi 2008), from MKT_VALUE_M (Data_Cleaner.Market_Vars)
#MB: book equity adjusted as in CHS, BE + 0.1 x (ME - BE), so tiny book values do not explode the ratio
#An adjusted book equity at or below 0 gives a null MB (CHS set it to $1, which put ~1% of the rows at 1e8 and above and
#survived the 99% winsorising); those firms are still visible through MB_MISSING and BOOK_LEV above 1
def Compute_Market_Ratios(df:pl.DataFrame) -> pl.DataFrame:
    mta = pl.col("MKT_VALUE_M") + pl.col("LIABILITIES")
    be = pl.col("COMMON_EQUITY") + 0.1 * (pl.col("MKT_VALUE_M") - pl.col("COMMON_EQUITY"))
    return df.with_columns(
        pl.when(mta > 0).then(pl.col("LIABILITIES") / mta).otherwise(None).alias("MLEV"),
        pl.when(mta > 0).then(pl.col("NET_INCOME_Q") / mta).otherwise(None).alias("NIMTA"),
        pl.when(mta > 0).then(pl.col("CASH_AND_ST_INVESTMENTS") / mta).otherwise(None).alias("CASHMTA"),
        pl.when((pl.col("MKT_VALUE_M") > 0) & (be > 0)).then(pl.col("MKT_VALUE_M") / be).otherwise(None).alias("MB"),
        pl.when(pl.col("ASSETS") > 0).then(pl.col("LIABILITIES") / pl.col("ASSETS")).otherwise(None).alias("BOOK_LEV"))
