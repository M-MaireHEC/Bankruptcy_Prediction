#File preparing the DATA_SPLIT for the models.

#Imports
from IMPORTS import *
from CONFIG import TRAIN_START, TRAIN_END, VALID_START, VALID_END, TEST_START, TEST_END, SVM_DIR, XGBOOST_DIR, NEURAL_NET_DIR, LOGISTIC_REGRESSION_DIR, EXIT_FLAGS, HORIZONS, DELIST_KEEP
from CONFIG import DISTRESS_DELIST, LABEL_SCHEME, MAX_GAP_MONTHS
from Tools import Lazy_read
from RATIOS import RATIOS, RATIOS_PAPER, LAGS_FEATURES, MODEL_FEATURES
from Data_Cleaner import Row_H_Before

#Positional labels inside one period (pass the whole period frame, e.g. train_df):
#   1. Exit markers whose event (EXIT_FLAG row) is not in df are cleared: that exit happens in a later period,
#      so the firm is a survivor in this one (otherwise the label would come from the next period)
#   2. Firms whose last row in df is not an exit get EXIT_FLAG = "SURVIVED" on that last row and
#      EXIT_<h>M = "SURVIVED" on the row h months before it, the same positions as for exits
#Only information inside df is used: a firm that exits in a later period is still a survivor here
def Flag_Survivors(df: pl.LazyFrame | pl.DataFrame, horizons: list = HORIZONS) -> pl.LazyFrame | pl.DataFrame:
    labels = [f"EXIT_{h}M" for h in horizons]
    has_event = pl.col("EXIT_FLAG").is_not_null().any().over("GVKEY")
    last = pl.col("DATE").max().over("GVKEY")
    df = df.with_columns(has_event.alias("_HAS_EVENT"))
    df = df.with_columns([pl.when(pl.col("_HAS_EVENT")).then(pl.col(c)).otherwise(None).alias(c) for c in labels])
    df = df.with_columns([pl.when(~pl.col("_HAS_EVENT") & Row_H_Before(h, last)).then(pl.lit("SURVIVED")).otherwise(pl.col(f"EXIT_{h}M")).alias(f"EXIT_{h}M")
                          for h in horizons])
    df = df.with_columns(pl.when(~pl.col("_HAS_EVENT") & (pl.col("DATE") == last)).then(pl.lit("SURVIVED")).otherwise(pl.col("EXIT_FLAG")).alias("EXIT_FLAG"))
    return df.drop("_HAS_EVENT")

#Exit reasons left out of the model data: OTHER (no clear reason) and UNKNOWN (exit timing can't be trusted)
DELIST_EXCLUDE = ["OTHER", "UNKNOWN"]

#Reasons labelled 1 and reasons left out of the data, for a label scheme (CONFIG.LABEL_SCHEME)
#   NARROW: bankruptcy / liquidation = 1, distress delistings left out (they look like bankruptcies, so they are not healthy 0s)
#   BROAD: bankruptcy / liquidation / distress delistings = 1
def Label_Sets(scheme: str = LABEL_SCHEME) -> tuple[list, list]:
    if scheme == "BROAD":
        return DELIST_KEEP + DISTRESS_DELIST, DELIST_EXCLUDE
    if scheme == "NARROW":
        return DELIST_KEEP, DELIST_EXCLUDE + DISTRESS_DELIST
    raise ValueError(f"Unknown label scheme {scheme}: NARROW or BROAD")
#Lower and upper quantiles for the tail flags and the winsorised robustness check
TAIL_QUANTILES = (0.01, 0.99)

