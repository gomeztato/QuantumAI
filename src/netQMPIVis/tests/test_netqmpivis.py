"""Tests of netQMPIVis."""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.patches import FancyBboxPatch, Rectangle

import netqmpivis
from netqmpi.sdk.operations import ClassicalControlledGate, ControlledGate, Gate, Measure, Operation
from netqmpivis.cli import main as cli
from netqmpivis.drawing import LEFT, format_angle
from netqmpivis.layout import arrange
from netqmpivis.pens import TikzPen
from netqmpivis.tracer import TraceError, trace

EXAMPLES = Path(__file__).parent.parent / "examples"


class SendBits(Operation):
    """Stand-in for the operation of the prototype of netQMPI.

    Args:
        cbits (list[int]): Classical bits.
        dest_rank (int): Destination.
        tag (str): Identifier of the transfer.
    """

    def __init__(self, cbits, dest_rank, tag):
        super().__init__([])
        self.cbits, self.dest_rank, self.tag = cbits, dest_rank, tag

    def __repr__(self):
        """Show the operation.

        Returns:
            str: Its name.
        """
        return "SendBits"


class RecvBits(Operation):
    """Stand-in for the operation of the prototype of netQMPI.

    Args:
        cbits (list[int]): Classical bits.
        src_rank (int): Source.
        tag (str): Identifier of the transfer.
    """

    def __init__(self, cbits, src_rank, tag):
        super().__init__([])
        self.cbits, self.src_rank, self.tag = cbits, src_rank, tag

    def __repr__(self):
        """Show the operation.

        Returns:
            str: Its name.
        """
        return "RecvBits"


def layout_of(body, size=2, qubits=2):
    """Trace a program with one circuit per rank and arrange it.

    Args:
        body (Callable): Receives the communicator and the circuit, and adds operations.
        size (int): Number of ranks.
        qubits (int): Qubits and classical bits of each circuit.

    Returns:
        netqmpivis.layout.Layout: The layout, which has also been drawn.
    """
    def main(env):
        """Create the circuit.

        Args:
            env (netqmpi.sdk.environment.Environment): Environment of the rank.
        """
        with env.comm:
            body(env.comm, env.create_circuit(num_qubits=qubits, num_clbits=qubits))

    (program,) = trace(main, size)
    netqmpivis.draw_program(program).canvas.draw()      # it must be possible to draw it
    return arrange(program)


def columns(layout, kind):
    """Get the columns of the events of a kind.

    Args:
        layout (netqmpivis.layout.Layout): Layout.
        kind (str): Kind of event.

    Returns:
        list[int]: Columns, in order.
    """
    return [e.column for e in layout.events if e.kind == kind]


def test_transfer_joins_both_ranks():
    """A send and its receive are one event, after the gate that prepares the qubit."""
    layout = layout_of(lambda comm, c: (c.h(0), comm.qsend(c, [0], 1)) if comm.rank == 0
                       else (comm.qrecv(c, [0], 0), c.measure(0, 0)))
    (event,) = [e for e in layout.events if e.kind == "transfer"]
    assert set(event.ops) == {0, 1} and not layout.problems
    assert [e.column for e in layout.events] == [0, 1, 2]


def test_independent_gates_share_column():
    """Gates on different qubits are drawn at the same time."""
    layout = layout_of(lambda comm, c: (c.h(0), c.x(1)))
    assert columns(layout, "local") == [0, 0, 0, 0]


def test_classical_condition_waits_for_measurement():
    """A conditional gate goes after the measurement of its bit, even on another qubit."""
    layout = layout_of(lambda comm, c: (c.h(0), c.measure(0, 0),
                                        c.ops.add(ClassicalControlledGate([0], [Gate("X", [1])]))), size=1)
    assert columns(layout, "local") == [0, 1, 2]


