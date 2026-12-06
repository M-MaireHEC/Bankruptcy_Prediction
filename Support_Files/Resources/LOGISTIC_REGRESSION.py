#Logistic Regression handler

from IMPORTS import *
from RATIOS import RATIOS_PAPER,RATIOS
from DATA_SPLIT import Prep_Data
from Tools import Load_Data_Split
from CONFIG import SEED, GRID_LOGISTIC, MAX_ITER_LOGISTIC, HORIZONS, TABLES_DIR, MAX_GAP_MONTHS, FEATURE_SETS, FITS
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
#   l1_ratio = 0 (L2, or no penalty when C = inf): lbfgs
#   l1_ratio = 1 (L1): liblinear, intercept_scaling high so the intercept is barely penalised
#   0 < l1_ratio < 1 (elastic-net): ElasticNet_Logit above
def Solver_For(g: dict) -> dict:
    if g["l1_ratio"] == 0:
        return {"solver": "lbfgs"}
    return {"solver": "liblinear", "intercept_scaling": 100}

#Scaler + logistic regression for one grid point
def Logit_Pipeline(g: dict):
    if 0 < g["l1_ratio"] < 1:
        return make_pipeline(StandardScaler(), ElasticNet_Logit(**g))
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=MAX_ITER_LOGISTIC, random_state=SEED, **Solver_For(g), **g))




#Grid search on validation AP for one feature set, then refit the best settings on train and on train + valid and score on test
#data = {"train": (x, y), "valid": (x, y), "test": (x, y)}
def Fit_Set(data:dict) -> dict:
    (train_x, train_y), (valid_x, valid_y), (test_x, test_y) = data["train"], data["valid"], data["test"]
    scores = []
    for g in GRID_LOGISTIC:
        #Regularization has no weight here
        if g["C"] == np.inf and g["l1_ratio"] > 0:
            continue
        proba = Logit_Pipeline(g).fit(train_x, train_y).predict_proba(valid_x)[:,1]
        scores.append((average_precision_score(y_true=valid_y, y_score=proba), roc_auc_score(y_true=valid_y, y_score=proba), g))

    #best model by precision score
    best_precision, best_roc, best_g = max(scores, key=lambda s: s[0])

    #Fresh pipeline per fit (stack the rows: + on numpy arrays adds the values instead)
    fit_data = {"train": (train_x, train_y),
                "train + valid": (np.vstack([train_x, valid_x]), np.concatenate([train_y, valid_y]))}
    output = {}
    for fit, (x, y) in fit_data.items():
        proba = Logit_Pipeline(best_g).fit(x, y).predict_proba(test_x)[:,1]
        output[fit] = {"BEST_G": best_g,
                       "VALID_PRECISION": best_precision,
                       "VALID_ROC": best_roc,
                       "PRECISION": average_precision_score(y_true=test_y, y_score=proba),
                       "ROC": roc_auc_score(y_true=test_y, y_score=proba),
                       "PROBA": proba}
    return output


def AUTO_LOGISTIC_REGRESSION(horizon:int = 3, winsor:bool = False)-> dict:
    df_dict = Load_Data_Split(model="LOGISTIC",horizon=horizon)
    prep_df = Prep_Data(df_dict=df_dict, winsor=winsor)

    result_test = {}
    curves = {fit: {} for fit in FITS}
    for set_name, (label, x_key, y_key) in FEATURE_SETS.items():
        data = {split: (prep_df[x_key.format(split)], prep_df[y_key.format(split)]) for split in ("train", "valid", "test")}
        output = Fit_Set(data)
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
            "WINSOR": winsor}

#One row per horizon, data (raw / winsorized), feature set and fit: test AP and ROC AUC, validation AP, best settings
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
                             "BEST_G": str(scores["BEST_G"])})
    return pl.DataFrame(rows)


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
    table.write_csv(TABLES_DIR/f"Logistic_regression_test_scores_{MAX_GAP_MONTHS}_MAX_GAP.csv")
    for fit in FITS:
        Winsor_Comparison(table.filter(pl.col("FIT") == fit), model="Logistic regression", labels={k: v[0] for k, v in FEATURE_SETS.items()}, fit=fit)
    return result

if __name__ == "__main__":
    s = time.time()
    a = LOGISTIC_HANDLER()
    print(a)
    e = time.time()
    print(e-s)
