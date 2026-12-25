#Config file for all sharable variables


from IMPORTS import *


#File paths
PROJECT_ROOT:Final = pathlib.Path(__file__).parent.parent.parent
SUPPORT_FILES:Final = PROJECT_ROOT / "Support_Files"
DATA_DIR:Final = SUPPORT_FILES / "Data"
CLEAN_DATA_DIR:Final = DATA_DIR / "Cleaned Data"
RAW_DATA_DIR:Final = DATA_DIR / "Raw Data"
RESOURCES_DIR:Final = SUPPORT_FILES/ "Resources"
PARQUET_DIR:Final = RAW_DATA_DIR/ "Parquet"
RESULTS:Final = SUPPORT_FILES/ "Results"
VISUALIZATIONS:Final = RESULTS/ "Visualizations"
HTML_DIR = VISUALIZATIONS / "HTML"
SVG_DIR = VISUALIZATIONS / "SVG"
PNG_DIR = VISUALIZATIONS / "PNG"
TABLES_DIR:Final = RESULTS / "Tables"
#Saved model outputs (scores, test probabilities) per run, to redraw charts / tables without training
RUNS_DIR:Final = RESULTS / "Runs"
#Disk cache of the neural network grid search (safe to delete: it is rebuilt on the next run)
CACHE_DIR:Final = SUPPORT_FILES / "Cache"
SPLIT_DATA_DIR:Final = DATA_DIR / "Split Data"
LOGISTIC_REGRESSION_DIR:Final = SPLIT_DATA_DIR / "Logistic Regression"
SVM_DIR:Final = SPLIT_DATA_DIR / "SVM"
XGBOOST_DIR:Final = SPLIT_DATA_DIR / "XGBoost"
NEURAL_NET_DIR:Final = SPLIT_DATA_DIR / "Neural Network"

#Lag before the monthly data is available
LAG_MONTH:Final = 3
#A missing value is carried forward from the firm's previous rows (quarterly) at most this many rows,
#so a firm that stops reporting an item does not keep its old, healthy-looking figure for years: it becomes a gap (and a _MISSING flag)
FFILL_LIMIT:Final = 1

#DATES
TRAIN_START:Final = pl.date(year=1970,month=1,day=1)
TRAIN_END:Final = pl.date(year=2005,month=12,day=31)

VALID_START:Final = pl.date(year=2006,month=1,day=1)
VALID_END:Final = pl.date(year=2015,month=12,day=31)

TEST_START:Final = pl.date(year=2016,month=1,day=1)
TEST_END:Final = pl.date(year=2025,month=12,day=31)

#Join list
JOIN_LIST:Final = ["GVKEY","DATE"]

MODEL_PATH:Final ={
    "SVM":SVM_DIR,
    "LOGISTIC":LOGISTIC_REGRESSION_DIR,
    "NEURAL":NEURAL_NET_DIR,
    "XGBOOST":XGBOOST_DIR

}

ADD_MARKET_CAP:Final = True

#SEED
SEED:Final = 0

#Prediction horizons (months) for the exit labels EXIT_<h>M
HORIZONS:Final = [3,6,12, 18, 24]
EXIT_FLAGS:Final = [f"EXIT_{HORIZON}M" for HORIZON in HORIZONS]
#EXIT_<h>M marks the row h months before the event; if that month has no row, the latest earlier row is used, at most this many months earlier
MARKER_TOLERANCE_M:Final = 3
#Max months between the last trade and the deletion date to trust the exit timing
MAX_GAP_MONTHS:Final = 12

file_paths = [PROJECT_ROOT,
              SUPPORT_FILES,
              DATA_DIR,
              CLEAN_DATA_DIR,
              RAW_DATA_DIR,
              RESOURCES_DIR,
              PARQUET_DIR,
              RESULTS,
              VISUALIZATIONS,
              HTML_DIR,
              SVG_DIR,
              PNG_DIR,
              TABLES_DIR,
              RUNS_DIR,
              CACHE_DIR,
              SPLIT_DATA_DIR,
              LOGISTIC_REGRESSION_DIR,
              SVM_DIR,
              XGBOOST_DIR,
              NEURAL_NET_DIR,
              ]
