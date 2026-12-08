#Neural network handler: same steps as LOGISTIC_REGRESSION.py, written in plain PyTorch
#   grid search on validation AP (fits in parallel, early stopping) -> refit the best settings on train and on train + valid
#   -> test AP / ROC AUC -> curves and table

from IMPORTS import *
from Tools import Load_Data_Split, Sync_Cache
from DATA_SPLIT import Prep_Data
from CONFIG import (SEED, NEURAL_GRID, MAX_EPOCHS, EARLY_STOP_PATIENCE, GRID_N_JOBS, DEVICE_NEURAL, HORIZONS, TABLES_DIR, RUN_TAG, FEATURE_SETS, FITS,
                    RUNS_DIR, CACHE_DIR, CACHE_VERSION, TOP_K_CANDIDATES)
from SELECTION import Top_Candidates, Select_Model, Test_Scores, Check_Refit, FP_Reasons
from VISUALS import ROC_Curve, PR_Curve, Winsor_Comparison
from LOGISTIC_REGRESSION import Results_Table, FP_Reasons_Table


#Feed-forward network: one Linear + activation per hidden layer, then one output (the logit; the sigmoid is applied in the loss / predict_proba)
#activations: one class for every layer (nn.ReLU) or one per layer ((nn.ReLU, nn.Tanh))
class Net(nn.Module):
    def __init__(self, n_in, layers=(32,), activations=nn.ReLU):
        super().__init__()
        if not isinstance(activations, (tuple, list)):
            activations = (activations,) * len(layers)
        if len(activations) != len(layers):
            raise ValueError(f"{len(layers)} layers but {len(activations)} activations")
        blocks, prev = [], n_in
        for size, act in zip(layers, activations):
            blocks += [nn.Linear(prev, size), act()]
            prev = size
        blocks.append(nn.Linear(prev, 1))
        self.net = nn.Sequential(*blocks)

    def forward(self, x):
        return self.net(x).squeeze(-1)


#sklearn-style classifier around Net, trained with a plain PyTorch loop (Adam, log-loss on the logit)
#   fit(x, y): trains exactly max_epochs epochs
#   fit(x, y, x_valid, y_valid): scores validation AP after every epoch, stops after `patience` epochs without a better AP
#       and keeps the weights of the best epoch (best_epoch_, valid_ap_, valid_roc_)
#The scaler is part of the model: fit on the training rows, then applied to validation / test rows
#Same seed -> same starting weights and same batch order, so a refit with max_epochs = best_epoch_ gives the same network
#device: "cuda" keeps the network and the rows on the GPU for the whole fit, "cpu" on the CPU (CONFIG.DEVICE_NEURAL)
class NN_Classifier(ClassifierMixin, BaseEstimator):
    def __init__(self, layers=(32,), activations=nn.ReLU, lr=1e-3, batch_size=128,
                 max_epochs=MAX_EPOCHS, patience=EARLY_STOP_PATIENCE, seed=SEED, device=DEVICE_NEURAL):
        self.layers = layers
        self.activations = activations
        self.lr = lr
        self.batch_size = batch_size
        self.max_epochs = max_epochs
        self.patience = patience
        self.seed = seed
        self.device = device

    #Scaled float32 tensor on the device (PyTorch works in float32, the polars -> numpy arrays are float64)
    def _tensor(self, x):
        return torch.from_numpy(self.scaler_.transform(x).astype(np.float32)).to(self.device)

    #Logits for a tensor, without tracking gradients, back on the CPU as numpy
    def _logit(self, X):
        self.model_.eval()
        with torch.no_grad():
            return self.model_(X).cpu().numpy()

    def fit(self, x, y, x_valid=None, y_valid=None):
        self.classes_ = np.array([0, 1])
        self.scaler_ = StandardScaler().fit(x)
        X, Y = self._tensor(x), torch.from_numpy(np.asarray(y, dtype=np.float32)).to(self.device)
        #Seeds the CPU and the GPU generators (starting weights); the batch order comes from its own CPU generator
        torch.manual_seed(self.seed)
        shuffle = torch.Generator().manual_seed(self.seed)
        self.model_ = Net(X.shape[1], self.layers, self.activations).to(self.device)
        optimizer = torch.optim.Adam(self.model_.parameters(), lr=self.lr)
        loss_fn = nn.BCEWithLogitsLoss()

        early_stopping = x_valid is not None
        if early_stopping:
            Xv = self._tensor(x_valid)
            best_ap, best_roc, best_epoch, best_weights = -np.inf, np.nan, 0, None

        for epoch in range(1, self.max_epochs + 1):
            #One pass over the training rows in shuffled mini-batches
            self.model_.train()
            order = torch.randperm(len(X), generator=shuffle).to(self.device)
            for i in range(0, len(X), self.batch_size):
                idx = order[i:i + self.batch_size]
                optimizer.zero_grad()
                loss_fn(self.model_(X[idx]), Y[idx]).backward()
                optimizer.step()

            #Validation AP after the epoch: keep the best weights, stop when it has not improved for `patience` epochs
            if early_stopping:
                score = self._logit(Xv)
                ap = average_precision_score(y_valid, score)
                if ap > best_ap:
                    best_ap, best_roc, best_epoch = ap, roc_auc_score(y_valid, score), epoch
                    best_weights = copy.deepcopy(self.model_.state_dict())
                elif epoch - best_epoch >= self.patience:
                    break

        self.n_epochs_ = epoch
        if early_stopping:
            self.model_.load_state_dict(best_weights)
            self.valid_ap_, self.valid_roc_, self.best_epoch_ = best_ap, best_roc, best_epoch
        return self

    def predict_proba(self, x):
        p = expit(self._logit(self._tensor(x)).astype(np.float64))
        return np.column_stack([1 - p, p])

    def predict(self, x):
        return (self.predict_proba(x)[:, 1] > 0.5).astype(int)


