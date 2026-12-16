# Predicting US Firm Bankruptcy

This project tests whether machine learning models predict the bankruptcy of US listed firms more accurately than conventional models, using CRSP and Compustat data from 1927 to 2025.

Advanced Data Analysis project, Martin Maire.

## Research question

Prior studies report that machine learning outperforms conventional bankruptcy prediction models:

| Study | Sample | Result |
|---|---|---|
| Barboza, Kimura & Altman (2017) [1] | North American firms | Random forest 87 % test accuracy, against 76 % for logistic regression and 52 % for discriminant analysis |
| Shetty, Musa & Brédart (2022) [2] | Belgian SMEs | Only three financial ratios reach 82–83 % accuracy; more complex models add little |

This project tests both findings on US listed equities.

## Aims

1. Verify whether machine learning reaches the reported accuracy of about 87 % on US equities.
2. Test whether the three ratios from the Belgian study (return on assets, current ratio, solvency ratio) perform as well for US firms.
3. Test whether additional information (other financial ratios, stock returns) improves accuracy.

## Data

| Source | Content |
|---|---|
| CRSP | Monthly stock prices and returns for US equities, 1927–2025, and the reason and date each security was delisted |
| Compustat | Financial statements, annual and quarterly |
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

Bankruptcies with a usable exit date (`EXIT_FLAG`, 24-month timing window):

| Period | Compustat only | Compustat + CRSP |
|---|---|---|
| 1970–2000 | 175 | 821 |
| 2001–2015 | 35 | 343 |
| 2016–2025 | 109 | 199 |

## Data pipeline

```mermaid
flowchart LR
    A[Quarterly financials<br/>Compustat] --> B[Clean and rename<br/>to standard names]
    B --> C[Lag 3 months<br/>to the date the data was public]
    D[Monthly prices<br/>CRSP] --> E[Join on GVKEY + DATE<br/>forward-fill per firm]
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
- **Prediction horizons.** `EXIT_FLAG` holds the exit reason on the firm's last trading row (the event). For h = 3, 6, …, 24 months, `EXIT_<h>M` holds the same reason on one row only: the row h months before the event (or the closest earlier row, at most 3 months earlier). Selecting the rows where `EXIT_<h>M` is filled gives the data the model sees h months before the exit. Within each train / validation / test period, firms whose last row is not an exit are marked `SURVIVED` in the same positions. A firm that exits in a later period counts as a survivor in the earlier one, so no label comes from outside the period.
- **Exit timing check.** A delisting is used only if it can be dated close to the last trade, within `MAX_GAP_MONTHS` (12 or 24): the Compustat deletion date up to that many months after the last trade, or the CRSP delisting date that many months on either side (a stock can keep trading over the counter after the exchange drops it). Otherwise the price may have stopped for a data gap, and the label is set to `UNKNOWN` and left out of training. A CRSP-only delisting long before the last trade is a security leaving the exchange while the firm keeps trading, so it is not counted as an exit.
- **No label leakage.** All future information (deletion dates, reasons and their source, last trade) is dropped once the labels are built.
- **Time-based split.** Models train on earlier years and are tested on later ones, not on a random split.

## Models

| Model | Role | Data | How it works |
|---|---|---|---|
| Logistic regression | Benchmark | Asinh ratios + flags; winsorized check | [LOGISTIC_REGRESSION_FLOW.md](DOCUMENTATION/LOGISTIC_REGRESSION_FLOW.md) |
| XGBoost | Gradient-boosted trees | Raw ratios, gaps left as NaN | [XGB_FLOW.md](DOCUMENTATION/XGB_FLOW.md) |
| Support vector machine | Margin-based classifier, linear and RBF kernels | Asinh ratios + flags; winsorized check | [SVM_FLOW.md](DOCUMENTATION/SVM_FLOW.md) |
| Neural network | Non-linear learner | Asinh ratios + flags; winsorized check | [NEURAL_NETWORK_FLOW.md](DOCUMENTATION/NEURAL_NETWORK_FLOW.md) |

All four follow the same steps for each horizon and feature set (PAPER, FULL, LAGS, MARKET): grid search on validation AP, selection of a model and cut-off (`SELECTION.py`), refit on train and on train + valid, then scores on test.

## Evaluation

Bankruptcies are rare, so a model that never predicts bankruptcy still reaches high accuracy. Results therefore report AUC and error rates (type I and type II errors) alongside accuracy.

## Repository layout

```
Bankrupcy_Prediction/
├── Support_Files/
│   ├── Data/                 # Raw and cleaned data (not tracked)
│   └── Resources/
│       ├── IMPORTS.py        # Shared third-party imports
│       ├── CONFIG.py         # Paths, lag, horizons, Compustat and CRSP delisting codes
│       ├── STANDARD_NAMES.py # Column renames to standard names
│       ├── RATIOS.py         # Financial ratios (ROA, current ratio, solvency, ...)
│       ├── Data_Cleaner.py   # Builds the labelled firm-month dataset
│       ├── Tools.py          # Shared helpers (reads the cleaned dataset, builds it if missing)
│       ├── DATA_SPLIT.py     # Train / valid / test files per model and horizon, feature sets
│       ├── SELECTION.py      # Model and cut-off selection after the grid search
│       ├── LOGISTIC_REGRESSION.py
│       ├── XGB.py
│       ├── SVM.py
│       ├── NEURAL_NETWORK.py
│       ├── main.py           # Builds the data and runs the models
│       └── VISUALS.py        # Figures for the report (HTML, SVG, PNG)
├── DOCUMENTATION/            # One flowchart per model (*_FLOW.md)
├── AI_USE.md                 # Log of every AI-assisted request
└── README.md
```

## Getting started

The project uses [Polars](https://pola.rs/), [PyArrow](https://arrow.apache.org/docs/python/), [Vortex](https://vortex.dev/) and [Plotly](https://plotly.com/python/) (with [Kaleido](https://github.com/plotly/Kaleido) to export static images).

```bash
python -m venv venv
venv\Scripts\activate          # Windows (source venv/bin/activate on macOS/Linux)
pip install polars pyarrow vortex-data plotly kaleido
```

Put the WRDS extracts as Parquet files in `Support_Files/Data/Raw Data/Parquet/` (file names are listed in `PARQUET_NAMES` in `CONFIG.py`), then build the dataset:

```bash
cd Support_Files/Resources
python Data_Cleaner.py
```

This writes `Support_Files/Data/Cleaned Data/master_<MAX_GAP_MONTHS>.parquet`. Rebuild after changing `MAX_GAP_MONTHS` or the delisting codes in `CONFIG.py`. The figures are then produced with `python VISUALS.py`.

## Limitations

The sample covers US listed equities only. Results may not generalise to private firms or SMEs, the population studied in [2].

## AI use

Every request made to the AI assistant during this project is logged, with its date, category and outcome, in [`AI_USE.md`](AI_USE.md).

## References

1. Barboza, F., Kimura, H., & Altman, E. (2017). Machine learning models and bankruptcy prediction. *Expert Systems with Applications*, 83, 405–417.
2. Shetty, S., Musa, M., & Brédart, X. (2022). Bankruptcy prediction using machine learning techniques. *Journal of Risk and Financial Management*, 15(1), 35.

## License

Released under the [GNU AGPL v3](LICENSE).
