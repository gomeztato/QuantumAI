"""Draws distributed programs, as images, TikZ code or web pages."""
import math
from fractions import Fraction
from pathlib import Path

from matplotlib.backends.backend_pdf import PdfPages

from netqmpi.sdk.operations import (
    Barrier, ClassicalControlledGate, ControlledGate, Gate, Measure, Reset,
)
from netqmpivis.layout import arrange, sends
from netqmpivis.pens import INCHES, MatplotlibPen, SvgPen, TikzPen, latex_document
from netqmpivis.tracer import trace
from netqmpivis.web import event_data, page

INK, MUTED, WIRE, BAND = "#191919", "#666666", "#9c9c9c", "#f4f5f7"
TRANSFER, EXPOSE, PROBLEM = "#257de0", "#f47230", "#dc3c3d"
MEASURE, MEASURE_FILL = "#00b894", "#d5f3ec"     # also classical bits
BOX = .62           # side of a gate, in columns
ROW = .8            # height of a row, in columns
GAP = .75           # space between ranks, in rows
MARGIN = .12        # space around the drawing, in inches
LINE = .32          # height of a line of text, in columns
LEFT = 2.6          # space for the names of ranks and wires, in columns


# Names of the colours in the TikZ code, where they can be changed
COLORS = {INK: "nqInk", MUTED: "nqMuted", WIRE: "nqWire", BAND: "nqBand", TRANSFER: "nqTransfer", EXPOSE: "nqExpose",
          PROBLEM: "nqProblem", MEASURE: "nqMeasure", MEASURE_FILL: "nqMeasureFill", "white": "white"}
#: Longest row, in columns. Longer circuits continue in another row, below.
COLUMNS = 20
#: Formats that can be created, by the extension of the file.
FORMATS = (".png", ".jpg", ".jpeg", ".pdf", ".svg", ".tikz", ".tex", ".html")


def format_angle(value):
    """Write an angle as a fraction of pi if it is a simple one.

    Args:
        value (float): Angle in radians.

    Returns:
        str: For example ``"π/2"``, ``"-3π/4"`` or ``"0.3"``.
    """
    if value == 0:
        return "0"
    ratio = Fraction(value / math.pi).limit_denominator(4096)
    if ratio and math.isclose(float(ratio) * math.pi, value, rel_tol=1e-9):
        top = {1: "", -1: "-"}.get(ratio.numerator, str(ratio.numerator)) + "π"
        return top if ratio.denominator == 1 else f"{top}/{ratio.denominator}"
    return f"{value:.3g}"


