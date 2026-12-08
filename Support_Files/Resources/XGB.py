#XGBoost handler: same steps as LOGISTIC_REGRESSION.py and NEURAL_NETWORK.py
#   grid search on validation AP (fits in parallel, early stopping on the number of trees, disk cache)
#   -> refit the best settings on train and on train + valid -> test AP / ROC AUC -> curves and table
#Raw ratios only: trees split on the order of the values, which asinh and winsorizing barely change,
#so the XGBoost split folder has no _winsor files and there is no winsorized run

from IMPORTS import *
from Tools import Load_Data_Split, Sync_Cache
from DATA_SPLIT import Prep_Data
from CONFIG import (SEED, GRID_XGB, MAX_TREES_XGB, EARLY_STOP_PATIENCE_XGB, GRID_N_JOBS, DEVICE_XGB, HORIZONS, TABLES_DIR, RUN_TAG,
                    FEATURE_SETS, FITS, RUNS_DIR, CACHE_DIR, CACHE_VERSION_XGB, TOP_K_CANDIDATES)
from SELECTION import Top_Candidates, Select_Model, Test_Scores, Check_Refit, FP_Reasons
from VISUALS import ROC_Curve, PR_Curve
from LOGISTIC_REGRESSION import Results_Table, FP_Reasons_Table


#XGBClassifier for one set of settings g
#   class_weight "balanced" -> scale_pos_weight = negatives / positives in y (the rows it is fit on)
#   n_estimators: from g after the grid search (best number of trees), otherwise the MAX_TREES_XGB cap
#   early_stopping: stop after EARLY_STOP_PATIENCE_XGB trees without a better validation AUC-PR (needs eval_set in fit)
#One thread per model: the grid runs models in parallel instead, which is faster on small data
#device: "cuda" trains the trees on the GPU, "cpu" on the CPU (CONFIG.DEVICE_XGB)
def XGB_Model(g:dict, y, early_stopping:bool=False, device:str=DEVICE_XGB) -> xgb.XGBClassifier:
    params = {k: v for k, v in g.items() if k not in ("class_weight", "n_estimators")}
    weight = (y == 0).sum() / (y == 1).sum() if g["class_weight"] == "balanced" else 1.0
    return xgb.XGBClassifier(n_estimators=g.get("n_estimators", MAX_TREES_XGB), scale_pos_weight=weight,
                             objective="binary:logistic", eval_metric="aucpr", tree_method="hist",
                             early_stopping_rounds=EARLY_STOP_PATIENCE_XGB if early_stopping else None,
                             n_jobs=1, random_state=SEED, device=device, **params)

#Probability of class 1, predicted on the CPU: the rows are a numpy array in RAM, and a GPU model would copy them over and warn
#(the trees are already built, so predicting is cheap)
def Proba(model:xgb.XGBClassifier, x) -> np.ndarray:
    return model.set_params(device="cpu").predict_proba(x)[:, 1]

#One grid point, run in a worker process: trees are added while the validation AUC-PR improves
#Returns validation AP and ROC AUC at the best number of trees, and the settings with n_estimators = that number (used for the refits)
#cache_version and device are part of the cache key: raising CACHE_VERSION_XGB or switching CPU / GPU trains again
def XGB_Fit(g:dict, train_x, train_y, valid_x, valid_y, cache_version:int=CACHE_VERSION_XGB, device:str=DEVICE_XGB) -> tuple:
    model = XGB_Model(g, train_y, early_stopping=True, device=device)
    model.fit(train_x, train_y, eval_set=[(valid_x, valid_y)], verbose=False)
    proba = Proba(model, valid_x)
    return (average_precision_score(y_true=valid_y, y_score=proba), roc_auc_score(y_true=valid_y, y_score=proba),
            {**g, "n_estimators": model.best_iteration + 1})

#Disk cache of XGB_Fit: a call with the same data, settings, cache_version and XGB_Fit code is read back instead of trained
XGB_Fit_Cached = Memory(CACHE_DIR, verbose=0).cache(XGB_Fit)

#Validation probabilities of one grid point, for the selection bootstrap: refit on train with n_estimators = its best number of trees
#(same seed, so the same trees as in the grid search; XGB_Fit does not return them, which keeps its cache)
def Valid_Proba(g:dict, train_x, train_y, valid_x, cache_version:int=CACHE_VERSION_XGB, device:str=DEVICE_XGB) -> np.ndarray:
    return Proba(XGB_Model(g, train_y, device=device).fit(train_x, train_y), valid_x)

Valid_Proba_Cached = Memory(CACHE_DIR, verbose=0).cache(Valid_Proba)

