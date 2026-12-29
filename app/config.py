import os
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
DB_PATH = os.getenv("DB_PATH", "runtime/ops.db")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = os.getenv("MODEL", "granite4.1:3b")

MAX_STEPS = int(os.getenv("MAX_STEPS", "6"))       # model calls per user message
NUM_CTX = int(os.getenv("NUM_CTX", "8192"))        # context window we ask Ollama for
NUM_PREDICT = int(os.getenv("NUM_PREDICT", "400"))  # tokens reserved for each reply
HISTORY_TURNS = int(os.getenv("HISTORY_TURNS", "4"))
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "300"))