#One grid point, run in a worker process: one torch thread per worker so the parallel fits do not compete for the same cores
#Returns validation AP and ROC AUC at the best epoch, and the settings with max_epochs = that epoch (used for the refits)
#cache_version and device are part of the cache key: raising CACHE_VERSION or switching CPU / GPU trains again
def Grid_Point(g:dict, train_x, train_y, valid_x, valid_y, cache_version:int=CACHE_VERSION, device:str=DEVICE_NEURAL) -> tuple:
    torch.set_num_threads(1)
    model = NN_Classifier(**g, device=device).fit(train_x, train_y, valid_x, valid_y)
    return model.valid_ap_, model.valid_roc_, {**g, "max_epochs": model.best_epoch_}

#Disk cache of Grid_Point: a call with the same data, settings, cache_version and Grid_Point code is read back instead of trained
#(new horizons, grid points or data are trained; everything else is reused)
Grid_Point_Cached = Memory(CACHE_DIR, verbose=0).cache(Grid_Point)

#Validation probabilities of one grid point, for the selection bootstrap: refit on train with max_epochs = its best epoch
#(same seed and batch order, so the same network as in the grid search; Grid_Point does not return them, which keeps its cache)
def Valid_Proba(g:dict, train_x, train_y, valid_x, cache_version:int=CACHE_VERSION, device:str=DEVICE_NEURAL) -> np.ndarray:
    torch.set_num_threads(1)
    return NN_Classifier(**g, device=device).fit(train_x, train_y).predict_proba(valid_x)[:, 1]

Valid_Proba_Cached = Memory(CACHE_DIR, verbose=0).cache(Valid_Proba)

#Grid search on validation AP for one feature set, selection (SELECTION.py: top set within noise of the best AP,
#tie-break and cut-off on CUTOFF_METRIC), then refit the chosen settings on train and on train + valid and score on test
#data = {"train": (x, y), "valid": (x, y), "test": (x, y)}
def Fit_Set(data:dict, grid=NEURAL_GRID, n_jobs:int=GRID_N_JOBS) -> dict:
    (train_x, train_y), (valid_x, valid_y), (test_x, test_y) = data["train"], data["valid"], data["test"]

    #Results come back in grid order whatever the number of workers, so the best settings do not depend on n_jobs
    start = time.time()
    Sync_Cache(Grid_Point_Cached, grid[0], train_x, train_y, valid_x, valid_y, CACHE_VERSION, DEVICE_NEURAL)
    scores = Parallel(n_jobs=n_jobs)(delayed(Grid_Point_Cached)(g, train_x, train_y, valid_x, valid_y, CACHE_VERSION, DEVICE_NEURAL) for g in grid)
    print(f"   {len(scores)} networks, {round(time.time() - start)}s")

    #Validation probabilities of the top candidates by AP, then the selection
    top = Top_Candidates(scores, TOP_K_CANDIDATES)
    Sync_Cache(Valid_Proba_Cached, top[0][2], train_x, train_y, valid_x, CACHE_VERSION, DEVICE_NEURAL)
    probas = Parallel(n_jobs=n_jobs)(delayed(Valid_Proba_Cached)(g, train_x, train_y, valid_x, CACHE_VERSION, DEVICE_NEURAL) for _, _, g in top)
    Check_Refit(top, probas, valid_y)
    selection = Select_Model(valid_y, [(ap, roc, g, p) for (ap, roc, g), p in zip(top, probas)])
    best_g = selection["BEST_G"]

    #Refit with the chosen epoch count, same seed (stack the rows: + on numpy arrays adds the values instead)
    fit_data = {"train": (train_x, train_y),
                "train + valid": (np.vstack([train_x, valid_x]), np.concatenate([train_y, valid_y]))}
    output = {}
    for fit, (x, y) in fit_data.items():
        proba = NN_Classifier(**best_g).fit(x, y).predict_proba(test_x)[:, 1]
        output[fit] = Test_Scores(selection, test_y, proba)
    return output


