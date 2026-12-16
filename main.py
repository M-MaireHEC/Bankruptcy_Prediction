from Support_Files.Resources.LOGISTIC_REGRESSION import LOGISTIC_HANDLER
from Support_Files.Resources.NEURAL_NETWORK import NEURAL_NETWORK_HANDLER
from Support_Files.Resources.SVM import SVM_HANDLER
from Support_Files.Resources.XGB import XGB_HANDLER
from Support_Files.Resources.Data_Cleaner import build
from Support_Files.Resources.DATA_SPLIT import Split_Data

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