"""Histograms of the global outcome (top) and of each QPU (below)."""
import matplotlib
matplotlib.use("Agg")       # no display: compute nodes do not have one
import matplotlib.pyplot as plt

BAR, TEXT, MUTED, GRID = "#257de0", "#191919", "#666666", "#e4e4e4"
#: Maximum number of bars. Beyond it, the least frequent outcomes are added up as "others".
MAX_BARS = 12
#: Number of QPU histograms per row.
COLUMNS = 4


def _top(counts):
    """Sort the outcomes by value, grouping the least frequent ones if there are many.

    Args:
        counts (collections.Counter): Number of times each outcome appears.

    Returns:
        list[tuple[str, int]]: Outcome and count of each bar, at most ``MAX_BARS``.
    """
    if len(counts) <= MAX_BARS:
        return sorted(counts.items())
    common = counts.most_common(MAX_BARS - 1)
    rest = len(counts) - len(common)
    return sorted(common) + [(f"others ({rest})", sum(counts.values()) - sum(v for _, v in common))]


def _panel(ax, counts, title, ymax, width_inches):
    """Draw one histogram.

    Args:
        ax (matplotlib.axes.Axes): Axes to draw on.
        counts (collections.Counter): Number of times each outcome appears.
        title (str): Title of the panel.
        ymax (int): Highest count of all the panels, so that they share the scale.
        width_inches (float): Width of the panel, used to size bars and labels.
    """
    items = _top(counts)
    x = range(len(items))
    slots = max(len(items), 2)
    ax.set_xlim(-.5, slots - .5)
    # Bars are at most 0.33 inches wide, even if there are few
    bars = ax.bar(x, [v for _, v in items], width=min(.7, .33 * slots / width_inches), color=BAR, zorder=2)
    ax.bar_label(bars, padding=3, color=TEXT, fontsize=9)
    longest = max(len(k) for k, _ in items)
    crowded = longest * len(items) * .085 > width_inches
    ax.set_xticks(list(x), [k for k, _ in items], family="monospace", fontsize=9, color=TEXT,
                  rotation=40 if crowded else 0, ha="right" if crowded else "center")
    ax.set_ylim(0, ymax * 1.15)     # same scale in every panel
    ax.set_title(title, loc="left", fontsize=10.5, color=TEXT)
    ax.yaxis.grid(True, color=GRID, linewidth=.8, zorder=0)
    ax.tick_params(axis="both", length=0)
    ax.tick_params(axis="y", labelcolor=MUTED, labelsize=8.5)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)


def draw_histograms(joint, per_qpu, path, title, names=None):
    """Save an image with the global histogram and, below it, one per QPU.

    All the panels share the vertical scale. If there are more than ``MAX_BARS``
    different outcomes, the least frequent ones are added up in a single bar.

    Args:
        joint (collections.Counter): Counts of all the QPUs combined shot by shot.
        per_qpu (list[collections.Counter]): Counts of each QPU, in rank order.
        path (str): Image file to create. Its extension sets the format.
        title (str): Title of the figure.
        names (list[str] | None): Name of each QPU. By default, ``QPU 0``, ``QPU 1``...
    """
    names = names or [f"QPU {i}" for i in range(len(per_qpu))]
    columns = min(len(per_qpu), COLUMNS)
    rows = -(-len(per_qpu) // columns)          # division rounded up
    width = max(7.5, 2.9 * columns)
    fig = plt.figure(figsize=(width, 3.9 + 2.5 * rows), constrained_layout=True, facecolor="white")
    grid = fig.add_gridspec(1 + rows, columns, height_ratios=[1.35] + [1] * rows)
    fig.suptitle(title, x=.01, ha="left", fontsize=13, fontweight="bold", color=TEXT)

    ymax = max(max(v for _, v in _top(c)) for c in (joint, *per_qpu))
    top = fig.add_subplot(grid[0, :])
    order = " | ".join(names)
    _panel(top, joint, f"Global outcome ({order})", ymax, width)
    top.set_ylabel("Shots", color=MUTED, fontsize=9)
    for i, counts in enumerate(per_qpu):
        ax = fig.add_subplot(grid[1 + i // columns, i % columns])
        _panel(ax, counts, names[i], ymax, width / columns)
        if i % columns == 0:
            ax.set_ylabel("Shots", color=MUTED, fontsize=9)
    fig.savefig(path, dpi=150)
    plt.close(fig)