#ensure the Data path is reachable in any case
def dir_make():
    for path in file_paths:
        path.mkdir(parents=True, exist_ok=True)


dir_make()

#Visual folders: <file type>/<chart type>/<max gap>/<horizon>, e.g. PNG/ROC/12_MAX_GAP/3M
#Charts that are not tied to one horizon (histograms, comparisons across horizons) stop at the max gap folder
VISUAL_TYPE_DIRS:Final = {"HTML": HTML_DIR, "SVG": SVG_DIR, "PNG": PNG_DIR}
CHART_DIRS:Final = {
    "HISTOGRAM": "Histogram",
    "ROC": "ROC",
    "PR": "Precision_Recall",
    "WINSOR": "Winsor_Comparison",
}

#Feature sets compared: key in RESULTS and in Prep_Data's output -> curve label
#Both sets use the same rows (every row where the paper ratios are complete), so they differ only by their columns:
#   PAPER: paper ratios
#   FULL: all ratios, gaps kept (NaN for XGBoost; training median + _MISSING flag for logistic and neural network)
#   LAGS: FULL + each ratio 3/6/9/12 months earlier + geometric average monthly return over 3/6/9/12 months, gaps handled like FULL
#   MARKET: LAGS + market variables (market leverage, NIMTA, CASHMTA, market-to-book, book leverage, relative size, log price,
#   volatility, excess returns: Shumway 2001, Campbell, Hilscher & Szilagyi 2008), gaps handled like FULL
FEATURE_SETS:Final = {
    "PAPER": "Paper ratios",
    "FULL": "All ratios",
    "LAGS": "Ratios + lags + returns",
    "MARKET": "Ratios + lags + returns + market",
}
#Data the final models are fit on before scoring on test; key = suffix in RESULTS
FITS:Final = {"train": "TRAIN", "train + valid": "TRAIN_VALID"}

def Visual_Dir(file_type:str, chart:str, horizon:int|None = None, max_gap:int = MAX_GAP_MONTHS) -> pathlib.Path:
    path = VISUAL_TYPE_DIRS[file_type] / CHART_DIRS[chart] / f"{max_gap}_MAX_GAP_{LABEL_SCHEME}"
    if horizon is not None:
        path = path / f"{horizon}M"
    path.mkdir(parents=True, exist_ok=True)
    return path

PARQUET_NAMES:Final = {
    "Balance Sheet": "Balance_Sheet.parquet",
    "Cash Flow": "Cash_Flow.parquet",
    "CRSP" : "CRSP_STOCKS.parquet",
    "Fama": "Fama_French_Data.parquet",
    "Industry Rations": "FINANCIAL_RATIOS.parquet",
    "Income Statement": "INCOME_STATEMENTS.parquet",
    "Link Table": "LINK_TABLE.parquet",
    "Quarterly": "quarterly_financials.parquet",
    "Short Interest": "SHORT_INTEREST.parquet",
    "Returns": "stock_prices.parquet",
    "Yields": "T10Y2Y",
    "Info":"INFO.parquet",

}

CAPS:Final = {
    "NANO":{
        "LOW":0,
        "HIGH":50,
        "NUM":1
    },
    "MICRO":{
        "LOW": 50,
        "HIGH":250,
        "NUM":2
    },
    "SMALL":{
        "LOW":250,
        "HIGH":2000,
        "NUM":3
    },
    "MEDIUM":{
        "LOW":2000,
        "HIGH":10000,
        "NUM":4
    },
    "LARGE":{
        "LOW":10000,
        "HIGH":np.inf,
        "NUM":5
    }
}

QUARTERS:Final = {
    "Q1": {
            "start": 1,
            "end": 3,
        },
        "Q2": {
            "start": 4,
            "end": 6
        },
        "Q3": {
            "start": 7,
            "end": 9
        },
        "Q4": {
            "start": 10,
            "end": 12
        }
    }



