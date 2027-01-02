"""Operator whose phases are estimated, its eigenvectors and the theory of the estimation.

The operator adds 1 to a register of s qubits, modulo N = 2^s: ``U|y> = |y + 1 mod N>``. It has N
eigenvectors, which are the Fourier states::

    |psi_k> = (|0> + w |1> + w^2 |2> + ...) / sqrt(N)    with w = exp(-2 pi i k / N)

and the eigenvalue of each one is exp(2 pi i k / N): its phase is k / N. The state ``|0>`` is the sum
of all of them with the same weight, so it is a superposition of all the eigenvectors.

The functions that write gates only need a circuit with the methods of netQMPI, and this module
only uses the standard library, so it can be used and tested anywhere.
"""
import math


def fourier(circuit, qubits, inverse=False):
    """Apply the quantum Fourier transform, without the final swap of the qubits.

    It turns the eigenvector k of the operator into the number k, with its bits in reverse order.

    Args:
        circuit (netqmpi.sdk.circuit.Circuit): Circuit.
        qubits (list[int]): Qubits of the register, from the least significant one.
        inverse (bool): Apply the inverse instead, which turns numbers into eigenvectors.
    """
    for i in range(len(qubits)) if inverse else reversed(range(len(qubits))):
        if not inverse:
            circuit.h(qubits[i])
        for j in range(i):
            circuit.cp(qubits[j], qubits[i], (-1 if inverse else 1) * math.pi / 2 ** (i - j))
        if inverse:
            circuit.h(qubits[i])


def controlled_add(circuit, control, qubits, amount):
    """Add a number to the register if the control qubit is 1, with Draper's adder.

    Adding 2^j is the same as applying the operator 2^j times, but it costs as much as applying it once.

    Args:
        circuit (netqmpi.sdk.circuit.Circuit): Circuit.
        control (int): Control qubit.
        qubits (list[int]): Qubits of the register, from the least significant one.
        amount (int): Number to add.
    """
    turns = [amount % 2 ** (q + 1) / 2 ** (q + 1) for q in range(len(qubits))]
    if not any(turns):
        return                      # a multiple of N: nothing changes
    fourier(circuit, qubits)
    for qubit, turn in zip(qubits, turns):
        if turn:
            circuit.cp(control, qubit, 2 * math.pi * turn)
    fourier(circuit, qubits, inverse=True)


def prepare_eigenvector(circuit, qubits, k):
    """Prepare an eigenvector of the operator in a register that is in ``|0>``.

    Args:
        circuit (netqmpi.sdk.circuit.Circuit): Circuit.
        qubits (list[int]): Qubits of the register, from the least significant one.
        k (int): Number of the eigenvector, from 0 to N - 1. Its phase is k / N.
    """
    for i, qubit in enumerate(reversed(qubits)):
        if k >> i & 1:
            circuit.x(qubit)
    fourier(circuit, qubits, inverse=True)


def outcome_probability(k, outcome, size, bits):
    """Compute the probability of an outcome of the phase estimation of an eigenvector.

    Args:
        k (int): Number of the eigenvector.
        outcome (int): Outcome, an integer. The phase estimated is ``outcome / 2**bits``.
        size (int): Qubits of the register.
        bits (int): Bits of the estimation.

    Returns:
        float: Probability. If the phase can be written with those bits, it is 0 or 1.
    """
    total = 2 ** bits
    difference = (k * total - outcome * 2 ** size) % (total * 2 ** size)       # exact, as an integer
    if difference == 0:
        return 1.0
    angle = math.pi * difference / (total * 2 ** size)
    return (math.sin(total * angle) / (total * math.sin(angle))) ** 2


def joint_distribution(weights, size, bits, smallest=1e-12):
    """Compute the probability of each outcome together with the eigenvector left in the register.

    Args:
        weights (dict[int, float]): Probability of each eigenvector in the initial state.
        size (int): Qubits of the register.
        bits (int): Bits of the estimation.
        smallest (float): Cases less likely than this are ignored.

    Returns:
        dict[tuple[int, int], float]: Probability of each outcome and eigenvector.
    """
    joint = {(outcome, k): weight * outcome_probability(k, outcome, size, bits)
             for k, weight in weights.items() for outcome in range(2 ** bits)}
    return {case: p for case, p in joint.items() if p > smallest}
