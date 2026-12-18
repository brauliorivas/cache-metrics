"""Compare clustering on the preprocessed trace metrics and on their PCA scores."""

from itertools import combinations

import matplotlib
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgba
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator
from scipy.cluster.hierarchy import cut_tree, linkage
from scipy.cluster.vq import kmeans, vq
from scipy.spatial.distance import pdist, squareform

from trace_pca import MARKERS, OUTPUT as OUTPUT_DIR, ROOT, TRACES, pca_matrix, read_report, select_pca_features


OUTPUT = OUTPUT_DIR / "cluster_results.txt"
METHODS = ("K-means", "Ward", "Average", "Complete")
CLUSTER_COLORS = ("#232629", "#C54E00")
TEXT_COLOR = "#242424"


def project(matrix):
    left, singular_values, _ = np.linalg.svd(matrix, full_matrices=False)
    variance = singular_values**2
    return left * singular_values, variance / variance.sum()


def fit_clusters(scores, method):
    if method != "K-means":
        tree = linkage(scores, method=method.lower())
        return cut_tree(tree, n_clusters=2)[:, 0]

    # Try every pair of distinct traces as initial centers for reproducible fits.
    best_error = np.inf
    for seeds in combinations(np.unique(scores, axis=0), 2):
        centers, _ = kmeans(scores, np.array(seeds))
        if len(centers) == 2:
            labels, distances = vq(scores, centers)
            error = distances @ distances
            if error < best_error:
                best_error, best_labels = error, labels
    return best_labels


def silhouette(scores, clusters):
    distances = squareform(pdist(scores))
    values = np.zeros(len(clusters))
    for index, cluster in enumerate(clusters):
        own = clusters == cluster
        own[index] = False
        if own.any():
            within = distances[index, own].mean()
            between = distances[index, clusters != cluster].mean()
            values[index] = (between - within) / max(within, between)
    return values.mean()


def adjusted_rand(groups, types):
    first, second = np.triu_indices(len(types), k=1)
    same_group = groups[first] == groups[second]
    same_type = types[first] == types[second]
    group_pairs = same_group.sum()
    type_pairs = same_type.sum()
    expected = group_pairs * type_pairs / len(first)
    return ((same_group & same_type).sum() - expected) / (
        (group_pairs + type_pairs) / 2 - expected
    )


def summarize_fit(method, coordinates, clusters, refits, names, types):
    first_group = clusters == clusters[0]

    changed = []
    for index, refit in enumerate(refits):
        refit_groups = fit_clusters(refit, method)
        remaining = np.delete(clusters, index)
        if not np.array_equal(remaining == remaining[0], refit_groups == refit_groups[0]):
            changed.append(names[index])

    label_match = "n/a"
    if np.unique(types).size == 2:
        agreement = np.count_nonzero(first_group == (types == types[0]))
        label_match = f"{max(agreement, len(types) - agreement)}/{len(types)}"

    return [
        method,
        f"  Silhouette             {silhouette(coordinates, clusters):.3f}",
        f"  Adjusted Rand index    {adjusted_rand(clusters, types):.3f}",
        f"  Label agreement        {label_match}",
        f"  Stable refits          {len(names) - len(changed)}/{len(names)}",
        f"  Group 1                {', '.join(names[first_group])}",
        f"  Group 2                {', '.join(names[~first_group])}",
        f"  Grouping changed when omitted  {', '.join(changed) or 'none'}",
        "",
    ]


