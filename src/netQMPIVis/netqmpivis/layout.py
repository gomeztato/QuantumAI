"""Decides where each operation of a distributed program is drawn.

The circuits of the ranks are stacked, one below the other, and share the horizontal axis.
An operation goes in the first column that is free in every row it covers and that follows
all the operations it depends on. Both halves of a communication form a single event, so
they always share the column.
"""
import heapq
from dataclasses import dataclass, field

from netqmpi.sdk.operations import (
    Barrier, ClassicalControlledGate, ControlledGate, Expose, Measure, OperationContainer,
    QGather, QRecv, QScatter, QSend, Unexpose,
)


def sends(op):
    """Tell whether an operation is the sending half of a transfer.

    The operations on classical bits are recognised by name, because netQMPI 0.4.0 does not
    have them: they come from a prototype.

    Args:
        op (netqmpi.sdk.operations.Operation): Operation.

    Returns:
        bool: True for ``QSend`` and ``SendBits``.
    """
    return type(op).__name__ in ("QSend", "SendBits")


def moves_bits(op):
    """Tell whether an operation sends or receives classical bits.

    Args:
        op (netqmpi.sdk.operations.Operation): Operation.

    Returns:
        bool: True for ``SendBits`` and ``RecvBits``.
    """
    return type(op).__name__ in ("SendBits", "RecvBits")


@dataclass(eq=False)
class Event:
    """Something drawn in a column: a local operation or a communication between ranks.

    Attributes:
        kind (str): ``"local"``, ``"transfer"`` (a qubit), ``"bits"`` (classical bits),
            ``"expose"`` or ``"unexpose"``.
        ops (dict[int, netqmpi.sdk.operations.Operation]): Operation of each rank involved.
        label (str): Name of the collective the transfer belongs to, or an empty string.
        problem (str): Why the communication could not take place, or an empty string.
        column (int): Assigned column.
        rows (dict[int, list[int]]): Wires used in each rank. Classical bits have no wire:
            they are drawn on that of the qubit they come from or act on.
    """

    kind: str
    ops: dict
    label: str = ""
    problem: str = ""
    column: int = -1
    rows: dict = field(default_factory=dict)

    @property
    def direction(self):
        """tuple[list[int], list[int]]: Ranks that give and ranks that receive.

        In an ``expose``, they give and receive a qubit. In an
        ``unexpose``, the receivers return a classical bit to the owner of the qubit, which
        uses it to correct its phase. A local operation has no direction.
        """
        if self.kind == "local":
            return [], []
        rank, op = next(iter(self.ops.items()))
        if self.kind in ("transfer", "bits"):
            return ([rank], [op.dest_rank]) if sends(op) else ([op.src_rank], [rank])
        ends = [op.root], list(op.receivers)
        return ends if self.kind == "expose" else ends[::-1]

    def describe(self):
        """Describe a communication in a few characters.

        Returns:
            str: Its name and direction, such as ``"expose 0→1,2"``. It is empty if the
            operation is local.
        """
        if self.kind == "local":
            return ""
        name = self.label or {"transfer": "qsend", "bits": "send_bits"}.get(self.kind, self.kind)
        ends = [",".join(map(str, r)) if len(r) < 5 else f"{len(r)} ranks" for r in self.direction]
        return f"{name} {ends[0]}→{ends[1]}"


@dataclass
class Layout:
    """Position of all the elements of a drawing.

    Attributes:
        program (netqmpivis.tracer.Program): Program to draw.
        events (list[Event]): Events, ordered by column.
        wires (dict[tuple[int, int], int]): Row of each wire, given by rank and index. As in
            netQMPI, indices from the number of data qubits on are communication qubits.
        columns (int): Number of columns.
    """

    program: object
    events: list
    wires: dict
    columns: int

    @property
    def problems(self):
        """list[str]: Errors of the program and of its communications, without repetitions."""
        return list(dict.fromkeys([*self.program.problems, *(e.problem for e in self.events if e.problem)]))


def _walk(container, label=""):
    """Go through the operations of a circuit, remembering the collective they come from.

    Args:
        container (netqmpi.sdk.operations.OperationContainer): Operations.
        label (str): Collective that contains them.

    Yields:
        tuple[netqmpi.sdk.operations.Operation, str]: Operation and name of its collective.
    """
    for op in container.children:
        if isinstance(op, OperationContainer):
            inner = {QScatter: "qscatter", QGather: "qgather"}.get(type(op), label)
            yield from _walk(op, inner)
        else:
            yield op, label


