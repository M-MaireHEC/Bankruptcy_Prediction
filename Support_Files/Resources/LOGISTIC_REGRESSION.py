#Logistic Regression handler

from IMPORTS import *
from RATIOS import RATIOS_PAPER,RATIOS
from Support_Files.Resources.DATA_SPLIT import Prep_Data
from Tools import Load_Data_Split
from CONFIG import SEED, GRID_LOGISTIC, MAX_ITER_LOGISTIC,  HORIZONS
from VISUALS import ROC_Curve, PR_Curve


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


def AUTO_LOGISTIC_REGRESSION(horizon = 3):
    df_dict = Load_Data_Split(model="LOGISTIC",horizon=horizon)
    prep_df = Prep_Data(df_dict=df_dict)


    train_df_paper_x, train_df_paper_y = prep_df["train_df_paper_x"], prep_df["train_df_paper_y"]
    valid_df_paper_x, valid_df_paper_y = prep_df["valid_df_paper_x"], prep_df["valid_df_paper_y"]
    test_df_paper_x, test_df_paper_y = prep_df["test_df_paper_x"], prep_df["test_df_paper_y"]

    train_df_x, train_df_y = prep_df["train_df_x"], prep_df["train_df_y"]
    valid_df_x, valid_df_y = prep_df["valid_df_x"], prep_df["valid_df_y"]
    test_df_x, test_df_y = prep_df["test_df_x"], prep_df["test_df_y"]

    stats = prep_df["stats"]

    result_paper = []
    result_full = []

    for g in GRID_LOGISTIC:
        #Regularization has no weight here
        if g["C"] == np.inf and g["l1_ratio"] > 0:
            continue
        model_paper = Logit_Pipeline(g)
        model_full = Logit_Pipeline(g)
        model_paper.fit(train_df_paper_x, train_df_paper_y)
        model_full.fit(train_df_x, train_df_y)

        #Validation judge
        proba_paper = model_paper.predict_proba(valid_df_paper_x)[:,1]
        proba_full = model_full.predict_proba(valid_df_x)[:,1]

        #Compute precision score, ROC
        result_paper.append((average_precision_score(y_true=valid_df_paper_y, y_score=proba_paper),roc_auc_score(y_true=valid_df_paper_y, y_score=proba_paper),g))
        result_full.append((average_precision_score(y_true=valid_df_y, y_score = proba_full),roc_auc_score(y_true=valid_df_y, y_score=proba_full),g))

    #best model by precision score
    best_precision_paper, best_roc_paper, best_g_paper = max(result_paper, key=lambda x: x[0])
    best_precision_full, best_roc_full, best_g_full = max(result_full, key=lambda x: x[0])

    final_paper_train = Logit_Pipeline(best_g_paper)
    final_full_train = Logit_Pipeline(best_g_full)

    #Separate objects: assigning final_paper_train would only copy the name, and the second fit would overwrite the first
    final_paper_train_test = clone(final_paper_train)
    final_full_train_test = clone(final_full_train)

    #Refit on train only
    final_paper_train.fit(train_df_paper_x, train_df_paper_y)
    final_full_train.fit(train_df_x, train_df_y)

    #Refit on train and valid (stack the rows: + on numpy arrays adds the values instead)
    final_paper_train_test.fit(np.vstack([train_df_paper_x, valid_df_paper_x]), np.concatenate([train_df_paper_y, valid_df_paper_y]))
    final_full_train_test.fit(np.vstack([train_df_x, valid_df_x]), np.concatenate([train_df_y, valid_df_y]))

    #Predict on test
    proba_test_paper_train = final_paper_train.predict_proba(test_df_paper_x)[:,1]
    proba_test_full_train = final_full_train.predict_proba(test_df_x)[:,1]

    proba_test_paper_train_test = final_paper_train_test.predict_proba(test_df_paper_x)[:,1]
    proba_test_full_train_test = final_full_train_test.predict_proba(test_df_x)[:,1]

    result_test = {
        "PAPER_TRAIN":
            {
                "BEST_G": best_g_paper,
                "PRECISION": average_precision_score(y_true = test_df_paper_y, y_score = proba_test_paper_train),
                "ROC": roc_auc_score(y_true = test_df_paper_y, y_score = proba_test_paper_train)
            },
        "FULL_TRAIN":{
            "BEST_G": best_g_full,
            "PRECISION": average_precision_score(y_true = test_df_y, y_score = proba_test_full_train),
            "ROC": roc_auc_score(y_true = test_df_y, y_score = proba_test_full_train)
        },
        "PAPER_TRAIN_VALID":{
            "BEST_G": best_g_paper,
            "PRECISION": average_precision_score(y_true = test_df_paper_y, y_score = proba_test_paper_train_test),
            "ROC": roc_auc_score(y_true = test_df_paper_y, y_score = proba_test_paper_train_test)
        },
        "FULL_TRAIN_VALID":{
            "BEST_G": best_g_full,
            "PRECISION": average_precision_score(y_true = test_df_y, y_score = proba_test_full_train_test),
            "ROC": roc_auc_score(y_true = test_df_y, y_score = proba_test_full_train_test)
        }
    }


    #CURVES: test labels and probabilities of the train-only models, the only entries the ROC / PR functions read
    return {"CURVES": {"Paper ratios": (test_df_paper_y, proba_test_paper_train),
                       "All ratios": (test_df_y, proba_test_full_train)},
            "RESULTS": result_test,
            "STATS": stats}


def LOGISTIC_HANDLER(Horizons = HORIZONS):
    result = {}
    for Horizon in Horizons:
        start = time.time()
        output = AUTO_LOGISTIC_REGRESSION(horizon = Horizon)
        ROC_Curve(output["CURVES"], model="Logistic regression", horizon=Horizon)
        PR_Curve(output["CURVES"], model="Logistic regression", horizon=Horizon)
        result[f"{Horizon}M"] = output
        end = time.time()
        print(f"{Horizon}: {round(end-start,3)}s")

if __name__ == "__main__":
    LOGISTIC_HANDLER()