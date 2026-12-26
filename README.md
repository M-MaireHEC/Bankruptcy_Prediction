# Predicting US Firm Bankruptcy

This project tests whether machine learning models predict the bankruptcy of US-listed firms better than a logistic regression, using CRSP and Compustat data from 1970 to 2025. It covers five horizons (3, 6, 12, 18 and 24 months), two definitions of bankruptcy and four sets of variables.

Advanced Data Analysis project, Martin Maire. The report is titled *Can we really predict bankruptcy risk?*

## Research question

Prior studies report that machine learning outperforms conventional bankruptcy prediction models:

| Study | Sample | Result |
|---|---|---|
| Barboza, Kimura & Altman (2017) [1] | North American firms | Random forest 87 % test accuracy, against 76 % for logistic regression and 52 % for discriminant analysis |
| Shetty, Musa & Brédart (2022) [2] | Belgian SMEs | Only three financial ratios reach 82–83 % accuracy; more complex models add little |

This project tests both findings on US-listed firms, through three questions:

1. Can the results of Barboza et al. be replicated on US-listed firms?
2. Do the three ratios used on Belgian firms (return on assets, current ratio, solvency ratio) work on US-listed firms?
3. Does additional information (other financial ratios, stock returns, market variables) improve the predictions?

## Main results

- **The two studies are only partly replicated.** At 12 months, the best ROC-AUC is 0.83, against 0.93 in Barboza et al.
- **Machine learning beats the logistic regression in most cases**, but by a small margin that almost disappears at 24 months. No model is the best on every metric.
- **The three ratios carry information, but less than for Belgian firms.** They are used here with a size class.
- **More information helps.** The largest set of variables beats the smallest one for every model, horizon and definition.
- **Firms can be ranked by risk, but bankrupt firms cannot be identified reliably:** there are too many false positives.

Test period (2016–2025), best configuration of each model:

| Horizon | Definition | Share of bankrupt firms | Mean AP | Best AP | Best ROC-AUC |
|---|---|---|---|---|---|
| 3 months | Narrow | 4.2 % | 0.248 | 0.303 | 0.903 |
| | Broad | 5.7 % | 0.238 | 0.304 | 0.883 |
| 6 months | Narrow | 4.1 % | 0.169 | 0.220 | 0.865 |
| | Broad | 5.5 % | 0.173 | 0.192 | 0.848 |
| 12 months | Narrow | 4.0 % | 0.119 | 0.154 | 0.829 |
| | Broad | 5.4 % | 0.126 | 0.140 | 0.807 |
| 18 months | Narrow | 3.7 % | 0.088 | 0.116 | 0.803 |
| | Broad | 5.0 % | 0.106 | 0.122 | 0.781 |
| 24 months | Narrow | 3.4 % | 0.071 | 0.074 | 0.757 |
| | Broad | 4.6 % | 0.088 | 0.095 | 0.765 |

AP is the average precision; a random ranking scores about the share of bankrupt firms. Configurations are chosen by test AP, so their level is slightly optimistic.

## Data

| Source | Content |
|---|---|
| CRSP | Monthly total stock returns for US equities, 1925–2025, and the reason and date each security was delisted |
| Compustat | Quarterly financial statements, and monthly prices and shares outstanding |
| Compustat–CRSP link table | Firm identifiers, links between Compustat firms (GVKEY) and CRSP securities (PERMNO), and Compustat deletion reasons and dates |

The raw data comes from WRDS under licence and is not included in this repository.

### Identifying bankruptcies

Exits are taken from two sources and combined per firm, because neither is complete on its own:

| Source | Field | Strength | Weakness |
|---|---|---|---|
| Compustat | Deletion reason (`DLRSN`) | Covers every firm | Records almost no bankruptcies between 2003 and 2008; the deletion date comes a median of 18 months after the stock stops trading |
| CRSP | Delisting action and reason (`DelActionType`, `DelReasonType`, e.g. `GDR/BKPY`) | Dated when the stock leaves the exchange; captures the 2001–02 and 2008–09 bankruptcy waves | Per security rather than per firm; many reasons are generic ("dropped", reason unavailable) |

CRSP securities are mapped to firms through primary Compustat–CRSP links that are active on the delisting date. When the two sources disagree:

1. A distress reason wins from either source, bankruptcy first, then liquidation (a bankrupt firm is often also recorded as acquired or dropped).
2. Otherwise CRSP wins when it gives a specific reason (acquisition).
3. Otherwise the Compustat reason is kept.

CRSP's other distress delistings (insufficient capital, insufficient float, low price) are kept as separate labels. Each build prints how often the two sources agree.

### Two definitions of bankruptcy

| Delisting reason | Narrow | Broad |
|---|---|---|
| Bankruptcy, liquidation | Bankrupt | Bankrupt |
| Insufficient capital, insufficient float, low price | Removed from the data | Bankrupt |
| Any other reason, or still listed | Healthy | Healthy |

