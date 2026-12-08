"""Central settings. Override with environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("VYRA_DATA", ROOT / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "vyra.sqlite3"
CHROMA_PATH = Path(os.environ.get("VYRA_CHROMA_PATH", DATA_DIR / "chroma"))
CHROMA_COLLECTION = os.environ.get("VYRA_CHROMA_COLLECTION", "vyra_kb")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL_HINT = os.environ.get("VYRA_LLM_HINT", "llama3")
# Python module that provides the RAG hooks. Default: backend.rag_adapter (edit that file).
ADAPTER_MODULE = os.environ.get("VYRA_ADAPTER", "backend.rag_adapter")
WEB_DIR = ROOT / "web"
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