def test_expose_window():
    """The lent qubit is used between the start and the end of the loan."""
    def body(comm, c):
        """Lend a qubit from rank 0.

        Args:
            comm (netqmpivis.tracer.TracingCommunicator): Communicator.
            c (netqmpivis.tracer.TracedCircuit): Circuit.
        """
        control = comm.expose(c, 0, [1, 2], root=0)
        if comm.rank:
            c.cx(control, 0)
        comm.unexpose(c, [1, 2], root=0)

    layout = layout_of(body, size=3)
    assert (columns(layout, "expose"), columns(layout, "local"), columns(layout, "unexpose")) == ([0], [1, 1], [2])
    assert (1, 2) in layout.wires and (0, 2) not in layout.wires      # only receivers show it


def test_direction():
    """Each communication tells which ranks give and which ones receive."""
    def body(comm, c):
        """Send a qubit from rank 2 to rank 0 and lend one from rank 1 to the others.

        Args:
            comm (netqmpivis.tracer.TracingCommunicator): Communicator.
            c (netqmpivis.tracer.TracedCircuit): Circuit.
        """
        if comm.rank == 2:
            comm.qsend(c, [0], 0)
        elif comm.rank == 0:
            comm.qrecv(c, [0], 2)
        comm.expose(c, 1, [0, 2], root=1)
        comm.unexpose(c, [0, 2], root=1)

    found = [e.describe() for e in layout_of(body, size=3).events]
    assert sorted(found) == ["expose 1→0,2", "qsend 2→0", "unexpose 0,2→1"]


def test_measurements_stand_out():
    """Measurements do not have the colour of the gates, and the legend explains it."""
    figure = netqmpivis.draw_program(layout_of(lambda comm, c: (c.h(0), c.measure(0, 0)), size=1).program)
    boxes = [p for p in figure.axes[0].patches if isinstance(p, FancyBboxPatch)]
    gate, measurement = sorted(boxes, key=lambda p: p.get_x())
    assert gate.get_facecolor() != measurement.get_facecolor()
    assert gate.get_edgecolor() != measurement.get_edgecolor()
    assert "measurement into a classical bit" in [t.get_text() for t in figure.axes[0].texts]


def test_legend_fits():
    """All the texts are inside the figure, even with every entry in the legend."""
    def body(comm, c):
        """Use every kind of communication, one of them wrong.

        Args:
            comm (netqmpivis.tracer.TracingCommunicator): Communicator.
            c (netqmpivis.tracer.TracedCircuit): Circuit.
        """
        comm.expose(c, 0, [1], root=0)
        comm.unexpose(c, [1], root=0)
        if comm.rank == 0:
            comm.qsend(c, [0], 1)
            comm.qsend(c, [1], 1)
        else:
            comm.qrecv(c, [0], 0)

    figure = netqmpivis.draw_program(layout_of(body).program)
    figure.canvas.draw()
    texts = [(item.get_text(), item.get_window_extent()) for item in figure.axes[0].texts]
    assert sum("→ " in text or "error" in text for text, _ in texts) == 4
    page = figure.bbox
    for text, box in texts:
        assert page.x0 <= box.x0 and box.x1 <= page.x1 and page.y0 <= box.y0 and box.y1 <= page.y1, text


@pytest.mark.parametrize("suffix, start", [
    (".png", b"\x89PNG"), (".jpg", b"\xff\xd8\xff"), (".jpeg", b"\xff\xd8\xff"), (".pdf", b"%PDF"), (".svg", b"<?xml"),
    (".tikz", b"% Created by netQMPIVis"), (".tex", b"\\documentclass"), (".html", b"<!DOCTYPE html>")])
def test_formats(tmp_path, suffix, start):
    """The extension sets the format of the file.

    Args:
        tmp_path (pathlib.Path): Temporary folder.
        suffix (str): Extension.
        start (bytes): First bytes of a file in that format.
    """
    netqmpivis.draw(EXAMPLES / "ghz.py", 3, tmp_path / f"drawing{suffix}")
    assert (tmp_path / f"drawing{suffix}").read_bytes().startswith(start)


