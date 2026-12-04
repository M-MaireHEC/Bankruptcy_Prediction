#File preparing the DATA_SPLIT for the models.

#Imports
from IMPORTS import *
from CONFIG import TRAIN_START, TRAIN_END, VALID_START, VALID_END, TEST_START, TEST_END, SVM_DIR, XGBOOST_DIR, NEURAL_NET_DIR, LOGISTIC_REGRESSION_DIR, EXIT_FLAGS, HORIZONS, DELIST_KEEP, MAX_GAP_MONTHS
from Tools import Lazy_read
from RATIOS import RATIOS, RATIOS_PAPER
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
#Lower and upper quantiles for the tail flags and the winsorised robustness check
TAIL_QUANTILES = (0.01, 0.99)

#Rows to model for horizon h: the marker rows of EXIT_<h>M, with OUTPUT = 1 if the reason is in keep, 0 otherwise
def Model_Data(df: pl.DataFrame, h: int, keep: list = DELIST_KEEP, exclude: list = DELIST_EXCLUDE) -> pl.DataFrame:
    label = f"EXIT_{h}M"
    return (df.filter(pl.col(label).is_not_null() & ~pl.col(label).is_in(exclude))
              .with_columns(pl.col(label).is_in(keep).cast(pl.Int8).alias("OUTPUT"))
              .select(label, *RATIOS, "OUTPUT"))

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
def Write_Horizon(sets: dict, h: int) -> None:
    raw_cutoffs = Fit_Cutoffs(sets["train"], RATIOS)
    asinh_sets = {name: ARC_SINH(d, RATIOS) for name, d in sets.items()}
    asinh_cutoffs = Fit_Cutoffs(asinh_sets["train"], RATIOS)
    for name, d in sets.items():
        file_name = f"{h}M_{MAX_GAP_MONTHS}_GAP_{name}.parquet"
        d.write_parquet(XGBOOST_DIR/file_name)
        transformed = Add_Flags(asinh_sets[name], asinh_cutoffs)
        winsorized = Winsorize_Cols(d, raw_cutoffs)
        for folder in (LOGISTIC_REGRESSION_DIR, SVM_DIR, NEURAL_NET_DIR):
            transformed.write_parquet(folder/file_name)
            winsorized.write_parquet(folder/file_name.replace(".parquet", "_winsor.parquet"))

def Split_Data(keep: list = DELIST_KEEP) -> None:
    df = Lazy_read()
    df = df.select("DATE", *RATIOS, *EXIT_FLAGS, "EXIT_FLAG", "GVKEY")

    #Slice between dates, flag the surviving companies of each period, then collect once per period
    periods = {"train": (TRAIN_START, TRAIN_END), "valid": (VALID_START, VALID_END), "test": (TEST_START, TEST_END)}
    period_dfs = {name: Flag_Survivors(df.filter(pl.col("DATE").is_between(start, end, closed="both"))).collect()
                  for name, (start, end) in periods.items()}

    #One set of files per horizon: the marker rows of EXIT_<h>M in each period
    for h in HORIZONS:
        sets = {name: Model_Data(d, h, keep=keep) for name, d in period_dfs.items()}
        Write_Horizon(sets, h)
        print(f"{h}M: " + " | ".join(f"{name} {d.height} rows, {d['OUTPUT'].sum()} positive" for name, d in sets.items()))