The Broad definition is similar to the "failure" of Campbell, Hilscher & Szilagyi (2008) [3], without their default-rating criterion. The definition is set by `LABEL_SCHEME` in `CONFIG.py`.

Bankrupt firms with a usable exit date (12-month maximum gap), by date of the last trade:

| Period | Use | Narrow | Broad |
|---|---|---|---|
| 1970–2005 | Training | 1,424 | 3,530 |
| 2006–2015 | Validation | 357 | 659 |
| 2016–2025 | Test | 341 | 465 |

## Data pipeline

```mermaid
flowchart LR
    A[Quarterly financials<br/>Compustat] --> B[Clean and rename<br/>to standard names]
    B --> C[Lag 3 months<br/>to the date the data was public]
    R[Monthly returns<br/>CRSP] --> E
    D[Monthly prices and shares<br/>Compustat] --> E[Join on GVKEY + DATE<br/>forward-fill per firm]
    C --> E
    F[Link table<br/>Compustat deletion reasons] --> M[Merge delisting events<br/>one per firm]
    K[CRSP delisting<br/>action and reason] --> M
    M --> G[Exit events<br/>last trade, exit date]
    D --> G
    E --> H[Exit labels<br/>EXIT_3M ... EXIT_24M]
    G --> H
    H --> I[Models]
```

The following design choices prevent look-ahead bias and label noise:

- **No look-ahead.** Financial statements are lagged by 3 months (`LAG_MONTH`), so a model only sees what investors could actually see on that date.
- **Prediction horizons.** `EXIT_FLAG` holds the exit reason on the firm's last trading row (the event). For h = 3, 6, 12, 18 and 24 months, `EXIT_<h>M` holds the same reason on one row only: the row h months before the event (or the closest earlier row, at most 3 months earlier). Selecting the rows where `EXIT_<h>M` is filled gives the data the model sees h months before the exit. Within each train / validation / test period, firms whose last row is not an exit are marked `SURVIVED` in the same positions. A firm that exits in a later period counts as a survivor in the earlier one, so no label comes from outside the period.
- **Exit timing check.** A delisting is used only if it can be dated close to the last trade, within `MAX_GAP_MONTHS` (12 months): the Compustat deletion date up to that many months after the last trade, or the CRSP delisting date that many months on either side (a stock can keep trading over the counter after the exchange drops it). Otherwise the price may have stopped for a data gap, and the label is set to `UNKNOWN` and left out of training. A CRSP-only delisting long before the last trade is a security leaving the exchange while the firm keeps trading, so it is not counted as an exit.
- **No label leakage.** All future information (deletion dates, reasons and their source, last trade) is dropped once the labels are built.
- **Time-based split.** Models train on 1970–2005, are selected on 2006–2015 and tested on 2016–2025, not on a random split.
- **Natural share of bankrupt firms.** The samples are not balanced. Class weights are only tested as a hyperparameter.

## Models

| Model | Role | Data | How it works |
|---|---|---|---|
| Logistic regression | Benchmark | Asinh ratios + flags; winsorized check | [LOGISTIC_REGRESSION_FLOW.md](DOCUMENTATION/LOGISTIC_REGRESSION_FLOW.md) |
| XGBoost | Gradient-boosted trees | Raw ratios, gaps left as NaN | [XGB_FLOW.md](DOCUMENTATION/XGB_FLOW.md) |
| Support vector machine | Margin-based classifier, linear and RBF kernels | Asinh ratios + flags; winsorized check | [SVM_FLOW.md](DOCUMENTATION/SVM_FLOW.md) |
| Neural network | Non-linear learner | Asinh ratios + flags; winsorized check | [NEURAL_NETWORK_FLOW.md](DOCUMENTATION/NEURAL_NETWORK_FLOW.md) |

### Sets of variables

Each set adds information to the previous one. All four use the same firms, so they differ only by their variables.

| Set | Content | Variables |
|---|---|---|
| PAPER | The three ratios of the Belgian study and a size class | 4 |
| FULL | PAPER + other ratios (ROE, margins, turnovers, per-share values) and the filing gap | 12 |
| LAGS | FULL + each variable 3, 6, 9 and 12 months earlier, and average monthly returns | 64 |
| MARKET | LAGS + market variables (leverage, volatility, excess return, relative size, ...) | 74 |

### Training and selection

All four models follow the same steps for each horizon and set of variables:

1. Grid search on the training set, scored by AP on the validation set.
2. Bootstrap of the validation set: every model whose AP is not significantly lower than the best one is considered tied with it.
3. Among the tied models, the one with the highest Matthews correlation coefficient (MCC) is selected, with its cut-off (`SELECTION.py`).
4. Refit on training, and on training + validation, then scores on the test set at that cut-off.

## Evaluation

