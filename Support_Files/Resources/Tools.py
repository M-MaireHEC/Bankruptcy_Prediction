#Common functions to be called in other files

from IMPORTS import *
from CONFIG import CLEAN_DATA_DIR,MAX_GAP_MONTHS, MODEL_PATH, LABEL_SCHEME
from Data_Cleaner import build


#Create a LazyFrame of the master.parquet
def Lazy_read(max_gap = MAX_GAP_MONTHS)-> pl.lazyframe.frame.LazyFrame:
    if not File_exist(file_name=CLEAN_DATA_DIR/f"master_{max_gap}.parquet"):
        build()
    lr = pl.scan_parquet(CLEAN_DATA_DIR/f"master_{max_gap}.parquet")
    return lr


#checks if file exists.
def File_exist(file_name:pathlib.Path) -> bool:
    return file_name.exists()

def Load_Data_Split(model:str, max_gap = MAX_GAP_MONTHS, horizon:int = 3) -> dict[str:pl.DataFrame]:
    file_name = f"{horizon}M_{max_gap}_GAP_{LABEL_SCHEME}"

    train_name = file_name+"_train.parquet"
    valid_name = file_name+"_valid.parquet"
    test_name = file_name + "_test.parquet"

    train_name_winsor = file_name+"_train_winsor.parquet"
    valid_name_winsor = file_name+"_valid_winsor.parquet"
    test_name_winsor = file_name+"_test_winsor.parquet"

    names = {
        "TRAIN": train_name,
             "VALID":valid_name,
             "TEST":test_name,
             "TRAIN_WINSOR":train_name_winsor,
             "VALID_WINSOR":valid_name_winsor,
             "TEST_WINSOR":test_name_winsor
    }
    result_df = {}

    model_path = MODEL_PATH[model]
    #Files that do not exist are skipped (the XGBoost folder has no _winsor files: trees do not need them)
    for key in names.keys():
        path = model_path/names[key]
        if path.exists():
            result_df[key] = pl.read_parquet(path)
    return result_df


if __name__ == "__main__":
    print(Lazy_read())
    print(Lazy_read().select("DATE", "LPERMNO").collect())
#Check a cached function's code against the disk cache in the main process, before Parallel sends calls to workers.
#When the code has changed, joblib clears that cache and rewrites its func_code file. If every worker does it at the
#same moment, Windows locks the file and joblib fails with "RuntimeError: No active exception to reraise". Done once
#here, the workers then find matching code and only read the cache. args = the arguments of one call
def Sync_Cache(cached_func, *args) -> None:
    cached_func.check_call_in_cache(*args)