class _Canvas:
    """Draws the elements of a layout, or of some of its columns.

    Args:
        pen (netqmpivis.pens.Pen): Pen to draw with.
        layout (netqmpivis.layout.Layout): Positions of the elements.
        first (int): First column to draw.
        last (int): Column after the last one to draw.
        shift (float): Distance to move the drawing down.
    """

    def __init__(self, pen, layout, first, last, shift=0):
        self.pen, self.layout, self.first, self.last = pen, layout, first, last
        ranks = sorted(layout.program.circuits)
        self._y = {(rank, wire): -(row + GAP * ranks.index(rank)) * ROW - shift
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
            style (str): Style of the line, as in :meth:`netqmpivis.pens.Pen.line`.
            width (float): Width in points.
        """
        self.pen.line([(x, min(ys)), (x, max(ys))], color, width, style)

    def dot(self, x, y, color=INK):
        """Draw the dot of a control.

        Args:
            x (float): Horizontal coordinate.
            y (float): Vertical coordinate.
            color (str): Colour.
        """
        self.pen.circle(x, y, .09, color)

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
        self.pen.rectangle(x - BOX / 2, y - BOX / 2, BOX, BOX, fill, color, 1.2, rounded=.07, layer=4)
        size = 9.5 if len(text) < 3 else 7.5 if len(text) == 3 else 6
        self.pen.text(x, y + (.1 if detail else 0), text, size, INK)
        if detail:
            self.pen.text(x, y - .17, detail, 6.5 if len(detail) < 6 else 5.2, MUTED)
        if above:
            self.pen.text(x, y + BOX / 2 + .03, above, 6, MUTED, valign="bottom")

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
                for side in (-.09, .09):
                    self.pen.line([(x - .09, y - side), (x + .09, y + side)], INK, 1.6, layer=5)
        elif controlled and gate.name == "X":
            for y in ys:
                self.pen.circle(x, y, .17, "white", INK, 1.3, layer=4)
                self.pen.line([(x - .17, y), (x + .17, y)], INK, 1.3, layer=5)
                self.pen.line([(x, y - .17), (x, y + .17)], INK, 1.3, layer=5)
        elif controlled and gate.name == "Z":
            for y in ys:
                self.dot(x, y)
        else:
            name = {"SDG": "S†", "TDG": "T†", "SXDG": "√X†", "SX": "√X"}.get(gate.name, gate.name)
            angles = ",".join(map(format_angle, gate.params or ()))
            for y in ys:
                self.box(x, y, name, angles or condition, above=condition if angles else "")

    def controlled(self, x, rank, op):
        """Draw a controlled gate.

        Args:
            x (float): Horizontal coordinate.
            rank (int): Rank that applies it.
            op (netqmpi.sdk.operations.ControlledGate): Gate.
        """
        self.line(x, [self.y(rank, q) for q in op.qubits])
        for control in op.controls:
            # A control on a communication qubit is a qubit lent by another rank
            remote = control >= self.layout.program.circuits[rank].num_qubits
            self.dot(x, self.y(rank, control), EXPOSE if remote else INK)
        for gate in op.targets:
            self.gate(x, rank, gate, controlled=True)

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
            self.controlled(x, rank, op)
        elif isinstance(op, ClassicalControlledGate):
            condition = "if " + ",".join(f"c{b}" for b in op.cbits)
            for gate in op.targets:
                if isinstance(gate, ControlledGate):        # only in the prototype of netQMPI
                    self.controlled(x, rank, gate)
                    self.pen.text(x, max(self.y(rank, q) for q in gate.qubits) + .2, condition, 6, MUTED, valign="bottom")
                else:
                    self.gate(x, rank, gate, condition=condition)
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
            way = math.copysign(1, end - start)
            if bits:
                head = end - .12 * way
                for side in (-.035, .035):
                    self.line(x + side, [start, head], color, width=1.2)
                self.pen.triangle(x, head, way > 0, color)
                self.pen.rectangle(x - .08, start - .08, .16, .16, color)
            else:
                head = end - .21 * way
                self.line(x, [start, head], color, width=1.8)
                self.pen.triangle(x, head, way > 0, color)
                self.pen.circle(x, start, .13, color)
                self.pen.circle(x, end, .13, "white", color, 1.8)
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
        self.pen.text(x + .09, (start + end) / 2, event.describe(), 6, INK, align="left", vertical=True, background=True)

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
                self.pen.circle(x, y, .13, color)
            else:
                self.pen.rectangle(x - .11, y - .11, .22, .22, "white", color, 1.8)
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
                self.pen.triangle(x, tip, up, color)
                if not captioned:
                    self.caption(x, previous, y, event)
                    captioned = True
                previous = y

    def background(self):
        """Draw the band, the name and the wires of each rank."""
        circuits = self.layout.program.circuits
        end = self.last - self.first
        for rank in sorted(circuits):
            ys = [y for (r, _), y in self._y.items() if r == rank]
            if not ys:
                continue
            self.pen.rectangle(-LEFT, min(ys) - .55, end + LEFT + .2, max(ys) - min(ys) + 1.1, BAND, layer=0)
            self.pen.text(.15 - LEFT, (max(ys) + min(ys)) / 2, f"Rank {rank}", 10, INK, align="left", bold=True)
            for (r, wire), y in self._y.items():
                if r != rank:
                    continue
                data = wire < circuits[rank].num_qubits
                name = f"q{wire}" if data else f"comm {wire - circuits[rank].num_qubits}"
                self.pen.text(-.45, y, name, 8 if data else 6.5, INK if data else MUTED, align="right")
                self.pen.line([(-.35, y), (end, y)], WIRE, 1 if data else .6, "-" if data else ".", layer=1)
        self._lent_wires()

    def _lent_wires(self):
        """Highlight the communication qubits while they hold a qubit of another rank."""
        opened, loans = {}, []
        for event in self.layout.events:
            if event.kind in ("expose", "unexpose"):
                for rank, op in event.ops.items():
                    key = rank, event.rows[rank][0]
                    if event.kind == "expose" and rank != op.root:
                        opened[key] = event.column + .5
                    elif key in opened:
                        loans.append((key, opened.pop(key), event.column + .5))
        loans += [(key, start, self.layout.columns) for key, start in opened.items()]       # never closed
        for key, start, end in loans:
            # A loan can go on from one row to the next
            start, end = max(start, self.first) - self.first, min(end, self.last) - self.first
            if start < end:
                self.pen.line([(start, self.y(*key)), (end, self.y(*key))], EXPOSE, 2, layer=2)

    def legend(self, x, y):
        """Explain the measurements and communications that appear in the drawing.

        Args:
            x (float): Left side.
            y (float): Height of the first entry.
        """
        for kind, label in _legend(self.layout):
            middle = x + .3
            if kind == "measure":
                self.pen.rectangle(middle - .1, y - .1, .2, .2, MEASURE_FILL, MEASURE, 1)
            elif kind == "problem":
                self.pen.rectangle(middle - .08, y - .08, .16, .16, "white", PROBLEM, 1.4)
            elif kind == "transfer":
                self.pen.line([(x, y), (x + .6, y)], TRANSFER, 1.8)
                self.pen.circle(middle, y, .08, TRANSFER)
            elif kind == "bits":
                for side in (-.035, .035):
                    self.pen.line([(x, y + side), (x + .6, y + side)], MEASURE, 1.2)
                self.pen.rectangle(middle - .07, y - .07, .14, .14, MEASURE)
            else:
                self.pen.line([(x, y), (x + .6, y)], EXPOSE, 1.8, "-" if kind == "expose" else ":")
                self.pen.rectangle(middle - .08, y - .08, .16, .16, "white", EXPOSE, 1.4)
            self.pen.text(x + .8, y, label, 8, INK, align="left")
            y -= LINE

    def render(self):
        """Draw the chosen columns."""
        self.background()
        for number, event in enumerate(self.layout.events):
            if not self.first <= event.column < self.last:
                continue
            self.pen.tag = number
            x = event.column - self.first + .5
            if event.kind in ("transfer", "bits"):
                self.transfer(x, event)
            elif event.kind == "local":
                (rank, op), = event.ops.items()
                self.local(x, rank, op, event.rows[rank])
            else:
                self.window(x, event)
        self.pen.tag = None


def _legend(layout):
    """List the entries of the legend.

    Args:
        layout (netqmpivis.layout.Layout): Layout.

    Returns:
        list[tuple[str, str]]: Kind and explanation of each symbol that appears.
    """
    kinds = {event.kind for event in layout.events if not event.problem or event.kind in ("expose", "unexpose")}
    if any(isinstance(op, Measure) for event in layout.events for op in event.ops.values()):
        kinds.add("measure")
    if any(event.problem for event in layout.events):
        kinds.add("problem")
    return [(kind, label) for kind, label in (
        ("measure", "measurement into a classical bit"),
        ("transfer", "qubit sent: sender → receiver"),
        ("bits", "classical bits sent: sender → receiver"),
        ("expose", "qubit lent as a control (expose): owner → receivers"),
        ("unexpose", "end of the loan (unexpose): receivers → owner"),
        ("problem", "communication with an error"),
    ) if kind in kinds]


def _share(total, limit):
    """Share out some elements among as few groups as possible, of similar size.

    Args:
        total (int): Number of elements.
        limit (int): Largest size of a group, or 0 if there is no limit.

    Returns:
        list[tuple[int, int]]: First element of each group and the one after its last.

    Raises:
        ValueError: If the limit is negative.
    """
    if limit < 0:
        raise ValueError("the number of columns and rows cannot be negative")
    count = max(1, math.ceil(total / limit)) if limit else 1
    limits = [math.ceil(i * total / count) for i in range(count + 1)]
    return list(zip(limits, limits[1:]))


def _compose(program, make_pen, columns, rows):
    """Draw a program with as many pages as needed.

    Each page has a title, some rows of the circuit and the legend. The errors are listed in
    the first one.

    Args:
        program (netqmpivis.tracer.Program): Program to draw.
        make_pen (Callable): Creates the pen of a page, given its left, right, bottom and top.
        columns (int): Longest row, or 0 if there is no limit.
        rows (int): Most rows in a page, or 0 if there is no limit.

    Returns:
        list[netqmpivis.pens.Pen]: The pen of each page, after drawing.
    """
    layout = arrange(program)
    spans = _share(layout.columns, columns)
    pages = _share(len(spans), rows)
    name = f"{program.name}, {program.size} rank" + ("s" if program.size > 1 else "")
    length = max(last - first for first, last in spans)
    wires = len(layout.wires) + GAP * (len(program.circuits) - 1)
    margin, edge = MARGIN / INCHES, .55         # edge: top of the first band
    height = wires * ROW + .3                   # from the top of the first band to the bottom of the last
    label = LINE if len(spans) > 1 else 0       # space for the columns of each row
    step = height + label + .3

    pens = []
    for number, (start, stop) in enumerate(pages):
        title = name + (f", page {number + 1} of {len(pages)}" if len(pages) > 1 else "")
        problems = layout.problems if number == 0 else []
        top = edge + .73 + LINE * len(problems)
        bottom = edge - step * (stop - start) + .3          # bottom of the last band of the last row
        # The width of the texts is not known, so it is estimated
        width = max(length + LEFT + .2, 7.7, .2 * len(title), *(.125 * len(p) for p in problems))
        pen = make_pen((-LEFT - margin, width - LEFT + margin, bottom - .16 - LINE * len(_legend(layout)), top))

        pen.text(-LEFT, top - .16, title, 12, INK, align="left", valign="top", bold=True)
        for i, problem in enumerate(problems):
            pen.text(-LEFT, top - .61 - LINE * i, "✗ " + problem, 8.5, PROBLEM, align="left", valign="top")
        for i, (first, last) in enumerate(spans[start:stop]):
            shift = i * step + label
            if label:
                pen.text(-LEFT, edge - shift + .05, f"Columns {first} to {last - 1}", 7.5, MUTED, align="left", valign="bottom")
            canvas = _Canvas(pen, layout, first, last, shift)
            canvas.render()
        canvas.legend(-LEFT, bottom - .2)
        pens.append(pen)
    return pens


def draw_program(program, columns=COLUMNS):
    """Draw one distributed circuit with matplotlib, in a single figure.

    Args:
        program (netqmpivis.tracer.Program): Program obtained with :func:`netqmpivis.trace`.
        columns (int): Longest row. Longer circuits continue below. With 0 there is no limit.

    Returns:
        matplotlib.figure.Figure: The drawing.
    """
    return draw_pages(program, columns)[0]


def draw_pages(program, columns=COLUMNS, rows=0):
    """Draw one distributed circuit with matplotlib, in one or more figures.

    Args:
        program (netqmpivis.tracer.Program): Program obtained with :func:`netqmpivis.trace`.
        columns (int): Longest row, as in :func:`draw_program`.
        rows (int): Most rows in each figure. With 0 there is no limit.

    Returns:
        list[matplotlib.figure.Figure]: The drawings, in order.
    """
    return [pen.figure for pen in _compose(program, MatplotlibPen, columns, rows)]


def to_tikz(program, standalone=False, columns=COLUMNS, rows=0):
    """Draw one distributed circuit as TikZ code.

    Args:
        program (netqmpivis.tracer.Program): Program obtained with :func:`netqmpivis.trace`.
        standalone (bool): Whether to write a complete LaTeX document, which can be compiled
            as it is, instead of only the ``tikzpicture``.
        columns (int): Longest row, as in :func:`draw_program`.
        rows (int): Most rows in each picture, as in :func:`draw_pages`. In a complete
            document, each picture is a page.

    Returns:
        str: LaTeX code, with one or more pictures.
    """
    pictures = _tikz_pages(program, columns, rows)
    return latex_document(pictures) if standalone else "\n".join(pictures)


def _tikz_pages(program, columns, rows):
    """Write the TikZ code of each page.

    Args:
        program (netqmpivis.tracer.Program): Program.
        columns (int): Longest row.
        rows (int): Most rows in each page.

    Returns:
        list[str]: One ``tikzpicture`` per page.
    """
    return [pen.code() for pen in _compose(program, lambda box: TikzPen(box, COLORS), columns, rows)]


def to_html(program):
    """Draw one distributed circuit as an interactive web page.

    The circuit is always in a single row, which can be moved and enlarged.

    Args:
        program (netqmpivis.tracer.Program): Program obtained with :func:`netqmpivis.trace`.

    Returns:
        str: HTML code of a page that does not need any other file.
    """
    layout = arrange(program)
    wires = len(layout.wires) + GAP * (len(program.circuits) - 1)
    edge = .35          # column where the names end and the circuit begins
    top, bottom = .7, .7 - (wires * ROW + .6)
    names = SvgPen((-LEFT, -edge, bottom, top), COLORS)
    _Canvas(names, layout, 0, layout.columns).background()

    circuit = SvgPen((-edge, layout.columns + .2, bottom, top), COLORS)
    canvas = _Canvas(circuit, layout, 0, layout.columns)
    canvas.render()
    circuit.area(0, bottom, top, layer=.5, id="now")            # column of the current step
    for number, event in enumerate(layout.events):
        ys = [canvas.y(rank, wire) for rank, used in event.rows.items() for wire in used]
        if ys:
            circuit.tag = number
            circuit.area(event.column, min(ys) - ROW / 2, max(ys) + ROW / 2, class_="hit")
    circuit.tag = None

    entries, legend = _legend(layout), None
    if entries:
        # The width of the texts is not known, so it is estimated
        right = .9 + .11 * max(len(label) for _, label in entries)
        legend = SvgPen((-.05, right, -LINE * (len(entries) - 1) - .2, .2), COLORS)
        _Canvas(legend, layout, 0, 0).legend(0, 0)
    title = f"{program.name}, {program.size} rank" + ("s" if program.size > 1 else "")
    return page(title, layout, event_data(layout, format_angle), names, circuit, legend)


def save(program, path, columns=COLUMNS, rows=0):
    """Draw one distributed circuit and save it.

    If there are several pages, ``.pdf`` and ``.tex`` files contain all of them. In the other
    formats there is one file per page, with ``_page1``, ``_page2``... added to its name.

    Args:
        program (netqmpivis.tracer.Program): Program obtained with :func:`netqmpivis.trace`.
        path (str | pathlib.Path): File to create. Its extension, one of :data:`FORMATS`, sets
            the format. ``.tikz`` only has the picture, to include it in a document with
            ``\\input``, and ``.tex`` is a complete document. ``.html`` is an interactive
            page, as in :func:`to_html`, without rows or pages.
        columns (int): Longest row, as in :func:`draw_program`.
        rows (int): Most rows in each page, as in :func:`draw_pages`.

    Returns:
        list[pathlib.Path]: Files created.

    Raises:
        ValueError: If the extension is not supported.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in FORMATS:
        raise ValueError(f"unknown format '{path.suffix}' in {path.name}. Use one of: {', '.join(FORMATS)}")
    if suffix in (".tex", ".html"):
        text = to_html(program) if suffix == ".html" else to_tikz(program, True, columns, rows)
        path.write_text(text, encoding="utf-8", newline="\n")
        return [path]
    options = {"dpi": 150, "bbox_inches": "tight", "pad_inches": .05}
    if suffix == ".pdf":
        with PdfPages(path) as document:
            for figure in draw_pages(program, columns, rows):
                document.savefig(figure, **options)
        return [path]

    pages = _tikz_pages(program, columns, rows) if suffix == ".tikz" else draw_pages(program, columns, rows)
    files = [path] if len(pages) == 1 else [path.with_stem(f"{path.stem}_page{i + 1}") for i in range(len(pages))]
    for file, page in zip(files, pages):
        if suffix == ".tikz":
            file.write_text(page, encoding="utf-8", newline="\n")
        else:
            page.savefig(file, **options, **({"pil_kwargs": {"quality": 95}} if suffix in (".jpg", ".jpeg") else {}))
    return files


def draw(program, size, output=None, args=(), columns=COLUMNS, rows=0):
    """Trace a netQMPI program and draw its circuits.

    Args:
        program (str | pathlib.Path | Callable): File of the program, or its ``main`` function.
        size (int): Number of ranks.
        output (str | pathlib.Path | None): File to create, as in :func:`save`. If there are
            several circuits, a number is added to each name. If it is ``None``, nothing is saved.
        args (Sequence[str]): Arguments for the program.
        columns (int): Longest row, as in :func:`draw_program`.
        rows (int): Most rows in each page, as in :func:`draw_pages`.

    Returns:
        list[matplotlib.figure.Figure]: The drawings: one per circuit, or one per page.
    """
    programs = trace(program, size, args)
    if output is not None:
        for item, path in zip(programs, output_paths(output, len(programs))):
            save(item, path, columns, rows)
    return [figure for item in programs for figure in draw_pages(item, columns, rows)]


def output_paths(output, count):
    """Name the files of a program.

    Args:
        output (str | pathlib.Path): Name given by the user.
        count (int): Number of files.

    Returns:
        list[pathlib.Path]: The same name, or numbered ones if there are several.
    """
    output = Path(output)
    return [output] if count == 1 else [output.with_stem(f"{output.stem}_{i + 1}") for i in range(count)]
