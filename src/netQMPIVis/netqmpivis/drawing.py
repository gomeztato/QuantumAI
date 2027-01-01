"""Draws distributed programs with matplotlib."""
import math
from fractions import Fraction
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

from netqmpi.sdk.operations import (
    Barrier, ClassicalControlledGate, ControlledGate, Gate, Measure, Reset,
)
from netqmpivis.layout import arrange, sends
from netqmpivis.tracer import trace

INK, MUTED, WIRE, BAND = "#191919", "#666666", "#9c9c9c", "#f4f5f7"
TRANSFER, EXPOSE, PROBLEM = "#257de0", "#f47230", "#dc3c3d"
MEASURE, MEASURE_FILL = "#00b894", "#d5f3ec"     # also classical bits
BOX = .62           # side of a gate, in columns
ROW = .8            # height of a row, in columns
GAP = .75           # space between ranks, in rows
INCHES = .62        # width of a column
MARGIN = .12        # space around the drawing, in inches
LEFT = 2.6          # space for the names of ranks and wires, in columns


def format_angle(value):
    """Write an angle as a fraction of pi if it is a simple one.

    Args:
        value (float): Angle in radians.

    Returns:
        str: For example ``"π/2"``, ``"-3π/4"`` or ``"0.3"``.
    """
    if value == 0:
        return "0"
    ratio = Fraction(value / math.pi).limit_denominator(64)
    if ratio and math.isclose(float(ratio) * math.pi, value, rel_tol=1e-9):
        top = {1: "", -1: "-"}.get(ratio.numerator, str(ratio.numerator)) + "π"
        return top if ratio.denominator == 1 else f"{top}/{ratio.denominator}"
    return f"{value:.3g}"


