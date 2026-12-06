"""Vercel Python Serverless ASGI entrypoint exposing the FreshMart FastAPI app."""

import os
from pathlib import Path
import sys

# Ensure backend/ is importable when Vercel executes api/index.py from the repository root
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if os.getenv("VERCEL") == "1":
    os.environ.setdefault("SERVERLESS_MODE", "true")

from app.main import app  # noqa: E402, F401
