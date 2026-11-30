# 📉 Predicting US Firm Bankruptcy

> **Can a machine see a bankruptcy coming before the market does?**
> This project puts that claim to the test on almost a century of US stock market data.

*Advanced Data Analysis project · Martin Maire*

---

## 🧭 The question

Studies report that machine learning predicts firm bankruptcy far better than the classic models:

| Study | Sample | Result |
|---|---|---|
| Barboza, Kimura & Altman (2017) [1] | North American firms | Random forest **87 %** test accuracy, against 76 % for logistic regression and 52 % for discriminant analysis |
| Shetty, Musa & Brédart (2022) [2] | Belgian SMEs | Only **three financial ratios** reach 82–83 % accuracy; more complex models add little |

So which is it: do we need heavy machinery, or do three ratios do the job? This project checks both claims on **US listed equities**.

## 🎯 Aims

1. **Replicate.** Does machine learning reach the reported ~87 % accuracy on US equities?
2. **Transfer.** Do the three Belgian ratios (**return on assets**, **current ratio**, **solvency ratio**) work as well for US firms?
3. **Extend.** Does more information (other financial ratios, stock returns) improve the prediction?

## 🗄️ Data

| Source | Content |
|---|---|
| **CRSP** | Monthly stock prices and returns for US equities, 1927–2025 |
| **Compustat** | Financial statements, annual and quarterly |
| **Compustat–CRSP link table** | Firm identifiers and deletion (delisting) reasons and dates |

Bankruptcies are identified from the delisting codes. The raw data comes from WRDS under licence and is **not included** in this repository.

## 🔧 How the pipeline works

```mermaid
flowchart LR
    A[Quarterly financials<br/>Compustat] --> B[Clean and rename<br/>to standard names]
    B --> C[Lag 3 months<br/>to the date the data was public]
    D[Monthly prices<br/>CRSP] --> E[Join on GVKEY + DATE<br/>forward-fill per firm]
    C --> E
    F[Link table<br/>deletion reasons] --> G[Exit events<br/>last trade, exit date]
    D --> G
    E --> H[Exit labels<br/>EXIT_3M ... EXIT_24M]
    G --> H
    H --> I[Models]
```

A few design choices keep the results honest:

- **No look-ahead.** Financial statements are lagged by 3 months (`LAG_MONTH`), so a model only sees what investors could actually see on that date.
- **Several horizons.** Each firm-month gets a label `EXIT_<h>M` for h = 3, 6, …, 24 months: "will this firm exit within h months, and why?"
- **Trusted timing only.** A delisting is used only if the deletion date falls within 12 months of the last trade (`MAX_GAP_MONTHS`). Otherwise the price may have stopped for a data gap, and the label is set to `UNKNOWN` and left out of training.
- **Leak-proof labels.** All future information (deletion date, reason, last trade) is dropped once the labels are built.
- **Time-based split.** Models train on earlier years and are tested on later ones, never on a random shuffle.

## 🤖 Models

| Model | Role |
|---|---|
| Logistic regression | Benchmark |
| XGBoost | Gradient-boosted trees |
| Support vector machine | Margin-based classifier |
| Neural network | Non-linear learner |

## 📏 Evaluation

Bankruptcies are rare: a model that always says "no bankruptcy" is right almost every time and useless. Results therefore report **AUC** and **error rates** (missed bankruptcies and false alarms) alongside accuracy.

## 📁 Repository layout

```
Bankrupcy_Prediction/
├── Support_Files/
│   ├── Data/                 # Raw and cleaned data (not tracked)
│   └── Resources/
│       ├── CONFIG.py         # Paths, lag, horizons, shared constants
│       ├── STANDARD_NAMES.py # Column renames, delisting code meanings
│       ├── Tools.py          # Shared helpers (joins, readers)
│       └── Data_Cleaner.py   # Builds the labelled firm-month dataset
├── AI_USE.md                 # Log of every AI-assisted request
└── README.md
```

## 🚀 Getting started

The project uses [Polars](https://pola.rs/), [PyArrow](https://arrow.apache.org/docs/python/) and [Vortex](https://vortex.dev/).

```bash
python -m venv venv
venv\Scripts\activate          # Windows (source venv/bin/activate on macOS/Linux)
pip install polars pyarrow vortex-data
```

Put the WRDS extracts as Parquet files in `Support_Files/Data/Raw Data/Parquet/` (file names are listed in `PARQUET_NAMES` in `CONFIG.py`), then build the dataset:

```bash
cd Support_Files/Resources
python Data_Cleaner.py
```

## ⚠️ Limitations

The sample covers **US listed equities only**. Results may not carry over to private firms or SMEs, which are exactly where the Belgian study [2] was run.

## 🤝 AI use

Every request made to the AI assistant during this project is logged, with its date, category and outcome, in [`AI_USE.md`](AI_USE.md).

## 📚 References

1. Barboza, F., Kimura, H., & Altman, E. (2017). Machine learning models and bankruptcy prediction. *Expert Systems with Applications*, 83, 405–417.
2. Shetty, S., Musa, M., & Brédart, X. (2022). Bankruptcy prediction using machine learning techniques. *Journal of Risk and Financial Management*, 15(1), 35.

## 📄 License

Released under the [GNU AGPL v3](LICENSE).