def test_several_formats(tmp_path):
    """The command line can create several formats at once, and rejects unknown ones.

    Args:
        tmp_path (pathlib.Path): Temporary folder.
    """
    script = str(EXAMPLES / "teleport.py")
    assert cli(["-n", "2", "-f", "pdf,jpeg,tikz", "-o", str(tmp_path / "a"), script]) == 0
    assert sorted(f.suffix for f in tmp_path.iterdir()) == [".jpeg", ".pdf", ".tikz"]
    assert cli(["-n", "2", "-o", str(tmp_path / "a.bmp"), script]) == 2
    with pytest.raises(SystemExit):
        cli(["-n", "2", "-f", "bmp", script])


@pytest.mark.parametrize("script, size", [("ghz.py", 3), ("teleport.py", 2), ("missing_recv.py", 2)])
def test_tikz_is_well_formed(script, size):
    """The code is balanced, only uses ASCII and defines the colours it uses.

    Args:
        script (str): Example to draw.
        size (int): Number of ranks.
    """
    (program,) = trace(EXAMPLES / script, size)
    code = netqmpivis.to_tikz(program, standalone=True)
    assert code.isascii()
    body = re.sub(r"\\[{}$%_&#\\]", "", code)      # without the escaped characters
    for opening, closing in ("{}", "[]", "()"):
        assert body.count(opening) == body.count(closing)
    assert body.count("$") % 2 == 0
    assert set(re.findall(r"nq[A-Za-z]+", code)) == set(re.findall(r"definecolor{(nq[A-Za-z]+)}", code))
    lines = [line.strip() for line in code.splitlines()]
    assert all(line.endswith(";") for line in lines if line.startswith((r"\draw", r"\path", r"\node", r"\useasboundingbox")))


def test_tikz_escapes_names():
    """Names with characters that LaTeX interprets are shown as they are."""
    assert TikzPen.escape("a_b 50% |0⟩→π √X") == r"a\_b 50\% $|0\rangle$$\rightarrow$$\pi$ $\sqrt{\mathrm{X}}$"


def test_classical_bits():
    """Bits go from the measured qubit to the gate that depends on them, in that order."""
    def body(comm, c):
        """Measure qubit 1 of rank 0 and apply X on qubit 1 of rank 1 if it is 1.

        Args:
            comm (netqmpivis.tracer.TracingCommunicator): Communicator.
            c (netqmpivis.tracer.TracedCircuit): Circuit.
        """
        if comm.rank == 0:
            c.h(1).measure(1, 0)
            c.ops.add(SendBits([0], 1, "b"))
        else:
            c.ops.add(RecvBits([1], 0, "b"))
            c.ops.add(ClassicalControlledGate([1], [Gate("X", [1])]))

    layout = layout_of(body)
    (event,) = [e for e in layout.events if e.kind == "bits"]
    assert event.describe() == "send_bits 0→1" and not layout.problems
    assert event.rows == {0: [1], 1: [1]}
    assert [e.column for e in layout.events] == [0, 1, 2, 3]


@pytest.mark.parametrize("rank0, rank1, text", [
    (lambda c: c.ops.add(SendBits([0], 1, "b")), lambda c: None, "does not receive them"),
    (lambda c: None, lambda c: c.ops.add(RecvBits([0], 0, "b")), "does not send them"),
    (lambda c: c.ops.add(SendBits([0], 1, "b")), lambda c: c.ops.add(RecvBits([0, 1], 0, "b")), "expects 2"),
    (lambda c: (c.ops.add(SendBits([0], 1, "b")), c.qsend([0], 1)),
     lambda c: (c.qrecv([0], 0), c.ops.add(RecvBits([0], 0, "b"))), "same order"),
])
def test_wrong_classical_bits(rank0, rank1, text):
    """Errors in the transfer of bits are drawn and explained.

    Args:
        rank0 (Callable): Operations of rank 0.
        rank1 (Callable): Operations of rank 1.
        text (str): Part of the explanation.
    """
    (problem,) = layout_of(lambda comm, c: (rank1 if comm.rank else rank0)(c)).problems
    assert text in problem


