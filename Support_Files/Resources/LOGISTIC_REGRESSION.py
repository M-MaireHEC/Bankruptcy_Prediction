#Logistic Regression handler

from IMPORTS import *
from RATIOS import RATIOS_PAPER,RATIOS
from DATA_SPLIT import Prep_Data
from Tools import Load_Data_Split
from CONFIG import (SEED, GRID_LOGISTIC, MAX_ITER_LOGISTIC, HORIZONS, TABLES_DIR, RUN_TAG, FEATURE_SETS, FITS,
                    TOP_K_CANDIDATES)
from SELECTION import Top_Candidates, Select_Model, Test_Scores, FP_Reasons
from VISUALS import ROC_Curve, PR_Curve, Winsor_Comparison


#Elastic-net logistic regression solved with L-BFGS-B, in place of sklearn's saga
#   saga is sklearn's only elastic-net solver, but it stalls on the full set with class_weight="balanced"
#   (balanced weights shrink its step size): after 5000 passes coefficients were still ~0.1 off
#Same objective as sklearn: C * sum_i s_i * logloss_i + l1_ratio * ||w||_1 + (1 - l1_ratio)/2 * ||w||^2 (intercept not penalised)
#|w| has no derivative at 0, so write w = u - v with u, v >= 0: ||w||_1 becomes sum(u + v), smooth, with simple bounds
class ElasticNet_Logit(ClassifierMixin, BaseEstimator):
    def __init__(self, C=1.0, l1_ratio=0.5, class_weight=None, max_iter=MAX_ITER_LOGISTIC):
        self.C = C
        self.l1_ratio = l1_ratio
        self.class_weight = class_weight
        self.max_iter = max_iter

    def fit(self, x, y):
        self.classes_ = np.unique(y)
        sign = np.where(y == self.classes_[1], 1.0, -1.0)
        sw = compute_sample_weight(self.class_weight, y)
        d, C, r = x.shape[1], self.C, self.l1_ratio

        #Objective and gradient in t = [u, v, intercept]
        def objective(t):
            w = t[:d] - t[d:2 * d]
            margin = sign * (x @ w + t[-1])
            dloss = -C * sw * expit(-margin) * sign
            grad_w = x.T @ dloss + (1 - r) * w
            value = C * np.sum(sw * np.logaddexp(0, -margin)) + r * np.sum(t[:2 * d]) + (1 - r) / 2 * (w @ w)
            return value, np.concatenate([grad_w + r, -grad_w + r, [dloss.sum()]])

        res = minimize(objective, np.zeros(2 * d + 1), jac=True, method="L-BFGS-B",
                       bounds=[(0, None)] * (2 * d) + [(None, None)],
                       options={"maxiter": self.max_iter, "ftol": 1e-12, "gtol": 1e-8})
        if not res.success:
            warnings.warn(f"ElasticNet_Logit did not converge: {res.message}", ConvergenceWarning)
        self.coef_ = (res.x[:d] - res.x[d:2 * d]).reshape(1, -1)
        self.intercept_ = res.x[-1:]
        self.n_iter_ = np.array([res.nit])
        return self

    def decision_function(self, x):
        return x @ self.coef_.ravel() + self.intercept_[0]

    def predict_proba(self, x):
        p = expit(self.decision_function(x))
        return np.column_stack([1 - p, p])

    def predict(self, x):
        return self.classes_[(self.decision_function(x) > 0).astype(int)]

#Solver per penalty (all give the same model once converged, they differ in speed):
#   l1_ratio = 0 (L2, or no penalty when C = inf): sklearn lbfgs
#   0 < l1_ratio <= 1 (elastic-net and pure L1): ElasticNet_Logit above
#Pure L1 used to go to liblinear, but its one-coefficient-at-a-time solver crawls on correlated columns with a weak penalty:
#on the LAGS set (a ratio and its 3/6/9/12M lags) one point ran over 5 min; ElasticNet_Logit takes <= 2s, same AP on FULL (AI_USE #135)
def Solver_For(g: dict) -> dict:
    return {"solver": "lbfgs"}

