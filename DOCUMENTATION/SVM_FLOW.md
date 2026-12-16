# Support vector machine: how `SVM.py` works

```mermaid
flowchart TD
    START(["SVM_HANDLER()"]) --> LOOP{"Next horizon in HORIZONS?<br/>3, 6, 12, 18, 24 months"}
    LOOP -- "no more" --> DRAW
    LOOP -- "h" --> WLOOP{"winsor = False, then True"}
    WLOOP -- "both done" --> LOOP
    WLOOP --> LOAD

    subgraph AUTO["AUTO_SVM(horizon = h, winsor)"]
        direction TB
        LOAD["Load_Data_Split(model = SVM)<br/>train / valid / test parquet files for h<br/>(_winsor files when winsor = True)"] --> PREP["Prep_Data(flags = True) (DATA_SPLIT.py)<br/>PAPER, FULL, LAGS, MARKET feature sets on the rows with complete paper ratios<br/>gaps filled with the training median + _MISSING flags, stats printed"]
        PREP --> SET["Fit_Set, once per feature set"]

        SET --> PAR["Parallel(n_jobs = GRID_N_JOBS)<br/>one worker per CPU core, one grid point each"]
        PAR --> CACHE{"SVM_Fit_Cached:<br/>same data, settings, code, CACHE_VERSION_SVM<br/>already in Support_Files/Cache?"}
        CACHE -- "yes" --> READ["Read validation AP, ROC AUC and validation scores<br/>from the cache (no training)"]
        CACHE -- "no" --> GP["SVM_Fit(g): SVM_Model(g)<br/>fit on TRAIN, decision_function on VALID"]
        GP --> STORE["Store result in the cache"]
        READ --> BEST
        STORE --> BEST["Selection (SELECTION.py): top 50 g by validation AP (all 44 here)<br/>top set = AP tied with the best (paired bootstrap)<br/>chosen g = best MCC in the top set; cut-off = its best MCC cut-off on VALID<br/>validation scores come straight from the grid search (no refit)"]

        BEST --> R1["Refit best g on TRAIN"]
        BEST --> R2["Refit best g on TRAIN + VALID<br/>rows stacked, scaler refit on them"]
        R1 --> TEST["Score TEST with decision_function<br/>AP and ROC AUC, errors at the cut-off, FP reasons"]
        R2 --> TEST
        TEST --> OUT["Return CURVES (per fit: train, train + valid), RESULTS, STATS, WINSOR"]
    end

    OUT --> SAVE["Save the run to Results/Runs<br/>SVM_hM(_Winsorized)_12_GAP_NARROW.pkl"]
    SAVE --> WLOOP

    subgraph DRAWG["Draw_Results(result)"]
        direction TB
        DRAW["ROC_Curve and PR_Curve per run<br/>one image per fit, two curves each"] --> TABLE["Results_Table and FP_Reasons_Table (from LOGISTIC_REGRESSION.py)<br/>saved to Results/Tables as CSV"]
        TABLE --> WIN["Winsor_Comparison<br/>asinh vs winsorized across horizons, one image per fit"]
    end
    WIN --> END(["Done"])

    REDRAW(["SVM_REDRAW()"]) --> LOADRUNS["Load the saved runs from Results/Runs<br/>(no training)"]
    LOADRUNS --> DRAW

    subgraph MODEL["Inside SVM_Model(g): make_pipeline(StandardScaler, SVM)"]
        direction TB
        M0["StandardScaler fit on the rows the pipeline is fit on"] --> M1{"g['kernel']?"}
        M1 -- "linear" --> M2["LinearSVC (liblinear)<br/>primal solver (dual = False), squared hinge loss<br/>C, class_weight from g; max_iter = MAX_ITER_SVM (5000)"]
        M1 -- "rbf" --> M3["SVC (libsvm), Gaussian kernel<br/>C, gamma, class_weight from g<br/>kernel cache CACHE_SIZE_SVM (1000 MB)"]
        M2 --> M4["Score = decision_function<br/>signed distance to the margin, higher = more likely to exit"]
        M3 --> M4
    end

    GP -.-> M0
```

**Reading it**

