"""Paths and settings, read from environment variables or a .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

RESTAURANT_NAME = "Mirchi Mehfil"

MENU_FILE = ROOT / "data" / "menu.csv"
DOCUMENTS_DIR = ROOT / "documents"
IMAGES_DIR = ROOT / "images"
ORDERS_DB = Path(os.getenv("ORDERS_DB") or ROOT / "runtime" / "orders.db")

# "<provider>:<model>", in the format LangChain's init_chat_model expects.
LLM_MODEL = os.getenv("LLM_MODEL") or "google_genai:gemini-3.5-flash-lite"

# The owner dashboard only exists when a password is set.
OWNER_PASSWORD = os.getenv("OWNER_PASSWORD") or ""

API_KEY_VARS = {
    "google_genai": "GOOGLE_API_KEY",
    "groq": "GROQ_API_KEY",
    "openai": "OPENAI_API_KEY",
    "azure_openai": "AZURE_OPENAI_API_KEY",
}


def missing_api_key() -> str | None:
    """Name of the API key variable that still has to be set, or None if ready."""
    variable = API_KEY_VARS.get(LLM_MODEL.split(":", 1)[0])
    return variable if variable and not os.getenv(variable) else None
