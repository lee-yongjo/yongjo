import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("LOCALAI_DATA", ROOT / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
OUTPUT_DIR = DATA_DIR / "outputs"
DB_PATH = DATA_DIR / "index.sqlite3"

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
CHAT_MODEL = os.environ.get("LOCALAI_CHAT_MODEL", "qwen2.5:7b-instruct")
VISION_MODEL = os.environ.get("LOCALAI_VISION_MODEL", "qwen2.5vl:3b")
EMBED_MODEL = os.environ.get("LOCALAI_EMBED_MODEL", "nomic-embed-text")

IMAGE_MODEL = os.environ.get("LOCALAI_IMAGE_MODEL", "stabilityai/sdxl-turbo")
MUSIC_MODEL = os.environ.get("LOCALAI_MUSIC_MODEL", "facebook/musicgen-small")
WHISPER_MODEL = os.environ.get("LOCALAI_WHISPER_MODEL", "base")

CHUNK_CHARS = int(os.environ.get("LOCALAI_CHUNK_CHARS", "1200"))
CHUNK_OVERLAP = int(os.environ.get("LOCALAI_CHUNK_OVERLAP", "150"))
MAX_AGENT_STEPS = int(os.environ.get("LOCALAI_MAX_AGENT_STEPS", "8"))
CODE_TIMEOUT = int(os.environ.get("LOCALAI_CODE_TIMEOUT", "30"))

for _d in (DATA_DIR, UPLOAD_DIR, OUTPUT_DIR):
    _d.mkdir(parents=True, exist_ok=True)
