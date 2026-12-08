# XGBoost: how `XGB.py` works

```mermaid
flowchart TD
    START(["XGB_HANDLER()"]) --> LOOP{"Next horizon in HORIZONS?<br/>6, 12, 18, 24 months"}
    LOOP -- "no more" --> DRAW
    LOOP -- "h" --> LOAD

    subgraph AUTO["AUTO_XGB(horizon = h)"]
        direction TB
        LOAD["Load_Data_Split(model = XGBOOST)<br/>train / valid / test parquet files for h<br/>raw ratios, no _winsor files"] --> PREP["Prep_Data (DATA_SPLIT.py)<br/>PAPER, FULL, LAGS, MARKET feature sets on the rows with complete paper ratios<br/>gaps left as NaN, no flags, stats printed"]
        PREP --> SET["Fit_Set, once per feature set"]

        SET --> PAR["Parallel(n_jobs = N_JOBS)<br/>one worker per CPU core, one grid point each"]
        PAR --> CACHE{"XGB_Fit_Cached:<br/>same data, settings, code, CACHE_VERSION_XGB<br/>already in Support_Files/Cache?"}
        CACHE -- "yes" --> READ["Read validation AP, ROC AUC, best number of trees<br/>from the cache (no training)"]
        CACHE -- "no" --> GP["XGB_Fit(g): XGB_Model(g)<br/>fit with early stopping on VALID"]
        GP --> STORE["Store result in the cache"]
        READ --> BEST
        STORE --> BEST["Selection (SELECTION.py): top 50 g by validation AP<br/>top set = AP tied with the best (paired bootstrap)<br/>chosen g = best MCC in the top set; cut-off = its best MCC cut-off on VALID<br/>validation probabilities: refit on TRAIN, cached (Valid_Proba)"]

        BEST --> R1["Refit best g on TRAIN<br/>exactly n_estimators trees"]
        BEST --> R2["Refit best g on TRAIN + VALID<br/>exactly n_estimators trees, rows stacked"]
        R1 --> TEST["Predict on TEST<br/>AP and ROC AUC, errors at the cut-off"]
        R2 --> TEST
        TEST --> OUT["Return CURVES (per fit: train, train + valid), RESULTS, STATS<br/>DATA = Raw"]
    end

    OUT --> SAVE["Save the run to Results/Runs<br/>XGBoost_hM_12_GAP_NARROW.pkl"]
    SAVE --> LOOP

    subgraph DRAWG["Draw_Results(result)"]
        direction TB
        DRAW["ROC_Curve and PR_Curve per horizon<br/>one image per fit, two curves each"] --> TABLE["Results_Table (from LOGISTIC_REGRESSION.py)<br/>saved to Results/Tables as CSV"]
    end
    TABLE --> END(["Done"])

    REDRAW(["XGB_REDRAW()"]) --> LOADRUNS["Load the saved runs from Results/Runs<br/>(no training)"]
    LOADRUNS --> DRAW

    subgraph TRAIN["Inside XGB_Fit: XGB_Model(g).fit(train, eval_set = valid)"]
        direction TB
        T0["XGBClassifier: hist trees, one thread, seed fixed<br/>max_depth, learning_rate, reg_alpha from g<br/>scale_pos_weight = negatives / positives if balanced, else 1"] --> T1{"trees <= MAX_TREES_XGB (2000)?"}
        T1 -- "yes" --> T2["Add one tree fitted to the current errors"]
        T2 --> T3["Validation AUC-PR after the tree"]
        T3 --> T4{"Better than the best so far?"}
        T4 -- "yes" --> T5["best number of trees = this one"]
        T5 --> T1
        T4 -- "no" --> T6{"EARLY_STOP_PATIENCE_XGB (50) trees<br/>without improvement?"}
        T6 -- "no" --> T1
        T6 -- "yes" --> T7["Stop; predictions use the trees up to the best one"]
        T1 -- "no" --> T7
        T7 --> T8["Validation AP and ROC AUC (sklearn)<br/>returned with n_estimators = best + 1"]
    end

    GP -.-> T0
```

**Reading it**

- **Same steps as the other models.** Each horizon loads the split, builds the four feature sets, searches the grid on validation AP, refits the best settings and scores on test. The curves and CSV table use the same format as the logistic regression and the neural network, so the three can be compared directly.
- **Raw ratios only, one run per horizon.** Trees split on the order of the values, which asinh and winsorizing barely change, so the XGBoost split folder has no `_winsor` files. There is no winsorized run and no asinh vs winsorized chart. The table shows `DATA = Raw`.
- **The grid** (`GRID_XGB` in CONFIG.py): depth 2/4/6/8 × learning rate 0.01/0.05/0.1 × L1 penalty `reg_alpha` 0/0.1/1/10 × class weight None / balanced = 96 points, each fitted on all four feature sets. The number of trees is not in the grid: early stopping finds it.
- **Early stopping (dotted arrow):** trees are added one at a time, up to 2,000. XGBoost checks the validation AUC-PR after each tree and stops after 50 trees without improvement. The best tree count is stored as `n_estimators`. The validation AP used to compare grid points is then computed with sklearn, the same way as for the other models.
- **Refits use exactly the best tree count**, so the train-only refit gives the same model that won the grid search. The train + valid refit uses the same count on more rows, with `scale_pos_weight` recomputed on those rows when balanced.
- **Parallel:** grid points are spread over the CPU cores (`N_JOBS = -1` = all cores), one XGBoost thread per model. Results come back in grid order, so the chosen settings don't depend on the number of workers.
- **Cache:** each grid result is stored in `Support_Files/Cache`. A rerun with the same data and settings reads it back instead of training. After changing `XGB_Model`, raise `CACHE_VERSION_XGB` in CONFIG.py.
- **Saved runs:** each horizon's scores and test probabilities go to `Results/Runs`. `XGB_REDRAW()` rebuilds the charts and the table from them without training.
- **Running it directly:** the `__main__` block imports `XGB` and calls the handler through it, because the parallel workers can import the module but not the script's `__main__`.
- **Selection (SELECTION.py).** The 50 grid points with the best validation AP are compared to the best one with a paired, stratified bootstrap of the validation rows (1,000 resamples). Those whose AP is not clearly lower form the top set. In the top set, the model with the best MCC at its own best cut-off on validation is kept, and that cut-off is applied unchanged on test. The table adds the top-set size, whether the best AP was kept, the cut-off, and on test: flagged firms, TP / FP / FN / TN, precision and recall at the cut-off, FPR (healthy firms flagged), FNR (exits missed), FDR (flags that are wrong), MCC and F-beta. Settings are in CONFIG.py (`TOP_K_CANDIDATES`, `N_BOOT`, `TIE_ALPHA`, `CUTOFF_METRIC`, `FBETA`).
