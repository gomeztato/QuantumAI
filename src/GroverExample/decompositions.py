"""Z gates with any number of controls, written with different sets of gates.

The gate changes the sign of the state in which all its *m* qubits are 1, so its phase is pi times
the product of the bits. That product is a sum of parities. For 3 bits::

    4 abc = a + b + c - (a xor b) - (a xor c) - (b xor c) + (a xor b xor c)

Each parity is obtained in one of the qubits with gates of 2 qubits, and its phase is added with an
RZ gate. Going through the parities in the order of a Gray code, each one only takes one more gate:
2^m - 2 in total, or 6 for 3 qubits. It is exact, up to a global phase, and does not need more
qubits. As the number of gates grows exponentially, it is only suitable for a few qubits.
"""
import math

#: Sets of gates, by the only gate with several qubits that each one uses.
GATE_SETS = ("mcz", "cz", "cx")


def mcz(circuit, qubits, gates="mcz", condition=None):
    """Apply a Z gate controlled by any number of qubits.

    Args:
        circuit (netqmpi.sdk.circuit.Circuit): Circuit.
        qubits (Iterable[int]): Qubits. All of them play the same role.
        gates (str): One of :data:`GATE_SETS`: ``"mcz"`` applies the gate directly, ``"cz"`` only
            uses CZ gates and gates of 1 qubit, and ``"cx"``, CX gates and gates of 1 qubit.
        condition (int | None): Classical bit that must be 1 to apply it. If it is 0, none of
            the gates is applied.

    Raises:
        ValueError: If the set of gates is unknown.
    """
    if gates not in GATE_SETS:
        raise ValueError(f"unknown set of gates: {gates}. Use one of: {', '.join(GATE_SETS)}")
    qubits = list(qubits)

    def on():
        """Get the object that applies the next gate.

        Returns:
            object: The circuit, or its conditional gates.
        """
        return circuit if condition is None else circuit.c_if([condition])

    if gates == "mcz":
        on().mcz(qubits)
    elif len(qubits) == 1:
        on().z(qubits[0])
    elif len(qubits) == 2 and gates == "cz":
        on().cz(*qubits)
    elif len(qubits) == 2:
        on().h(qubits[1])
        on().cx(*qubits)
        on().h(qubits[1])
    else:
        _with_parities(on, qubits, gates)


def _cx(on, control, target, gates):
    """Apply a CX gate, or its equivalent with a CZ gate.

    Args:
        on (Callable): Gets the object that applies the next gate.
        control (int): Control qubit.
        target (int): Target qubit.
        gates (str): ``"cz"`` or ``"cx"``.
    """
    if gates == "cx":
        on().cx(control, target)
    else:
        on().h(target)
        on().cz(control, target)
        on().h(target)


def _with_parities(on, qubits, gates):
    """Apply the gate as a sum of parities.

    Args:
        on (Callable): Gets the object that applies the next gate.
        qubits (list[int]): Qubits.
        gates (str): ``"cz"`` or ``"cx"``.
    """
    angle = math.pi / 2 ** (len(qubits) - 1)
    for last, target in enumerate(qubits):
        # Parities of this qubit with each subset of the previous ones
        subset = 0
        on().rz(angle, target)
        for step in range(1, 2 ** last):
            change = (step & -step).bit_length() - 1        # in a Gray code, only one element changes
            subset ^= 1 << change
            _cx(on, qubits[change], target, gates)
            on().rz(-angle if subset.bit_count() % 2 else angle, target)
        if last:
            _cx(on, qubits[last - 1], target, gates)        # the subset left is the last element