#Rows to model for horizon h: the marker rows of EXIT_<h>M, with OUTPUT = 1 if the reason is in keep, 0 otherwise
#REASON = the exit reason ("SURVIVED" for survivors), kept to break the false positives down by reason (SELECTION.FP_Reasons)
def Model_Data(df: pl.DataFrame, h: int, keep: list = DELIST_KEEP, exclude: list = DELIST_EXCLUDE) -> pl.DataFrame:
    label = f"EXIT_{h}M"
    return (df.filter(pl.col(label).is_not_null() & ~pl.col(label).is_in(exclude))
              .with_columns(pl.col(label).is_in(keep).cast(pl.Int8).alias("OUTPUT"))
              .select(pl.col(label).alias("REASON"), *MODEL_FEATURES, "OUTPUT"))

#Cut-offs per column, computed on the training data only, then reused unchanged for validation and test
def Fit_Cutoffs(train_df: pl.DataFrame, cols: list, quantiles: tuple = TAIL_QUANTILES) -> dict:
    return {c: (train_df[c].quantile(quantiles[0]), train_df[c].quantile(quantiles[1])) for c in cols}

#Clip each column to its training cut-offs (robustness check only)
def Winsorize_Cols(df: pl.DataFrame, cutoffs: dict) -> pl.DataFrame:
    return df.with_columns([pl.col(c).clip(lower_bound=lo, upper_bound=hi) for c, (lo, hi) in cutoffs.items()])

#Signed log: near-linear around 0, log-like in the tails, works for negative values and 0
def ARC_SINH(df: pl.DataFrame, cols: list) -> pl.DataFrame:
    return df.with_columns([pl.col(c).arcsinh() for c in cols])

#<col>_LOW / <col>_HIGH = 1 below / above the training cut-offs, <col>_MISSING = 1 if the ratio is null
def Add_Flags(df: pl.DataFrame, cutoffs: dict) -> pl.DataFrame:
    flags = []
    for c, (lo, hi) in cutoffs.items():
        flags.append((pl.col(c) < lo).fill_null(False).cast(pl.Int8).alias(f"{c}_LOW"))
        flags.append((pl.col(c) > hi).fill_null(False).cast(pl.Int8).alias(f"{c}_HIGH"))
        flags.append(pl.col(c).is_null().cast(pl.Int8).alias(f"{c}_MISSING"))
    return df.with_columns(flags)

#Write the files of one horizon for every model
#   XGBoost: raw ratios
#   Logistic regression, SVM, neural network: asinh ratios + tail and missing flags (cut-offs from train)
#   Same three models, "_winsor" files: raw ratios winsorised at the training cut-offs (robustness check)
#Standardising and filling nulls are left to the model code (fit them on train as well)
#Every feature column (ratios, their lags, geometric returns, market variables) gets the same treatment, cut-offs from train only
def Write_Horizon(sets: dict, h: int, scheme: str = LABEL_SCHEME) -> None:
    raw_cutoffs = Fit_Cutoffs(sets["train"], MODEL_FEATURES)
    asinh_sets = {name: ARC_SINH(d, MODEL_FEATURES) for name, d in sets.items()}
    asinh_cutoffs = Fit_Cutoffs(asinh_sets["train"], MODEL_FEATURES)
    for name, d in sets.items():
        file_name = f"{h}M_{MAX_GAP_MONTHS}_GAP_{scheme}_{name}.parquet"
        d.write_parquet(XGBOOST_DIR/file_name)
        transformed = Add_Flags(asinh_sets[name], asinh_cutoffs)
        winsorized = Winsorize_Cols(d, raw_cutoffs)
        for folder in (LOGISTIC_REGRESSION_DIR, SVM_DIR, NEURAL_NET_DIR):
            transformed.write_parquet(folder/file_name)
            winsorized.write_parquet(folder/file_name.replace(".parquet", "_winsor.parquet"))

