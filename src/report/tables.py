"""Report tables (markdown + LaTeX) from the stored results: page-macro CER with paired bootstrap CI.

  python -m report.tables > results/stage5/tables.md"""
import json
import sys
from pathlib import Path

from .stats import macro, paired_change

R = Path("results/stage5")
PB, TR = ("paper", "book"), ("table", "receipt")


def load(p):
    p = R / p
    return json.loads(p.read_text())["images"] if p.exists() else None


def method_table(title, recs, methods: dict[str, str], value_key="cer"):
    """methods: pipeline name -> label. Rows: test paper+book, test table+receipt, tuning paper+book."""
    out = [f"### {title}", "", "| Method | " + " | ".join(
        ["test paper+book", "change [95% CI], pages better", "test table+receipt", "tuning paper+book"]) + " |",
        "|---|---|---|---|---|"]
    sel = {"tpb": lambda r: r["split"] == "test" and r["doc_type"] in PB,
           "ttr": lambda r: r["split"] == "test" and r["doc_type"] in TR,
           "upb": lambda r: r["split"] == "tuning" and r["doc_type"] in PB}
    groups = {k: [r for r in recs if f(r)] for k, f in sel.items()}
    p0 = lambda r: r["p0_" + value_key]
    out.append("| no processing | " + " | ".join([f"{100 * macro(groups['tpb'], p0):.1f}", "",
               f"{100 * macro(groups['ttr'], p0):.1f}", f"{100 * macro(groups['upb'], p0):.1f}"]) + " |")
    for name, label in methods.items():
        v = lambda r, n=name: r["pipelines"][n][value_key]
        mu, lo, hi, imp, n = paired_change(groups["tpb"], v, base=p0)
        out.append(f"| {label} | {100 * macro(groups['tpb'], v):.1f} | {mu:+.1f} [{lo:+.1f}, {hi:+.1f}], {imp}/{n} | "
                   f"{100 * macro(groups['ttr'], v):.1f} | {100 * macro(groups['upb'], v):.1f} |")
    return "\n".join(out) + "\n"


def order_table(title, recs, names=("P0", "P1", "P2", "P3", "P4", "P5", "P6")):
    if not set(names) <= set(recs[0]["pipelines"]):  # e.g. the P1 chain grid: one column per chain
        names = list(recs[0]["pipelines"])
    out = [f"### {title}", "", "| Group | pages | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
    for g, f in (("paper+book (all pages)", lambda r: r["doc_type"] in PB),
                 ("table+receipt (all pages)", lambda r: r["doc_type"] in TR),
                 ("tuning paper+book", lambda r: r["split"] == "tuning" and r["doc_type"] in PB),
                 ("test paper+book", lambda r: r["split"] == "test" and r["doc_type"] in PB),
                 ("all", lambda r: True)):
        rs = [r for r in recs if f(r)]
        if not rs:
            continue
        out.append(f"| {g} | {len({r['page_id'] for r in rs})} | " +
                   " | ".join(f"{100 * macro(rs, lambda r, n=n: r['pipelines'][n]['cer']):.1f}" for n in names) + " |")
    return "\n".join(out) + "\n"


def main():
    parts = ["# Stage 5 tables (page-macro mean CER %, paired page bootstrap)", ""]
    specs = [("Perspective", "compare/persp/results.json",
              {"contour": "contour + homography (primary)", "hough": "Hough + RANSAC (comparison)",
               "robust": "candidate fusion (improved)"}),
             ("Shadow", "compare/shadow/results.json",
              {"bgdiv": "background division + Sauvola (primary)", "bgdiv_gray": "background division, gray",
               "homomorphic": "homomorphic + Sauvola (comparison)", "ssr": "SSR + Sauvola", "msr": "MSR + Sauvola",
               "adaptive": "text-height kernel (improved)"}),
             ("Blur", "compare/blur/results.json",
              {"wiener": "Wiener K=0.02 (primary)", "rl": "Richardson-Lucy 40 it. (comparison)",
               "adaptive": "noise-adaptive K (improved)"})]
    for title, path, methods in specs:
        recs = load(path)
        if recs:
            methods = {k: v for k, v in methods.items() if k in recs[0]["pipelines"]}
            parts.append(method_table(title, recs, methods))
    for run in sorted((R / "order").glob("*/results.json")) if (R / "order").exists() else []:
        recs = json.loads(run.read_text())["images"]
        parts.append(order_table(f"Order ablation on real combo photos: {run.parent.name}", recs))
    sys.stdout.write("\n".join(parts))


if __name__ == "__main__":
    main()
