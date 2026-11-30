"""Supplementary Figure S4: replacement differences in the hard-case sample by selection stratum (replaces the former
hard-case strata table).

For Research Domains and Analytical Purposes: delta_min with its 95% percentile bootstrap CI for the random baseline
(n = 150, reference), all 75 hard cases, and each 25-record stratum (models disagreed on domains only, purposes only,
or both). The coder-panel alpha for each row is printed beside its label. Inputs, each checked against its committed
version: Stage A ``replacement_panel_results.csv`` and ``replacement_delta_results.csv`` (S3T001, S3T002, S3T007,
S3T008) and the post hoc stratum file ``hard_case_stratum_replacement.csv``.

Run from the repository root:  python -m analysis.visualisations.hard_case_figure_s4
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
import render_scratch_coder_pass3 as p3  # noqa: E402

import matplotlib  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FixedLocator, FuncFormatter  # noqa: E402

from figure_style import COLOURS  # noqa: E402

STRATA_FILE = "analysis/outputs_validation_scratch_hard_case_strata_20260825/hard_case_stratum_replacement.csv"
PANEL_FILE = "analysis/outputs_validation_scratch_20260824/replacement_panel_results.csv"
DELTA_FILE = "analysis/outputs_validation_scratch_20260824/replacement_delta_results.csv"
SLUG = "supplementary_figure_s4_hard_case_strata"
DELIVERABLE = "Supplementary Figure S4"
FIGURES, FIGURE_DATA, PAPER = REPO / "analysis/figures", REPO / "analysis/figure_data", REPO / "DEA_paper/figures"
DIMENSIONS = ("Research Domains", "Analytical Purposes")
STRATA = (("domain_only", "Disagreed on domains only"), ("purpose_only", "Disagreed on purposes only"),
          ("both", "Disagreed on both"))


def committed_rows(rel: str) -> list[dict]:
    lf = (REPO / rel).read_bytes().replace(b"\r\n", b"\n")
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=REPO, capture_output=True, check=True).stdout.replace(b"\r\n", b"\n")
    if lf != blob:
        raise SystemExit(f"{rel} differs from its committed version")
    return list(csv.DictReader(lf.decode("utf-8").splitlines()))


def load() -> dict:
    strata = {(r["stratum"], r["dimension"]): r for r in committed_rows(STRATA_FILE)}
    panels = {(r["population"], r["dimension"], r["panel"]): r for r in committed_rows(PANEL_FILE)}
    deltas = {(r["population"], r["dimension"], r["delta"]): r for r in committed_rows(DELTA_FILE)}
    out = {}
    for dim in DIMENSIONS:
        rows = []
        for pop, label, n in (("baseline", "Random baseline", 150), ("hard_case", "All hard cases", 75)):
            dm = deltas[(pop, dim, "delta_min")]
            ds = [float(deltas[(pop, dim, k)]["point_estimate"]) for k in ("delta_A", "delta_B", "delta_C")]
            if int(panels[(pop, dim, "ABC")]["n_records"]) != n or abs(min(ds) - float(dm["point_estimate"])) > 1e-12:
                raise SystemExit(f"{dim} {pop}: Stage A rows do not reconcile")
            rows.append({"row": label, "n": n, "alpha_abc": float(panels[(pop, dim, "ABC")]["point_estimate"]),
                         "delta_min": float(dm["point_estimate"]), "lower": float(dm["ci_lower"]), "upper": float(dm["ci_upper"]),
                         "status": "preregistered" if pop == "baseline" else "preregistered diagnostic"})
        total = 0
        for key, label in STRATA:
            r = strata[(key, dim)]
            d = [float(r[k]) for k in ("delta_a", "delta_b", "delta_c")]
            if abs(min(d) - float(r["delta_min"])) > 1e-12 or int(r["bootstrap_valid_n"]) < 1800:
                raise SystemExit(f"{key} {dim}: stratum row does not reconcile")
            total += int(r["n_records"])
            rows.append({"row": label, "n": int(r["n_records"]), "alpha_abc": float(r["human_alpha"]),
                         "delta_min": float(r["delta_min"]), "lower": float(r["delta_min_ci_lower"]),
                         "upper": float(r["delta_min_ci_upper"]), "status": "post hoc"})
        if total != 75:
            raise SystemExit(f"{dim}: strata do not sum to 75")
        out[dim] = rows
    return out


def draw(data: dict):
    fig, axes = plt.subplots(1, 2, figsize=(p3.FIGURE_WIDTH, 2.9), sharey=True, constrained_layout=True)
    plotted = []
    for ax, dim in zip(axes, DIMENSIONS):
        for y, r in enumerate(data[dim]):
            colour = COLOURS["baseline"] if r["row"] == "Random baseline" else COLOURS["hardcase"]
            hollow = r["status"] == "post hoc"
            ax.hlines(y, r["lower"], r["upper"], color=colour, linewidth=1.3, zorder=3)
            ax.scatter(r["delta_min"], y, s=42, marker="o", facecolors="white" if hollow else colour, edgecolors=colour,
                       linewidths=1.2, zorder=4)
            plotted.append({"dimension": dim, **r, "y": y})
        ax.axvline(0, color="#333333", linewidth=0.8, zorder=1)
        ax.axhline(0.5, color="#BDBDBD", linewidth=0.6, zorder=1)
        ax.axhline(1.5, color="#E0E0E0", linewidth=0.5, zorder=1)
        ax.set_xlim(-0.30, 0.27)
        ax.xaxis.set_major_locator(FixedLocator([-0.3, -0.2, -0.1, 0, 0.1]))
        ax.xaxis.set_major_formatter(FuncFormatter(p3.minus_tick))
        p3.style_axis(ax)
        ax.set_title(dim, fontsize=9.5, loc="left", fontweight="bold")
        ax.tick_params(axis="x", labelsize=8.5)
        ax.set_ylim(len(data[dim]) - 0.5, -0.6)
    labels = [f"{r['row']} (n = {r['n']})" for r in data[DIMENSIONS[0]]]
    axes[0].set_yticks(range(len(labels)), labels)
    axes[0].tick_params(axis="y", labelsize=8.5, length=0)
    for ax, dim in zip(axes, DIMENSIONS):
        # one column header per panel; the values sit beside their rows
        ax.annotate("Benchmark α", xy=(1.0, 1.0), xycoords="axes fraction", xytext=(-2, 3), textcoords="offset points",
                    ha="right", va="bottom", fontsize=8, color="0.35", fontweight="bold")
        for y, r in enumerate(data[dim]):
            ax.annotate(f"{r['alpha_abc']:.2f}", xy=(1.0, y), xycoords=("axes fraction", "data"),
                        xytext=(-2, 0), textcoords="offset points", ha="right", va="center", fontsize=8, color="0.35")
    fig.supxlabel("Least favourable replacement difference (δ$_{\\mathrm{min}}$) with 95% CI", fontsize=9.5)
    return p3.save_figure(fig, FIGURES / SLUG, DELIVERABLE), plotted


def main() -> None:
    data = load()
    metrics, plotted = draw(data)
    banned = p3.banned_check_text(metrics["rendered_text"], DELIVERABLE)
    ascii_minus = [t for t in metrics["rendered_text"] if re.search(r"(?<![A-Za-z0-9])-(?=\d)", t)]
    if banned or ascii_minus or metrics["font_status"] != "PASS" or metrics["edge_status"] != "PASS":
        raise SystemExit(f"{DELIVERABLE} checks failed: banned={banned} minus={ascii_minus} font={metrics['font_status']} "
                         f"edges={metrics['edge_failures']}")
    FIGURE_DATA.mkdir(parents=True, exist_ok=True)
    with (FIGURE_DATA / f"{SLUG}.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(plotted[0]), lineterminator="\n"); w.writeheader(); w.writerows(plotted)
    (FIGURE_DATA / f"{SLUG}_metadata.json").write_text(json.dumps({
        "deliverable": DELIVERABLE, "inputs": [STRATA_FILE, PANEL_FILE, DELTA_FILE],
        "builder_sha256": hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "matplotlib_version": matplotlib.__version__,
        "checks": {"font_status": metrics["font_status"], "minimum_effective_pt": metrics["minimum_effective_pt"],
                   "edge_status": metrics["edge_status"], "banned_text": "PASS", "minus_sign": "PASS",
                   "inputs_match_HEAD": "PASS", "strata_sum_to_75": "PASS", "delta_min_is_min_of_deltas": "PASS"},
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    PAPER.mkdir(parents=True, exist_ok=True)
    for suffix in (".png", ".svg"):
        shutil.copy2(FIGURES / f"{SLUG}{suffix}", PAPER / f"{SLUG}{suffix}")
    print(f"{DELIVERABLE} written to {FIGURES.relative_to(REPO)} and copied to {PAPER.relative_to(REPO)}; "
          f"minimum {metrics['minimum_effective_pt']:.2f} pt; checks passed")


if __name__ == "__main__":
    main()
