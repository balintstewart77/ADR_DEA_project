"""Supplementary Figure S1: label-level agreement, random baseline (replaces former Supplementary Tables S1a-S1d).

(a) Cohen's kappa per label for each pair of coders (grey) and for Fable 5 against each coder (blue), with 95%
    percentile bootstrap CIs (2,000 record resamples; Stage B ``per_label_pairwise_kappa.csv``; S5T001-S5T006).
(b) Fable 5 against the labelwise coder majority: precision and recall per label with 95% CIs (Stage B
    ``per_label_model_performance.csv``; S6T001-S6T002).
Labels are those the coder majority applied to at least 10 baseline records (the preregistered label-level set),
including Unclear from Register Entry. Inputs are read from their committed versions and checked.

Writes ``analysis/figures/supplementary_figure_s1_label_agreement.{svg,png}``, figure data and metadata in
``analysis/figure_data/``, and copies to ``DEA_paper/figures/``. Run from the repository root:
    python -m analysis.visualisations.label_agreement_figure_s1
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scratch_coder_pass3 as p3  # noqa: E402  (sets the shared rcParams)

import matplotlib  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import FixedLocator  # noqa: E402

from figure_style import COLOURS  # noqa: E402

STAGE_B = "analysis/outputs_validation_scratch_stage_b_20260825"
KAPPA = f"{STAGE_B}/per_label_pairwise_kappa.csv"
PERF = f"{STAGE_B}/per_label_model_performance.csv"
SLUG = "supplementary_figure_s1_label_agreement"
DELIVERABLE = "Supplementary Figure S1"
FIGURES, FIGURE_DATA, PAPER = REPO / "analysis/figures", REPO / "analysis/figure_data", REPO / "DEA_paper/figures"
DIMENSIONS = ("Research Domains", "Analytical Purposes")
CODER_PAIRS = ("A-B", "A-C", "B-C")
MODEL_PAIRS = ("L-A", "L-B", "L-C")
GREY, BLUE, ORANGE = "#8C8C8C", COLOURS["baseline"], COLOURS["strict"]
OFFSETS = {"A-B": -0.30, "A-C": -0.19, "B-C": -0.08, "L-A": 0.08, "L-B": 0.19, "L-C": 0.30}


def committed_rows(rel: str) -> list[dict]:
    lf = (REPO / rel).read_bytes().replace(b"\r\n", b"\n")
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=REPO, capture_output=True, check=True).stdout.replace(b"\r\n", b"\n")
    if lf != blob:
        raise SystemExit(f"{rel} differs from its committed version")
    return list(csv.DictReader(lf.decode("utf-8").splitlines()))


def short(label: str) -> str:
    return "Unclear" if label == "Unclear from Register Entry" else label


def load():
    kappa = {(r["dimension"], r["label"], r["pair"]): r for r in committed_rows(KAPPA)}
    perf = {(r["dimension"], r["label"]): r for r in committed_rows(PERF)}
    order = {}
    for dim in DIMENSIONS:
        labels = sorted({lab for (d, lab) in perf if d == dim}, key=lambda lab: (lab == "Unclear from Register Entry", -int(perf[(dim, lab)]["support_n"])))
        for lab in labels:
            for pair in CODER_PAIRS + MODEL_PAIRS:
                r = kappa.get((dim, lab, pair))
                if r is None or int(r["bootstrap_valid_n"]) < 1800 or int(r["n_records"]) != 150:
                    raise SystemExit(f"{dim} {lab} {pair}: missing or under-resampled kappa")
            if int(perf[(dim, lab)]["recall_bootstrap_valid_n"]) < 1800:
                raise SystemExit(f"{dim} {lab}: too few valid recall resamples")
        order[dim] = labels
    if sum(len(v) for v in order.values()) != len({(d, l) for (d, l, _) in kappa}):
        raise SystemExit("kappa and performance label sets differ")
    return kappa, perf, order


def interval(ax, x, lo, hi, y, colour, marker, hollow=False, size=22):
    if lo is not None:
        ax.hlines(y, lo, hi, color=colour, linewidth=1.0, zorder=3)
    ax.scatter(x, y, s=size, marker=marker, facecolors="white" if hollow else colour, edgecolors=colour,
               linewidths=1.0, zorder=4)


def draw(kappa, perf, order):
    rows, plotted = [], []
    y = 0
    for dim in DIMENSIONS:
        for lab in order[dim]:
            rows.append((dim, lab, y)); y += 1
        y += 0.6  # gap between dimensions
    height = 0.33 * y + 1.3
    fig, (ax_k, ax_p) = plt.subplots(1, 2, figsize=(p3.FIGURE_WIDTH, height), sharey=True, constrained_layout=True,
                                     gridspec_kw={"width_ratios": [1.15, 1]})
    for dim, lab, yy in rows:
        for pair in CODER_PAIRS + MODEL_PAIRS:
            r = kappa[(dim, lab, pair)]
            colour, hollow = (GREY, True) if pair in CODER_PAIRS else (BLUE, False)
            interval(ax_k, float(r["kappa"]), float(r["ci_lower"]), float(r["ci_upper"]), yy + OFFSETS[pair], colour, "o", hollow)
            plotted.append({"panel": "a", "dimension": dim, "label": lab, "series": pair, "y": yy + OFFSETS[pair],
                            "estimate": float(r["kappa"]), "lower": float(r["ci_lower"]), "upper": float(r["ci_upper"])})
        p = perf[(dim, lab)]
        for metric, off, colour, marker in (("precision", -0.13, BLUE, "o"), ("recall", 0.13, ORANGE, "D")):
            # an interval is drawn only where at least 1,800 of 2,000 resamples define the statistic; precision for
            # Unclear rests on a single Fable 5 application and has none (shown hollow, without a CI)
            ok = int(p[f"{metric}_bootstrap_valid_n"]) >= 1800 and p[f"{metric}_ci_lower"] != ""
            lo, hi = (float(p[f"{metric}_ci_lower"]), float(p[f"{metric}_ci_upper"])) if ok else (None, None)
            interval(ax_p, float(p[metric]), lo, hi, yy + off, colour, marker, hollow=not ok, size=20)
            plotted.append({"panel": "b", "dimension": dim, "label": lab, "series": metric, "y": yy + off,
                            "estimate": float(p[metric]), "lower": lo if ok else "", "upper": hi if ok else ""})
    ticks = [yy for _, _, yy in rows]
    ax_k.set_yticks(ticks, [f"{short(lab)}  (n = {perf[(dim, lab)]['support_n']})" for dim, lab, _ in rows])
    ax_k.tick_params(axis="y", labelsize=8.5, length=0)
    for ax, title, xlabel in ((ax_k, "(a) Cohen's κ per label", "κ with 95% CI"),
                              (ax_p, "(b) Fable 5 against the majority", "Precision or recall with 95% CI")):
        ax.set_xlim(-0.05, 1.02)
        ax.xaxis.set_major_locator(FixedLocator([0, 0.25, 0.5, 0.75, 1.0]))
        ax.set_ylim(y - 0.4, -0.7)
        p3.style_axis(ax)
        ax.set_title(title, fontsize=9.5, loc="left")
        ax.set_xlabel(xlabel, fontsize=9)
        ax.tick_params(axis="x", labelsize=8.5)
    # dimension headers and separators
    for dim in DIMENSIONS:
        first = min(yy for d, _, yy in rows if d == dim)
        ax_k.annotate(dim, xy=(0, first - 0.55), xycoords=("axes fraction", "data"), xytext=(-4, 0),
                      textcoords="offset points", ha="right", va="center", fontsize=9, fontweight="bold")
        if first > 0:
            for ax in (ax_k, ax_p):
                ax.axhline(first - 0.8, color="#BDBDBD", linewidth=0.6, zorder=1)
    handles_k = [Line2D([], [], marker="o", color=GREY, markerfacecolor="white", linewidth=1.0, label="Coder pair"),
                 Line2D([], [], marker="o", color=BLUE, linewidth=1.0, label="Fable 5 and one coder")]
    handles_p = [Line2D([], [], marker="o", color=BLUE, linewidth=1.0, label="Precision"),
                 Line2D([], [], marker="D", color=ORANGE, linewidth=1.0, label="Recall")]
    ax_k.legend(handles=handles_k, loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=2, fontsize=8, frameon=False)
    ax_p.legend(handles=handles_p, loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=2, fontsize=8, frameon=False)
    return p3.save_figure(fig, FIGURES / SLUG, DELIVERABLE), plotted


def main() -> None:
    kappa, perf, order = load()
    metrics, plotted = draw(kappa, perf, order)
    banned = p3.banned_check_text(metrics["rendered_text"], DELIVERABLE)
    ascii_minus = [t for t in metrics["rendered_text"] if re.search(r"(?<![A-Za-z0-9])-(?=\d)", t)]
    if banned or ascii_minus or metrics["font_status"] != "PASS" or metrics["edge_status"] != "PASS":
        raise SystemExit(f"{DELIVERABLE} checks failed: banned={banned} minus={ascii_minus} font={metrics['font_status']} "
                         f"edges={metrics['edge_failures']}")
    FIGURE_DATA.mkdir(parents=True, exist_ok=True)
    with (FIGURE_DATA / f"{SLUG}.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(plotted[0]), lineterminator="\n"); w.writeheader(); w.writerows(plotted)
    (FIGURE_DATA / f"{SLUG}_metadata.json").write_text(json.dumps({
        "deliverable": DELIVERABLE, "inputs": [KAPPA, PERF],
        "builder_sha256": hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "matplotlib_version": matplotlib.__version__,
        "checks": {"font_status": metrics["font_status"], "minimum_effective_pt": metrics["minimum_effective_pt"],
                   "edge_status": metrics["edge_status"], "banned_text": "PASS", "minus_sign": "PASS",
                   "inputs_match_HEAD": "PASS", "kappa_and_recall_bootstrap_valid_at_least_1800": "PASS"},
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    PAPER.mkdir(parents=True, exist_ok=True)
    for suffix in (".png", ".svg"):
        shutil.copy2(FIGURES / f"{SLUG}{suffix}", PAPER / f"{SLUG}{suffix}")
    print(f"{DELIVERABLE} written to {FIGURES.relative_to(REPO)} and copied to {PAPER.relative_to(REPO)}; "
          f"minimum {metrics['minimum_effective_pt']:.2f} pt; checks passed")


if __name__ == "__main__":
    main()