- **Same steps as the logistic regression and the neural network.** Each horizon runs on the asinh files, then on the `_winsor` files (raw ratios winsorized, a robustness check). Each run loads the split, builds the four feature sets, searches the grid on validation AP, refits the best settings and scores on test. Charts, the CSV tables and the asinh vs winsorized comparison use the same format, so all four models can be compared directly.
- **No missing values.** SVMs cannot take NaN, so `Prep_Data(flags=True)` fills the gaps with the training median, and the `_MISSING` flags keep the fact that a value was missing.
- **Scores, not probabilities.** The model outputs `decision_function`, the signed distance to the margin. AP, ROC AUC and the cut-off search in SELECTION.py only need a ranking, so no probabilities are computed. `SVC(probability=True)` would run an internal 5-fold Platt scaling: about 5 times slower and not reproducible. The cut-off in the tables is therefore on the decision-function scale, not between 0 and 1.
- **The grid** (`GRID_SVM` in CONFIG.py) has two sub-grids, because `gamma` means nothing for a linear kernel:
  - linear: `C` 0.0001 / 0.001 / 0.01 / 0.1 / 1 / 10 × class weight None / balanced = 12 points
  - RBF: `C` 0.01 / 0.1 / 1 / 10 × `gamma` "scale" / 0.001 / 0.01 / 0.1 × class weight = 32 points

  That makes 44 points, each fitted on all four feature sets. `C` is the penalty on margin violations (small = wide, smooth margin; large = follows the training rows closely). `gamma` is the reach of one row in the RBF kernel.
- **Linear kernel uses LinearSVC.** `SVC(kernel="linear")` goes through libsvm and slows down sharply as C grows: on the 12M MARKET set it took 8 s at C = 0.01, 29 s at C = 1 and over 9 minutes at C = 100 (C = 100 is not in the current grid). `LinearSVC` takes 1–2 s at every C and gave the same validation AP (about 0.375). It differs slightly: squared hinge loss and a primal solver, which suits data with far more rows than columns.
- **No early stopping, so no extra refit for selection.** An SVM has no epoch or tree count to tune on validation. The grid search already returns each point's validation scores, and the bootstrap selection uses them directly. The XGBoost and neural network pipelines need a separate refit (`Valid_Proba`) for that.
- **Refits.** The chosen settings are refit on train, and on train + valid with the scaler refit on the stacked rows. The cut-off chosen on validation from the train fit is applied unchanged to both, since no other unseen data is left to choose it on.
- **Parallel:** grid points are spread over the CPU cores (`GRID_N_JOBS`: all cores, or `QUIET_N_JOBS` when `LIMIT_CPU_LOAD` is True). Results come back in grid order, so the chosen settings don't depend on the number of workers. Each RBF worker can use up to `CACHE_SIZE_SVM` MB of kernel cache, so RAM use grows with the number of workers.
- **Cache:** each grid result (AP, ROC AUC, settings, validation scores) is stored in `Support_Files/Cache/SVM`. A rerun with the same data and settings reads it back instead of training. After changing `SVM_Model` or `SVM_Fit`, raise `CACHE_VERSION_SVM` in CONFIG.py. `Sync_Cache` checks the first grid point in the main process before the workers start. The cache key depends on how the arrays reach the function (loky passes large arrays to the workers as memmaps), so only a rerun through `Parallel` with `n_jobs ≠ 1` finds the stored results.
- **Saved runs:** each run's scores and test scores go to `Results/Runs`. `SVM_REDRAW()` rebuilds every chart and table from them without training.
- **False positives by reason.** For each final model, the healthy firms flagged at the cut-off are counted by their exit reason (`FP_Reasons`), saved to `SVM_FP_reasons_<RUN_TAG>.csv`.
- **Running it directly:** the `__main__` block imports `SVM` and calls the handler through it, because the parallel workers can import the module but not the script's `__main__`.
- **Selection (SELECTION.py).** The 50 grid points with the best validation AP are compared to the best one with a paired, stratified bootstrap of the validation rows (1,000 resamples). Those whose AP is not clearly lower form the top set. In the top set, the model with the best MCC at its own best cut-off on validation is kept, and that cut-off is applied unchanged on test. The table adds the top-set size, whether the best AP was kept, the cut-off, and on test: flagged firms, TP / FP / FN / TN, precision and recall at the cut-off, FPR (healthy firms flagged), FNR (exits missed), FDR (flags that are wrong), MCC and F-beta. Settings are in CONFIG.py (`TOP_K_CANDIDATES`, `N_BOOT`, `TIE_ALPHA`, `CUTOFF_METRIC`, `FBETA`). With 44 grid points, every point is a candidate.