def AUTO_NEURAL_NETWORK(horizon:int = 3, winsor:bool = False, grid=NEURAL_GRID, n_jobs:int=GRID_N_JOBS) -> dict:
    df_dict = Load_Data_Split(model="NEURAL", horizon=horizon)
    prep_df = Prep_Data(df_dict=df_dict, winsor=winsor)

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
            "WINSOR": winsor}


#Saved output of one run (one horizon, asinh or winsorized): scores, test labels and probabilities, stats
def Run_Key(horizon:int, winsor:bool) -> str:
    return f"{horizon}M_Winsorized" if winsor else f"{horizon}M"

def Run_File(key:str) -> pathlib.Path:
    return RUNS_DIR/f"Neural_network_{key}_{RUN_TAG}.pkl"

#ROC / PR curves per run, then the score table and the asinh vs winsorized charts across horizons
def Draw_Results(result:dict) -> None:
    for output in result.values():
        model = "Neural network winsorized" if output["WINSOR"] else "Neural network"
        for fit, curves in output["CURVES"].items():
            ROC_Curve(curves, model=model, horizon=output["HORIZON"], fit=fit)
            PR_Curve(curves, model=model, horizon=output["HORIZON"], fit=fit)
    table = Results_Table(result)
    table.write_csv(TABLES_DIR/f"Neural_network_test_scores_{RUN_TAG}.csv")
    FP_Reasons_Table(result).write_csv(TABLES_DIR/f"Neural_network_FP_reasons_{RUN_TAG}.csv")
    for fit in FITS:
        Winsor_Comparison(table.filter(pl.col("FIT") == fit), model="Neural network", labels=FEATURE_SETS, fit=fit)

def NEURAL_NETWORK_HANDLER(Horizons = HORIZONS, grid=NEURAL_GRID, n_jobs:int=GRID_N_JOBS) -> dict:
    result = {}
    for Horizon in Horizons:
        #Asinh ratios + flags (main files), then raw ratios winsorized (robustness check)
        for winsor in (False, True):
            start = time.time()
            key = Run_Key(Horizon, winsor)
            print(key)
            result[key] = AUTO_NEURAL_NETWORK(horizon=Horizon, winsor=winsor, grid=grid, n_jobs=n_jobs)
            with open(Run_File(key), "wb") as f:
                pickle.dump(result[key], f)
            print(f"{key}: {round(time.time() - start, 3)}s")
    Draw_Results(result)
    return result

#Redraw the charts and the table from the saved runs, without training (e.g. after changing VISUALS.py)
def NEURAL_NETWORK_REDRAW(Horizons = HORIZONS) -> dict:
    result = {}
    for Horizon in Horizons:
        for winsor in (False, True):
            key = Run_Key(Horizon, winsor)
            with open(Run_File(key), "rb") as f:
                result[key] = pickle.load(f)
    Draw_Results(result)
    return result

if __name__ == "__main__":
    #Run through the module, not __main__: the parallel workers receive Grid_Point as a reference to its module,
    #and they can import NEURAL_NETWORK but not this script's __main__ (AttributeError: module '__main__' has no attribute ...)
    import NEURAL_NETWORK
    s = time.time()
    a = NEURAL_NETWORK.NEURAL_NETWORK_HANDLER()
    print(a)
    e = time.time()
    print(e-s)
