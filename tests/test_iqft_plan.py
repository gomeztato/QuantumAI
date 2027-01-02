"""Tests of the plan of the distributed inverse Fourier transform, which do not need any QPU."""
import cmath
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "IQFTExample"))
import iqft_plan as plan  # noqa: E402

INF = math.inf


def transform(state, nodes, qubits, t, pruning):
    """Apply the distributed transform to a state vector, gate by gate and in the order of the program.

    Args:
        state (list[complex]): Amplitudes. It is not changed.
        nodes (int): Number of nodes.
        qubits (int): Qubits of each node.
        t (float): Threshold.
        pruning (str): One of ``iqft_plan.PRUNINGS``.

    Returns:
        list[complex]: Amplitudes of the output.
    """
    def rotate(control, target, k):
        """Apply a controlled rotation.

        Args:
            control (int): Control qubit.
            target (int): Target qubit.
            k (int): Distance between them, which gives the angle.
        """
        for s in range(len(state)):
            if s >> control & 1 and s >> target & 1:
                state[s] *= cmath.exp(-1j * math.pi / 2 ** k)

    state = list(state)
    for node in range(nodes):
        first = node * qubits
        for target in range(qubits):
            for control, k in plan.local_rotations(qubits, target, t, pruning):
                rotate(first + control, first + target, k)
            bit = 1 << first + target
            for s in range(len(state)):
                if not s & bit:
                    a, b = state[s], state[s | bit]
                    state[s], state[s | bit] = (a + b) / math.sqrt(2), (a - b) / math.sqrt(2)
        for other in range(node + 1, nodes):
            for control, pairs in plan.remote_rotations(qubits, other - node, t, pruning).items():
                for target, k in pairs:
                    rotate(first + control, other * qubits + target, k)
    return state


def reverse(value, total):
    """Reverse the bits of a number.

    Args:
        value (float): Number encoded in the input.
        total (int): Number of bits.

    Returns:
        int: The number with its bits in reverse order.
    """
    return int(f"{value:0{total}b}"[::-1], 2)


@pytest.mark.parametrize("nodes, qubits", [(1, 4), (2, 2), (3, 2), (2, 3), (5, 1)])
def test_exact_transform_is_the_inverse_fourier_matrix(nodes, qubits):
    """Without pruning, each input gives its column of the matrix, with the qubits of the input reversed.

    Args:
        nodes (int): Number of nodes.
        qubits (int): Qubits of each node.
    """
    total = nodes * qubits
    size = 2 ** total
    for y in range(size):
        out = transform([float(s == reverse(y, total)) for s in range(size)], nodes, qubits, INF, "block")
        for x in range(size):
            assert out[x] == pytest.approx(cmath.exp(-2j * math.pi * x * y / size) / math.sqrt(size), abs=1e-9)


@pytest.mark.parametrize("pruning", plan.PRUNINGS)
@pytest.mark.parametrize("t", [1, 2, 3, INF])
@pytest.mark.parametrize("value", [0, 27, 63, 20.3])
def test_theory_of_fourier_inputs(pruning, t, value):
    """The distribution of the outcomes is that of the simulation.

    Args:
        pruning (str): Way of removing rotations.
        t (float): Threshold.
        value (float): Number encoded in the input.
    """
    state = [1.0]
    for phase in plan.fourier_phases(value, 6):
        state = [a / math.sqrt(2) for a in state] + [a * cmath.exp(1j * phase) / math.sqrt(2) for a in state]
    out = transform(state, 3, 2, t, pruning)
    theory = plan.outcome_distribution(value, 6, plan.removed_rotations(3, 2, t, pruning))
    for x in range(64):
        assert abs(out[x]) ** 2 == pytest.approx(theory.get(x, 0), abs=1e-6)


@pytest.mark.parametrize("pruning", plan.PRUNINGS)
@pytest.mark.parametrize("t", [1, 2, 3, INF])
@pytest.mark.parametrize("value", [0, 27, 63])
def test_theory_of_basis_inputs(pruning, t, value):
    """The fidelity with the exact output is that of the simulation.

    Args:
        pruning (str): Way of removing rotations.
        t (float): Threshold.
        value (float): Number encoded in the input.
    """
    start = [float(s == value) for s in range(64)]
    exact, pruned = (transform(start, 3, 2, limit, pruning) for limit in (INF, t))
    overlap = sum(a.conjugate() * b for a, b in zip(exact, pruned))
    assert abs(overlap) ** 2 == pytest.approx(plan.basis_fidelity(value, 6, plan.removed_rotations(3, 2, t, pruning)))


@pytest.mark.parametrize("pruning", plan.PRUNINGS)
@pytest.mark.parametrize("t", range(1, 8))
def test_fidelity_is_within_the_bound(pruning, t):
    """Theorem 1 holds for the worst number, which has all its bits at 1.

    Args:
        pruning (str): Way of removing rotations.
        t (float): Threshold.
    """
    removed = plan.removed_rotations(4, 3, t, pruning)
    assert plan.basis_fidelity(2 ** 12 - 1, 12, removed) >= plan.fidelity_bound(12, t) - 1e-12


def test_example_of_the_paper():
    """Section 3.2.1: 4 qubits per node and a tolerance of 1e-5 need the 5 closest nodes."""
    assert plan.threshold(1e-5) == 17
    assert plan.horizon(4, 17) == 5
    assert plan.threshold(0) == plan.horizon(4, INF) == INF


@pytest.mark.parametrize("t, row, cells", [
    (INF, 19, [18, 27, 36, 45, 54, 63, 72, 81, 90]), (7, 2, [1, 2, 2, 3, 3, 4, 4, 4, 4]),
    (7, 4, [3, 4, 5, 5, 5, 5, 5, 5, 5]), (7, 19, [6, 6, 6, 7, 7, 7, 7, 7, 7]), (3, 19, [3, 3, 3, 3, 3, 3, 3, 3, 3])])
def test_bell_pairs_of_figure_12(t, row, cells):
    """Bell pairs per node with 2 to 10 qubits per node, which are those of pruning by qubit.

    Args:
        t (float): Threshold.
        row (int): Number of nodes, one row of the figure.
        cells (list[int]): Numbers in the figure.
    """
    pairs = [plan.cost(row, q, t, "qubit")[0] / row for q in range(2, 11)]
    assert [math.floor(x + .5) for x in pairs] == cells


def test_block_pruning_is_linear_in_the_nodes():
    """Corollary 1: each new node adds the same number of Bell pairs."""
    pairs = [plan.cost(p, 4, 7)[0] for p in range(2, 12)]
    assert {b - a for a, b in zip(pairs, pairs[1:])} == {8}
    assert plan.cost(10, 4, INF)[0] == 4 * 45
