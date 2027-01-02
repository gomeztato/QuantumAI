"""Rotations, communication and theory of the distributed inverse quantum Fourier transform.

It follows F. J. Cardama, J. Vazquez-Perez, T. F. Pena and A. Gomez, "Communication-Efficient
Distributed Inverse Quantum Fourier Transform", https://arxiv.org/abs/2605.10710

The register has n = P Q qubits, in P nodes of Q qubits. Qubit q of node p is the qubit p Q + q of
the register, and qubit 0 is the least significant one. Each qubit i receives a phase rotation of
-pi / 2^k from every previous qubit i - k, and then a Hadamard gate.

This module only needs the standard library, so that it can be used and tested anywhere.
"""
import math

#: Ways of removing rotations. ``block``: all those between two nodes, or none, as in section 3.2 of
#: the paper. ``qubit``: all those between a control qubit and a node, or none, which gives the Bell
#: pairs of figure 12. ``gate``: one by one, also inside each node, as in the usual approximate transform.
PRUNINGS = ("block", "qubit", "gate")


def threshold(epsilon):
    """Compute the largest distance between qubits whose rotation is needed (equation 16).

    Args:
        epsilon (float): Tolerance, as a fraction of pi, between 0 and 1. With 0, nothing is removed.

    Returns:
        float: The threshold t, an integer of at least 1, or infinity.
    """
    return max(1, math.ceil(-math.log2(epsilon))) if epsilon else math.inf


def horizon(qubits, t):
    """Compute the largest distance between nodes that communicate (equation 21).

    Args:
        qubits (int): Qubits of each node.
        t (float): Threshold.

    Returns:
        float: The communication horizon, or infinity.
    """
    return math.inf if math.isinf(t) else (t - 1) // qubits + 1


def remote_rotations(qubits, distance, t, pruning="block"):
    """List the rotations between two nodes.

    Args:
        qubits (int): Qubits of each node.
        distance (int): Distance between the nodes. The control is in the lower one.
        t (float): Threshold.
        pruning (str): One of :data:`PRUNINGS`.

    Returns:
        dict[int, list[tuple[int, int]]]: For each control qubit that is needed, which costs a Bell
        pair, its target qubits and the distance k of each rotation.
    """
    plan = {}
    for control in range(qubits):
        pairs = [(target, qubits * distance + target - control) for target in range(qubits)]
        if pruning == "block":
            needed = distance <= horizon(qubits, t)
        else:                       # the first target is the closest one
            needed = pairs[0][1] <= t
        if pruning == "gate":
            pairs = [(target, k) for target, k in pairs if k <= t]
        if needed:
            plan[control] = pairs
    return plan


def local_rotations(qubits, target, t, pruning="block"):
    """List the rotations of a qubit that are controlled by others of its node.

    Args:
        qubits (int): Qubits of each node.
        target (int): Target qubit, inside its node.
        t (float): Threshold.
        pruning (str): One of :data:`PRUNINGS`. Only ``gate`` changes the local part.

    Returns:
        list[tuple[int, int]]: Control qubits and distance k of each rotation.
    """
    return [(control, target - control) for control in range(target) if pruning != "gate" or target - control <= t]


def removed_rotations(nodes, qubits, t, pruning="block"):
    """List the rotations of the exact transform that are not applied.

    Args:
        nodes (int): Number of nodes.
        qubits (int): Qubits of each node.
        t (float): Threshold.
        pruning (str): One of :data:`PRUNINGS`.

    Returns:
        list[tuple[int, int]]: Control and target qubits, numbered in the whole register.
    """
    kept = set()
    for node in range(nodes):
        first = node * qubits
        for target in range(qubits):
            kept |= {(first + control, first + target) for control, _ in local_rotations(qubits, target, t, pruning)}
        for other in range(node):
            for control, pairs in remote_rotations(qubits, node - other, t, pruning).items():
                kept |= {(other * qubits + control, first + target) for target, _ in pairs}
    total = nodes * qubits
    return [(i, j) for j in range(total) for i in range(j) if (i, j) not in kept]


def cost(nodes, qubits, t, pruning="block"):
    """Count the resources of the distributed transform.

    Args:
        nodes (int): Number of nodes.
        qubits (int): Qubits of each node.
        t (float): Threshold.
        pruning (str): One of :data:`PRUNINGS`.

    Returns:
        tuple[int, int, int]: Bell pairs, rotations between nodes and rotations inside them.
    """
    pairs = remote = 0
    for distance in range(1, nodes):
        plan = remote_rotations(qubits, distance, t, pruning)
        pairs += (nodes - distance) * len(plan)
        remote += (nodes - distance) * sum(map(len, plan.values()))
    local = nodes * sum(len(local_rotations(qubits, q, t, pruning)) for q in range(qubits))
    return pairs, remote, local


def fourier_phases(value, total):
    """Compute the phases of the state that the transform turns into a number.

    It is the quantum Fourier transform of the number, without the final swap of the qubits: each
    qubit is in ``|0> + exp(i phase) |1>``, so it can be prepared without communication. If the number
    is not an integer, it is the state of a phase estimation whose result is not exact.

    Args:
        value (float): The number.
        total (int): Qubits of the register.

    Returns:
        list[float]: Phase of each qubit, in radians.
    """
    return [2 * math.pi * (value / 2 ** (i + 1) % 1) for i in range(total)]


def outcome_distribution(value, total, removed, smallest=1e-7):
    """Compute the exact probability of each outcome when the input is a Fourier state.

    Each qubit is measured right after its Hadamard gate, and until then it only receives phases
    that depend on the previous ones. Its probability is therefore that of a single qubit.

    Args:
        value (float): Number encoded in the input, as in :func:`fourier_phases`.
        total (int): Qubits of the register.
        removed (list[tuple[int, int]]): Rotations that are not applied.
        smallest (float): Outcomes less likely than this are ignored.

    Returns:
        dict[int, float]: Probability of each outcome.
    """
    phases, missing = fourier_phases(value, total), set(removed)
    found = {0: 1.0}
    for i in range(total):
        following = {}
        for outcome, probability in found.items():
            phase = phases[i] - sum(math.pi / 2 ** (i - j) for j in range(i) if outcome >> j & 1 and (j, i) not in missing)
            one = math.sin(phase / 2) ** 2
            for bit, p in ((0, 1 - one), (1, one)):
                if probability * p > smallest:
                    following[outcome | bit << i] = probability * p
        found = following
    return found


def basis_fidelity(value, total, removed):
    """Compute the fidelity of the output when the input is a state of the computational basis.

    The output should be a product state. Each rotation removed changes the phase of its control
    qubit if its target was 1.

    Args:
        value (int): Number whose bits are the input.
        total (int): Qubits of the register.
        removed (list[tuple[int, int]]): Rotations that are not applied.

    Returns:
        float: Fidelity with the output of the exact transform.
    """
    errors = [0.0] * total
    for control, target in removed:
        if value >> target & 1:
            errors[control] += math.pi / 2 ** (target - control)
    return math.prod(math.cos(e / 2) ** 2 for e in errors)


def fidelity_bound(total, t):
    """Compute the worst fidelity that theorem 1 allows for any number.

    Each qubit accumulates an error of phase of at most pi / 2^t.

    Args:
        total (int): Qubits of the register.
        t (float): Threshold.

    Returns:
        float: Lower bound of the fidelity.
    """
    return math.cos(math.pi / 2 ** (t + 1)) ** (2 * total)