def Split_Data(scheme: str = LABEL_SCHEME) -> None:
    keep, exclude = Label_Sets(scheme)
    df = Lazy_read()
    df = df.select("DATE", *MODEL_FEATURES, *EXIT_FLAGS, "EXIT_FLAG", "GVKEY")

    #Slice between dates, flag the surviving companies of each period, then collect once per period
    periods = {"train": (TRAIN_START, TRAIN_END), "valid": (VALID_START, VALID_END), "test": (TEST_START, TEST_END)}
    period_dfs = {name: Flag_Survivors(df.filter(pl.col("DATE").is_between(start, end, closed="both"))).collect()
                  for name, (start, end) in periods.items()}

    #One set of files per horizon: the marker rows of EXIT_<h>M in each period
    for h in HORIZONS:
        sets = {name: Model_Data(d, h, keep=keep, exclude=exclude) for name, d in period_dfs.items()}
        Write_Horizon(sets, h, scheme)
        print(f"{h}M: " + " | ".join(f"{name} {d.height} rows, {d['OUTPUT'].sum()} positive" for name, d in sets.items()))

#Feature sets: name (CONFIG.FEATURE_SETS) -> ratios
#LAGS: all ratios + their 3/6/9/12M lags + geometric returns (same rows as the other sets, gaps handled like FULL)
#MARKET: LAGS + market variables (RATIOS.MARKET_FEATURES)
SET_RATIOS = {"PAPER": RATIOS_PAPER, "FULL": RATIOS, "LAGS": LAGS_FEATURES, "MARKET": MODEL_FEATURES}

#Columns given to the models for a list of ratios
#   flags=False (XGBoost): the ratios only, gaps left as NaN (trees learn where missing values go)
#   flags=True (logistic, neural network): the ratios, then <c>_LOW / <c>_HIGH (from the split files, asinh data only)
#   and <c>_MISSING (from the files, or added here for the winsorized files that have none)
def Feature_Frame(df: pl.DataFrame, ratios: list, flags: bool) -> pl.DataFrame:
    if not flags:
        return df.select(ratios)
    df = df.with_columns([pl.col(c).is_null().cast(pl.Int8).alias(f"{c}_MISSING")
                          for c in ratios if f"{c}_MISSING" not in df.columns])
    extra = [f"{c}_{s}" for c in ratios for s in ("LOW", "HIGH", "MISSING") if f"{c}_{s}" in df.columns]
    return df.select(ratios + extra)

#Model inputs per feature set: {set: {"train": (x, y), "valid": (x, y), "test": (x, y), "REASON_TEST": reasons}, "stats": ...}
#Rows: every row where the paper ratios are complete, the same rows for both feature sets (the extra ratios no longer remove rows:
#a gap is itself information, distressed firms report less)
#flags=True: gaps filled with the training median of the ratio (train only, reused on validation and test) + the flags
def Prep_Data(df_dict: dict, winsor: bool = False, flags: bool = True) -> dict:
    suffix = "_WINSOR" if winsor else ""
    splits = {s: df_dict[f"{s.upper()}{suffix}"].drop_nulls(RATIOS_PAPER) for s in ("train", "valid", "test")}

    out, stats = {}, {}
    for set_name, ratios in SET_RATIOS.items():
        medians = {c: splits["train"][c].median() for c in ratios}
        out[set_name], stats[set_name] = {}, {}
        for s, d in splits.items():
            x = Feature_Frame(d, ratios, flags)
            if flags:
                x = x.with_columns([pl.col(c).fill_null(m) for c, m in medians.items()])
            y = d["OUTPUT"].to_numpy()
            #Null -> NaN (only left when flags=False)
            out[set_name][s] = (x.cast(pl.Float64).to_numpy(), y)
            stats[set_name][s] = y
        out[set_name]["REASON_TEST"] = splits["test"]["REASON"].to_numpy()

    #STATS: rows, bankrupt rows (OUTPUT == 1) and bankrupt share per set
    for set_name, ys in stats.items():
        for name, y in ys.items():
            total = y.shape[0]
            bankrupt = int((y == 1).sum())
            share = bankrupt / total if total else 0.0
            print(f"{set_name} {name}: {total} companies, {bankrupt} bankrupt ({share:.2%})")
    out["stats"] = stats
    return out

if "__main__" == __name__:
    Split_Data()
