"""Histograms of the phases measured in each case, with the theoretical values."""
from collections import Counter

import matplotlib
matplotlib.use("Agg")       # no display: compute nodes do not have one
import matplotlib.pyplot as plt

BAR, TEXT, MUTED, GRID = "#257de0", "#191919", "#666666", "#e4e4e4"
#: With more phases than these, only some of them are named in the axis.
MAX_NAMES = 32


def draw_phases(panels, bits, path):
    """Draw a histogram for each case, one above the other.

    Args:
        panels (list[tuple[str, collections.Counter, dict]]): Title of each case, counts and
            theoretical probabilities, both by phase and final eigenvector.
        bits (int): Bits of the phase.
        path (str): Image file to create. Its extension sets the format.
    """
    total = 2 ** bits
    fig, axes = plt.subplots(len(panels), 1, figsize=(max(8, min(.55 * total, 14)), 3.1 * len(panels)), constrained_layout=True,
                             facecolor="white", squeeze=False)
    for ax, (title, joint, theory) in zip(axes[:, 0], panels):
        counts, expected, shots = Counter(), Counter(), sum(joint.values())
        for (outcome, _), count in joint.items():
            counts[outcome] += count
        for (outcome, _), p in theory.items():
            expected[outcome] += p * shots
        ax.bar(range(total), [counts[i] for i in range(total)], width=.7, color=BAR, zorder=2, label="Measured")
        ax.plot(range(total), [expected[i] for i in range(total)], linestyle="", marker="_", markersize=min(22, 400 / total),
                markeredgewidth=2, color=TEXT, zorder=3, label="Theory")
        if total <= MAX_NAMES:
            for i in (i for i in range(total) if counts[i]):        # above both the bar and the theory
                ax.annotate(str(counts[i]), (i, max(counts[i], expected[i])), xytext=(0, 4), textcoords="offset points",
                            ha="center", color=TEXT, fontsize=8.5)
        step = max(1, total // MAX_NAMES)
        ax.set_xticks(range(0, total, step), [f"0.{i:0{bits}b}" for i in range(0, total, step)], family="monospace", fontsize=8.5,
                      color=TEXT, rotation=40, ha="right", rotation_mode="anchor")
        ax.set_xlim(-.7, total - .3)
        ax.set_ylim(0, 1.18 * max([*counts.values(), *expected.values()]))
        ax.set_title(title, loc="left", fontsize=10.5, color=TEXT)
        ax.set_ylabel("Shots", color=MUTED, fontsize=9)
        ax.yaxis.grid(True, color=GRID, linewidth=.8, zorder=0)
        ax.tick_params(axis="both", length=0)
        ax.tick_params(axis="y", labelcolor=MUTED, labelsize=8.5)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(MUTED)
    axes[0, 0].legend(loc="upper right", bbox_to_anchor=(1, 1.16), ncols=2, frameon=False, fontsize=8.5, labelcolor=TEXT)
    axes[-1, 0].set_xlabel("Phase measured, in binary", color=MUTED, fontsize=9)
    fig.savefig(path, dpi=150)
    plt.close(fig)
