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
            PREP["Three feature sets, rows with any null ratio dropped"] --> PAPER["PAPER: RATIOS_PAPER, its complete rows"]
            PREP --> FULL["FULL: all RATIOS, their complete rows"]
            FULL --> PFULL["PAPER_FULL: RATIOS_PAPER on the FULL rows"]
            PAPER --> STATS["Print rows, bankrupt rows, bankrupt share per set"]
            FULL --> STATS
            PFULL --> STATS
        end

        STATS --> GRID{"Next grid point g in GRID_LOGISTIC?<br/>C x l1_ratio x class_weight"}
        GRID -- "C = inf and l1_ratio > 0" --> GRID
        GRID -- "g" --> PIPE["Logit_Pipeline(g), once per feature set (Fit_Set)"]
        PIPE --> FIT["Fit on TRAIN"]
        FIT --> VAL["Predict on VALID<br/>store AP and ROC AUC with g"]
        VAL --> GRID
        GRID -- "grid done" --> BEST["Best g per feature set = highest validation AP"]

        BEST --> R1["Refit best g on TRAIN"]
        BEST --> R2["Refit best g on TRAIN + VALID<br/>(clone, rows stacked)"]
        R1 --> TEST["Predict on TEST<br/>AP and ROC AUC"]
        R2 --> TEST
        TEST --> OUT["Return CURVES (per fit: train, train + valid), RESULTS, STATS"]
    end

    OUT --> PLOT["ROC_Curve and PR_Curve (VISUALS.py)<br/>one image per fit, three curves each<br/>saved as SVG, PNG, HTML"]
    PLOT --> WLOOP

    subgraph SOLVER["Inside Logit_Pipeline(g): StandardScaler, then the solver picked by l1_ratio"]
        direction LR
        S0{"l1_ratio"} -- "0 (L2, or none if C = inf)" --> LBFGS["sklearn LogisticRegression<br/>solver lbfgs"]
        S0 -- "1 (L1)" --> LIB["sklearn LogisticRegression<br/>solver liblinear, intercept_scaling 100"]
        S0 -- "between 0 and 1 (elastic-net)" --> EN["ElasticNet_Logit<br/>w = u - v, u, v >= 0<br/>minimised with SciPy L-BFGS-B"]
    end

    PIPE -.-> S0
```

**Reading it**

- Each horizon runs the same steps: load the split, keep the complete rows, search the grid on validation, refit the best settings, score on test, draw the curves.
- The grid has 8 values of C × 11 of l1_ratio × 2 of class_weight = 176 points. The 20 points with C = inf and l1_ratio > 0 are skipped, since a penalty mix means nothing without a penalty. That leaves 156 points, each fitted on the three feature sets.
- The best settings are picked on validation **average precision**. ROC AUC is stored too, but not used to choose.
- Two final models per feature set, one fit on train and one on train + valid. All six are scored on test, in `RESULTS`. Each fit gets its own ROC and PR image (`..._fit_train` and `..._fit_train_valid`), comparing the three feature sets.
- FULL keeps fewer rows than PAPER, so PAPER vs FULL mixes two effects. FULL vs PAPER_FULL uses the same rows, so the gap between them is what the extra ratios add.
- Every horizon runs twice: on the asinh files and on the `_winsor` files (raw ratios clipped at the training 1% / 99% cut-offs). `Winsor_Comparison` plots both across horizons, solid for asinh and dashed for winsorized.
- Images are saved under `<file type>/<chart type>/<max gap>/<horizon>`, e.g. `PNG/ROC/12_MAX_GAP/3M/` (`Visual_Dir` in CONFIG.py). Histograms and the winsor comparison have no horizon folder.
- The dotted arrow shows the solver choice inside every `Logit_Pipeline` call. Elastic-net uses `ElasticNet_Logit` because sklearn's saga stalled on the balanced full set.