class _Canvas:
    """Draws the elements of a layout on some axes.

    Args:
        ax (matplotlib.axes.Axes): Axes to draw on.
        layout (netqmpivis.layout.Layout): Positions of the elements.
    """

    def __init__(self, ax, layout):
        self.ax, self.layout = ax, layout
        ranks = sorted(layout.program.circuits)
        self._y = {(rank, wire): -(row + GAP * ranks.index(rank)) * ROW
                   for (rank, wire), row in layout.wires.items()}

    def y(self, rank, wire):
        """Get the height of a wire.

        Args:
            rank (int): Rank.
            wire (int): Index of the wire.

        Returns:
            float: Vertical coordinate.
        """
        return self._y[rank, wire]

    def line(self, x, ys, color=INK, style="-", width=1.4):
        """Draw a vertical line between several heights.

        Args:
            x (float): Horizontal coordinate.
            ys (list[float]): Heights to cover.
            color (str): Colour.
            style (str): Style of the line, as in matplotlib.
            width (float): Width in points.
        """
        self.ax.plot([x, x], [min(ys), max(ys)], color=color, ls=style, lw=width, zorder=3)

    def dot(self, x, y, color=INK):
        """Draw the dot of a control.

        Args:
            x (float): Horizontal coordinate.
            y (float): Vertical coordinate.
            color (str): Colour.
        """
        self.ax.add_patch(Circle((x, y), .09, color=color, zorder=5))

    def box(self, x, y, text, detail="", color=INK, above="", fill="white"):
        """Draw a box with a name.

        Args:
            x (float): Horizontal coordinate of the centre.
            y (float): Vertical coordinate of the centre.
            text (str): Name.
            detail (str): Second line, in smaller type.
            color (str): Colour of the border.
            above (str): Text above the box.
            fill (str): Colour of the background.
        """
        self.ax.add_patch(FancyBboxPatch((x - BOX / 2, y - BOX / 2), BOX, BOX, fc=fill, ec=color, lw=1.2,
                                         boxstyle="round,pad=0,rounding_size=.07", zorder=4))
        size = 9.5 if len(text) < 3 else 7.5 if len(text) == 3 else 6
        self.ax.text(x, y + (.1 if detail else 0), text, ha="center", va="center", fontsize=size, color=INK, zorder=6)
        if detail:
            self.ax.text(x, y - .17, detail, ha="center", va="center", color=MUTED, zorder=6,
                         fontsize=6.5 if len(detail) < 6 else 5.2)
        if above:
            self.ax.text(x, y + BOX / 2 + .03, above, ha="center", va="bottom", fontsize=6, color=MUTED, zorder=6)

    def gate(self, x, rank, gate, controlled=False, condition=""):
        """Draw a gate, with the usual symbols for X, Z and SWAP where they apply.

        Args:
            x (float): Horizontal coordinate.
            rank (int): Rank that applies it.
            gate (netqmpi.sdk.operations.Gate): Gate.
            controlled (bool): Whether it is the target of a controlled gate.
            condition (str): Classical condition, written inside the box if there is room.
        """
        ys = [self.y(rank, q) for q in gate.qubits]
        if gate.name == "SWAP":
            self.line(x, ys)
            for y in ys:
                self.ax.plot(x, y, marker="x", ms=8, mew=1.6, color=INK, zorder=5)
        elif controlled and gate.name == "X":
            for y in ys:
                self.ax.add_patch(Circle((x, y), .17, fc="white", ec=INK, lw=1.3, zorder=4))
                self.ax.plot([x - .17, x + .17], [y, y], color=INK, lw=1.3, zorder=5)
                self.ax.plot([x, x], [y - .17, y + .17], color=INK, lw=1.3, zorder=5)
        elif controlled and gate.name == "Z":
            for y in ys:
                self.dot(x, y)
        else:
            name = {"SDG": "S†", "TDG": "T†", "SXDG": "√X†", "SX": "√X"}.get(gate.name, gate.name)
            angles = ",".join(map(format_angle, gate.params or ()))
            for y in ys:
                self.box(x, y, name, angles or condition, above=condition if angles else "")

    def local(self, x, rank, op, wires):
        """Draw an operation that only involves one rank.

        Args:
            x (float): Horizontal coordinate.
            rank (int): Rank that makes it.
            op (netqmpi.sdk.operations.Operation): Operation.
            wires (list[int]): Wires it uses.
        """
        ys = [self.y(rank, w) for w in wires]
        if isinstance(op, Gate):
            self.gate(x, rank, op)
        elif isinstance(op, ControlledGate):
            self.line(x, ys)
            for control in op.controls:
                # A control on a communication qubit is a qubit lent by another rank
                remote = control >= self.layout.program.circuits[rank].num_qubits
                self.dot(x, self.y(rank, control), EXPOSE if remote else INK)
            for gate in op.targets:
                self.gate(x, rank, gate, controlled=True)
        elif isinstance(op, ClassicalControlledGate):
            for gate in op.targets:
                self.gate(x, rank, gate, condition="if " + ",".join(f"c{b}" for b in op.cbits))
        elif isinstance(op, Measure):
            self.box(x, ys[0], "M", f"c{op.cbit}", MEASURE, fill=MEASURE_FILL)
        elif isinstance(op, Reset):
            self.box(x, ys[0], "|0⟩", color=MUTED)
        elif isinstance(op, Barrier):
            self.line(x, [max(ys) + .3, min(ys) - .3], MUTED, "--", 1)
        else:       # an operation added to netQMPI after this was written
            for y in ys:
                self.box(x, y, type(op).__name__[:6])

    def transfer(self, x, event):
        """Draw a qubit or some classical bits moving between ranks, or the half that exists.

        Classical bits are drawn with a double line.

        Args:
            x (float): Horizontal coordinate.
            event (netqmpivis.layout.Event): Transfer.
        """
        ends = {sends(op): (rank, self.y(rank, event.rows[rank][0])) for rank, op in event.ops.items()}
        bits = event.kind == "bits"
        color = PROBLEM if event.problem else MEASURE if bits else TRANSFER
        if len(ends) == 2:
            (_, start), (_, end) = ends[True], ends[False]
            away = math.copysign(.13, end - start)
            if bits:
                head = end - math.copysign(.12, end - start)
                for side in (-.035, .035):
                    self.line(x + side, [start, head], color, width=1.2)
                self.ax.plot(x, head, marker="^" if end > start else "v", ms=7, color=color, zorder=5)
                self.ax.add_patch(Rectangle((x - .08, start - .08), .16, .16, color=color, zorder=5))
                self.caption(x, start, end, event)
                return
            self.ax.annotate("", (x, end - away), (x, start), zorder=5,
                             arrowprops=dict(arrowstyle="-|>", color=color, lw=1.8, shrinkA=0, shrinkB=0))
            self.ax.add_patch(Circle((x, start), .13, color=color, zorder=5))
            self.ax.add_patch(Circle((x, end), .13, fc="white", ec=color, lw=1.8, zorder=5))
            self.caption(x, start, end, event)
        else:
            for giving, (rank, y) in ends.items():
                other = f"to {event.ops[rank].dest_rank}?" if giving else f"from {event.ops[rank].src_rank}?"
                self.box(x, y, "send" if giving else "recv", ("bits " if bits else "") + other, color)

    def caption(self, x, start, end, event):
        """Write the name and the direction of a communication next to its line.

        Args:
            x (float): Horizontal coordinate of the line.
            start (float): Height of one end of the line.
            end (float): Height of the other end.
            event (netqmpivis.layout.Event): Communication.
        """
        self.ax.text(x + .09, (start + end) / 2, event.describe(), rotation=90, ha="left", va="center", fontsize=6,
                     color=INK, zorder=6, bbox=dict(fc="white", ec="none", alpha=.75, pad=.6))

    def window(self, x, event):
        """Draw the start or the end of an expose, when a qubit is lent to other ranks.

        The arrows go from the owner to the receivers in an ``expose``, and back in an
        ``unexpose``.

        Args:
            x (float): Horizontal coordinate.
            event (netqmpivis.layout.Event): ``expose`` or ``unexpose``.
        """
        color = PROBLEM if event.problem else EXPOSE
        points = {rank: self.y(rank, wires[0]) for rank, wires in event.rows.items()}
        root = next(iter(event.ops.values())).root
        for rank, y in points.items():
            if rank == root:
                self.ax.add_patch(Circle((x, y), .13, color=color, zorder=5))
            else:
                self.ax.add_patch(Rectangle((x - .11, y - .11), .22, .22, fc="white", ec=color, lw=1.8, zorder=5))
        if root not in points:
            return
        owner, captioned = points[root], False
        for side in (-1, 1):        # receivers below and above the owner, from near to far
            previous = owner
            for y in sorted((p for p in points.values() if (p - owner) * side > 0), key=lambda p: abs(p - owner)):
                self.line(x, [previous, y], color, "-" if event.kind == "expose" else ":", 1.8)
                if event.kind == "expose":
                    tip, up = y - .21 * side, side > 0
                else:
                    tip, up = previous + .23 * side, side < 0
                self.ax.plot(x, tip, marker="^" if up else "v", ms=6.5, color=color, zorder=5)
                if not captioned:
                    self.caption(x, previous, y, event)
                    captioned = True
                previous = y

    def background(self):
        """Draw the band, the name and the wires of each rank."""
        circuits = self.layout.program.circuits
        end = self.layout.columns
        for rank in sorted(circuits):
            ys = [y for (r, _), y in self._y.items() if r == rank]
            if not ys:
                continue
            self.ax.add_patch(Rectangle((-LEFT, min(ys) - .55), end + LEFT + .2, max(ys) - min(ys) + 1.1, fc=BAND, ec="none", zorder=0))
            self.ax.text(.15 - LEFT, (max(ys) + min(ys)) / 2, f"Rank {rank}", ha="left", va="center",
                         fontsize=10, fontweight="bold", color=INK)
            for (r, wire), y in self._y.items():
                if r != rank:
                    continue
                data = wire < circuits[rank].num_qubits
                name = f"q{wire}" if data else f"comm {wire - circuits[rank].num_qubits}"
                self.ax.text(-.45, y, name, ha="right", va="center", fontsize=8 if data else 6.5, color=INK if data else MUTED)
                self.ax.plot([-.35, end], [y, y], color=WIRE, lw=1 if data else .6, ls="-" if data else (0, (1, 3)), zorder=1)
        self._lent_wires(end)

    def _lent_wires(self, end):
        """Highlight the communication qubits while they hold a qubit of another rank.

        Args:
            end (float): Horizontal coordinate where the wires finish.
        """
        opened = {}
        for event in self.layout.events:
            if event.kind in ("expose", "unexpose"):
                for rank, op in event.ops.items():
                    key = rank, event.rows[rank][0]
                    if event.kind == "expose" and rank != op.root:
                        opened[key] = event.column + .5
                    elif key in opened:
                        self.ax.plot([opened.pop(key), event.column + .5], [self.y(*key)] * 2, color=EXPOSE, lw=2, zorder=2)
        for key, start in opened.items():       # never closed
            self.ax.plot([start, end], [self.y(*key)] * 2, color=EXPOSE, lw=2, zorder=2)

    def legend(self):
        """Explain the measurements and communications that appear in the drawing.

        Returns:
            list[matplotlib.lines.Line2D]: One entry for each kind.
        """
        kinds = {e.kind for e in self.layout.events}
        items = []
        if any(isinstance(op, Measure) for e in self.layout.events for op in e.ops.values()):
            items.append(Line2D([], [], color=MEASURE, marker="s", ms=8, mfc=MEASURE_FILL, lw=0, label="measurement into a classical bit"))
        if any(e.kind == "transfer" and not e.problem for e in self.layout.events):
            items.append(Line2D([], [], color=TRANSFER, marker="o", lw=1.8, label="qubit sent: sender → receiver"))
        if any(e.kind == "bits" and not e.problem for e in self.layout.events):
            items.append(Line2D([], [], color=MEASURE, marker="s", ms=4, lw=3.2, label="classical bits sent: sender → receiver"))
        if "expose" in kinds:
            items.append(Line2D([], [], color=EXPOSE, marker="s", mfc="white", lw=1.8, label="qubit lent as a control (expose): owner → receivers"))
        if "unexpose" in kinds:
            items.append(Line2D([], [], color=EXPOSE, marker="s", mfc="white", lw=1.8, ls=":", label="end of the loan (unexpose): receivers → owner"))
        if self.layout.problems:
            items.append(Line2D([], [], color=PROBLEM, marker="s", mfc="white", lw=0, label="communication with an error"))
        return items

    def render(self):
        """Draw the whole program."""
        self.background()
        for event in self.layout.events:
            x = event.column + .5
            if event.kind in ("transfer", "bits"):
                self.transfer(x, event)
            elif event.kind == "local":
                (rank, op), = event.ops.items()
                self.local(x, rank, op, event.rows[rank])
            else:
                self.window(x, event)


