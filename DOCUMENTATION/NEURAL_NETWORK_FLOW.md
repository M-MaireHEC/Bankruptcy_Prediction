# Neural network: how `NEURAL_NETWORK.py` works

```mermaid
flowchart TD
    START(["NEURAL_NETWORK_HANDLER()"]) --> LOOP{"Next horizon in HORIZONS?<br/>6, 12, 18, 24 months"}
    LOOP -- "no more" --> DRAW
    LOOP -- "h" --> WLOOP{"winsor = False, then True"}
    WLOOP -- "both done" --> LOOP
    WLOOP --> LOAD

    subgraph AUTO["AUTO_NEURAL_NETWORK(horizon = h, winsor)"]
        direction TB
        LOAD["Load_Data_Split(model = NEURAL)<br/>train / valid / test parquet files for h<br/>(_winsor files when winsor = True)"] --> PREP["Prep_Data (DATA_SPLIT.py)<br/>PAPER, FULL, LAGS, MARKET feature sets on the rows with complete paper ratios<br/>gaps filled with the training median + flags, stats printed"]
        PREP --> SET["Fit_Set, once per feature set"]

        SET --> PAR["Parallel(n_jobs = N_JOBS)<br/>one worker per CPU core, one grid point each"]
        PAR --> CACHE{"Grid_Point_Cached:<br/>same data, settings, code, CACHE_VERSION<br/>already in Support_Files/Cache?"}
        CACHE -- "yes" --> READ["Read validation AP, ROC AUC, best epoch<br/>from the cache (no training)"]
        CACHE -- "no" --> GP["Grid_Point(g): NN_Classifier(**g)<br/>fit with early stopping on VALID"]
        GP --> STORE["Store result in the cache"]
        READ --> BEST
        STORE --> BEST["Selection (SELECTION.py): top 50 g by validation AP<br/>top set = AP tied with the best (paired bootstrap)<br/>chosen g = best MCC in the top set; cut-off = its best MCC cut-off on VALID<br/>validation probabilities: refit on TRAIN, cached (Valid_Proba)"]

        BEST --> R1["Refit best g on TRAIN<br/>exactly best-epoch epochs"]
        BEST --> R2["Refit best g on TRAIN + VALID<br/>exactly best-epoch epochs, rows stacked"]
        R1 --> TEST["Predict on TEST<br/>AP and ROC AUC, errors at the cut-off"]
        R2 --> TEST
        TEST --> OUT["Return CURVES (per fit: train, train + valid), RESULTS, STATS"]
    end

    OUT --> SAVE["Save the run to Results/Runs<br/>Neural_network_hM(_Winsorized)_12_GAP_NARROW.pkl"]
    SAVE --> WLOOP

    subgraph DRAWG["Draw_Results(result)"]
        direction TB
        DRAW["ROC_Curve and PR_Curve per run<br/>one image per fit, two curves each"] --> TABLE["Results_Table (from LOGISTIC_REGRESSION.py)<br/>saved to Results/Tables as CSV"]
        TABLE --> WIN["Winsor_Comparison<br/>asinh vs winsorized across horizons, one image per fit"]
    end
    WIN --> END(["Done"])

    REDRAW(["NEURAL_NETWORK_REDRAW()"]) --> LOADRUNS["Load the saved runs from Results/Runs<br/>(no training)"]
    LOADRUNS --> DRAW

    subgraph TRAIN["Inside NN_Classifier.fit(x, y, x_valid, y_valid)"]
        direction TB
        T0["StandardScaler fit on the training rows<br/>float32 tensors, seed fixed<br/>Net(layers, activations), Adam(lr), BCEWithLogitsLoss"] --> T1{"epoch <= MAX_EPOCHS (100)?"}
        T1 -- "yes" --> T2["One pass over shuffled mini-batches of batch_size"]
        T2 --> T3["Validation AP after the epoch"]
        T3 --> T4{"Better than the best so far?"}
        T4 -- "yes" --> T5["Keep a copy of the weights<br/>best epoch = this epoch"]
        T5 --> T1
        T4 -- "no" --> T6{"EARLY_STOP_PATIENCE (10) epochs<br/>without improvement?"}
        T6 -- "no" --> T1
        T6 -- "yes" --> T7["Stop, load the best weights"]
        T1 -- "no" --> T7
    end

    GP -.-> T0
```

**Reading it**

- **Same steps as the logistic regression.** Each horizon runs on the asinh files, then on the `_winsor` files. Each run loads the split, builds the four feature sets, searches the grid on validation AP, refits the best settings and scores on test. Charts, the CSV table and the asinh vs winsorized comparison follow the same format, so the two models can be compared side by side.
- **The grid** (`NEURAL_GRID` in CONFIG.py) covers layer shapes × activation (`CELU`, `Tanh`, `Sigmoid`) × learning rate × batch size: 234 points, each fitted on all four feature sets. The number of epochs is not in the grid: early stopping finds it.
- **Early stopping (dotted arrow):** each network trains for at most 100 epochs. Validation AP is checked after every epoch, and training stops once it hasn't improved for 10 epochs. The weights from the best epoch are kept, and that epoch is stored as `max_epochs` in the best settings.
- **Refits use exactly the best epoch count** with the same seed, so the train-only refit gives the same network that won the grid search. The train + valid refit uses the same epoch count on more rows.
- **Parallel:** grid points are spread over the CPU cores (`N_JOBS = -1` = all cores, on any machine). Each worker uses one torch thread. Results come back in grid order, so the chosen settings don't depend on the number of workers.
- **Cache:** each grid result is stored in `Support_Files/Cache`. A rerun with the same data and settings reads it back instead of training; only new horizons or grid points train. After changing `Net` or `NN_Classifier`, raise `CACHE_VERSION` in CONFIG.py, otherwise old results are reused.
- **Saved runs:** each run's scores and test probabilities go to `Results/Runs`. `NEURAL_NETWORK_REDRAW()` rebuilds every chart and the table from them without any training.
- **Running it directly:** the `__main__` block imports `NEURAL_NETWORK` and calls the handler through it, because the parallel workers can import the module but not the script's `__main__`.
- **Selection (SELECTION.py).** The 50 grid points with the best validation AP are compared to the best one with a paired, stratified bootstrap of the validation rows (1,000 resamples). Those whose AP is not clearly lower form the top set. In the top set, the model with the best MCC at its own best cut-off on validation is kept, and that cut-off is applied unchanged on test. The table adds the top-set size, whether the best AP was kept, the cut-off, and on test: flagged firms, TP / FP / FN / TN, precision and recall at the cut-off, FPR (healthy firms flagged), FNR (exits missed), FDR (flags that are wrong), MCC and F-beta. Settings are in CONFIG.py (`TOP_K_CANDIDATES`, `N_BOOT`, `TIE_ALPHA`, `CUTOFF_METRIC`, `FBETA`).