def test_nothing_overlaps():
    """No two events cover the same row in the same column."""
    for name, size in (("ghz.py", 4), ("teleport.py", 2)):
        (program,) = trace(EXAMPLES / name, size)
        layout, seen = arrange(program), set()
        for event in layout.events:
            rows = [layout.wires[r, w] for r, wires in event.rows.items() for w in wires]
            cells = {(event.column, r) for r in range(min(rows), max(rows) + 1)}
            assert not cells & seen
            seen |= cells


@pytest.mark.parametrize("body, text", [
    (lambda comm, c: comm.rank == 0 and comm.qsend(c, [0], 1), "does not receive it"),
    (lambda comm, c: comm.rank == 0 and comm.qrecv(c, [0], 1), "does not send it"),
    (lambda comm, c: comm.rank == 0 and comm.expose(c, 0, [1], root=0), "rank 1 does not call it"),
    (lambda comm, c: (comm.qsend(c, [0], 1 - comm.rank), comm.qrecv(c, [0], 1 - comm.rank)), "deadlock"),
])
def test_problems_are_reported(body, text):
    """Programs with communication errors are drawn and the error is explained.

    Args:
        body (Callable): Operations of the program.
        text (str): Part of the explanation.
    """
    (problem,) = layout_of(body).problems
    assert text in problem


def test_collective_label():
    """Transfers remember the collective they come from."""
    layout = layout_of(lambda comm, c: comm.qgather(c, [0, 1] if comm.rank == 0 else [0], root=0))
    assert [e.label for e in layout.events if e.kind == "transfer"] == ["qgather"]


def test_program_that_needs_results():
    """The circuits created before needing results are kept."""
    def main(env):
        """Use the results of the first circuit.

        Args:
            env (netqmpi.sdk.environment.Environment): Environment of the rank.
        """
        with env.comm:
            env.create_circuit(1, 1).measure(0, 0)
        env.comm.results[0]

    assert len(trace(main, 2)) == 1


def test_failing_program():
    """A program that fails before creating circuits is an error."""
    with pytest.raises(TraceError, match="rank 0: ZeroDivisionError"):
        trace(lambda env: 1 / 0, 1)


@pytest.mark.parametrize("value, text", [
    (0, "0"), (3.141592653589793, "π"), (-2.356194490192345, "-3π/4"), (1.5707963267948966, "π/2"), (.02454369260617026, "π/128"), (.3, "0.3"), (1e-9, "1e-09")])
def test_format_angle(value, text):
    """Simple fractions of pi are written as such.

    Args:
        value (float): Angle.
        text (str): Expected text.
    """
    assert format_angle(value) == text


@pytest.mark.parametrize("script, code", [("teleport.py", 0), ("missing_recv.py", 1), ("does_not_exist.py", 2)])
def test_command_line(tmp_path, script, code):
    """The exit code tells whether the program is correct.

    Args:
        tmp_path (pathlib.Path): Temporary folder.
        script (str): Example to draw.
        code (int): Expected exit code.
    """
    output = tmp_path / "drawing.svg"
    assert cli(["-n", "2", "-o", str(output), str(EXAMPLES / script)]) == code
    assert output.exists() == (code < 2)


