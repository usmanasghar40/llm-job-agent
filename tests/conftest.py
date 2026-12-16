import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Dummy settings: the tests never reach a real service.
for name in ("FT_CLIENT_ID", "FT_CLIENT_SECRET", "TG_TOKEN", "TG_CHAT_ID", "OPENAI_API_KEY"):
    os.environ.setdefault(name, "test")
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["SMTP_USER"] = "me@example.org"
os.environ["SMTP_PASS"] = "test"
