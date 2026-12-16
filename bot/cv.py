"""Load the CV PDFs once and expose their plain text to the LLM."""

import functools
import re

from . import config

try:
    import fitz  # PyMuPDF — handles letter-spaced/kerned PDFs cleanly
    _HAVE_FITZ = True
except ImportError:  # pragma: no cover
    _HAVE_FITZ = False
    from pypdf import PdfReader


def _extract(path) -> str:
    if _HAVE_FITZ:
        with fitz.open(str(path)) as doc:
            text = "\n".join(page.get_text() for page in doc)
    else:
        reader = PdfReader(str(path))
        text = "\n".join((p.extract_text() or "") for p in reader.pages)
    # collapse runs like "M u h a m m a d" that some PDFs still produce
    if len(re.findall(r"\b\w\b", text)) > len(text.split()) * 0.4:
        text = re.sub(r"(?<=\b\w) (?=\w\b)", "", text)
    return text.strip()


@functools.lru_cache(maxsize=1)
def catalog() -> dict[str, str]:
    """Return {filename: extracted_text} for every PDF in cv/."""
    out = {}
    if not config.CV_DIR.exists():
        return out
    for pdf in sorted(config.CV_DIR.glob("*.pdf")):
        try:
            out[pdf.name] = _extract(pdf)
        except Exception as exc:  # noqa: BLE001
            out[pdf.name] = f"(could not read: {exc})"
    return out


def summary_block() -> str:
    """Compact catalogue string for the LLM prompt."""
    lines = []
    for name, text in catalog().items():
        excerpt = " ".join(text.split())[:600]
        lines.append(f"### {name}\n{excerpt}")
    return "\n\n".join(lines) if lines else "(no CVs found in cv/)"


def path_for(filename: str):
    p = config.CV_DIR / filename
    return p if p.exists() else None
