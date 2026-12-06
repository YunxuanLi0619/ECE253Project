"""Page-level statistics for the report tables.

Repeated shots of one page are correlated, so every number here averages the shots of a page first
and then the pages (macro). The 95% interval of a method's change against P0 resamples pages
(paired bootstrap, 10 000 draws, seed 253)."""
import statistics
from collections import defaultdict

import numpy as np


def page_means(recs, value) -> dict[str, float]:
    by = defaultdict(list)
    for r in recs:
        by[r["page_id"]].append(value(r))
    return {p: statistics.mean(v) for p, v in by.items()}


def macro(recs, value) -> float:
    pm = page_means(recs, value)
    return statistics.mean(pm.values()) if pm else float("nan")


def paired_change(recs, value, base=lambda r: r["p0_cer"], draws: int = 10_000, seed: int = 253):
    """(mean page change in points, 95% CI low, high, pages improved, pages) of value - base."""
    a, b = page_means(recs, value), page_means(recs, base)
    d = np.array([a[p] - b[p] for p in a])
    if len(d) == 0:
        return float("nan"), float("nan"), float("nan"), 0, 0
    rng = np.random.default_rng(seed)
    boot = d[rng.integers(0, len(d), (draws, len(d)))].mean(1)
    return 100 * d.mean(), 100 * np.percentile(boot, 2.5), 100 * np.percentile(boot, 97.5), int((d < 0).sum()), len(d)


def table(recs, methods: dict[str, callable], groups: dict[str, callable]) -> str:
    """Markdown: rows = groups, columns = macro CER of P0 and each method, with change CI."""
    head = "| Group | pages | P0 | " + " | ".join(methods) + " |"
    lines = [head, "|" + "---|" * (3 + len(methods))]
    for g, sel in groups.items():
        rs = [r for r in recs if sel(r)]
        if not rs:
            continue
        cells = []
        for m, val in methods.items():
            mu, lo, hi, imp, n = paired_change(rs, val)
            cells.append(f"{100 * macro(rs, val):.1f} ({mu:+.1f} [{lo:+.1f}, {hi:+.1f}]; {imp}/{n})")
        lines.append(f"| {g} | {len({r['page_id'] for r in rs})} | {100 * macro(rs, lambda r: r['p0_cer']):.1f} | "
                     + " | ".join(cells) + " |")
    return "\n".join(lines)