def draw_program(program):
    """Draw one distributed circuit.

    Args:
        program (netqmpivis.tracer.Program): Program obtained with :func:`netqmpivis.trace`.

    Returns:
        matplotlib.figure.Figure: The drawing.
    """
    layout = arrange(program)
    figure = Figure(facecolor="white")
    ax = figure.add_axes((0, 0, 1, 1))
    canvas = _Canvas(ax, layout)
    canvas.render()
    items, problems = canvas.legend(), layout.problems
    title = f"{program.name}, {program.size} rank" + ("s" if program.size > 1 else "")

    # Everything is placed in inches, from top to bottom: title, problems, drawing and legend
    rows = len(layout.wires) + GAP * (len(program.circuits) - 1)
    columns, height = layout.columns + LEFT + .2, rows * ROW + .3
    header, footer = .45 + .2 * len(problems), .1 + .2 * len(items)
    total = header + height * INCHES + footer
    width = max(5, columns * INCHES + 2 * MARGIN, *(.075 * len(p) for p in problems), .12 * len(title))
    figure.set_size_inches(width, total)
    ax.set_position((MARGIN / width, footer / total, columns * INCHES / width, height * INCHES / total))
    ax.set_xlim(-LEFT, layout.columns + .2)
    ax.set_ylim(.55 - height, .55)
    ax.axis("off")
    figure.text(MARGIN / width, 1 - .1 / total, title, va="top", fontsize=12, fontweight="bold", color=INK)
    for i, problem in enumerate(problems):
        figure.text(MARGIN / width, 1 - (.38 + .2 * i) / total, "✗ " + problem, va="top", fontsize=8.5, color=PROBLEM)
    if items:
        figure.legend(handles=items, loc="upper left", bbox_to_anchor=(MARGIN / width, footer / total), ncols=1,
                      borderaxespad=0, borderpad=.3, frameon=False, fontsize=8, labelcolor=INK)
    return figure


