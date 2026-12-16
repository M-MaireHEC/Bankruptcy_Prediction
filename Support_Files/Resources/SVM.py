#SVM handler: same steps as LOGISTIC_REGRESSION.py and XGB.py
#   grid search on validation AP -> selection (SELECTION.py) -> refit on train and on train + valid -> test scores
#Data: asinh ratios + tail / missing flags (main files) and raw ratios winsorized (robustness check), like the logistic regression
#SVC cannot take NaN: Prep_Data(flags=True) fills the gaps with the training median, the _MISSING flags keep the information
#Scores: SVC.decision_function (signed distance to the margin), not probabilities. probability=True runs an internal
#5-fold Platt scaling (about 5x slower, not reproducible); AP, ROC AUC and the cut-offs in SELECTION.py only need a ranking score
from IMPORTS import *
from Tools import Load_Data_Split, Sync_Cache
from DATA_SPLIT import Prep_Data
from CONFIG import (SEED, GRID_SVM, CACHE_SIZE_SVM, MAX_ITER_SVM, CACHE_VERSION_SVM, GRID_N_JOBS, HORIZONS, TABLES_DIR, RUN_TAG,
                    FEATURE_SETS, FITS, RUNS_DIR, CACHE_DIR, TOP_K_CANDIDATES)
from SELECTION import Top_Candidates, Select_Model, Test_Scores, FP_Reasons
from VISUALS import ROC_Curve, PR_Curve, Winsor_Comparison
from LOGISTIC_REGRESSION import Results_Table, FP_Reasons_Table


#Scaler + SVM for one grid point g = {"kernel", "C", "class_weight"} (+ "gamma" for the RBF kernel)
#   "linear": LinearSVC (liblinear). SVC(kernel="linear") goes through libsvm, which needs minutes per fit at large C
#            (8 s at C=0.01, 29 s at C=1, > 9 min at C=100 on the 12M MARKET set); LinearSVC takes 1-2 s at every C
#            and gave the same validation AP. Differences: squared hinge loss, primal solver (dual=False, rows >> columns)
#   "rbf":    SVC (libsvm) with the Gaussian kernel
#The scaler is fit on the rows the pipeline is fit on (train, or train + valid for the final refit)
def SVM_Model(g:dict):
    params = {k: v for k, v in g.items() if k != "kernel"}
    if g["kernel"] == "linear":
        svm = LinearSVC(dual=False, max_iter=MAX_ITER_SVM, random_state=SEED, **params)
    else:
        svm = SVC(kernel=g["kernel"], cache_size=CACHE_SIZE_SVM, random_state=SEED, **params)
    return make_pipeline(StandardScaler(), svm)

#Score of class 1: higher = more likely to exit
def Score(model, x) -> np.ndarray:
    return model.decision_function(x)

#One grid point, run in a worker process: fit on train, score validation
#Returns validation AP, ROC AUC, the settings and the validation scores (no early stopping, so no refit is needed for the bootstrap)
#cache_version is part of the cache key: raising CACHE_VERSION_SVM trains again
def SVM_Fit(g:dict, train_x, train_y, valid_x, valid_y, cache_version:int=CACHE_VERSION_SVM) -> tuple:
    score = Score(SVM_Model(g).fit(train_x, train_y), valid_x)
    return (average_precision_score(y_true=valid_y, y_score=score), roc_auc_score(y_true=valid_y, y_score=score), g, score)

#Disk cache of SVM_Fit: a call with the same data, settings, cache_version and SVM_Fit code is read back instead of trained
SVM_Fit_Cached = Memory(CACHE_DIR, verbose=0).cache(SVM_Fit)

#Grid search on validation AP for one feature set, selection (SELECTION.py: top set within noise of the best AP,
#tie-break and cut-off on CUTOFF_METRIC), then refit the chosen settings on train and on train + valid and score on test
#data = {"train": (x, y), "valid": (x, y), "test": (x, y)}
def Fit_Set(data:dict, grid=GRID_SVM, n_jobs:int=GRID_N_JOBS) -> dict:
    (train_x, train_y), (valid_x, valid_y), (test_x, test_y) = data["train"], data["valid"], data["test"]
    grid = list(grid)

    #Results come back in grid order whatever the number of workers, so the best settings do not depend on n_jobs
    start = time.time()
    Sync_Cache(SVM_Fit_Cached, grid[0], train_x, train_y, valid_x, valid_y, CACHE_VERSION_SVM)
    scores = Parallel(n_jobs=n_jobs)(delayed(SVM_Fit_Cached)(g, train_x, train_y, valid_x, valid_y, CACHE_VERSION_SVM) for g in grid)
    print(f"   {len(scores)} models, {round(time.time() - start)}s")

    #Top candidates by AP already carry their validation scores, then the selection
    top = Top_Candidates(scores, TOP_K_CANDIDATES)
    selection = Select_Model(valid_y, top)
    best_g = selection["BEST_G"]

    #Refit the chosen settings (stack the rows: + on numpy arrays adds the values instead)
    #The cut-off was chosen on validation scores of the train fit; the train + valid fit uses it as is
    fit_data = {"train": (train_x, train_y),
                "train + valid": (np.vstack([train_x, valid_x]), np.concatenate([train_y, valid_y]))}
    output = {}
    for fit, (x, y) in fit_data.items():
        score = Score(SVM_Model(best_g).fit(x, y), test_x)
        output[fit] = Test_Scores(selection, test_y, score)
    return output