def _wires_of(op, rank, circuit):
    """List the wires that an operation uses in a rank.

    Args:
        op (netqmpi.sdk.operations.Operation): Operation.
        rank (int): Rank that makes it.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit of the rank.

    Returns:
        list[int]: Indices of the wires, without repetitions.
    """
    if isinstance(op, (Expose, Unexpose)):
        # The root lends a data qubit; the others receive it on a communication qubit
        return [op.data_qubit if rank == op.root else circuit.num_qubits + op.comm_slot]
    if isinstance(op, ControlledGate):
        wires = [*op.controls, *(q for gate in op.targets for q in gate.qubits)]
    elif isinstance(op, ClassicalControlledGate):
        wires = [q for gate in op.targets for q in gate.qubits]
    elif moves_bits(op):
        wires = []      # chosen later, by _place_bits
    elif isinstance(op, Barrier) and not op.qubits:
        wires = range(circuit.num_qubits)
    else:
        wires = op.qubits
    return list(dict.fromkeys(wires))


def _clbits_of(op):
    """List the classical bits of the program that an operation writes or reads.

    Args:
        op (netqmpi.sdk.operations.Operation): Operation.

    Returns:
        list[int]: Indices of the bits.
    """
    if isinstance(op, Measure):
        return [op.cbit]
    return list(op.cbits) if isinstance(op, ClassicalControlledGate) or moves_bits(op) else []


def _place_bits(events, rank):
    """Choose the wires where the transfers of classical bits of a rank are drawn.

    A bit is sent from the qubit whose measurement gave it, and received on the qubit of
    the first gate that depends on it. If there is none, the first qubit is used.

    Args:
        events (list[Event]): Events of the rank, in program order. They are modified.
        rank (int): Rank.
    """
    holder = {}     # qubit that gave its value to each bit
    for i, event in enumerate(events):
        op = event.ops[rank]
        if isinstance(op, Measure):
            holder[op.cbit] = op.qubit
        elif moves_bits(op):
            if sends(op):
                wire = holder.get(op.cbits[0], 0)
            else:
                later = (e.ops[rank] for e in events[i + 1:])
                wire = next((o.targets[0].qubits[0] for o in later
                             if isinstance(o, ClassicalControlledGate) and set(o.cbits) & set(op.cbits)), 0)
                holder.update(dict.fromkeys(op.cbits, wire))
            event.rows[rank] = [wire]


def _build_events(program):
    """Turn the operations of all the ranks into events, joining the communications.

    Args:
        program (netqmpivis.tracer.Program): Program to draw.

    Returns:
        dict[int, list[Event]]: Events of each rank, in program order. A communication is
        the same object in all the ranks that take part in it.
    """
    joint, sequences = {}, {}
    for rank, circuit in program.circuits.items():
        sequences[rank] = []
        for op, label in _walk(circuit.ops):
            if isinstance(op, (QSend, QRecv)):
                kind, tag = "transfer", op.tag
            elif moves_bits(op):
                kind, tag = "bits", op.tag
            elif isinstance(op, (Expose, Unexpose)):
                kind, tag = type(op).__name__.lower(), op.tag
            else:
                kind, tag = "local", None
            event = Event(kind, {}) if kind == "local" else joint.setdefault((kind, tag), Event(kind, {}))
            event.ops[rank] = op
            event.label = event.label or label
            event.rows[rank] = _wires_of(op, rank, circuit)
            sequences[rank].append(event)
        _place_bits(sequences[rank], rank)
    for event in joint.values():
        event.problem = _missing(event)
    _check_order(sequences)
    return sequences


def _missing(event):
    """Explain which ranks do not take part in a communication when they should.

    Args:
        event (Event): Communication.

    Returns:
        str: The explanation, or an empty string if nobody is missing.
    """
    rank, op = next(iter(event.ops.items()))
    if event.kind not in ("transfer", "bits"):
        absent = [r for r in op.ranks if r not in event.ops]
        names = ", ".join(map(str, absent))
        return f"{event.kind} from rank {op.root}: rank {names} does not call it" if absent else ""
    if event.kind == "bits":
        (source,), (dest,) = event.direction
        if len(event.ops) == 2:
            sent, expected = len(event.ops[source].cbits), len(event.ops[dest].cbits)
            return "" if sent == expected else f"rank {source} sends {sent} bit(s) to rank {dest}, which expects {expected}"
        if sends(op):
            return f"rank {source} sends classical bits to rank {dest}, which does not receive them"
        return f"rank {dest} waits for classical bits from rank {source}, which does not send them"
    if len(event.ops) == 2:
        return ""
    if isinstance(op, QSend):
        return f"rank {rank} sends qubit {op.qubits[0]} to rank {op.dest_rank}, which does not receive it"
    return f"rank {rank} waits for a qubit from rank {op.src_rank}, which does not send it"


