# Logistic regression: how `LOGISTIC_REGRESSION.py` works

```mermaid
flowchart TD
    START(["LOGISTIC_HANDLER()"]) --> LOOP{"Next horizon in HORIZONS?<br/>3, 6, 9, ..., 24 months"}
    LOOP -- "no more" --> TABLE["Results_Table: one row per horizon, data, set, fit<br/>saved to Results/Tables as CSV"]
    TABLE --> WIN["Winsor_Comparison (VISUALS.py)<br/>asinh vs winsorized AP and ROC AUC across horizons, one image per fit"]
    WIN --> END(["Done"])
    LOOP -- "h" --> WLOOP{"winsor = False, then True"}
    WLOOP --> LOAD

    subgraph AUTO["AUTO_LOGISTIC_REGRESSION(horizon = h, winsor)"]
        direction TB
        LOAD["Load_Data_Split<br/>train / valid / test parquet files for h<br/>(_winsor files when winsor = True)"] --> PREP

        subgraph PREPG["Prep_Data (DATA_SPLIT.py)"]
            PREP["Rows where the paper ratios are complete<br/>(same rows for every feature set)"] --> PAPER["PAPER: RATIOS_PAPER + their flags"]
            PREP --> FULL["FULL: all RATIOS, gaps filled with the training median<br/>+ _LOW / _HIGH / _MISSING flags"]
            PREP --> LAGS["LAGS: FULL + 3/6/9/12M lags of every ratio<br/>+ geometric returns over 3/6/9/12M, same gap handling"]
            PREP --> MARKET["MARKET: LAGS + market variables<br/>(MLEV, NIMTA, CASHMTA, MB, BOOK_LEV, RSIZE,<br/>PRICE_LOG, SIGMA_12M, EXRET_3M / 12M)"]
            PAPER --> STATS["Print rows, bankrupt rows, bankrupt share per set"]
            FULL --> STATS
            LAGS --> STATS
            MARKET --> STATS
        end

        STATS --> GRID{"Next grid point g in GRID_LOGISTIC?<br/>C x l1_ratio x class_weight"}
        GRID -- "C = inf and l1_ratio > 0" --> GRID
        GRID -- "g" --> PIPE["Logit_Pipeline(g), once per feature set (Fit_Set)"]
        PIPE --> FIT["Fit on TRAIN"]
        FIT --> VAL["Predict on VALID<br/>store AP and ROC AUC with g"]
        VAL --> GRID
        GRID -- "grid done" --> BEST["Selection (SELECTION.py): top 50 g by validation AP<br/>top set = AP tied with the best (paired bootstrap)<br/>chosen g = best MCC in the top set; cut-off = its best MCC cut-off on VALID"]

        BEST --> R1["Refit best g on TRAIN"]
        BEST --> R2["Refit best g on TRAIN + VALID<br/>(clone, rows stacked)"]
        R1 --> TEST["Predict on TEST<br/>AP and ROC AUC, errors at the cut-off"]
        R2 --> TEST
        TEST --> OUT["Return CURVES (per fit: train, train + valid), RESULTS, STATS"]
    end

    OUT --> PLOT["ROC_Curve and PR_Curve (VISUALS.py)<br/>one image per fit, three curves each<br/>saved as SVG, PNG, HTML"]
    PLOT --> WLOOP

    subgraph SOLVER["Inside Logit_Pipeline(g): StandardScaler, then the solver picked by l1_ratio"]
        direction LR
        S0{"l1_ratio"} -- "0 (L2, or none if C = inf)" --> LBFGS["sklearn LogisticRegression<br/>solver lbfgs"]
        S0 -- "above 0 (elastic-net, or L1 at 1)" --> EN["ElasticNet_Logit<br/>w = u - v, u, v >= 0<br/>minimised with SciPy L-BFGS-B"]
    end

    PIPE -.-> S0
```

**Reading it**

- Each horizon runs the same steps: load the split, keep the rows with complete paper ratios, search the grid on validation, refit the best settings, score on test, draw the curves.
- The grid has 8 values of C × 11 of l1_ratio × 2 of class_weight = 176 points. The 20 points with C = inf and l1_ratio > 0 are skipped, since a penalty mix means nothing without a penalty. That leaves 156 points, each fitted on every feature set (PAPER, FULL, LAGS, MARKET).
- The best settings are picked on validation **average precision**. ROC AUC is stored too, but not used to choose.
- Two final models per feature set, one fit on train and one on train + valid. All four are scored on test, in `RESULTS`. Each fit gets its own ROC and PR image (`..._fit_train` and `..._fit_train_valid`), comparing the feature sets.
- All four sets use the same rows, so the gap between two sets is what the extra columns add. The paper ratios are never changed: LAGS and MARKET only add columns on top of them. MARKET adds the market variables of Shumway (2001) and Campbell, Hilscher & Szilagyi (2008), built in `Data_Cleaner.Market_Vars` and `RATIOS.Compute_Market_Ratios`; the market is the value-weighted average of the non-ADR stocks, with ADR share counts divided by their ADR ratio.
- PAPER and FULL use the same rows, so the gap between them is what the extra ratios add. A missing extra ratio no longer drops the row: it is filled with the training median and flagged by `<ratio>_MISSING`, since distressed firms report less. The `_LOW` / `_HIGH` tail flags are model inputs too.
- Labels follow `LABEL_SCHEME` in CONFIG.py: NARROW (bankruptcy / liquidation = 1, distress delistings LOW_PRICE / INSUFFICIENT_CAPITAL / INSUFFICIENT_FLOAT left out) or BROAD (those delistings = 1). The scheme is part of every split, run, table and chart name.
- `FP_Reasons_Table` saves the false positives at the cut-off by exit reason (`..._FP_reasons_<tag>.csv`).
- Every horizon runs twice: on the asinh files and on the `_winsor` files (raw ratios clipped at the training 1% / 99% cut-offs). `Winsor_Comparison` plots both across horizons, solid for asinh and dashed for winsorized.
- Images are saved under `<file type>/<chart type>/<max gap>/<horizon>`, e.g. `PNG/ROC/12_MAX_GAP_NARROW/3M/` (`Visual_Dir` in CONFIG.py). Histograms and the winsor comparison have no horizon folder.
- The dotted arrow shows the solver choice inside every `Logit_Pipeline` call. Elastic-net uses `ElasticNet_Logit` because sklearn's saga stalled on the balanced full set. Pure L1 uses it too: sklearn's liblinear updates one coefficient at a time and crawled on the LAGS set (a ratio and its lags are strongly correlated), over 5 minutes for a single grid point, against 2 seconds or less with L-BFGS-B and the same AP on FULL.
- **Selection (SELECTION.py).** The 50 grid points with the best validation AP are compared to the best one with a paired, stratified bootstrap of the validation rows (1,000 resamples). Those whose AP is not clearly lower form the top set. In the top set, the model with the best MCC at its own best cut-off on validation is kept, and that cut-off is applied unchanged on test. The table adds the top-set size, whether the best AP was kept, the cut-off, and on test: flagged firms, TP / FP / FN / TN, precision and recall at the cut-off, FPR (healthy firms flagged), FNR (exits missed), FDR (flags that are wrong), MCC and F-beta. Settings are in CONFIG.py (`TOP_K_CANDIDATES`, `N_BOOT`, `TIE_ALPHA`, `CUTOFF_METRIC`, `FBETA`).