#Adapted from code lists
DELIST_CODES:Final = {
    1: "ACQUISITION",
    2: "BANKRUPTCY",
    3: "LIQUIDATION",
    4: "ACQUIRER",
    5: "MISSMATCH",
    6: "LBO",
    7: "OTHER",
    8: "OTHER",
    9: "PRIVATE",
    10: "OTHER",
}

DELIST_KEEP:Final = ["BANKRUPTCY", "LIQUIDATION"]
#Exchange delistings for financial reasons (CRSP): distress without a court filing
DISTRESS_DELIST:Final = ["INSUFFICIENT_CAPITAL", "INSUFFICIENT_FLOAT", "LOW_PRICE"]
#Label scheme (DATA_SPLIT.Label_Sets), also part of the split, run, table and chart names so the two schemes do not overwrite each other
#   "NARROW": 1 = bankruptcy / liquidation, distress delistings left out of the data (neither 0 nor 1)
#   "BROAD":  1 = bankruptcy / liquidation / distress delisting (the "failure" of Campbell, Hilscher & Szilagyi 2008)
LABEL_SCHEME:Final = "NARROW"
#Name tag of the split files, runs, tables and charts: max gap + label scheme, e.g. 12_GAP_NARROW
RUN_TAG:Final = f"{MAX_GAP_MONTHS}_GAP_{LABEL_SCHEME}"

#CRSP (CIZ format) delisting codes, keyed "DelActionType/DelReasonType"
#GDR = dropped by the exchange, GLI = liquidation, MER = merger | GEX (moved exchange) is not an exit, so it is left out
CRSP_DELIST_CODES:Final = {
    "GDR/BKPY": "BANKRUPTCY",
    "GDR/INSC": "INSUFFICIENT_CAPITAL",
    "GDR/INSF": "INSUFFICIENT_FLOAT",
    "GDR/LP": "LOW_PRICE",
}
#Fallback on the action alone when the reason is not in CRSP_DELIST_CODES
CRSP_DELIST_ACTIONS:Final = {
    "GLI": "LIQUIDATION",
    "MER": "ACQUISITION",
    "GDR": "OTHER",
}
#Distress reasons win any conflict, in this order, whichever source gives them (bankrupt firms are often also merged or dropped)
#The distress delistings come after them, so a CRSP LOW_PRICE (etc.) wins over a Compustat OTHER / ACQUISITION instead of being dropped as OTHER
DISTRESS_PRIORITY:Final = ["BANKRUPTCY", "LIQUIDATION", *DISTRESS_DELIST]
#Other CRSP reasons that win over Compustat when the two disagree (otherwise Compustat is kept)
CRSP_PRIORITY_REASONS:Final = ["BANKRUPTCY", "LIQUIDATION", "ACQUISITION"]
#Compustat-CRSP links kept: primary links only, researched links only
LINK_PRIMARY:Final = ["P", "C"]
LINK_TYPES:Final = ["LU", "LC"]
#Order to pick one CRSP event when a GVKEY has several securities ending the same month (first = kept)
CRSP_SEVERITY:Final = ["BANKRUPTCY", "LIQUIDATION", "INSUFFICIENT_CAPITAL", "INSUFFICIENT_FLOAT", "LOW_PRICE", "OTHER", "ACQUISITION"]

DATES_COL:Final = ["DATE","DELETION_DATE"]

NON_NEGATIVE_ASSETS:Final = ["ASSETS", "CURRENT_ASSETS", "CASH", "INVENTORY", "RECEIVABLES", "PPE_NET"]

#Hyper-parameters

#Logistic Regression
C:Final = [0.001, 0.01, 0.1, 1, 10, 100, 1000, np.inf]
l1_ratio:Final = [a/10 for a in range(0,11)]
Class_weights:Final = [None, "balanced"]
MAX_ITER_LOGISTIC:Final = 5000

GRID_LOGISTIC:Final = ParameterGrid({
    "C":C,
    "l1_ratio":l1_ratio,
    "class_weight":Class_weights
})