Bankruptcies are rare, so a model that never predicts bankruptcy still reaches 94 % to 97 % accuracy. The main metrics are therefore AP and ROC-AUC, which measure the ranking of firms over all cut-offs. The false positive rate, false negative rate, recall, F1, accuracy and confusion matrix are reported at the selected cut-off.

## Repository layout

```
Bankruptcy_Prediction/
├── main.py                       # Builds the data, then trains and tests the four models
├── requirements.txt
├── Support_Files/
│   ├── Data/                     # Raw, cleaned and split data (not tracked)
│   ├── Cache/                    # Grid search results, reused by the next run (not tracked)
│   ├── Resources/
│   │   ├── IMPORTS.py            # Shared third-party imports
│   │   ├── CONFIG.py             # Paths, dates, horizons, definitions, delisting codes, hyperparameters
│   │   ├── STANDARD_NAMES.py     # Column renames to standard names
│   │   ├── RATIOS.py             # Financial ratios and market variables
│   │   ├── Data_Cleaner.py       # Builds the labelled dataset
│   │   ├── DATA_SPLIT.py         # Train / valid / test files per model and horizon, sets of variables
│   │   ├── Tools.py              # Shared helpers
│   │   ├── SELECTION.py          # Model and cut-off selection after the grid search
│   │   ├── LOGISTIC_REGRESSION.py
│   │   ├── NEURAL_NETWORK.py
│   │   ├── SVM.py
│   │   ├── XGB.py
│   │   ├── TABLES.py             # LaTeX tables of the report, from the CSV files
│   │   └── VISUALS.py            # Figures (HTML, SVG, PNG)
│   └── Results/
│       ├── Tables/               # Test scores and false positives by exit reason (CSV)
│       ├── Runs/                 # Saved model outputs (not tracked)
│       └── Visualizations/       # Charts (not tracked)
├── DOCUMENTATION/                # One flowchart per model (*_FLOW.md), LaTeX report and tables
├── AI_USE.md                     # Log of every AI-assisted request
└── README.md
```

## Getting started

### 1. Install

The project was developed on Python 3.14; the packages need Python 3.12 or later. `requirements.txt` lists the exact versions used:

```bash
git clone https://github.com/M-MaireHEC/Bankruptcy_Prediction.git
cd Bankruptcy_Prediction
python -m venv venv
venv\Scripts\activate          # Windows (source venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
```

No GPU is needed: the models run on the CPU by default. To train XGBoost on an NVIDIA GPU, set `USE_GPU = True` in `CONFIG.py` and install the CUDA build of PyTorch first:

```bash
pip install torch==2.15.0+cu134 --index-url https://download.pytorch.org/whl/cu134
```

### 2. Add the data

Put the WRDS extracts as Parquet files in `Support_Files/Data/Raw Data/Parquet/` (names set in `PARQUET_NAMES` in `CONFIG.py`). The build reads four of them: `quarterly_financials.parquet`, `stock_prices.parquet`, `CRSP_STOCKS.parquet` and `LINK_TABLE.parquet`. If you received the archive with the data and the cache, unzip it in `Support_Files/` instead.

### 3. Run

```bash
python main.py
```

This builds the dataset (`Support_Files/Data/Cleaned Data/master_12.parquet`), writes the split files, then trains and tests the four models. A full run takes several hours without the cache; grid search results already in the cache are reused.

One run covers one definition of bankruptcy. For both, run `main.py` once with `LABEL_SCHEME = "NARROW"` and once with `"BROAD"` in `CONFIG.py`. The definition is part of the file names, so the runs do not overwrite each other.

### 4. Tables and figures

```bash
python Support_Files/Resources/TABLES.py      # LaTeX tables, written to DOCUMENTATION/
python Support_Files/Resources/VISUALS.py     # Histograms of bankruptcies
```

The ROC and precision-recall charts are drawn during the model runs.

## Limitations

- The sample covers US-listed firms only. Results may not generalise to private firms or SMEs, the population studied in [2].
- Random forest, the most accurate model in [1], is not tested.
- A single observation is kept per firm and horizon.
- Models predict an exit exactly h months ahead, not at any time within the next h months.

## AI use

Every request made to the AI assistant during this project is logged, with its date, category and outcome, in [`AI_USE.md`](AI_USE.md).

## References

1. Barboza, F., Kimura, H., & Altman, E. (2017). Machine learning models and bankruptcy prediction. *Expert Systems with Applications*, 83, 405–417.
2. Shetty, S., Musa, M., & Brédart, X. (2022). Bankruptcy prediction using machine learning techniques. *Journal of Risk and Financial Management*, 15(1), 35.
3. Campbell, J. Y., Hilscher, J., & Szilagyi, J. (2008). In search of distress risk. *Journal of Finance*, 63(6), 2899–2939.

## License

Released under the [GNU AGPL v3](LICENSE).
