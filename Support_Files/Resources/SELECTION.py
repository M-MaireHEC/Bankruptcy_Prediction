#Model selection after the grid search, shared by LOGISTIC_REGRESSION.py, NEURAL_NETWORK.py and XGB.py
#   1. Top set: the best validation AP and every candidate whose AP is not clearly lower than it
#      (paired, stratified bootstrap of the validation rows: the interval of AP_best - AP_other contains 0)
#   2. Tie-break: in the top set, the candidate with the best CUTOFF_METRIC (MCC or F-beta) at its own best cut-off on validation
#   3. Cut-off: that candidate's best cut-off on validation, applied unchanged to its test probabilities
#Rows are resampled one by one: a firm with several rows counts as several draws, so the intervals are a little
#too narrow and the top set a little too small

from IMPORTS import *
from CONFIG import SEED, N_BOOT, TIE_ALPHA, CUTOFF_METRIC, FBETA


#(n_boot, n) draw counts: how many times each row is drawn in each resample
#Positives and negatives are drawn separately, so every resample keeps the same number of each (AP needs positives)
def Bootstrap_Weights(y, n_boot:int=N_BOOT, seed:int=SEED) -> np.ndarray:
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    w = np.zeros((n_boot, len(y)))
    for cls in (0, 1):
        idx = np.flatnonzero(y == cls)
        w[:, idx] = rng.multinomial(len(idx), np.full(len(idx), 1 / len(idx)), size=n_boot)
    return w

#AP of one model on every resample at once (same formula as sklearn's average_precision_score with sample_weight)
#AP = sum over cut-offs of (recall step) * precision; rows with the same score form one cut-off
def Bootstrap_AP(y, proba, w:np.ndarray) -> np.ndarray:
    order = np.argsort(-np.asarray(proba), kind="mergesort")
    p, yy, ww = np.asarray(proba)[order], np.asarray(y, dtype=float)[order], w[:, order]
    last = np.r_[np.flatnonzero(np.diff(p)), len(p) - 1]
    tp = np.cumsum(ww * yy, axis=1)[:, last]
    fp = np.cumsum(ww * (1 - yy), axis=1)[:, last]
    precision = np.divide(tp, tp + fp, out=np.zeros_like(tp), where=(tp + fp) > 0)
    recall = tp / tp[:, -1:]
    return np.sum(np.diff(recall, axis=1, prepend=0) * precision, axis=1)

#Index of the best AP and of the candidates tied with it (best included)
def Top_Set(y, probas:list, aps:list) -> tuple[int, list[int]]:
    w = Bootstrap_Weights(y)
    best = int(np.argmax(aps))
    ap_best = Bootstrap_AP(y, probas[best], w)
    tied = [best]
    for i, proba in enumerate(probas):
        if i != best and np.quantile(ap_best - Bootstrap_AP(y, proba, w), TIE_ALPHA / 2) <= 0:
            tied.append(i)
    return best, sorted(tied)


#Confusion-matrix counts at every possible cut-off (flag a firm when its probability >= cut-off)
def Cutoff_Counts(y, proba) -> tuple:
    order = np.argsort(-np.asarray(proba), kind="mergesort")
    p, yy = np.asarray(proba)[order], np.asarray(y, dtype=float)[order]
    last = np.r_[np.flatnonzero(np.diff(p)), len(p) - 1]
    tp = np.cumsum(yy)[last]
    fp = (last + 1) - tp
    pos, neg = yy.sum(), len(yy) - yy.sum()
    return p[last], tp, fp, pos - tp, neg - fp

#MCC or F-beta from the counts (arrays or numbers); 0 where undefined (nothing flagged, or everything flagged)
def Metric(tp, fp, fn, tn, metric:str=CUTOFF_METRIC):
    tp, fp, fn, tn = (np.asarray(v, dtype=float) for v in (tp, fp, fn, tn))
    if metric == "MCC":
        num, den = tp * tn - fp * fn, np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    elif metric == "FBETA":
        b2 = FBETA ** 2
        num, den = (1 + b2) * tp, (1 + b2) * tp + b2 * fn + fp
    else:
        raise ValueError(f"Unknown cut-off metric {metric}")
    return np.divide(num, den, out=np.zeros_like(num), where=den > 0)