#Scaler + logistic regression for one grid point
def Logit_Pipeline(g: dict):
    if g["l1_ratio"] > 0:
        return make_pipeline(StandardScaler(), ElasticNet_Logit(**g))
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=MAX_ITER_LOGISTIC, random_state=SEED, **Solver_For(g), **g))




#Grid search on validation AP for one feature set, selection (SELECTION.py: top set within noise of the best AP,
#tie-break and cut-off on CUTOFF_METRIC), then refit the chosen settings on train and on train + valid and score on test
#data = {"train": (x, y), "valid": (x, y), "test": (x, y)}
#One fit at a time on purpose: these fits are limited by memory speed, not by cores. Running the 156 grid points
#on 8 or 16 workers took 253-273s against 156s in this loop (12M split, AI_USE #134)
def Fit_Set(data:dict) -> dict:
    (train_x, train_y), (valid_x, valid_y), (test_x, test_y) = data["train"], data["valid"], data["test"]
    scores, probas = [], {}
    for g in GRID_LOGISTIC:
        #Regularization has no weight here
        if g["C"] == np.inf and g["l1_ratio"] > 0:
            continue
        proba = Logit_Pipeline(g).fit(train_x, train_y).predict_proba(valid_x)[:,1]
        probas[str(g)] = proba
        scores.append((average_precision_score(y_true=valid_y, y_score=proba), roc_auc_score(y_true=valid_y, y_score=proba), g))

    #Top candidates by validation AP (their validation probabilities are already computed), then the selection
    candidates = [(ap, roc, g, probas[str(g)]) for ap, roc, g in Top_Candidates(scores, TOP_K_CANDIDATES)]
    selection = Select_Model(valid_y, candidates)
    best_g = selection["BEST_G"]

    #Fresh pipeline per fit (stack the rows: + on numpy arrays adds the values instead)
    fit_data = {"train": (train_x, train_y),
                "train + valid": (np.vstack([train_x, valid_x]), np.concatenate([train_y, valid_y]))}
    output = {}
    for fit, (x, y) in fit_data.items():
        proba = Logit_Pipeline(best_g).fit(x, y).predict_proba(test_x)[:,1]
        output[fit] = Test_Scores(selection, test_y, proba)
    return output


def AUTO_LOGISTIC_REGRESSION(horizon:int = 3, winsor:bool = False)-> dict:
    df_dict = Load_Data_Split(model="LOGISTIC",horizon=horizon)
    prep_df = Prep_Data(df_dict=df_dict, winsor=winsor)

    result_test = {}
    curves = {fit: {} for fit in FITS}
    for set_name, label in FEATURE_SETS.items():
        data = {split: prep_df[set_name][split] for split in ("train", "valid", "test")}
        output = Fit_Set(data)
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
            "WINSOR": winsor}

#Selection and cut-off columns (SELECTION.py); runs saved before the selection step have none of them -> empty cells
#   TOP_SET / CANDIDATES: grid points tied with the best validation AP / grid points compared; CHOSE_BEST_AP: the tie-break kept the best AP
#   CUTOFF, VALID_CUTOFF_SCORE: cut-off chosen on validation and its CUTOFF_METRIC there
#   test at that cut-off: FLAGGED, TP, FP, FN, TN, PRECISION_AT_CUTOFF, RECALL,
#   FPR (healthy firms flagged), FNR (exits missed), FDR (flags that are wrong = 1 - precision), MCC, FBETA
SELECTION_COLUMNS:Final = ["TOP_SET", "CANDIDATES", "CHOSE_BEST_AP", "CUTOFF_METRIC", "CUTOFF", "VALID_CUTOFF_SCORE",
                           "FLAGGED", "TP", "FP", "FN", "TN", "PRECISION_AT_CUTOFF", "RECALL", "FPR", "FNR", "FDR", "MCC", "FBETA"]