def plot_comparison(coordinates, fits, explained, names, types, title, output):
    dimensions = coordinates.shape[1]
    is_3d = dimensions == 3
    subplot_kw = {"projection": "3d", "proj_type": "ortho"} if is_3d else {}
    scatter_kw = {"depthshade": False} if is_3d else {}
    rows = (len(fits) + 1) // 2
    fig, axes = plt.subplots(
        rows, 2, figsize=(13, 5 * rows), layout="constrained", subplot_kw=subplot_kw,
    )
    fig.patch.set_facecolor("#F6F5F1")
    fig.suptitle(
        title,
        fontsize=21, fontweight="bold", color=TEXT_COLOR,
    )
    markers = {
        label: MARKERS[index % len(MARKERS)]
        for index, label in enumerate(dict.fromkeys(types))
    }
    for ax, (method, clusters) in zip(axes.flat, fits.items()):
        ax.set_facecolor("#FFFDFC")
        ax.set_title(method, loc="left", fontsize=14, fontweight="bold", color=TEXT_COLOR)
        for name, kind, point, cluster in zip(names, types, coordinates, clusters):
            ax.scatter(
                *point, s=90, color=CLUSTER_COLORS[int(cluster != clusters[0])],
                marker=markers[kind], edgecolors="white", linewidth=1.1, **scatter_kw,
            )
            if is_3d:
                x, y, z = point
                ax.text(x, y, z + 0.09, name, ha="center", fontsize=7.5, color=TEXT_COLOR)
            else:
                right = point[0] <= 0
                ax.annotate(
                    name, point, xytext=(7 if right else -7, 7), textcoords="offset points",
                    ha="left" if right else "right", fontsize=8, color=TEXT_COLOR,
                )

        ax.set_xlabel(f"PC1 · {explained[0]:.1%}")
        ax.set_ylabel(f"PC2 · {explained[1]:.1%}")
        if is_3d:
            ax.set_zlabel(f"PC3 · {explained[2]:.1%}")
            for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
                axis.set_pane_color(to_rgba("#F1EFE8"))
                axis.set_major_locator(MaxNLocator(nbins=4))
            ax.set_box_aspect((1.3, 1, 0.8))
            ax.margins(x=0.15, y=0.16, z=0.20)
            ax.view_init(elev=23, azim=-58)
        else:
            ax.set_axisbelow(True)
            ax.grid(color="#E4E1DA", linewidth=0.8)
            ax.spines[["top", "right"]].set_visible(False)
            ax.spines[["left", "bottom"]].set_color("#B8B5AD")
            ax.margins(x=0.24, y=0.20)

    group_handles = [Patch(facecolor=CLUSTER_COLORS[i], label=f"Fitted group {i + 1}") for i in range(2)]
    type_handles = [
        Line2D([], [], marker=marker, linestyle="none", color=TEXT_COLOR, label=label)
        for label, marker in markers.items()
    ]
    handles = group_handles + type_handles
    fig.legend(handles=handles, loc="outside lower center", ncols=len(handles), frameon=False)
    fig.savefig(output, dpi=180, bbox_inches="tight", pad_inches=0.16)
    plt.close(fig)
    print(f"Saved {output}")


def compare_fits(coordinates, refits, methods, names, types, lines):
    fits = {method: fit_clusters(coordinates, method) for method in methods}
    for method, clusters in fits.items():
        lines.extend(summarize_fit(method, coordinates, clusters, refits, names, types))
    return fits


def main():
    matplotlib.use("Agg")
    names = np.array(list(TRACES))
    types = np.array(list(TRACES.values()))
    reports = [
        read_report(ROOT / "traces" / name / "normal" / "report.txt")
        for name in names
    ]
    matrices = [pca_matrix(reports)] + [
        pca_matrix(reports[:index] + reports[index + 1 :])
        for index in range(len(reports))
    ]
    if any(min(matrix.shape[0] - 1, matrix.shape[1]) < 3 for matrix in matrices):
        raise ValueError("The 3-PC comparison needs three components in every refit.")

    scores, explained = project(matrices[0])
    refits = matrices[1:]
    projected_refits = [project(matrix)[0] for matrix in refits]
    metric_count = matrices[0].shape[1]
    OUTPUT.parent.mkdir(exist_ok=True)
    lines = [
        "Clustering the normal trace reports",
        "",
        f"{len(names)} traces · {metric_count} varying metrics",
        "A/B labels are used only to score agreement after fitting.",
        "Stability counts leave-one-out refits that preserve the remaining memberships.",
        "Each refit repeats preprocessing and clustering, plus PCA for the PCA-based fits.",
        "",
        "Feature selection",
    ]
    for family, features in select_pca_features(reports[0]).items():
        lines.append(f"  {family}  {', '.join(features)}")
    lines.append("")

    lines.extend([
        f"Full input · all {metric_count} preprocessed metrics",
        "K-means and Ward fit the full metric matrix. The image shows their assignments on PC1 and PC2.",
        "",
    ])
    full_fits = compare_fits(matrices[0], refits, METHODS[:2], names, types, lines)
    plot_comparison(
        scores[:, :2], full_fits, explained, names, types,
        f"Clustering on {metric_count} metrics · shown on PC1 and PC2",
        OUTPUT.with_name("cluster_full_metrics_projection.png"),
    )

    for dimensions in (2, 3):
        lines.append(f"First {dimensions} PCs explain {explained[:dimensions].sum():.1%} of variance.")
        lines.append("")
        coordinates = scores[:, :dimensions]
        fit_refits = [refit[:, :dimensions] for refit in projected_refits]
        fits = compare_fits(coordinates, fit_refits, METHODS, names, types, lines)
        plot_comparison(
            coordinates, fits, explained, names, types,
            f"Two-cluster comparison · {dimensions} principal components",
            OUTPUT.with_name(f"cluster_comparison_{dimensions}pc.png"),
        )

    result = "\n".join(lines)
    OUTPUT.write_text(result, encoding="utf-8")
    print(result)
    print(f"Saved {OUTPUT}")


if __name__ == "__main__":
    main()
