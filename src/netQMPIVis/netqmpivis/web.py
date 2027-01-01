"""Interactive version of the drawings: a web page in a single file.

The page does not need a server or a connection. It contains the circuit, drawn with the
same shapes as the other formats, and a description of each operation.
"""
import json
import re
from html import escape
from importlib.resources import files

from netqmpi.sdk.operations import (
    Barrier, ClassicalControlledGate, ControlledGate, Expose, Gate, Measure, Reset,
)
from netqmpivis.layout import moves_bits, sends
from netqmpivis.pens import SvgPen


def _list(name, items):
    """Write some numbered elements, such as qubits.

    Args:
        name (str): Letter that precedes each number.
        items (Iterable[int]): Numbers.

    Returns:
        str: For example ``"q0, q2"``.
    """
    return ", ".join(f"{name}{i}" for i in items)


def _wire(wire, circuit):
    """Name a wire as in the drawing.

    Args:
        wire (int): Index.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit that contains it.

    Returns:
        str: ``"q1"`` for a data qubit or ``"comm 0"`` for a communication qubit.
    """
    return f"q{wire}" if wire < circuit.num_qubits else f"comm {wire - circuit.num_qubits}"


def _angles(gate, format_angle):
    """Describe the parameters of a gate.

    Args:
        gate (netqmpi.sdk.operations.Gate): Gate.
        format_angle (Callable): Writes an angle.

    Returns:
        list[tuple[str, str]]: The angles, or nothing if it has none.
    """
    shown = []
    for value in gate.params or ():
        text = format_angle(value)
        shown.append(f"{text} ({value:.4g} rad)" if "π" in text else f"{text} rad")
    return [("Angle", ", ".join(shown))] if shown else []


def _describe_local(op, circuit, format_angle):
    """Describe an operation that only involves one rank.

    Args:
        op (netqmpi.sdk.operations.Operation): Operation.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit that contains it.
        format_angle (Callable): Writes an angle.

    Returns:
        tuple[str, list[tuple[str, str]]]: Its name, and its details as labels and values.
    """
    if isinstance(op, Gate):
        return f"{op.name} gate", [("Qubit" if len(op.qubits) == 1 else "Qubits", _list("q", op.qubits)), *_angles(op, format_angle)]
    if isinstance(op, ControlledGate):
        details = [("Control", ", ".join(_wire(w, circuit) for w in op.controls))]
        for gate in op.targets:
            details += [("Target", _list("q", gate.qubits)), *_angles(gate, format_angle)]
        if any(w >= circuit.num_qubits for w in op.controls):
            details.append(("Note", "the control is a qubit lent by another rank"))
        return f"Controlled {', '.join(g.name for g in op.targets)}", details
    if isinstance(op, ClassicalControlledGate):
        described = [_describe_local(gate, circuit, format_angle) for gate in op.targets]
        details = [("Condition", " and ".join(f"c{b} = 1" for b in op.cbits)), *(d for _, more in described for d in more)]
        return f"{', '.join(name for name, _ in described)}, if {_list('c', op.cbits)}", details
    if isinstance(op, Measure):
        return "Measurement", [("Qubit", f"q{op.qubit}"), ("Saved in", f"c{op.cbit}")]
    if isinstance(op, Reset):
        return "Reset to |0⟩", [("Qubit", _list("q", op.qubits))]
    if isinstance(op, Barrier):
        return "Barrier", [("Qubits", _list("q", op.qubits) or "all")]
    return type(op).__name__, [("Qubits", _list("q", op.qubits))]