#Grid search on validation AP for one feature set, selection (SELECTION.py: top set within noise of the best AP,
#tie-break and cut-off on CUTOFF_METRIC), then refit the chosen settings on train and on train + valid and score on test
#data = {"train": (x, y), "valid": (x, y), "test": (x, y)}
def Fit_Set(data:dict, grid=GRID_XGB, n_jobs:int=GRID_N_JOBS) -> dict:
    (train_x, train_y), (valid_x, valid_y), (test_x, test_y) = data["train"], data["valid"], data["test"]

    #Results come back in grid order whatever the number of workers, so the best settings do not depend on n_jobs
    start = time.time()
    Sync_Cache(XGB_Fit_Cached, grid[0], train_x, train_y, valid_x, valid_y, CACHE_VERSION_XGB, DEVICE_XGB)
    scores = Parallel(n_jobs=n_jobs)(delayed(XGB_Fit_Cached)(g, train_x, train_y, valid_x, valid_y, CACHE_VERSION_XGB, DEVICE_XGB) for g in grid)
    print(f"   {len(scores)} models, {round(time.time() - start)}s")

    #Validation probabilities of the top candidates by AP, then the selection
    top = Top_Candidates(scores, TOP_K_CANDIDATES)
    Sync_Cache(Valid_Proba_Cached, top[0][2], train_x, train_y, valid_x, CACHE_VERSION_XGB, DEVICE_XGB)
    probas = Parallel(n_jobs=n_jobs)(delayed(Valid_Proba_Cached)(g, train_x, train_y, valid_x, CACHE_VERSION_XGB, DEVICE_XGB) for _, _, g in top)
    Check_Refit(top, probas, valid_y)
    selection = Select_Model(valid_y, [(ap, roc, g, p) for (ap, roc, g), p in zip(top, probas)])
    best_g = selection["BEST_G"]

    #Refit with the chosen number of trees (stack the rows: + on numpy arrays adds the values instead)
    fit_data = {"train": (train_x, train_y),
                "train + valid": (np.vstack([train_x, valid_x]), np.concatenate([train_y, valid_y]))}
    output = {}
    for fit, (x, y) in fit_data.items():
        proba = Proba(XGB_Model(best_g, y).fit(x, y), test_x)
        output[fit] = Test_Scores(selection, test_y, proba)
    return output


def AUTO_XGB(horizon:int = 3, grid=GRID_XGB, n_jobs:int=GRID_N_JOBS) -> dict:
    df_dict = Load_Data_Split(model="XGBOOST", horizon=horizon)
    #No flags and no filling: the gaps stay NaN, XGBoost learns which side of each split they go to
    prep_df = Prep_Data(df_dict=df_dict, winsor=False, flags=False)

    result_test = {}
    curves = {fit: {} for fit in FITS}
    for set_name, label in FEATURE_SETS.items():
        print(f"  {set_name}")
        data = {split: prep_df[set_name][split] for split in ("train", "valid", "test")}
        output = Fit_Set(data, grid=grid, n_jobs=n_jobs)
        test_y = data["test"][1]
        for fit, suffix in FITS.items():
            scores = output[fit]
            proba = scores.pop("PROBA")
            scores["FP_REASONS"] = FP_Reasons(prep_df[set_name]["REASON_TEST"], test_y, proba, scores["CUTOFF"])
            curves[fit][label] = (test_y, proba)
            result_test[f"{set_name}_{suffix}"] = scores

    #CURVES: test labels and probabilities of the final models, one group per fit (one image each), read by the ROC / PR functions
    return {"CURVES": curves,
            "RESULTS": result_test,
            "STATS": prep_df["stats"],
            "HORIZON": horizon,
            "WINSOR": False,
            "DATA": "Raw"}


#Saved output of one run (one horizon): scores, test labels and probabilities, stats
def Run_File(horizon:int) -> pathlib.Path:
    return RUNS_DIR/f"XGBoost_{horizon}M_{RUN_TAG}.pkl"

#ROC / PR curves per horizon, then the score table (no asinh vs winsorized chart: XGBoost runs on raw ratios only)
def Draw_Results(result:dict) -> None:
    for output in result.values():
        for fit, curves in output["CURVES"].items():
            ROC_Curve(curves, model="XGBoost", horizon=output["HORIZON"], fit=fit)
            PR_Curve(curves, model="XGBoost", horizon=output["HORIZON"], fit=fit)
    Results_Table(result).write_csv(TABLES_DIR/f"XGBoost_test_scores_{RUN_TAG}.csv")
    FP_Reasons_Table(result).write_csv(TABLES_DIR/f"XGBoost_FP_reasons_{RUN_TAG}.csv")

def XGB_HANDLER(Horizons = HORIZONS, grid=GRID_XGB, n_jobs:int=GRID_N_JOBS) -> dict:
    result = {}
    for Horizon in Horizons:
        start = time.time()
        key = f"{Horizon}M"
        print(key)
        result[key] = AUTO_XGB(horizon=Horizon, grid=grid, n_jobs=n_jobs)
        with open(Run_File(Horizon), "wb") as f:
            pickle.dump(result[key], f)
        print(f"{key}: {round(time.time() - start, 3)}s")
    Draw_Results(result)
    return result

#Redraw the charts and the table from the saved runs, without training (e.g. after changing VISUALS.py)
def XGB_REDRAW(Horizons = HORIZONS) -> dict:
    result = {}
    for Horizon in Horizons:
        with open(Run_File(Horizon), "rb") as f:
            result[f"{Horizon}M"] = pickle.load(f)
    Draw_Results(result)
    return result

if __name__ == "__main__":
    #Run through the module, not __main__: the parallel workers receive XGB_Fit as a reference to its module,
    #and they can import XGB but not this script's __main__
    import XGB
    s = time.time()
    a = XGB.XGB_HANDLER()
    print(a)
    e = time.time()
    print(e-s)