#Neural Network
ONE_LAYER_NETWORK:Final = [(2**x,) for x in range(0,7)]
TWO_LAYER_NETWORK = [(2**x,int(2**x/2)) for x in range(1,8)] + [(2**x,)*2 for x in range(0,7)]
THREE_LAYER_NETWORK = [(2**x, int(2**x/2), int(2**x/2)) for x in range(1,7)] + [(2**x, int(2**x/2), int(2**x/4))for x in range(2,7)] + [(2**x,)*3 for x in range(0,7)]
FOUR_LAYER_NETWORK = [((2**x, int(2**x/2), int(2**x/2),int(2**x/2) ))for x in range(1,7)] + [(2**x, int(2**x/2), int(2**x/4), int(2**x/8))for x in range(3,7)]+ [(2**x, int(2**x/2), int(2**x/4), int(2**x/4))for x in range(2,7)] + [(2**x,)*4 for x in range(0,7)]
FIVE_LAYER_NETWORK = [((2**x, int(2**x/2), int(2**x/2),int(2**x/2), int(2**x/2)  ))for x in range(1,7)] + [(2**x, int(2**x/2), int(2**x/4), int(2**x/8),int(2**x/16))for x in range(4,7)] + [(2**x, int(2**x/2), int(2**x/4), int(2**x/8),int(2**x/8))for x in range(3,7)]+[(2**x, int(2**x/2), int(2**x/4), int(2**x/4),int(2**x/4))for x in range(2,7)] + [(2**x,)*5 for x in range(0,7)]
LAYERS_NEURAL_NETWORK:Final = ONE_LAYER_NETWORK +TWO_LAYER_NETWORK +THREE_LAYER_NETWORK#+FOUR_LAYER_NETWORK+FIVE_LAYER_NETWORK

ACTIVATION_PER_LAYER:Final = [nn.CELU, nn.Tanh, nn.Sigmoid]
LEARNING_RATES: Final = [1e-3]
BATCH_SIZES: Final = [128,256]

#Early stopping: train at most MAX_EPOCHS epochs, stop after EARLY_STOP_PATIENCE epochs without a better validation AP,
#keep the weights of the best epoch (the number of epochs is chosen by validation, so it is not in the grid)
MAX_EPOCHS:Final = 100
EARLY_STOP_PATIENCE:Final = 10
#Grid fits run in parallel, one per CPU core: -1 = all cores of whatever machine runs it, 1 = one fit at a time
N_JOBS:Final = -1
#Device per model ("cuda" = GPU, "cpu"); the logistic regression is sklearn and always runs on the CPU
#   XGBoost: on the GPU when USE_GPU is True and PyTorch finds a CUDA GPU (about 1.6x faster per model)
#   Neural network: on the CPU. Its batches are small (128-256 rows), so on the GPU the time goes to launching each step:
#   about 2x slower, and one CPU core stays busy driving the GPU anyway (measured on the 12M split, AI_USE #130)
USE_GPU:Final = False
DEVICE_XGB:Final = "cuda" if USE_GPU and torch.cuda.is_available() else "cpu"
DEVICE_NEURAL:Final = "cpu"
#Grid workers of XGBoost and the neural network: each worker keeps about one CPU core busy, whatever the device
#LIMIT_CPU_LOAD caps them at QUIET_N_JOBS (lower CPU load and temperature, longer runs); False = N_JOBS (every core)
LIMIT_CPU_LOAD:Final = False
QUIET_N_JOBS:Final = 2
GRID_N_JOBS:Final = QUIET_N_JOBS if LIMIT_CPU_LOAD else N_JOBS
#Grid results are cached on disk and reused when the data, the settings and Grid_Point are unchanged
#The cache does not see changes inside Net / NN_Classifier: raise CACHE_VERSION after changing them to retrain everything
CACHE_VERSION:Final = 1

NEURAL_GRID = ParameterGrid({
    "layers": LAYERS_NEURAL_NETWORK,
    "lr": LEARNING_RATES,
    "batch_size": BATCH_SIZES,
    "activations": ACTIVATION_PER_LAYER,
})

