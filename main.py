import sys
import pathlib

#The modules in Support_Files/Resources import each other by bare name (from IMPORTS import *, import SVM, ...),
#so that folder must be on the import path. It is when a module is run from inside it, but not from the project root.
#Import the modules by the same bare names here, so each one is loaded once (not also as Support_Files.Resources.X)
sys.path.insert(0, str(pathlib.Path(__file__).parent / "Support_Files" / "Resources"))

from LOGISTIC_REGRESSION import LOGISTIC_HANDLER
from NEURAL_NETWORK import NEURAL_NETWORK_HANDLER
from SVM import SVM_HANDLER
from XGB import XGB_HANDLER
from Data_Cleaner import build
from DATA_SPLIT import Split_Data


#Guard: on Windows, the parallel workers start new Python processes that must not rerun the whole pipeline
if __name__ == "__main__":
    build()
    Split_Data()
    print("LOGISTIC_HANDLER")
    LOGISTIC_HANDLER()
    print("NEURAL_NETWORK_HANDLER")
    NEURAL_NETWORK_HANDLER()
    print("XGB_HANDLER")
    XGB_HANDLER()
    print("SVM_HANDLER")
    SVM_HANDLER()
