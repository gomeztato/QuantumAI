"""Figures of the distributed inverse Fourier transform.

Run it on its own to draw the scaling of the algorithm, which does not need any QPU::

    python iqft_plot.py OUTPUT
"""
import math
import sys

import matplotlib
matplotlib.use("Agg")       # no display: compute nodes do not have one
import matplotlib.pyplot as plt

import iqft_plan as plan

BLUE, ORANGE, GREEN = "#257de0", "#f47230", "#00b894"
TEXT, MUTED, GRID = "#191919", "#666666", "#e4e4e4"


def _style(ax, title, ylabel):
    """Give the same look to all the panels.

    Args:
        ax (matplotlib.axes.Axes): Axes to change.
        title (str): Title of the panel.
        ylabel (str): Label of the vertical axis.
    """
    ax.set_title(title, loc="left", fontsize=10.5, color=TEXT)
    ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=.8, zorder=0)
    ax.tick_params(axis="both", length=0, labelcolor=MUTED, labelsize=8.5)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)


def draw_tolerances(rows, nodes, qubits, path):
    """Draw the outcomes measured with each tolerance, and the Bell pairs used.

    Args:
        rows (list[dict]): Data of each tolerance, from :func:`prog_iqft.verify`.
        nodes (int): Nodes used.
        qubits (int): Qubits of each node.
        path (str): Image file to create. Its extension sets the format.
    """
    fig, (left, right) = plt.subplots(1, 2, figsize=(max(8, 1.9 * len(rows) + 3), 3.9), constrained_layout=True, facecolor="white")
    fig.suptitle(f"Distributed inverse Fourier transform: {nodes} QPUs of {qubits} qubits", x=.01, ha="left",
                 fontsize=13, fontweight="bold", color=TEXT)
    x = range(len(rows))
    names = ["Exact" if math.isinf(r["t"]) else f"ε = {r['epsilon']:g}\n(t = {r['t']})" for r in rows]
    width = min(.6, .2 * len(rows))

    bars = left.bar(x, [r["measured"] for r in rows], width=width, color=BLUE, zorder=2, label="Measured")
    left.errorbar(x, [r["theory"] for r in rows], yerr=[r["margin"] for r in rows], fmt="_", markersize=22, markeredgewidth=2,
                  color=TEXT, elinewidth=1, zorder=3, label="Theory, ±4 standard deviations")
    for bar, r in zip(bars, rows):
        left.text(bar.get_x() + bar.get_width() / 2, .5 * r["measured"], f"{r['measured']:.3f}", ha="center", color="white", fontsize=9)
    left.set_ylim(0, 1.3)
    left.set_yticks([0, .25, .5, .75, 1])
    left.legend(loc="upper left", frameon=False, fontsize=8.5, labelcolor=TEXT, ncols=2)
    _style(left, "Probability of the right outcome", "Fraction of the shots")

    bars = right.bar(x, [r["pairs"] for r in rows], width=width, color=BLUE, zorder=2)
    right.set_ylim(0, 1.15 * max([1, *(r["pairs"] for r in rows)]))
    right.bar_label(bars, padding=3, color=TEXT, fontsize=9)
    _style(right, "Bell pairs in each shot", "Bell pairs")
    for ax in (left, right):
        ax.set_xlim(-.6, max(len(rows), 2) - .4)
        ax.set_xticks(list(x), names, color=TEXT)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def draw_scaling(path, total=18, qubits=4, nodes=20):
    """Draw the error and the communication of the algorithm, as figures 9 and 12 of the paper.

    Args:
        path (str): Image file to create. Its extension sets the format.
        total (int): Qubits of the register, for the error.
        qubits (int): Qubits of each node, for the communication.
        nodes (int): Largest number of nodes, for the communication.
    """
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True, facecolor="white")
    t = range(1, total - 1)
    worst = [1 - plan.basis_fidelity(2 ** total - 1, total, plan.removed_rotations(1, total, v, "gate")) for v in t]
    left.semilogy(t, [1 - plan.fidelity_bound(total, v) for v in t], color=MUTED, linewidth=2, linestyle="--", label="Bound of theorem 1")
    left.semilogy(t, worst, color=BLUE, linewidth=2, marker="o", markersize=5, label="Number with all its bits at 1")
    left.legend(frameon=False, fontsize=8.5, labelcolor=TEXT)
    left.set_xlabel("Threshold t", color=MUTED, fontsize=9)
    _style(left, f"Error of the approximate transform of {total} qubits", "1 − fidelity")

    p = range(2, nodes + 1)
    for limit, color, name in ((math.inf, BLUE, "Exact"), (7, ORANGE, "t = 7"), (3, GREEN, "t = 3")):
        pairs = [plan.cost(v, qubits, limit)[0] / v for v in p]
        right.plot(p, pairs, color=color, linewidth=2)
        right.annotate(name, (p[-1], pairs[-1]), xytext=(6, 0), textcoords="offset points", va="center", color=TEXT, fontsize=9)
    right.set_xlim(2, nodes * 1.12)
    right.set_xticks(range(2, nodes + 1, 3))
    right.set_ylim(0)
    right.set_xlabel("Number of nodes", color=MUTED, fontsize=9)
    _style(right, f"Bell pairs per node, with {qubits} qubits in each one", "Bell pairs per node")
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    draw_scaling(sys.argv[1])
