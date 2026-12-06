#XGBoost handler: same steps as LOGISTIC_REGRESSION.py and NEURAL_NETWORK.py
#   grid search on validation AP (fits in parallel, early stopping on the number of trees, disk cache)
#   -> refit the best settings on train and on train + valid -> test AP / ROC AUC -> curves and table
#Raw ratios only: trees split on the order of the values, which asinh and winsorizing barely change,
#so the XGBoost split folder has no _winsor files and there is no winsorized run

from IMPORTS import *
from Tools import Load_Data_Split
from DATA_SPLIT import Prep_Data
from CONFIG import (SEED, GRID_XGB, MAX_TREES_XGB, EARLY_STOP_PATIENCE_XGB, N_JOBS, HORIZONS, TABLES_DIR, MAX_GAP_MONTHS,
                    FEATURE_SETS, FITS, RUNS_DIR, CACHE_DIR, CACHE_VERSION_XGB)
from VISUALS import ROC_Curve, PR_Curve
from LOGISTIC_REGRESSION import Results_Table


#XGBClassifier for one set of settings g
#   class_weight "balanced" -> scale_pos_weight = negatives / positives in y (the rows it is fit on)
#   n_estimators: from g after the grid search (best number of trees), otherwise the MAX_TREES_XGB cap
#   early_stopping: stop after EARLY_STOP_PATIENCE_XGB trees without a better validation AUC-PR (needs eval_set in fit)
#One thread per model: the grid runs models in parallel instead, which is faster on small data
def XGB_Model(g:dict, y, early_stopping:bool=False) -> xgb.XGBClassifier:
    params = {k: v for k, v in g.items() if k not in ("class_weight", "n_estimators")}
    weight = (y == 0).sum() / (y == 1).sum() if g["class_weight"] == "balanced" else 1.0
    return xgb.XGBClassifier(n_estimators=g.get("n_estimators", MAX_TREES_XGB), scale_pos_weight=weight,
                             objective="binary:logistic", eval_metric="aucpr", tree_method="hist",
                             early_stopping_rounds=EARLY_STOP_PATIENCE_XGB if early_stopping else None,
                             n_jobs=1, random_state=SEED, **params)

#One grid point, run in a worker process: trees are added while the validation AUC-PR improves
#Returns validation AP and ROC AUC at the best number of trees, and the settings with n_estimators = that number (used for the refits)
#cache_version is not used inside: it is part of the cache key, so raising CACHE_VERSION_XGB forces a retrain
def XGB_Fit(g:dict, train_x, train_y, valid_x, valid_y, cache_version:int=CACHE_VERSION_XGB) -> tuple:
    model = XGB_Model(g, train_y, early_stopping=True)
    model.fit(train_x, train_y, eval_set=[(valid_x, valid_y)], verbose=False)
    proba = model.predict_proba(valid_x)[:, 1]
    return (average_precision_score(y_true=valid_y, y_score=proba), roc_auc_score(y_true=valid_y, y_score=proba),
            {**g, "n_estimators": model.best_iteration + 1})

#Disk cache of XGB_Fit: a call with the same data, settings, cache_version and XGB_Fit code is read back instead of trained
XGB_Fit_Cached = Memory(CACHE_DIR, verbose=0).cache(XGB_Fit)

#Grid search on validation AP for one feature set, then refit the best settings on train and on train + valid and score on test
#data = {"train": (x, y), "valid": (x, y), "test": (x, y)}
def Fit_Set(data:dict, grid=GRID_XGB, n_jobs:int=N_JOBS) -> dict:
    (train_x, train_y), (valid_x, valid_y), (test_x, test_y) = data["train"], data["valid"], data["test"]

    #Results come back in grid order whatever the number of workers, so the best settings do not depend on n_jobs
    start = time.time()
    scores = Parallel(n_jobs=n_jobs)(delayed(XGB_Fit_Cached)(g, train_x, train_y, valid_x, valid_y, CACHE_VERSION_XGB) for g in grid)
    print(f"   {len(scores)} models, {round(time.time() - start)}s")

    #best model by precision score
    best_precision, best_roc, best_g = max(scores, key=lambda s: s[0])

    #Refit with the best number of trees (stack the rows: + on numpy arrays adds the values instead)
    fit_data = {"train": (train_x, train_y),
                "train + valid": (np.vstack([train_x, valid_x]), np.concatenate([train_y, valid_y]))}
    output = {}
    for fit, (x, y) in fit_data.items():
        proba = XGB_Model(best_g, y).fit(x, y).predict_proba(test_x)[:, 1]
        output[fit] = {"BEST_G": best_g,
                       "VALID_PRECISION": best_precision,
                       "VALID_ROC": best_roc,
                       "PRECISION": average_precision_score(y_true=test_y, y_score=proba),
                       "ROC": roc_auc_score(y_true=test_y, y_score=proba),
                       "PROBA": proba}
    return output


def AUTO_XGB(horizon:int = 3, grid=GRID_XGB, n_jobs:int=N_JOBS) -> dict:
    df_dict = Load_Data_Split(model="XGBOOST", horizon=horizon)
    prep_df = Prep_Data(df_dict=df_dict, winsor=False)

    result_test = {}
    curves = {fit: {} for fit in FITS}
    for set_name, (label, x_key, y_key) in FEATURE_SETS.items():
        print(f"  {set_name}")
        data = {split: (prep_df[x_key.format(split)], prep_df[y_key.format(split)]) for split in ("train", "valid", "test")}
        output = Fit_Set(data, grid=grid, n_jobs=n_jobs)
        test_y = data["test"][1]
        for fit, suffix in FITS.items():
            scores = output[fit]
            curves[fit][label] = (test_y, scores.pop("PROBA"))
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
    return RUNS_DIR/f"XGBoost_{horizon}M_{MAX_GAP_MONTHS}_MAX_GAP.pkl"

#ROC / PR curves per horizon, then the score table (no asinh vs winsorized chart: XGBoost runs on raw ratios only)
def Draw_Results(result:dict) -> None:
    for output in result.values():
        for fit, curves in output["CURVES"].items():
            ROC_Curve(curves, model="XGBoost", horizon=output["HORIZON"], fit=fit)
            PR_Curve(curves, model="XGBoost", horizon=output["HORIZON"], fit=fit)
    Results_Table(result).write_csv(TABLES_DIR/f"XGBoost_test_scores_{MAX_GAP_MONTHS}_MAX_GAP.csv")

def XGB_HANDLER(Horizons = HORIZONS, grid=GRID_XGB, n_jobs:int=N_JOBS) -> dict:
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
