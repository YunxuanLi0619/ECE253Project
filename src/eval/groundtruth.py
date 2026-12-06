"""Ground truth from a PDF text layer (ADR-0001): poppler pdftotext, no -layout.

Pages whose pdftotext order is not their reading order get a reviewed text file instead (ADR-0003);
`pdf_ground_truth(..., columns=2)` produces one for a two-column page."""
import subprocess
from pathlib import Path


def _blocks(pdf: str, page: int) -> tuple[float, list[tuple[float, float, float, str]]]:
    """Page width and the text blocks of one page as (xMin, xMax, yMin, text), from pdftotext -bbox-layout."""
    import xml.etree.ElementTree as ET
    out = subprocess.run(["pdftotext", "-bbox-layout", "-f", str(page), "-l", str(page), str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    root = ET.fromstring(out)
    ns = {"h": "http://www.w3.org/1999/xhtml"}
    pg = root.find(".//h:page", ns)
    blocks = []
    for b in pg.iterfind(".//h:block", ns):
        lines = [" ".join(w.text or "" for w in ln.iterfind("h:word", ns)) for ln in b.iterfind("h:line", ns)]
        blocks.append((float(b.get("xMin")), float(b.get("xMax")), float(b.get("yMin")), "\n".join(lines)))
    return float(pg.get("width")), blocks


def pdf_ground_truth(pdf: str, page: int | None = None, columns: int = 1) -> str:
    """Raw (unnormalized) text of the PDF, or of one 1-based page.

    columns=2 (needs `page`) reads a two-column page in reading order: blocks that cross the page
    centre above the columns (title, authors), then the left column top to bottom, then the right
    column, then centre-crossing blocks below (page number)."""
    if page is not None and columns == 1:  # reviewed text next to the PDF (shadow/perspective scripts)
        override = Path(pdf).with_suffix(".gt") / f"{page}.txt"
        if override.is_file():
            return override.read_text(encoding="utf-8")
    cmd = ["pdftotext"]
    if page is not None:
        cmd += ["-f", str(page), "-l", str(page)]
    if columns == 1:
        return subprocess.run(cmd + [str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    if columns != 2 or page is None:
        raise ValueError("only columns=2 on a single page is supported")
    width, blocks = _blocks(pdf, page)
    mid = width / 2
    spanning = [b for b in blocks if b[0] < mid < b[1]]
    left = sorted((b for b in blocks if b[1] <= mid), key=lambda b: b[2])
    right = sorted((b for b in blocks if b[0] >= mid), key=lambda b: b[2])
    col_top = min((b[2] for b in left + right), default=float("inf"))
    top = sorted((b for b in spanning if b[2] < col_top), key=lambda b: b[2])
    bottom = sorted((b for b in spanning if b[2] >= col_top), key=lambda b: b[2])
    return "\n".join(b[3] for b in top + left + right + bottom) + "\n"


def override_path(gt_dir: Path | None, label: str) -> Path | None:
    """The reviewed ground-truth file for a page label (e.g. p07 -> gt_dir/p07.txt), if there is one."""
    if gt_dir is None:
        return None
    path = Path(gt_dir) / f"{label}.txt"
    return path if path.is_file() else None
