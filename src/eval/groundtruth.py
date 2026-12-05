"""Ground truth from a PDF text layer (ADR-0001): poppler pdftotext, no -layout.

Override: if <pdf stem>.gt/<page>.txt exists next to the PDF, that file is the page's ground
truth. Used for two-column pages, where pdftotext's default reading order scrambles the columns.
"""
import subprocess
from pathlib import Path


def pdf_ground_truth(pdf: str, page: int | None = None) -> str:
    """Raw (unnormalized) text of the PDF, or of one 1-based page."""
    if page is not None:
        override = Path(pdf).with_suffix(".gt") / f"{page}.txt"
        if override.is_file():
            return override.read_text(encoding="utf-8")
    cmd = ["pdftotext"]
    if page is not None:
        cmd += ["-f", str(page), "-l", str(page)]
    out = subprocess.run(cmd + [str(pdf), "-"], capture_output=True, text=True, check=True)
    return out.stdout
