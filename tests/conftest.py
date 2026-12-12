import os, sys, pathlib, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ["CS1_LLM_MODE"] = "mock"                      # tests are offline + deterministic
os.environ["CS1_LOG_DIR"] = tempfile.mkdtemp(prefix="cs1_logs_")