def Prep_Data(df_dict:dict, winsor:bool = False)-> dict:
    if winsor:
        train_df, valid_df, test_df = df_dict["TRAIN_WINSOR"], df_dict["VALID_WINSOR"], df_dict["TEST_WINSOR"]
    else:
        train_df, valid_df, test_df = df_dict["TRAIN"], df_dict["VALID"], df_dict["TEST"]

    #Keep only with full entries
    train_df_paper = train_df.select(*RATIOS_PAPER,"OUTPUT").drop_nulls()
    valid_df_paper = valid_df.select(*RATIOS_PAPER,"OUTPUT").drop_nulls()
    test_df_paper = test_df.select(*RATIOS_PAPER,"OUTPUT").drop_nulls()

    #Keep only full entries
    train_df_full = train_df.select(*RATIOS, "OUTPUT").drop_nulls()
    valid_df_full = valid_df.select(*RATIOS, "OUTPUT").drop_nulls()
    test_df_full = test_df.select(*RATIOS, "OUTPUT").drop_nulls()

    #Common paper full ratio universe
    train_df_full_paper = train_df_full.select(*RATIOS_PAPER, "OUTPUT")
    valid_df_full_paper = valid_df_full.select(*RATIOS_PAPER, "OUTPUT")
    test_df_full_paper = test_df_full.select(*RATIOS_PAPER, "OUTPUT")

    train_df_paper_x, train_df_paper_y = (train_df_paper.select(*RATIOS_PAPER)).to_numpy(), (train_df_paper["OUTPUT"]).to_numpy()
    valid_df_paper_x, valid_df_paper_y = (valid_df_paper.select(*RATIOS_PAPER)).to_numpy(), (valid_df_paper["OUTPUT"]).to_numpy()
    test_df_paper_x, test_df_paper_y = (test_df_paper.select(*RATIOS_PAPER)).to_numpy(), (test_df_paper["OUTPUT"]).to_numpy()

    train_df_x, train_df_y = (train_df_full.select(*RATIOS)).to_numpy(), (train_df_full["OUTPUT"]).to_numpy()
    valid_df_x, valid_df_y = (valid_df_full.select(*RATIOS)).to_numpy(), (valid_df_full["OUTPUT"]).to_numpy()
    test_df_x, test_df_y = (test_df_full.select(*RATIOS)).to_numpy(), (test_df_full["OUTPUT"]).to_numpy()

    train_df_x_paper_full, train_df_y_paper_full = (train_df_full_paper.select(*RATIOS_PAPER)).to_numpy(), (train_df_full_paper["OUTPUT"]).to_numpy()
    valid_df_x_paper_full, valid_df_y_paper_full = (valid_df_full_paper.select(*RATIOS_PAPER)).to_numpy(), (valid_df_full_paper["OUTPUT"]).to_numpy()
    test_df_x_paper_full, test_df_y_paper_full = (test_df_full_paper.select(*RATIOS_PAPER)).to_numpy(), (test_df_full_paper["OUTPUT"]).to_numpy()

    #STATS: rows, bankrupt rows (OUTPUT == 1) and bankrupt share per set
    stats = {"FULL": {"train": train_df_y, "valid": valid_df_y, "test": test_df_y},
             "PAPER": {"train": train_df_paper_y, "valid": valid_df_paper_y, "test": test_df_paper_y},
             "PAPER_FULL": {"train": train_df_y_paper_full, "valid": valid_df_y_paper_full, "test": test_df_y_paper_full}}
    for set_name, ys in stats.items():
        for name, y in ys.items():
            total = y.shape[0]
            bankrupt = int((y == 1).sum())
            share = bankrupt / total if total else 0.0
            print(f"{set_name} {name}: {total} companies, {bankrupt} bankrupt ({share:.2%})")


    return {
        "train_df_paper_x": train_df_paper_x,
        "train_df_paper_y": train_df_paper_y,
        "valid_df_paper_x": valid_df_paper_x,
        "valid_df_paper_y": valid_df_paper_y,
        "test_df_paper_x": test_df_paper_x,
        "test_df_paper_y": test_df_paper_y,
        "train_df_x": train_df_x,
        "train_df_y": train_df_y,
        "valid_df_x": valid_df_x,
        "valid_df_y": valid_df_y,
        "test_df_x": test_df_x,
        "test_df_y": test_df_y,
        "stats": stats,
        "train_df_x_paper_full": train_df_x_paper_full,
        "train_df_y_paper_full": train_df_y_paper_full,
        "valid_df_x_paper_full": valid_df_x_paper_full,
        "valid_df_y_paper_full": valid_df_y_paper_full,
        "test_df_x_paper_full": test_df_x_paper_full,
        "test_df_y_paper_full": test_df_y_paper_full,
    }

if "__main__" == __name__:
    Split_Data()
