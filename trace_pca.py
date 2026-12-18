"""Draw PCA scores and explained variance for the selected normal reports."""

from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgba
import numpy as np
from matplotlib.ticker import MaxNLocator, PercentFormatter


# Map each trace directory name to the label shown in the score plot.
TRACES = {
    "msr_src1_1": "Type A",
    "msr_web_2": "Type A",
    "msr_proj_2": "Type A",
    "cluster34": "Type A",
    "msr_usr_1": "Type B",
    "cluster45": "Type B",
    "202401_kv_traces_all_sort": "Type B",
    "wiki_2019t": "Type B",
}

QUARTILES = ("q1", "q2", "q3")
MISS_POLICIES = ("LIRS", "SLRU", "Random")
MISS_CACHE_SIZES = (10, 50)
MISS_RATIO_KIND = "byte"  # Set to "request" to use request miss ratios instead.

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "clusters"
TRACE_COLORS = ("#232629", "#C54E00", "#4E693C", "#8B5943")
TEXT_COLOR = "#242424"
MARKERS = ("o", "D", "s", "^")


def read_summary(line):
    stats = line.removeprefix("SummaryStats(").removesuffix(")")
    return {
        name: float(value.removeprefix("np.float64(").removesuffix(")"))
        for name, value in (entry.split("=") for entry in stats.split(", "))
    }


def read_report(path):
    lines = [line.strip() for line in path.read_text().splitlines() if line.strip()]
    working_set = {}
    for heading, summary in zip(lines[2:8:2], lines[3:8:2]):
        window = heading.split("=")[1].removesuffix("):")
        working_set.update(
            {f"{window} {stat}": value for stat, value in read_summary(summary).items()}
        )

    misses = {}
    for line in lines[11:]:
        heading, ratios = line.split(": ")
        request, byte = ratios.split(", ")
        misses[f"{heading} request"] = float(request.split("=")[1])
        misses[f"{heading} byte"] = float(byte.split("=")[1])

    return {
        "stack_distance": read_summary(lines[1]),
        "working_set": working_set,
        "frequency": {
            "zipf_alpha": float(lines[8].split(": ")[1]),
            "cardinality": float(lines[9].split(": ")[1]),
        },
        "cache_misses": misses,
    }


def select_pca_features(report):
    misses = [
        f"{policy} (cache_size={size:.1f}%) {MISS_RATIO_KIND}"
        for policy in MISS_POLICIES
        for size in MISS_CACHE_SIZES
    ]
    return {
        "stack_distance": {stat: report["stack_distance"][stat] for stat in QUARTILES},
        "working_set": {
            name: value
            for name, value in report["working_set"].items()
            if name.rsplit(" ", 1)[1] in QUARTILES
        },
        "frequency": {"zipf_alpha": report["frequency"]["zipf_alpha"]},
        "cache_misses": {name: report["cache_misses"][name] for name in misses},
    }


def pca_matrix(reports):
    reports = [select_pca_features(report) for report in reports]
    blocks = []
    for family, metrics in reports[0].items():
        values = np.array(
            [[report[family][name] for name in metrics] for report in reports]
        )

        if family in ("stack_distance", "working_set"):
            values = np.log1p(values)

        values = values[:, np.ptp(values, axis=0) > 0]
        if values.shape[1]:
            standardized = (values - values.mean(axis=0)) / values.std(axis=0)
            # Give each metric family equal total variance before PCA.
            blocks.append(standardized / np.sqrt(values.shape[1]))

    if not blocks:
        raise ValueError("PCA needs variation across the selected reports.")
    return np.column_stack(blocks)