def _check_order(sequences):
    """Mark the transfers of bits that two ranks make in a different order.

    The corrections of ``qsend``, ``expose`` and ``unexpose`` travel in the same queue as
    the bits of the program, so each rank could read those meant for another call.

    Args:
        sequences (dict[int, list[Event]]): Events of each rank. They are modified.
    """
    def exchanges(rank, source, dest):
        """List the communications of a rank in which a given pair exchanges bits.

        Args:
            rank (int): Rank whose calls are listed.
            source (int): Rank that gives.
            dest (int): Rank that receives.

        Returns:
            list[Event]: Complete communications, in the order of the rank.
        """
        return [e for e in sequences.get(rank, ()) if not e.problem and e.kind != "local"
                and source in e.direction[0] and dest in e.direction[1]]

    pairs = {(e.direction[0][0], e.direction[1][0]) for events in sequences.values() for e in events if e.kind == "bits"}
    for source, dest in sorted(pairs):
        for given, taken in zip(exchanges(source, source, dest), exchanges(dest, source, dest)):
            if given is not taken:
                wrong = given if given.kind == "bits" else taken
                if wrong.kind == "bits":
                    wrong.problem = f"ranks {source} and {dest} do not communicate in the same order: bits would be mixed up"
                break


def _dependencies(sequences):
    """Find which events must come before each one.

    Two events of a rank are ordered if they share a qubit or a classical bit.

    Args:
        sequences (dict[int, list[Event]]): Events of each rank.

    Returns:
        dict[Event, set[Event]]: Events that precede each event.
    """
    before = {}
    for rank, events in sequences.items():
        last = {}
        for event in events:
            needs = before.setdefault(event, set())
            wires = [] if event.kind == "bits" else event.rows[rank]    # bits do not use the qubit
            resources = [("q", w) for w in wires] + [("c", b) for b in _clbits_of(event.ops[rank])]
            for resource in resources:
                if last.get(resource) not in (None, event):
                    needs.add(last[resource])
                last[resource] = event
    return before


def _order(sequences):
    """Sort the events so that each one follows those it depends on.

    If some communications wait for each other, they could never take place. To draw them
    anyway, one of them is separated into its halves, marked as a problem.

    Args:
        sequences (dict[int, list[Event]]): Events of each rank. It is modified if a
            communication has to be separated.

    Returns:
        tuple[list[Event], dict[Event, set[Event]]]: Sorted events and their dependencies.
    """
    while True:
        before = _dependencies(sequences)
        # Among the events that are ready, take first those that are earlier in their rank
        priority = {}
        for rank, events in sequences.items():
            for i, event in enumerate(events):
                priority[event] = max(priority.get(event, (0, 0)), (i, rank))
        waiting = {event: set(needs) for event, needs in before.items()}
        after = {}
        for event, needs in before.items():
            for other in needs:
                after.setdefault(other, []).append(event)
        ready = [(priority[e], id(e), e) for e, needs in waiting.items() if not needs]
        heapq.heapify(ready)
        done = []
        while ready:
            _, _, event = heapq.heappop(ready)
            done.append(event)
            for other in after.get(event, ()):
                waiting[other].discard(event)
                if not waiting[other]:
                    heapq.heappush(ready, (priority[other], id(other), other))
        if len(done) == len(before):
            return done, before
        finished = set(done)
        stuck = min((e for e in before if e not in finished and len(e.ops) > 1), key=priority.get)
        reason = f"ranks {', '.join(map(str, sorted(stuck.ops)))} wait for each other: deadlock"
        for rank in stuck.ops:
            half = Event(stuck.kind, {rank: stuck.ops[rank]}, stuck.label, reason, rows={rank: stuck.rows[rank]})
            sequences[rank] = [half if e is stuck else e for e in sequences[rank]]


def arrange(program):
    """Compute the position of everything that has to be drawn.

    Args:
        program (netqmpivis.tracer.Program): Program to draw.

    Returns:
        Layout: The positions.
    """
    sequences = _build_events(program)
    wires, row = {}, 0
    for rank in sorted(program.circuits):
        circuit = program.circuits[rank]
        # Only the communication qubits that the program can address are shown
        used = {w for event in sequences[rank] for w in event.rows[rank]}
        extra = sorted(w for w in used if w >= circuit.num_qubits)
        for wire in [*range(circuit.num_qubits), *extra]:
            wires[rank, wire] = row
            row += 1

    events, before = _order(sequences)
    free = [0] * row        # first free column of each row
    for event in events:
        rows = [wires[rank, w] for rank, used in event.rows.items() for w in used]
        span = range(min(rows), max(rows) + 1) if rows else range(0)
        event.column = max([free[r] for r in span] + [e.column + 1 for e in before[event]], default=0)
        for r in span:
            free[r] = event.column + 1
    events.sort(key=lambda e: e.column)
    return Layout(program, events, wires, max([e.column + 1 for e in events], default=0))