def _describe_communication(event, circuits):
    """Describe a communication between ranks.

    Args:
        event (netqmpivis.layout.Event): Communication.
        circuits (dict[int, netqmpi.sdk.circuit.Circuit]): Circuit of each rank.

    Returns:
        list[tuple[str, str]]: Its details as labels and values.
    """
    what = {
        "transfer": "a qubit moves to another rank",
        "bits": "classical bits are sent to another rank",
        "expose": "a qubit is lent as a control",
        "unexpose": "the loan ends: each receiver returns a bit to the owner",
    }[event.kind]
    details = [("What", what)]
    givers, receivers = event.direction
    for label, ranks in (("From", givers), ("To", receivers)):
        for rank in ranks:
            op = event.ops.get(rank)
            if op is None:
                where = "(it does not take part)"
            elif moves_bits(op):
                where = _list("c", op.cbits)
            else:
                where = ", ".join(_wire(w, circuits[rank]) for w in event.rows[rank])
            details.append((label, f"rank {rank}, {where}"))
    if event.label:
        details.append(("Part of", event.label))
    if event.problem:
        details.append(("Error", event.problem))
    return details


def event_data(layout, format_angle):
    """Describe all the events of a drawing for the page.

    Args:
        layout (netqmpivis.layout.Layout): Layout.
        format_angle (Callable): Writes an angle.

    Returns:
        list[dict]: Title, details, column and ranks of each event, in the order of the layout.
    """
    circuits, data = layout.program.circuits, []
    for event in layout.events:
        ranks = sorted({*event.ops, *(r for side in event.direction for r in side)})
        if event.kind == "local":
            (rank, op), = event.ops.items()
            title, details = _describe_local(op, circuits[rank], format_angle)
            details = [("Rank", str(rank)), *details]
        else:
            title, details = event.describe(), _describe_communication(event, circuits)
        data.append({"title": title, "details": [*details, ("Column", str(event.column))], "column": event.column,
                     "ranks": ranks, "communication": event.kind != "local"})
    return data


def page(title, layout, data, names, circuit, legend):
    """Write the web page.

    Args:
        title (str): Title.
        layout (netqmpivis.layout.Layout): Layout.
        data (list[dict]): Result of :func:`event_data`.
        names (netqmpivis.pens.SvgPen): Names of the ranks and wires.
        circuit (netqmpivis.pens.SvgPen): Circuit.
        legend (netqmpivis.pens.SvgPen | None): Legend, if there is anything to explain.

    Returns:
        str: HTML code.
    """
    kinds = [e.kind for e in layout.events if not e.problem]
    counts = [(len(layout.events), "operation"), (kinds.count("transfer"), "qubit sent"), (kinds.count("expose"), "qubit lent"),
              (kinds.count("bits"), "transfer of bits"), (layout.columns, "column")]
    plurals = {"qubit sent": "qubits sent", "qubit lent": "qubits lent", "transfer of bits": "transfers of bits"}
    summary = ", ".join(f"{n} {word if n == 1 else plurals.get(word, word + 's')}" for n, word in counts
                        if n or word in ("operation", "column"))
    info = {"events": data, "columns": layout.columns, "left": names.width, "width": circuit.width, "height": circuit.height}
    values = {
        "TITLE": escape(title),
        "SUMMARY": summary + ".",
        "ERRORS": "<ul class=\"errors\" aria-label=\"Errors\">" + "".join(f"<li>{escape(p)}</li>" for p in layout.problems) + "</ul>"
                  if layout.problems else "",
        "RANKS": "".join(f'<option value="{r}">rank {r}</option>' for r in sorted(layout.program.circuits)),
        "NAMES": names.code('id="names" aria-hidden="true"'),
        "CIRCUIT": circuit.code('id="circuit" role="img" aria-label="Circuit"'),
        "LEGEND": legend.code('class="legend" role="img" aria-label="Legend"') if legend else "",
        # "<" is escaped so that no text can close the script element
        "DATA": json.dumps(info, ensure_ascii=False).replace("<", "\\u003c"),
    }
    template = files("netqmpivis").joinpath("viewer.html").read_text(encoding="utf-8")
    # A single pass: the texts of the program are not searched for marks
    return re.sub("@([A-Z]+)@", lambda mark: values[mark.group(1)], template)