#XGBoost Hyper-Parameters
#Early stopping, as for the neural network: add trees up to MAX_TREES_XGB, stop after EARLY_STOP_PATIENCE_XGB trees
#without a better validation AP, keep the best number of trees (so n_estimators is chosen by validation, not in the grid)
MAX_TREES_XGB:Final = 2000
EARLY_STOP_PATIENCE_XGB:Final = 50
#Tree depth: with ~10 ratios and ~10k rows, depth 2-8 covers simple to complex interactions (depth 0 is not a valid depth)
MAX_DEPTH_XGB:Final = [2, 4, 6, 8]
#Step size per tree: smaller = more trees needed (1e-3 would need tens of thousands of trees)
LEARNING_RATES_XGB:Final = [0.01, 0.05, 0.1]
#L1 penalty on the leaf weights (0 = none; inf is not allowed)
REG_ALPHA_XGB:Final = [0, 0.1, 1, 10]
#"balanced" -> scale_pos_weight = negatives / positives in the training rows, like class_weight="balanced" for the logistic
CLASS_WEIGHTS_XGB:Final = [None, "balanced"]

GRID_XGB:Final = ParameterGrid({
    "max_depth": MAX_DEPTH_XGB,
    "learning_rate": LEARNING_RATES_XGB,
    "reg_alpha": REG_ALPHA_XGB,
    "class_weight": CLASS_WEIGHTS_XGB,
})
#Raise after changing XGB_Fit / XGB_Model in XGB.py so cached grid results are not reused
CACHE_VERSION_XGB:Final = 1

#SVM Hyper-Parameters (sklearn SVC on standardised asinh ratios + flags)
#kernel: "linear" = straight boundary in the feature space, "rbf" = curved boundary (Gaussian kernel)
#C: penalty on margin violations (small = wide, smooth margin; large = fits the training rows closely, slower to fit)
C_SVM:Final = [0.01, 0.1, 1, 10]
#Linear kernel: fits take 1-2 s, so C also goes lower (on 12M MARKET, AP barely moves from C=0.01 up)
C_LINEAR_SVM:Final = [0.0001, 0.001] + C_SVM
#Iteration cap of the LinearSVC solver
MAX_ITER_SVM:Final = 5000
#gamma: reach of one row's kernel ("scale" = 1 / (n_features * variance of x), sklearn's default); RBF only
GAMMA_SVM:Final = ["scale", 0.001, 0.01, 0.1]
CLASS_WEIGHTS_SVM:Final = [None, "balanced"]

#Two sub-grids: gamma is not used by the linear kernel, so it is left out there instead of repeating the same model
#for every gamma (6 x 2 = 12 linear points + 4 x 4 x 2 = 32 RBF points = 44)
GRID_SVM:Final = ParameterGrid([
    {"kernel": ["linear"], "C": C_LINEAR_SVM, "class_weight": CLASS_WEIGHTS_SVM},
    {"kernel": ["rbf"], "C": C_SVM, "gamma": GAMMA_SVM, "class_weight": CLASS_WEIGHTS_SVM},
])
#Kernel cache per fit in MB (sklearn default 200): larger = faster fits, times the number of grid workers in RAM
CACHE_SIZE_SVM:Final = 1000
#Raise after changing SVM_Fit / SVM_Model in SVM.py so cached grid results are not reused
CACHE_VERSION_SVM:Final = 1

#Model selection after the grid search (SELECTION.py), same for the three models
#Candidates: the TOP_K_CANDIDATES grid points with the best validation AP; their validation probabilities feed the bootstrap
TOP_K_CANDIDATES:Final = 50
#Paired, stratified bootstrap of the validation rows: number of resamples and two-sided level of the interval of AP_best - AP_other
N_BOOT:Final = 1000
TIE_ALPHA:Final = 0.05
#Tie-break inside the top set and choice of the cut-off: "MCC" or "FBETA"
#FBETA < 1 weights precision more (false alarms cost more), > 1 weights recall more (missed exits cost more)
CUTOFF_METRIC:Final = "MCC"
FBETA:Final = 0.5

if __name__ == "__main__":
    l = [x.values() for x in NEURAL_GRID]
    print(len(l))