def plot_axes(title):
    fig, ax = plt.subplots(figsize=(9, 5.3), layout="constrained")
    fig.patch.set_facecolor("#F6F5F1")
    ax.set_facecolor("#FFFDFC")
    ax.set_title(title, loc="left", fontsize=19, fontweight="bold", pad=16)
    ax.set_axisbelow(True)
    ax.grid(color="#E4E1DA", linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#B8B5AD")
    return fig, ax


def scatter_groups(ax, scores, **kwargs):
    labels = np.array(list(TRACES.values()))
    for i, label in enumerate(dict.fromkeys(labels)):
        group = scores[labels == label]
        ax.scatter(
            *group.T, s=100, label=label,
            color=TRACE_COLORS[i % len(TRACE_COLORS)], marker=MARKERS[i % len(MARKERS)],
            edgecolor="white", linewidth=1.1, zorder=3, **kwargs,
        )


def plot_scores(scores, explained):
    fig, ax = plot_axes("Cache trace PCA")
    scatter_groups(ax, scores)

    for name, (x, y) in zip(TRACES, scores):
        right = x <= scores[:, 0].mean()
        ax.annotate(
            name, (x, y), xytext=(8 if right else -8, 8),
            textcoords="offset points", ha="left" if right else "right",
            fontsize=9, color=TEXT_COLOR,
        )

    ax.margins(x=0.22, y=0.22)
    ax.axhline(0, color="#ACA89D", lw=0.8)
    ax.axvline(0, color="#ACA89D", lw=0.8)
    ax.set_xlabel(f"PC1 · {explained[0]:.1%} of variance")
    ax.set_ylabel(f"PC2 · {explained[1]:.1%} of variance")
    ax.legend(frameon=False, loc="upper right")
    fig.savefig(OUTPUT / "pca_scores.png", dpi=180)
    plt.close(fig)


def plot_scores_3d(scores, explained):
    fig = plt.figure(figsize=(9.4, 7.2), layout="constrained", facecolor="#F6F5F1")
    ax = fig.add_subplot(projection="3d", proj_type="ortho")
    ax.set_facecolor("#F6F5F1")
    ax.set_title(
        "Cache trace PCA · three components",
        loc="left", fontsize=19, fontweight="bold", pad=12,
    )
    scatter_groups(ax, scores, depthshade=False)

    for name, (x, y, z) in zip(TRACES, scores):
        ax.text(
            x, y, z + 0.15, name, ha="center", va="bottom",
            fontsize=9, color=TEXT_COLOR,
        )

    ax.set_xlabel(f"PC1 · {explained[0]:.1%}", labelpad=10)
    ax.set_ylabel(f"PC2 · {explained[1]:.1%}", labelpad=10)
    ax.set_zlabel(f"PC3 · {explained[2]:.1%}", labelpad=9)
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.set_pane_color(to_rgba("#F1EFE8"))
        axis.set_major_locator(MaxNLocator(nbins=5))
    ax.set_box_aspect((1.3, 1, 0.8))
    ax.margins(x=0.13, y=0.15, z=0.20)
    ax.view_init(elev=23, azim=-58)
    ax.legend(frameon=False, loc="upper right")
    fig.savefig(OUTPUT / "pca_scores_3d.png", dpi=180)
    plt.close(fig)


def plot_variance(explained):
    fig, ax = plot_axes("Explained variance by component")
    components = np.arange(1, len(explained) + 1)
    ax.bar(
        components, explained, width=0.56, label="Individual",
        color=[TRACE_COLORS[1]] * 2 + ["#B8B5AD"] * (len(explained) - 2),
    )
    ax.plot(
        components, np.cumsum(explained), label="Cumulative",
        color=TRACE_COLORS[0], marker="o", linewidth=2, markersize=5,
    )
    ax.set_xticks(components, [f"PC{i}" for i in components])
    ax.set_ylim(0, 1.08)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.set_ylabel("Share of variance")
    ax.xaxis.grid(False)
    ax.legend(frameon=False, loc="center right")
    fig.savefig(OUTPUT / "pca_variance.png", dpi=180)
    plt.close(fig)


def main():
    matplotlib.use("Agg")
    reports = [
        read_report(ROOT / "traces" / name / "normal" / "report.txt")
        for name in TRACES
    ]
    matrix = pca_matrix(reports)
    if min(len(reports) - 1, matrix.shape[1]) < 2:
        raise ValueError("Use at least three traces and two varying metrics for the 2D plot.")
    left, singular_values, _ = np.linalg.svd(matrix, full_matrices=False)
    # Centering limits the number of components to one fewer than the trace count.
    singular_values = singular_values[: len(reports) - 1]
    variance = singular_values**2
    explained = variance / variance.sum()
    scores = left[:, :3] * singular_values[:3]

    OUTPUT.mkdir(exist_ok=True)
    plot_scores(scores[:, :2], explained)
    if scores.shape[1] == 3:
        plot_scores_3d(scores, explained)
    plot_variance(explained)
    print(f"{len(reports)} traces, {matrix.shape[1]} varying metrics")
    print(" · ".join(f"PC{i}: {share:.1%}" for i, share in enumerate(explained[:3], 1)))
    print(f"Saved plots in {OUTPUT}")


if __name__ == "__main__":
    main()