def AUTO_SVM(horizon:int = 3, winsor:bool = False, grid=GRID_SVM, n_jobs:int=GRID_N_JOBS) -> dict:
    df_dict = Load_Data_Split(model="SVM", horizon=horizon)
    #Flags + median filling: SVC needs complete rows
    prep_df = Prep_Data(df_dict=df_dict, winsor=winsor, flags=True)

    result_test = {}
    curves = {fit: {} for fit in FITS}
    for set_name, label in FEATURE_SETS.items():
        print(f"  {set_name}")
        data = {split: prep_df[set_name][split] for split in ("train", "valid", "test")}
        output = Fit_Set(data, grid=grid, n_jobs=n_jobs)
        test_y = data["test"][1]
        for fit, suffix in FITS.items():
            scores = output[fit]
            score = scores.pop("PROBA")
            scores["FP_REASONS"] = FP_Reasons(prep_df[set_name]["REASON_TEST"], test_y, score, scores["CUTOFF"])
            curves[fit][label] = (test_y, score)
            result_test[f"{set_name}_{suffix}"] = scores

    #CURVES: test labels and scores of the final models, one group per fit (one image each), read by the ROC / PR functions
    #No "DATA" key: Results_Table labels the rows Asinh / Winsorized from WINSOR
    return {"CURVES": curves,
            "RESULTS": result_test,
            "STATS": prep_df["stats"],
            "HORIZON": horizon,
            "WINSOR": winsor}


#Key of one run in the result dict, also used for its saved file
def Run_Key(horizon:int, winsor:bool) -> str:
    return f"{horizon}M_Winsorized" if winsor else f"{horizon}M"

#Saved output of one run (one horizon, one data version): scores, test labels and scores, stats
def Run_File(horizon:int, winsor:bool) -> pathlib.Path:
    return RUNS_DIR/f"SVM_{Run_Key(horizon, winsor)}_{RUN_TAG}.pkl"

#ROC / PR curves per run, the score tables, then asinh vs winsorized across horizons (one image per fit)
def Draw_Results(result:dict) -> None:
    for output in result.values():
        model = "SVM winsorized" if output["WINSOR"] else "SVM"
        for fit, curves in output["CURVES"].items():
            ROC_Curve(curves, model=model, horizon=output["HORIZON"], fit=fit)
            PR_Curve(curves, model=model, horizon=output["HORIZON"], fit=fit)
    table = Results_Table(result)
    table.write_csv(TABLES_DIR/f"SVM_test_scores_{RUN_TAG}.csv")
    FP_Reasons_Table(result).write_csv(TABLES_DIR/f"SVM_FP_reasons_{RUN_TAG}.csv")
    for fit in FITS:
        Winsor_Comparison(table.filter(pl.col("FIT") == fit), model="SVM", labels=FEATURE_SETS, fit=fit)

def SVM_HANDLER(Horizons = HORIZONS, grid=GRID_SVM, n_jobs:int=GRID_N_JOBS) -> dict:
    result = {}
    for Horizon in Horizons:
        #Asinh ratios + flags (main files), then raw ratios winsorized (robustness check)
        for winsor in (False, True):
            start = time.time()
            key = Run_Key(Horizon, winsor)
            print(key)
            result[key] = AUTO_SVM(horizon=Horizon, winsor=winsor, grid=grid, n_jobs=n_jobs)
            with open(Run_File(Horizon, winsor), "wb") as f:
                pickle.dump(result[key], f)
            print(f"{key}: {round(time.time() - start, 3)}s")
    Draw_Results(result)
    return result

#Redraw the charts and the tables from the saved runs, without training (e.g. after changing VISUALS.py)
def SVM_REDRAW(Horizons = HORIZONS) -> dict:
    result = {}
    for Horizon in Horizons:
        for winsor in (False, True):
            with open(Run_File(Horizon, winsor), "rb") as f:
                result[Run_Key(Horizon, winsor)] = pickle.load(f)
    Draw_Results(result)
    return result

if __name__ == "__main__":
    #Run through the module, not __main__: the parallel workers receive SVM_Fit as a reference to its module,
    #and they can import SVM but not this script's __main__
    import SVM
    s = time.time()
    a = SVM.SVM_HANDLER()
    print(a)
    e = time.time()
    print(e-s)
