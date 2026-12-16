"""Secrets come from environment variables; search terms and your profile from local files.
Nothing personal is kept in git."""

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CV_DIR = ROOT / "cv"
DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "bot.db"


def _req(name: str) -> str:
    v = os.getenv(name)
    if not v:
        raise SystemExit(f"Missing required environment variable: {name}")
    return v


def _opt(name: str, default: str = "") -> str:
    return os.getenv(name, default)


# --- France Travail -------------------------------------------------------
FT_CLIENT_ID = _req("FT_CLIENT_ID")
FT_CLIENT_SECRET = _req("FT_CLIENT_SECRET")

# --- Telegram ----------------------------------------------------------------
TG_TOKEN = _req("TG_TOKEN")
TG_CHAT_ID = _req("TG_CHAT_ID")

# --- OpenAI --------------------------------------------------------------
OPENAI_API_KEY = _req("OPENAI_API_KEY")
OPENAI_MODEL = _opt("OPENAI_MODEL", "gpt-4o-mini")

# --- Mailbox that receives the job-alert emails (IMAP, read-only) ---------
IMAP_HOST = _opt("IMAP_HOST", "imap.gmail.com")
IMAP_USER = _opt("IMAP_USER")           # e.g. yourjobs@gmail.com
IMAP_PASS = _opt("IMAP_PASS")           # Gmail app password
IMAP_FOLDER = _opt("IMAP_FOLDER", "INBOX")
EMAIL_INGEST_ENABLED = bool(IMAP_USER and IMAP_PASS)

# --- Outgoing mail for actually sending applications (SMTP) --------------
SMTP_HOST = _opt("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(_opt("SMTP_PORT", "587"))
SMTP_USER = _opt("SMTP_USER")           # usually same as IMAP_USER
SMTP_PASS = _opt("SMTP_PASS")           # Gmail app password
APPLICANT_NAME = _opt("APPLICANT_NAME")
APPLICANT_EMAIL = _opt("APPLICANT_EMAIL", SMTP_USER)
APPLICANT_PHONE = _opt("APPLICANT_PHONE", "")
SEND_ENABLED = bool(SMTP_USER and SMTP_PASS)

# --- Behaviour ----------------------------------------------------------------
POLL_SECONDS = int(_opt("POLL_SECONDS", "600"))       # source poll cadence
MIN_FIT_SCORE = int(_opt("MIN_FIT_SCORE", "55"))      # 0-100; below this -> skip silently
MAX_LLM_PER_CYCLE = int(_opt("MAX_LLM_PER_CYCLE", "25"))
FOLLOWUP_DAYS = int(_opt("FOLLOWUP_DAYS", "6"))
COMMUNE = _opt("FT_COMMUNE", "69123")                 # INSEE code of your town (Lyon)
RAYON_KM = int(_opt("FT_RAYON_KM", "30"))


def _local_or_example(name: str) -> Path:
    """Use your own file if it exists, otherwise the committed example."""
    own = ROOT / name
    return own if own.exists() else ROOT / name.replace(".", ".example.", 1)


# Who the agent is applying for, in plain words. It becomes part of the prompt.
PROFILE = _local_or_example("profile.txt").read_text(encoding="utf-8").strip()

# France Travail keyword searches: (keyword, area) where area is "local" | "national"
SEARCHES = [
    tuple(pair)
    for pair in json.loads(_local_or_example("searches.json").read_text(encoding="utf-8"))
]

# Contract types to drop before spending an LLM call on them.
BLOCKLIST = [
    "auto-entrepreneur", "autoentrepreneur", "micro-entrepreneur",
    "independant", "freelance", "portage salarial",
]

DATA_DIR.mkdir(parents=True, exist_ok=True)
