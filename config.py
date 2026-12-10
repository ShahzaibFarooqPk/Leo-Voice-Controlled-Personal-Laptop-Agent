"""Application paths and environment loading."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent
ENV_PATH = PROJECT_ROOT / ".env"
DATA_DIR = PROJECT_ROOT / "data"
CREDENTIALS_DIR = PROJECT_ROOT / "credentials"

load_dotenv(ENV_PATH)


def env(name: str, default: str = "") -> str:
    """Return a non-secret configuration string or an empty default."""
    return os.getenv(name, default).strip()

