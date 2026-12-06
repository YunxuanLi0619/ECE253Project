"""Figures and tables for the slides and the report from the stored results (no recomputation).

  python -m report.figures --out results/figures"""
import argparse
import json
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# validated categorical order (dataviz reference palette, light mode), assigned in fixed order
C = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
GRAY = "#8a8985"
GRAY2 = "#c4c2bc"
INK = "#0b0b0b"
INK2 = "#52514e"
R = Path("results")
TYPES = ["paper", "book", "table", "receipt"]

plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#e4e3df", "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "legend.frameon": False, "figure.dpi": 100})


def load(p):
    p = R / p
    return json.loads(p.read_text()) if p.exists() else None


def mean(xs):
    xs = list(xs)
    return statistics.mean(xs) if xs else float("nan")


def bar_labels(ax, bars, fmt="{:.0f}", dy=1.0):
    for b in bars:
        h = b.get_height()
        if not np.isnan(h):
            ax.text(b.get_x() + b.get_width() / 2, h + dy, fmt.format(h), ha="center", va="bottom", fontsize=7, color=INK2)


# ---------------------------------------------------------------- baseline
def fig_baseline(out):
    s = load("stage1-baseline/baseline_summary.json")
    conds = ["clean", "blur", "shadow", "persp", "combo"]
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    w = 0.2
    for i, t in enumerate(TYPES):
        vals = [100 * s["cells"]["cer"][c][t]["mean"] for c in conds]
        bars = ax.bar(np.arange(5) + (i - 1.5) * w, vals, w - 0.03, color=C[i], label=t)
        bar_labels(ax, bars)
    ax.set_xticks(range(5), conds)
    ax.set_ylabel("CER (%), no preprocessing")
    ax.set_ylim(0, 112)
    ax.legend(ncol=4, loc="upper left", fontsize=8)
    ax.set_title("Stage 1 baseline: mean page CER by capture condition", loc="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(out / "baseline.png", dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------- method comparison
def comparison_rows(res, names, split="test", types=("paper", "book")):
    rs = [r for r in res["images"] if (split == "all" or r["split"] == split) and r["doc_type"] in types]
    rows = {"P0 (none)": mean(r["p0_cer"] for r in rs)}
    for n in names:
        rows[n] = mean(r["pipelines"][n]["cer"] for r in rs)
    return rows, len(rs)


def load_shadow_with_aplus():
    """Shadow comparison plus the teammate's A+ (scored by shadow/run.py into a CSV) as pipeline "aplus"."""
    import csv
    res = load("stage5/compare/shadow/results.json")
    path = R / "stage5/compare/shadow_teammate/results.csv"
    if not res or not path.exists():
        return res
    with open(path, newline="") as f:
        aplus = {r["filename"]: float(r["cer"]) for r in csv.DictReader(f) if r["variant"] == "A+"}
    res["images"] = [r for r in res["images"] if r["filename"] in aplus]
    for r in res["images"]:
        r["pipelines"]["aplus"] = {"cer": aplus[r["filename"]]}
    return res


def fig_methods(out, specs):
    """specs: list of (title, results path, {pipeline name: display label}, improved label)."""
    avail = [(t, p() if callable(p) else load(p), m, imp) for t, p, m, imp in specs]
    avail = [a for a in avail if a[1]]
    if not avail:
        return
    fig, axes = plt.subplots(1, len(avail), figsize=(3.3 * len(avail), 2.9), squeeze=False)
    for ax, (title, res, mapping, imp) in zip(axes[0], avail):
        rows, n = comparison_rows(res, list(mapping))
        labels = ["none"] + [mapping[k] for k in mapping]
        vals = [100 * v for v in rows.values()]
        cols = [GRAY] + [C[0] if lab != imp else C[1] for lab in labels[1:]]
        bars = ax.bar(range(len(vals)), vals, 0.62, color=cols)
        bar_labels(ax, bars, "{:.1f}", 0.6)
        ax.set_xticks(range(len(vals)), labels, rotation=25, ha="right", fontsize=8)
        ax.set_title(f"{title} (test, paper+book, n={n})", fontsize=9, loc="left", color=INK)
        ax.set_ylim(0, max(vals) * 1.18)
    axes[0][0].set_ylabel("mean CER (%)")
    fig.tight_layout()
    fig.savefig(out / "methods.png", dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------- sweeps
def _curve(res_list, pick, types):
    """pick(name) -> x or None; points over all results files given (later files add points)."""
    pts = {}
    for res in res_list:
        if not res:
            continue
        rs = [r for r in res["images"] if types is None or r["doc_type"] in types]
        for name in res["header"]["pipelines"]:
            x = pick(name)
            if x is not None:
                pts[x] = 100 * mean(r["pipelines"][name]["cer"] for r in rs)
    return sorted(pts.items())


def fig_sweeps(out):
    b, s, s2, h = (load(p) for p in ("stage5/sweeps/blur/results.json", "stage5/sweeps/shadow/results.json",
                                     "stage5/sweeps/shadow2/results.json", "stage5/sweeps/persp_hough/results.json"))
    ba = load("stage5/sweeps/blur_adaptK/results.json")
    def num_after(prefix):
        return lambda n: float(n[len(prefix):]) if n.startswith(prefix) and n[len(prefix):].replace(".", "").isdigit() else None
    def kernel(n):
        return 71.0 if n == "bgdiv" else num_after("bgdiv_kernel")(n)
    def sk(n):
        return 0.2 if n == "bgdiv" else num_after("bgdiv_sauvola_k")(n)
    def mult(n):
        return {"adaptive_x1.5": 1.5, "adaptive_x3": 3.0, "adaptive_x6": 6.0, "adaptive_x10": 10.0}.get(n)
    panels = [("Wiener K", "K", [b], num_after("wiener_k"), True, 0.02, [0.002, 0.005, 0.01, 0.02, 0.05, 0.1]),
              ("Richardson-Lucy iterations", "iterations", [b], num_after("rl_it"), True, 40, [3, 5, 10, 20, 40]),
              ("Noise-adaptive Wiener: c", "c in K = c σn²/σf²", [ba], num_after("adapt_c"), True, 300, [30, 100, 300]),
              ("Background closing kernel", "kernel (px)", [s], kernel, True, 71, [15, 31, 71, 151, 301]),
              ("Sauvola k", "k", [s], sk, False, 0.2, [0.05, 0.1, 0.2, 0.3, 0.4]),
              ("Adaptive kernel = m × text height", "m", [s, s2], mult, True, 6, [1.5, 3, 6, 10]),
              ("Hough vote threshold", "votes", [h], num_after("hough_v"), True, 80, [40, 80, 150, 300])]
    panels = [p for p in panels if any(p[2])]
    if not panels:
        return
    ncol = 4
    nrow = (len(panels) + ncol - 1) // ncol
    fig, axes = plt.subplots(nrow, ncol, figsize=(11, 2.7 * nrow), squeeze=False)
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
    for ax, (title, xl, res_list, pick, logx, chosen, ticks) in zip(axes.flat, panels):
        for lab, col, types in (("paper+book", C[0], ("paper", "book")), ("all types", C[1], None)):
            pts = _curve(res_list, pick, types)
            if pts:
                ax.plot(*zip(*pts), "-o", color=col, lw=2, ms=5, label=lab)
        if logx:
            ax.set_xscale("log")
        ax.xaxis.set_major_locator(FixedLocator(ticks))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.axvline(chosen, color=INK2, lw=1, ls="--")
        ax.set_title(title, fontsize=9, loc="left", color=INK)
        ax.set_xlabel(xl + "   (dashed = chosen)", fontsize=7.5, color=INK2)
        ax.tick_params(labelsize=7.5)
    for ax in axes.flat[len(panels):]:
        ax.axis("off")
    for row in axes:
        row[0].set_ylabel("mean CER (%), tuning")
    axes.flat[0].legend(fontsize=7.5)
    fig.tight_layout()
    fig.savefig(out / "sweeps.png", dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------- order ablation
ORDER_LABEL = {"P0": "P0 none", "P1": "P1 B→R→S", "P2": "P2 B→S→R", "P3": "P3 R→B→S",
               "P4": "P4 R→S→B", "P5": "P5 S→B→R", "P6": "P6 S→R→B"}


SYN_EXTRA = {"P1_oracle": "P1_oracle", "estB": "P1_est_deblur_only", "estR": "P1_est_rectify_only", "estS": "P1_est_deshadow_only"}
SYN_EXTRA_LABEL = {"P1_oracle": "P1 all true", "estB": "only B est.", "estR": "only R est.", "estS": "only S est."}


def fig_order(out, real_name):
    real = load(f"stage5/order/{real_name}/results.json")
    syn = load("stage5/synth/combo.json")
    panels = []
    if real:
        for title, types in (("Real combo, paper+book", ("paper", "book")), ("Real combo, table+receipt", ("table", "receipt"))):
            rs = [r for r in real["images"] if r["doc_type"] in types]
            panels.append((f"{title} (n={len(rs)})", {p: 100 * mean(r["pipelines"][p]["cer"] for r in rs) for p in ORDER_LABEL}))
    if syn:
        rs = [r for r in syn["images"] if int(r["page"][1:]) < 23]  # pages 1-22 are paper and book
        vals = {"P0": 100 * mean(r["methods"]["none"]["cer"] for r in rs)}
        vals.update({p: 100 * mean(r["methods"][p]["cer"] for r in rs) for p in list(ORDER_LABEL)[1:]})
        vals.update({k: 100 * mean(r["methods"][m]["cer"] for r in rs) for k, m in SYN_EXTRA.items()})
        panels.append((f"Synthetic combo, paper+book (n={len(rs)})", vals))
    if not panels:
        return
    widths = [7 + len(SYN_EXTRA) if "P1_oracle" in v else 7 for _, v in panels]
    fig, axes = plt.subplots(1, len(panels), figsize=(0.5 * sum(widths) + 0.6 * len(panels), 3.0), squeeze=False,
                             gridspec_kw={"width_ratios": widths})
    for ax, (title, vals) in zip(axes[0], panels):
        keys = [k for k in [*ORDER_LABEL, *SYN_EXTRA] if k in vals]
        v = [vals[k] for k in keys]
        best = min(range(1, 7), key=lambda i: v[i])
        cols = [GRAY] + [C[1] if i == best else C[0] for i in range(1, 7)] + [GRAY2] * (len(keys) - 7)
        xs = [i if i < 7 else i + 0.6 for i in range(len(keys))]
        bars = ax.bar(xs, [min(x, 104) for x in v], 0.62, color=cols)
        for b, x in zip(bars, v):
            ax.text(b.get_x() + b.get_width() / 2, min(x, 104) + 0.8, f"{x:.0f}", ha="center", va="bottom", fontsize=7, color=INK2)
        ax.set_xticks(xs, [ORDER_LABEL.get(k) or SYN_EXTRA_LABEL[k] for k in keys], rotation=35, ha="right", fontsize=7.5)
        ax.set_title(title, fontsize=9, loc="left", color=INK)
        ax.set_ylim(0, 108)
    axes[0][0].set_ylabel("mean CER (%)")
    fig.text(0.01, 0.01, "B = deblur, R = rectify, S = deshadow; orange = best order; light gray = P1 with true parameters (all steps, or all but one)", fontsize=7, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out / "order.png", dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=R / "figures")
    ap.add_argument("--order-run", default="final")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    fig_baseline(args.out)
    fig_sweeps(args.out)
    fig_methods(args.out, [
        ("Perspective", "stage5/compare/persp/results.json",
         {"contour": "contour+H", "hough": "Hough+RANSAC", "robust": "fused (impr.)"}, "fused (impr.)"),
        ("Shadow", load_shadow_with_aplus,
         {"bgdiv": "bg-div+Sauvola", "homomorphic": "homomorphic", "msr": "MSR", "adaptive": "text-height",
          "aplus": "page-only A+ (impr.)"}, "page-only A+ (impr.)"),
        ("Blur", "stage5/compare/blur/results.json",
         {"wiener": "Wiener", "rl": "Richardson-Lucy", "adaptive": "adaptive K (impr.)"}, "adaptive K (impr.)"),
    ])
    fig_order(args.out, args.order_run)


if __name__ == "__main__":
    main()