#One row per horizon, data (raw / winsorized), feature set and fit: test AP and ROC AUC, validation AP, chosen settings,
#then the selection and the errors at the cut-off
def Results_Table(result:dict) -> pl.DataFrame:
    rows = []
    for output in result.values():
        horizon, winsor = output["HORIZON"], output["WINSOR"]
        for set_name in FEATURE_SETS:
            for fit, suffix in FITS.items():
                scores = output["RESULTS"][f"{set_name}_{suffix}"]
                #DATA: label given by the model's output if any (XGBoost: "Raw"), otherwise asinh / winsorized
                data = output.get("DATA", "Winsorized" if winsor else "Asinh")
                rows.append({"HORIZON": horizon, "DATA": data, "SET": set_name, "FIT": fit,
                             "TEST_PRECISION": scores["PRECISION"], "TEST_ROC": scores["ROC"],
                             "VALID_PRECISION": scores["VALID_PRECISION"], "VALID_ROC": scores["VALID_ROC"],
                             "TEST_ROWS": len(output["STATS"][set_name]["test"]),
                             "TEST_POSITIVES": int(output["STATS"][set_name]["test"].sum()),
                             "BEST_G": str(scores["BEST_G"]),
                             **{col: scores.get(col) for col in SELECTION_COLUMNS}})
    return pl.DataFrame(rows, infer_schema_length=None)

#False positives at the cut-off by exit reason: one row per horizon, data, feature set, fit and reason
#(runs saved before FP_REASONS existed give no rows)
def FP_Reasons_Table(result:dict) -> pl.DataFrame:
    rows = []
    for output in result.values():
        data = output.get("DATA", "Winsorized" if output["WINSOR"] else "Asinh")
        for set_name in FEATURE_SETS:
            for fit, suffix in FITS.items():
                reasons = output["RESULTS"][f"{set_name}_{suffix}"].get("FP_REASONS", {})
                total = sum(reasons.values())
                rows += [{"HORIZON": output["HORIZON"], "DATA": data, "SET": set_name, "FIT": fit,
                          "REASON": r, "FP": n, "SHARE": n / total} for r, n in reasons.items()]
    return pl.DataFrame(rows, infer_schema_length=None)


def LOGISTIC_HANDLER(Horizons = HORIZONS)->dict:
    result = {}
    for Horizon in Horizons:
        #Asinh ratios + flags (main files), then raw ratios winsorized (robustness check)
        for winsor in (False, True):
            start = time.time()
            output = AUTO_LOGISTIC_REGRESSION(horizon = Horizon, winsor=winsor)
            model = "Logistic regression winsorized" if winsor else "Logistic regression"
            for fit, curves in output["CURVES"].items():
                ROC_Curve(curves, model=model, horizon=Horizon, fit=fit)
                PR_Curve(curves, model=model, horizon=Horizon, fit=fit)
            key = f"{Horizon}M_Winsorized" if winsor else f"{Horizon}M"
            result[key] = output
            end = time.time()
            print(f"{key}: {round(end-start,3)}s")

    #Asinh vs winsorized across horizons, one image per fit; scores also saved as a table
    table = Results_Table(result)
    table.write_csv(TABLES_DIR/f"Logistic_regression_test_scores_{RUN_TAG}.csv")
    FP_Reasons_Table(result).write_csv(TABLES_DIR/f"Logistic_regression_FP_reasons_{RUN_TAG}.csv")
    for fit in FITS:
        Winsor_Comparison(table.filter(pl.col("FIT") == fit), model="Logistic regression", labels=FEATURE_SETS, fit=fit)
    return result

if __name__ == "__main__":
    s = time.time()
    a = LOGISTIC_HANDLER()
    print(a)
    e = time.time()
    print(e-s)