def draw(program, size, output=None, args=()):
    """Trace a netQMPI program and draw its circuits.

    Args:
        program (str | pathlib.Path | Callable): File of the program, or its ``main`` function.
        size (int): Number of ranks.
        output (str | pathlib.Path | None): Image to create. Its extension sets the format:
            ``.png``, ``.svg`` or ``.pdf``. If there are several circuits, a number is added
            to each name. If it is ``None``, nothing is saved.
        args (Sequence[str]): Arguments for the program.

    Returns:
        list[matplotlib.figure.Figure]: One drawing per distributed circuit.
    """
    figures = [draw_program(p) for p in trace(program, size, args)]
    if output is not None:
        for figure, path in zip(figures, output_paths(output, len(figures))):
            save(figure, path)
    return figures


def save(figure, path):
    """Save a drawing, adjusting the image to its content.

    Args:
        figure (matplotlib.figure.Figure): Drawing.
        path (str | pathlib.Path): Image to create.
    """
    figure.savefig(path, dpi=150, bbox_inches="tight", pad_inches=.12)


def output_paths(output, count):
    """Name the images of a program.

    Args:
        output (str | pathlib.Path): Name given by the user.
        count (int): Number of images.

    Returns:
        list[pathlib.Path]: The same name, or numbered ones if there are several.
    """
    output = Path(output)
    return [output] if count == 1 else [output.with_stem(f"{output.stem}_{i + 1}") for i in range(count)]
