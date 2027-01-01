"""Tests of the gates of GroverExample, with a small simulator that does not need any library."""
import cmath
import importlib.util
import math
from pathlib import Path

import pytest

_PATH = Path(__file__).parent.parent / "src" / "GroverExample" / "decompositions.py"
_SPEC = importlib.util.spec_from_file_location("decompositions", _PATH)
decompositions = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(decompositions)


class FakeCircuit:
    """Circuit that applies each gate to a state, and notes down its name.

    Args:
        state (list[complex]): Initial state.
        bit (int): Value of the classical bits.

    Attributes:
        state (list[complex]): State.
        names (list[str]): Gates applied.
    """

    def __init__(self, state, bit=1):
        self.state, self.names, self._bit, self._active = list(state), [], bit, True

    def c_if(self, cbits):
        """Make the next gate conditional.

        Args:
            cbits (list[int]): Classical bits.

        Returns:
            FakeCircuit: This circuit.
        """
        self._active = bool(self._bit)
        return self

    def _phase(self, name, phase):
        """Apply a diagonal gate.

        Args:
            name (str): Name.
            phase (Callable): Gets the phase of each basis state.
        """
        if self._active:
            self.names.append(name)
            self.state = [a * cmath.exp(1j * phase(i)) for i, a in enumerate(self.state)]
        self._active = True

    def z(self, q):
        """Apply a Z gate.

        Args:
            q (int): Qubit.
        """
        self._phase("z", lambda i: math.pi * (i >> q & 1))

    def rz(self, theta, q):
        """Apply an RZ gate.

        Args:
            theta (float): Angle.
            q (int): Qubit.
        """
        self._phase("rz", lambda i: theta * ((i >> q & 1) - .5))

    def cz(self, a, b):
        """Apply a CZ gate.

        Args:
            a (int): Qubit.
            b (int): Qubit.
        """
        self._phase("cz", lambda i: math.pi * (i >> a & i >> b & 1))

    def h(self, q):
        """Apply an H gate.

        Args:
            q (int): Qubit.
        """
        if self._active:
            self.names.append("h")
            m = 1 << q
            self.state = [(self.state[i & ~m] + (-1) ** (i >> q & 1) * self.state[i | m]) / math.sqrt(2)
                          for i in range(len(self.state))]
        self._active = True

    def cx(self, control, target):
        """Apply a CX gate.

        Args:
            control (int): Control qubit.
            target (int): Target qubit.
        """
        if self._active:
            self.names.append("cx")
            self.state = [self.state[i ^ (i >> control & 1) << target] for i in range(len(self.state))]
        self._active = True


def random_state(qubits):
    """Create a state with different amplitudes and phases, always the same.

    Args:
        qubits (int): Number of qubits.

    Returns:
        list[complex]: Normalised state.
    """
    state = [cmath.rect(1 + math.sin(7 * i + 1) / 2, 3 * i * i + .4 * i) for i in range(2 ** qubits)]
    norm = math.sqrt(sum(abs(a) ** 2 for a in state))
    return [a / norm for a in state]


@pytest.mark.parametrize("gates", ["cz", "cx"])
@pytest.mark.parametrize("size", [1, 2, 3, 4, 5, 6])
@pytest.mark.parametrize("condition", [None, 0])
def test_same_as_mcz(gates, size, condition):
    """The gate is exact, up to a global phase, and only uses the gates allowed.

    Args:
        gates (str): Set of gates.
        size (int): Number of qubits.
        condition (int | None): Classical bit, which is 1.
    """
    qubits = list(range(size))[::-1]
    before = random_state(size)
    circuit = FakeCircuit(before)
    decompositions.mcz(circuit, qubits, gates, condition)
    expected = before[:-1] + [-before[-1]]
    assert abs(sum(a.conjugate() * b for a, b in zip(expected, circuit.state))) == pytest.approx(1, abs=1e-12)
    assert set(circuit.names) <= {gates, "h", "rz", "z"}
    assert circuit.names.count(gates) == {1: 0, 2: 1}.get(size, 2 ** size - 2)


@pytest.mark.parametrize("gates", ["cz", "cx"])
@pytest.mark.parametrize("size", [1, 2, 3, 4])
def test_nothing_is_applied_if_the_bit_is_zero(gates, size):
    """With a condition, every gate depends on it.

    Args:
        gates (str): Set of gates.
        size (int): Number of qubits.
    """
    circuit = FakeCircuit(random_state(size), bit=0)
    decompositions.mcz(circuit, range(size), gates, condition=0)
    assert circuit.names == []


def test_unknown_gates():
    """Other sets of gates are refused."""
    with pytest.raises(ValueError, match="ccx"):
        decompositions.mcz(FakeCircuit([1]), [0], "ccx")