@pytest.mark.parametrize("columns", [1, 7, 20, 0, 1000])
def test_long_circuits_are_split(columns):
    """Every row is short enough, rows do not overlap and nothing is lost.

    Args:
        columns (int): Longest row.
    """
    (program,) = trace(EXAMPLES / "qft.py", 3)
    layout = arrange(program)
    limit = columns or layout.columns
    rows = -(-layout.columns // limit)
    figure = netqmpivis.draw_program(program, columns)
    renderer = FigureCanvasAgg(figure).get_renderer()       # to measure the texts without drawing them
    ax = figure.axes[0]

    bands = [p for p in ax.patches if type(p) is Rectangle and p.get_zorder() == 0]
    assert len(bands) == 3 * rows
    lengths = sorted({b.get_width() for b in bands})
    assert lengths[-1] - lengths[0] < 1 + 1e-9      # one column of difference at most
    assert all(b.get_width() <= limit + LEFT + .2 + 1e-9 for b in bands)
    edges = sorted((b.get_y(), b.get_y() + b.get_height()) for b in bands)
    assert all(top < bottom for (_, top), (bottom, _) in zip(edges, edges[1:]))

    texts = [t.get_text() for t in ax.texts]
    operations = [op for circuit in program.circuits.values() for op in circuit.ops.flatten()]
    assert texts.count("H") == sum(getattr(op, "name", "") == "H" for op in operations)
    assert texts.count("M") == sum(isinstance(op, Measure) for op in operations)
    assert sum(t.startswith("expose ") for t in texts) == sum(e.kind == "expose" for e in layout.events)
    for text in ax.texts:
        box = text.get_window_extent(renderer)
        assert figure.bbox.x0 <= box.x0 and figure.bbox.y0 <= box.y0 and box.y1 <= figure.bbox.y1


def test_loan_continues_in_next_row():
    """A loan that is not over when a row ends is drawn in both rows."""
    def body(comm, c):
        """Lend a qubit during 4 columns.

        Args:
            comm (netqmpivis.tracer.TracingCommunicator): Communicator.
            c (netqmpivis.tracer.TracedCircuit): Circuit.
        """
        control = comm.expose(c, 0, [1], root=0)
        if comm.rank == 1:
            c.cx(control, 0).cx(control, 0)
        comm.unexpose(c, [1], root=0)

    def loans(columns):
        """Measure the highlighted parts of the communication qubit.

        Args:
            columns (int): Longest row.

        Returns:
            list[tuple[float, float]]: Ends of each part.
        """
        figure = netqmpivis.draw_program(layout_of(body).program, columns)
        return [tuple(line.get_xdata()) for line in figure.axes[0].lines if line.get_zorder() == 2]

    assert loans(0) == [(.5, 3.5)]
    assert loans(2) == [(.5, 2), (0, 1.5)]


def test_negative_columns():
    """A negative length is an error, also in the command line."""
    assert cli(["-n", "2", "-c", "-1", str(EXAMPLES / "teleport.py")]) == 2


@pytest.mark.parametrize("columns, rows, expected", [(20, 0, [5]), (20, 2, [2, 2, 1]), (10, 4, [3, 3, 3]), (20, 9, [5]), (0, 1, [1])])
def test_pages(columns, rows, expected):
    """Rows are shared out among the pages, in order and without losing any.

    Args:
        columns (int): Longest row.
        rows (int): Most rows in each page.
        expected (list[int]): Rows of each page.
    """
    (program,) = trace(EXAMPLES / "qft.py", 4)
    pages = [[t.get_text() for t in f.axes[0].texts] for f in netqmpivis.draw_pages(program, columns, rows)]
    spans = [[t for t in page if t.startswith("Columns ")] for page in pages]
    if columns:
        assert [len(s) for s in spans] == expected
        limits = [tuple(map(int, re.findall(r"\d+", t))) for page in spans for t in page]
        assert limits[0][0] == 0 and limits[-1][1] == arrange(program).columns - 1
        assert all(a[1] + 1 == b[0] for a, b in zip(limits, limits[1:]))
    assert len(pages) == len(expected)
    assert sum(page.count("M") for page in pages) == 8
    for i, page in enumerate(pages):
        assert page[0].endswith(f"page {i + 1} of {len(pages)}") == (len(pages) > 1)
        assert "measurement into a classical bit" in page


def test_files_with_pages(tmp_path):
    """PDF and LaTeX keep all the pages in a file, and the other formats use one for each.

    Args:
        tmp_path (pathlib.Path): Temporary folder.
    """
    script = str(EXAMPLES / "qft.py")
    assert cli(["-n", "3", "-r", "1", "-f", "pdf,tex,tikz,svg", "-o", str(tmp_path / "q"), script]) == 0
    assert sorted(f.name for f in tmp_path.iterdir()) == [
        "q.pdf", "q.tex", *(f"q_page{i}.{e}" for i in (1, 2, 3) for e in ("svg", "tikz"))]
    assert len(re.findall(rb"/Type /Page\b", (tmp_path / "q.pdf").read_bytes())) == 3
    assert (tmp_path / "q.tex").read_text(encoding="utf-8").count(r"\begin{tikzpicture}") == 3
    assert cli(["-n", "3", "-r", "-1", "-o", str(tmp_path / "x.png"), script]) == 2


def test_errors_are_listed_once():
    """The errors only appear in the first page."""
    def body(comm, c):
        """Make a long circuit with a qubit that is not received.

        Args:
            comm (netqmpivis.tracer.TracingCommunicator): Communicator.
            c (netqmpivis.tracer.TracedCircuit): Circuit.
        """
        for _ in range(6):
            c.h(0)
        if comm.rank == 0:
            comm.qsend(c, [0], 1)

    pages = netqmpivis.draw_pages(layout_of(body).program, 3, 1)
    assert [sum(t.get_text().startswith("✗") for t in f.axes[0].texts) for f in pages] == [1, 0, 0]


class PageReader(HTMLParser):
    """Reads a page, checking that its elements are well nested.

    Args:
        code (str): HTML code.

    Attributes:
        elements (list[tuple[str, dict]]): Name and attributes of each element.
        data (dict): Description of the circuit for the page.
        title (str): Main title.
    """

    def __init__(self, code):
        super().__init__()
        self.elements, self.data, self.title, self._open = [], None, "", []
        self.feed(code)
        assert not self._open

    def handle_starttag(self, tag, attrs):
        """Note down an element.

        Args:
            tag (str): Name.
            attrs (list[tuple[str, str]]): Attributes.
        """
        self.elements.append((tag, dict(attrs)))
        if tag not in ("meta", "input"):
            self._open.append((tag, dict(attrs)))

    def handle_startendtag(self, tag, attrs):
        """Note down an element without content.

        Args:
            tag (str): Name.
            attrs (list[tuple[str, str]]): Attributes.
        """
        self.elements.append((tag, dict(attrs)))

    def handle_endtag(self, tag):
        """Check that the element that ends is the last one that began.

        Args:
            tag (str): Name.
        """
        assert self._open.pop()[0] == tag

    def handle_data(self, data):
        """Keep the title and the description of the circuit.

        Args:
            data (str): Text.
        """
        tag, attributes = self._open[-1] if self._open else ("", {})
        if attributes.get("id") == "data":
            self.data = json.loads(data)
        elif tag == "h1":
            self.title += data


@pytest.mark.parametrize("script, size", [("qft.py", 3), ("ghz.py", 3), ("teleport.py", 2), ("missing_recv.py", 2)])
def test_page(script, size):
    """The page describes every operation, each with its shapes, and loads nothing.

    Args:
        script (str): Example to draw.
        size (int): Number of ranks.
    """
    (program,) = trace(EXAMPLES / script, size)
    code, layout = netqmpivis.to_html(program), arrange(program)
    reader = PageReader(code)
    assert [e["column"] for e in reader.data["events"]] == [e.column for e in layout.events]
    assert reader.data["columns"] == layout.columns
    marked = [int(a["data-e"]) for _, a in reader.elements if "data-e" in a and a.get("class") != "hit"]
    areas = [int(a["data-e"]) for _, a in reader.elements if a.get("class") == "hit"]
    assert set(marked) == set(areas) == set(range(len(layout.events))) and len(areas) == len(layout.events)
    assert not any({"src", "href"} & set(attributes) for _, attributes in reader.elements)
    assert "http://" not in code and "https://" not in code and "url(" not in code
    used = set(re.findall(r"var\((--\w+)\)", code))
    assert used <= set(re.findall(r"(--\w+):", code))
    assert all(problem in str(reader.data["events"]) for problem in layout.problems)


def test_page_details():
    """Operations are described with words."""
    (program,) = trace(EXAMPLES / "teleport.py", 2)
    events = PageReader(netqmpivis.to_html(program)).data["events"]
    assert [e["title"] for e in events] == ["RY gate", "qsend 0→1", "Measurement"]
    assert dict(events[0]["details"])["Angle"] == "π/3 (1.047 rad)"
    assert dict(events[1]["details"])["From"] == "rank 0, q0" and events[1]["ranks"] == [0, 1]


def test_page_with_strange_name():
    """The name of a program is always a text, whatever it contains."""
    name = '</script><script>alert(1)</script> @DATA@ & "x"'
    (program,) = trace(lambda env: env.create_circuit(1, 1).h(0), 1, name=name)
    reader = PageReader(netqmpivis.to_html(program))
    assert reader.title == f"{name}, 1 rank"
    assert sum(tag == "script" for tag, _ in reader.elements) == 2


def test_different_number_of_circuits(tmp_path, caplog):
    """It is an error of the program: it is drawn, explained once and changes the exit code.

    Args:
        tmp_path (pathlib.Path): Temporary folder.
        caplog (pytest.LogCaptureFixture): Captures the messages.
    """
    script = tmp_path / "program.py"
    script.write_text("def main(env):\n    with env.comm:\n"
                      "        for _ in range(2 - env.comm.rank):\n            env.create_circuit(1, 1).h(0)\n", encoding="utf-8")
    text = "the ranks do not create the same number of circuits: rank 0 creates 2, rank 1 creates 1"
    assert cli(["-n", "2", "-o", str(tmp_path / "a.svg"), str(script)]) == 1
    assert [r.getMessage() for r in caplog.records if r.levelname == "WARNING"] == [text]
    assert (tmp_path / "a_1.svg").exists() and (tmp_path / "a_2.svg").exists()
    first, second = trace(script, 2)
    assert set(first.circuits) == {0, 1} and set(second.circuits) == {0}
    texts = [t.get_text() for t in netqmpivis.draw_program(second).axes[0].texts]
    assert "✗ " + text in texts and "communication with an error" not in texts


def test_controlled_gate_under_condition():
    """A gate with several qubits and a classical condition, as in the prototype of netQMPI."""
    gate = ClassicalControlledGate([0], [Gate("Z", [2])])
    gate._targets = [ControlledGate([0, 1], [Gate("Z", [2])])]      # netQMPI 0.4.0 does not accept it
    gate._qubits = [0, 1, 2]
    (program,) = trace(lambda env: env.create_circuit(3, 1).measure(0, 0).ops.add(gate), 1)
    texts = [t.get_text() for t in netqmpivis.draw_program(program).axes[0].texts]
    assert "if c0" in texts
    event = PageReader(netqmpivis.to_html(program)).data["events"][1]
    assert event["title"] == "Controlled Z, if c0"
    assert dict(event["details"]) == {"Rank": "0", "Condition": "c0 = 1", "Control": "q0, q1", "Target": "q2", "Column": "1"}


def test_name(tmp_path):
    """The name of the drawing can be chosen in the command line.

    Args:
        tmp_path (pathlib.Path): Temporary folder.
    """
    page = tmp_path / "page.html"
    assert cli(["-n", "2", "--name", "My circuit", "-o", str(page), str(EXAMPLES / "teleport.py")]) == 0
    assert PageReader(page.read_text(encoding="utf-8")).title == "My circuit, 2 ranks"
