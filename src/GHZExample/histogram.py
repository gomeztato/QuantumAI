"""Histograms of the global outcome (top) and of each QPU (below)."""
import matplotlib
matplotlib.use("Agg")       # no display: compute nodes do not have one
import matplotlib.pyplot as plt

BAR, TEXT, MUTED, GRID = "#257de0", "#191919", "#666666", "#e4e4e4"
MAX_BARS = 12               # beyond this, the least frequent outcomes are added up as "others"
COLUMNS = 4                 # QPU histograms per row


def _top(counts):
    """Outcomes sorted by value, grouping the least frequent ones if there are many."""
    if len(counts) <= MAX_BARS:
        return sorted(counts.items())
    common = counts.most_common(MAX_BARS - 1)
    rest = len(counts) - len(common)
    return sorted(common) + [(f"others ({rest})", sum(counts.values()) - sum(v for _, v in common))]


def _panel(ax, counts, title, ymax, width_inches):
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


def draw_histograms(joint, per_qpu, path, title):
    """Save to path the global histogram and, below it, one per QPU."""
    columns = min(len(per_qpu), COLUMNS)
    rows = -(-len(per_qpu) // columns)          # division rounded up
    width = max(7.5, 2.9 * columns)
    fig = plt.figure(figsize=(width, 3.9 + 2.5 * rows), constrained_layout=True, facecolor="white")
    grid = fig.add_gridspec(1 + rows, columns, height_ratios=[1.35] + [1] * rows)
    fig.suptitle(title, x=.01, ha="left", fontsize=13, fontweight="bold", color=TEXT)

    ymax = max(max(v for _, v in _top(c)) for c in (joint, *per_qpu))
    top = fig.add_subplot(grid[0, :])
    order = " | ".join(f"QPU {i}" for i in range(len(per_qpu)))
    _panel(top, joint, f"Global outcome ({order})", ymax, width)
    top.set_ylabel("Shots", color=MUTED, fontsize=9)
    for i, counts in enumerate(per_qpu):
        ax = fig.add_subplot(grid[1 + i // columns, i % columns])
        _panel(ax, counts, f"QPU {i}", ymax, width / columns)
        if i % columns == 0:
            ax.set_ylabel("Shots", color=MUTED, fontsize=9)
    fig.savefig(path, dpi=150)
    plt.close(fig)
