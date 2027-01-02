"""Tests of the operator of the phase estimation example, with a small simulator and without QPUs."""
import cmath
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "QPEExample"))
import adder  # noqa: E402


class StateVector:
    """Simulator with the methods of a netQMPI circuit that the operator uses.

    Args:
        qubits (int): Number of qubits.
        value (int): Initial state of the computational basis.

    Attributes:
        amplitudes (list[complex]): State. Qubit 0 is the least significant bit of the index.
    """

    def __init__(self, qubits, value=0):
        self.amplitudes = [complex(i == value) for i in range(2 ** qubits)]

    def x(self, qubit):
        """Apply an X gate.

        Args:
            qubit (int): Qubit.
        """
        self.amplitudes = [self.amplitudes[i ^ 1 << qubit] for i in range(len(self.amplitudes))]

    def h(self, qubit):
        """Apply a Hadamard gate.

        Args:
            qubit (int): Qubit.
        """
        a, bit = self.amplitudes, 1 << qubit
        self.amplitudes = [(a[i & ~bit] + (-1 if i & bit else 1) * a[i | bit]) / math.sqrt(2) for i in range(len(a))]

    def cp(self, control, target, theta):
        """Apply a controlled phase.

        Args:
            control (int): Control qubit.
            target (int): Target qubit.
            theta (float): Angle.
        """
        both = 1 << control | 1 << target
        self.amplitudes = [a * cmath.exp(1j * theta) if i & both == both else a for i, a in enumerate(self.amplitudes)]


@pytest.mark.parametrize("size", [1, 2, 3])
@pytest.mark.parametrize("amount", [1, 2, 4, 8])
def test_controlled_add(size, amount):
    """The register only changes if the control is 1.

    Args:
        size (int): Qubits of the register.
        amount (int): Number to add.
    """
    for control in (0, 1):
        for y in range(2 ** size):
            state = StateVector(size + 1, control << size | y)
            adder.controlled_add(state, size, list(range(size)), amount)
            expected = control << size | (y + control * amount) % 2 ** size
            assert state.amplitudes[expected] == pytest.approx(1)


@pytest.mark.parametrize("size, k", [(s, k) for s in (1, 2, 3) for k in range(2 ** s)])
def test_eigenvectors(size, k):
    """Each one is a Fourier state, and adding 1 multiplies it by its eigenvalue.

    Args:
        size (int): Qubits of the register.
        k (int): Number of the eigenvector.
    """
    n, state = 2 ** size, StateVector(size)
    adder.prepare_eigenvector(state, list(range(size)), k)
    for y in range(n):
        assert state.amplitudes[y] == pytest.approx(cmath.exp(-2j * math.pi * k * y / n) / math.sqrt(n))
        shifted = state.amplitudes[(y - 1) % n]         # amplitude of y after adding 1
        assert shifted == pytest.approx(cmath.exp(2j * math.pi * k / n) * state.amplitudes[y])
    adder.fourier(state, list(range(size)))
    assert abs(state.amplitudes[int(f"{k:0{size}b}"[::-1], 2)]) == pytest.approx(1)


@pytest.mark.parametrize("size", [1, 2, 3])
def test_zero_is_the_superposition_of_all_the_eigenvectors(size):
    """All the eigenvectors have the same weight and the same sign.

    Args:
        size (int): Qubits of the register.
    """
    state = StateVector(size)
    adder.fourier(state, list(range(size)))
    assert all(a == pytest.approx(2 ** (-size / 2)) for a in state.amplitudes)


@pytest.mark.parametrize("size, bits", [(3, 3), (2, 4), (3, 2), (4, 1)])
def test_probabilities(size, bits):
    """They are those of the definition and add up to 1.

    Args:
        size (int): Qubits of the register.
        bits (int): Bits of the estimation.
    """
    n, total = 2 ** size, 2 ** bits
    for k in range(n):
        for outcome in range(total):
            amplitude = sum(cmath.exp(2j * math.pi * t * (k / n - outcome / total)) for t in range(total)) / total
            assert adder.outcome_probability(k, outcome, size, bits) == pytest.approx(abs(amplitude) ** 2, abs=1e-12)
    joint = adder.joint_distribution({k: 1 / n for k in range(n)}, size, bits)
    assert sum(joint.values()) == pytest.approx(1)
    if bits >= size:
        assert all(outcome * n == k * total for outcome, k in joint)
