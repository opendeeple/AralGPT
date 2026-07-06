"""Entrypoint: run the backend API server."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=[str(BACKEND_DIR)],
        # chroma_db/ (and its ondate_cache/) gets written to on every RAG
        # query — without this, --reload restarts the worker mid-request,
        # killing in-flight chat streams that call the lex tool. uvicorn's
        # reload_excludes only excludes whole directories (checked via
        # Path.is_dir()), not glob patterns on files, so this must be the
        # literal directory path, not "chroma_db/*".
        reload_excludes=[str(BACKEND_DIR / "chroma_db")],
    )