#Cut-off with the best metric on (y, proba), and that score
def Best_Cutoff(y, proba, metric:str=CUTOFF_METRIC) -> tuple[float, float]:
    cutoffs, tp, fp, fn, tn = Cutoff_Counts(y, proba)
    scores = Metric(tp, fp, fn, tn, metric)
    i = int(np.argmax(scores))
    return float(cutoffs[i]), float(scores[i])

#What the cut-off gives on (y, proba): counts and rates
#   FPR: share of healthy firms flagged          FNR: share of exits missed
#   FDR: share of flagged firms that are healthy (= 1 - precision at the cut-off)
def Cutoff_Scores(y, proba, cutoff:float) -> dict:
    y, flag = np.asarray(y) == 1, np.asarray(proba) >= cutoff
    tp, fp = int(np.sum(flag & y)), int(np.sum(flag & ~y))
    fn, tn = int(np.sum(~flag & y)), int(np.sum(~flag & ~y))
    rate = lambda a, b: a / b if b else np.nan
    return {"FLAGGED": tp + fp, "TP": tp, "FP": fp, "FN": fn, "TN": tn,
            "PRECISION_AT_CUTOFF": rate(tp, tp + fp), "RECALL": rate(tp, tp + fn),
            "FPR": rate(fp, fp + tn), "FNR": rate(fn, fn + tp), "FDR": rate(fp, tp + fp),
            "MCC": float(Metric(tp, fp, fn, tn, "MCC")), "FBETA": float(Metric(tp, fp, fn, tn, "FBETA"))}


#False positives at the cut-off, by exit reason of the test row (SURVIVED, ACQUISITION, LOW_PRICE, ...): {reason: count}
#Shows whether the false alarms are healthy firms or firms that left for another distress-like reason
def FP_Reasons(reason, y, proba, cutoff:float) -> dict:
    fp = (np.asarray(proba) >= cutoff) & (np.asarray(y) == 0)
    names, counts = np.unique(np.asarray(reason)[fp], return_counts=True)
    return {str(n): int(c) for n, c in zip(names, counts)}


#The TOP_K_CANDIDATES best grid points by validation AP, best first; scores = [(ap, roc, g), ...] in grid order
def Top_Candidates(scores:list, k:int) -> list:
    return sorted(scores, key=lambda s: s[0], reverse=True)[:k]

#The refit that gives the validation probabilities must reproduce the grid search model: warn if its AP differs
def Check_Refit(top:list, probas:list, valid_y, tol:float=1e-6) -> None:
    for (ap, _, g), proba in zip(top, probas):
        refit_ap = average_precision_score(valid_y, proba)
        if abs(refit_ap - ap) > tol:
            warnings.warn(f"Refit validation AP {refit_ap:.6f} differs from the grid search {ap:.6f} for {g}")

#Steps 1-3 above. candidates = [(ap, roc, g, valid_proba), ...]
def Select_Model(valid_y, candidates:list, metric:str=CUTOFF_METRIC) -> dict:
    aps = [c[0] for c in candidates]
    best, tied = Top_Set(valid_y, [c[3] for c in candidates], aps)
    cuts = {i: Best_Cutoff(valid_y, candidates[i][3], metric) for i in tied}
    #Highest metric wins; equal metric -> higher AP
    chosen = max(tied, key=lambda i: (cuts[i][1], aps[i]))
    ap, roc, g, _ = candidates[chosen]
    return {"BEST_G": g, "VALID_PRECISION": ap, "VALID_ROC": roc,
            "CUTOFF": cuts[chosen][0], "VALID_CUTOFF_SCORE": cuts[chosen][1], "CUTOFF_METRIC": metric,
            "BEST_VALID_AP": aps[best], "CHOSE_BEST_AP": chosen == best,
            "TOP_SET": len(tied), "CANDIDATES": len(candidates)}

#Scores of one final model on test: AP / ROC AUC (no cut-off) and the error counts at the cut-off chosen on validation
#(for the train + valid refit the cut-off still comes from the train fit on validation: there is no other unseen data to choose it on)
def Test_Scores(selection:dict, test_y, proba) -> dict:
    return {**selection,
            "PRECISION": average_precision_score(y_true=test_y, y_score=proba),
            "ROC": roc_auc_score(y_true=test_y, y_score=proba),
            **Cutoff_Scores(test_y, proba, selection["CUTOFF"]),
            "PROBA": proba}
