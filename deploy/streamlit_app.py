"""
Entry point for Streamlit Community Cloud (see deploy/README.md).

The cloud runs one Streamlit process, so this file starts the FastAPI
backend inside it, loads the sample policies and the accounts from the
app's secrets, and then shows the normal website (ui/streamlit_app.py).

For local use, keep running the backend and website as in the main README.
"""

import os
import runpy
import socket
import sys
import threading
import time
from pathlib import Path

import requests
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent

# Secrets that become environment variables for the app
SETTINGS = ("JWT_SECRET_KEY", "GROQ_API_KEY", "GROQ_MODELS", "QUESTIONS_PER_MINUTE")

SAMPLE_POLICIES = {
    "academic": "KSBL_Academic_Policy_SAMPLE.pdf",
    "faculty": "KSBL_Faculty_Policy_SAMPLE.pdf",
    "hr": "KSBL_HR_Policy_SAMPLE.pdf",
    "it": "KSBL_IT_Policy_SAMPLE.pdf",
}


def use_small_embedding_runtime():
    """Run all-MiniLM-L6-v2 with ChromaDB's own ONNX version. It is the same
    model without PyTorch, which would not fit comfortably in the free tier."""

    from chromadb.utils import embedding_functions

    embedding_functions.SentenceTransformerEmbeddingFunction = (
        lambda model_name: embedding_functions.ONNXMiniLM_L6_V2()
    )


def add_sample_policies():

    import shutil

    from app.ingestion.ingest import ingest_document
    from app.ingestion.vector_store import get_collection
    from app.main import POLICY_DIR

    if get_collection().count():
        return

    for category, name in SAMPLE_POLICIES.items():
        folder = POLICY_DIR / category
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "sample_policies" / name, folder / name)
        ingest_document(folder / name, category)


def add_accounts():
    """Cloud storage is wiped on every restart, so the accounts in the
    secrets ([accounts.admin], [accounts.student]...) are created again."""

    import bcrypt

    from app.db.database import create_user, get_user_by_email, initialize_database

    initialize_database()

    for role, account in st.secrets.get("accounts", {}).items():
        email = account["email"].strip().lower()

        if role in ("admin", "faculty", "student") and not get_user_by_email(email):
            password = bcrypt.hashpw(account["password"].encode(), bcrypt.gensalt())
            create_user(account["name"], email, password.decode(), role)


@st.cache_resource(show_spinner="Starting the assistant. This can take a minute...")
def start_backend():
    """Runs once per server start; returns the backend's local address."""

    for name in SETTINGS:
        if name in st.secrets:
            os.environ[name] = str(st.secrets[name])

    os.environ["MODEL_PROVIDER"] = "groq"

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    use_small_embedding_runtime()

    import uvicorn

    from app.main import app

    add_accounts()
    add_sample_policies()

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    # Only reachable from inside the server: the public sees the website
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port))
    threading.Thread(target=server.run, daemon=True).start()

    address = f"http://127.0.0.1:{port}"

    for _ in range(60):
        try:
            if requests.get(f"{address}/health", timeout=2).ok:
                return address
        except requests.exceptions.RequestException:
            time.sleep(0.5)

    raise RuntimeError("The backend did not start.")


missing = [name for name in ("JWT_SECRET_KEY", "GROQ_API_KEY") if name not in st.secrets]

if missing:
    st.error(f"Add {' and '.join(missing)} to this app's secrets (see deploy/README.md).")
    st.stop()

os.environ["API_BASE_URL"] = start_backend()

runpy.run_path(str(ROOT / "ui" / "streamlit_app.py"), run_name="__main__")
