"""Distributed inverse quantum Fourier transform with a communication horizon, written with netQMPI.

It implements F. J. Cardama, J. Vazquez-Perez, T. F. Pena and A. Gomez, "Communication-Efficient
Distributed Inverse Quantum Fourier Transform", https://arxiv.org/abs/2605.10710

The qubits of the transform are shared out among several QPUs, the nodes. Each node receives the
rotations controlled by the previous nodes, from the most distant to the closest one, and then
applies a local inverse transform. Nodes further apart than the horizon do not communicate, as
their rotations are too small to matter. The program runs the transform with several tolerances
and compares the outcomes with the theory.

Arguments:

``-e``, ``--epsilon``
    Tolerances, separated by commas (default: 0,0.02,0.1). With 0, the transform is exact.
``-q``, ``--qubits``
    Qubits of the transform on each node (default: 4).
``-n``, ``--nodes``
    Nodes used (default: all the QPUs).
``-x``, ``--value``
    Number encoded in the input (default: the one with all its bits at 1, which is the most
    affected by pruning). With ``-i fourier`` it can have decimals.
``-i``, ``--input``
    ``fourier`` (default) starts from the Fourier transform of the number, as in the paper, so the
    outcome is the number. ``basis`` starts from the number itself, and the outcome is 0 after
    undoing the phases that the transform should give, which checks that they are right.
``-p``, ``--pruning``
    Which rotations are removed: ``block`` (default), ``qubit`` or ``gate``. See
    :data:`iqft_plan.PRUNINGS`.
``-o``, ``--output``
    Image with the results (default: ``iqft.png``).

The exit code is 0 if the outcomes agree with the theory, 1 if they do not and 2 if the QPUs are
too small.
"""
import argparse
import logging
import math
import sys
from collections import Counter

from netqmpi.sdk.operations import ControlledGate, Expose

import iqft_plan as plan

log = logging.getLogger("netqmpi_mpi.iqft")


def tolerances(text):
    """Read a command-line argument with several tolerances.

    Args:
        text (str): Numbers separated by commas.

    Returns:
        list[float]: The tolerances.

    Raises:
        argparse.ArgumentTypeError: If any of them is not between 0 and 1.
    """
    try:
        values = [float(v) for v in text.split(",")]
    except ValueError:
        values = []
    if not values or not all(0 <= v < 1 for v in values):
        raise argparse.ArgumentTypeError("numbers from 0 to 1 (not included), separated by commas, are needed")
    return values


def parse_args():
    """Read the arguments of the program.

    Returns:
        argparse.Namespace: ``epsilon``, ``qubits``, ``nodes``, ``value``, ``input``, ``pruning`` and ``output``.
    """
    parser = argparse.ArgumentParser(prog="prog_iqft.py", description="Distributed inverse quantum Fourier transform.")
    parser.add_argument("-e", "--epsilon", type=tolerances, default="0,0.02,0.1", help="tolerances, separated by commas")
    parser.add_argument("-q", "--qubits", type=int, default=4, help="qubits of the transform on each node")
    parser.add_argument("-n", "--nodes", type=int, default=0, help="nodes used, or 0 for all")
    parser.add_argument("-x", "--value", type=float, default=None, help="number encoded in the input")
    parser.add_argument("-i", "--input", choices=("fourier", "basis"), default="fourier", help="initial state")
    parser.add_argument("-p", "--pruning", choices=plan.PRUNINGS, default="block", help="rotations that are removed")
    parser.add_argument("-o", "--output", default="iqft.png", help="output image")
    args = parser.parse_args()
    if args.qubits < 1 or args.nodes < 0:
        parser.error("--qubits must be 1 or more, and --nodes 0 or more")
    if args.input == "basis" and args.value is not None and args.value != int(args.value):
        parser.error("--input basis needs an integer")
    return args


def distributed_iqft(comm, circuit, nodes, qubits, t, pruning="block"):
    """Apply the inverse Fourier transform to the data qubits of several ranks.

    All the ranks that take part must call this function. As is usual, the qubits are not swapped:
    the input has its qubits in reverse order with respect to the output.

    Args:
        comm (netqmpi.sdk.communicator.QMPICommunicator): Communicator of this rank.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit of this rank.
        nodes (int): Ranks that take part: 0, 1... The first one has the least significant qubits.
        qubits (int): Qubits of the transform on each rank.
        t (float): Threshold. Rotations between qubits further apart are not needed.
        pruning (str): One of :data:`iqft_plan.PRUNINGS`.
    """
    # Communication blocks, from the most distant node to the closest one. Each control qubit is
    # lent once, with a single Bell pair, for all its rotations in this node (telegate)
    for control_node in range(comm.rank):
        for control, pairs in plan.remote_rotations(qubits, comm.rank - control_node, t, pruning).items():
            proxy = comm.expose(circuit, None, [comm.rank], root=control_node)
            for target, k in pairs:
                circuit.cp(proxy, target, -math.pi / 2 ** k)
            comm.unexpose(circuit, [comm.rank], root=control_node)
    # Local block, an inverse transform of the qubits of this node
    for target in range(qubits):
        for control, k in plan.local_rotations(qubits, target, t, pruning):
            circuit.cp(control, target, -math.pi / 2 ** k)
        circuit.h(target)
    # Now these qubits can be controls for the following nodes
    for target_node in range(comm.rank + 1, nodes):
        for control in plan.remote_rotations(qubits, target_node - comm.rank, t, pruning):
            comm.expose(circuit, control, [target_node], root=comm.rank)
            comm.unexpose(circuit, [target_node], root=comm.rank)


def build_iqft(comm, circuit, args, nodes, value, t):
    """Write the part of the program that belongs to this rank: input, transform and measurement.

    Args:
        comm (netqmpi.sdk.communicator.QMPICommunicator): Communicator of this rank.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit of this rank.
        args (argparse.Namespace): Arguments of the program.
        nodes (int): Nodes used.
        value (float): Number encoded in the input.
        t (float): Threshold.
    """
    if comm.rank >= nodes:
        circuit.measure(0, 0)           # this QPU is not needed, but CUNQA does not accept empty circuits
        return
    first, total = comm.rank * args.qubits, nodes * args.qubits
    data = range(args.qubits)
    if args.input == "fourier":
        phases = plan.fourier_phases(value, total)
        for q in data:
            circuit.h(q)
            circuit.rz(phases[first + q], q)
    else:
        for q in data:
            if int(value) >> first + q & 1:
                circuit.x(q)
    distributed_iqft(comm, circuit, nodes, args.qubits, t, args.pruning)
    if args.input == "basis":
        # The exact output is a product state. Without errors, this turns it into |0...0>
        reverse = int(f"{int(value):0{total}b}"[::-1], 2)
        for q in data:
            circuit.rz(2 * math.pi * (reverse * 2 ** (first + q) % 2 ** total) / 2 ** total, q)
            circuit.h(q)
    for q in data:
        circuit.measure(q, q)


def count_operations(circuit):
    """Count the Bell pairs that a rank lends and the controlled rotations that it applies.

    Args:
        circuit (netqmpi.sdk.circuit.Circuit): Circuit.

    Returns:
        tuple[int, int]: Bell pairs and controlled rotations.
    """
    ops = list(circuit.ops.flatten())
    rank = circuit.comm.rank
    return (sum(isinstance(op, Expose) and op.ranks[0] == rank for op in ops), sum(isinstance(op, ControlledGate) for op in ops))


def check_infrastructure(comm, nodes, qubits):
    """Exit from all the processes if there are too few QPUs or any of them is too small.

    Each process only queries the QPU of its own node. The answer is shared so that all of
    them take the same decision and none is left waiting.

    Args:
        comm (netqmpi_mpi.MPICommunicator): Communicator of this rank.
        nodes (int): Nodes used.
        qubits (int): Qubits of the transform on each node.

    Raises:
        SystemExit: With code 2, if the circuit cannot be run.
    """
    if nodes > comm.size:
        if comm.rank == 0:
            log.error("%d QPUs are needed, and there are %d", nodes, comm.size)
        sys.exit(2)
    data, communication = comm.qpu_qubits
    fits = comm.rank >= nodes or data >= qubits and communication >= 1
    if not fits:
        log.error("The QPU of this node has %d data and %d communication qubits; %d and 1 are needed", data, communication, qubits)
    if not all(comm.mpi.allgather(fits)):
        if comm.rank == 0:
            log.error("Some QPUs are too small. No circuit has been launched")
        sys.exit(2)


def report(ok, text, *values):
    """Log a check, as info if it passes and as an error if it does not.

    Args:
        ok (bool): Whether the check passes.
        text (str): Message, with the format of :mod:`logging`.
        *values: Values for the message.

    Returns:
        bool: The value of ``ok``.
    """
    log.log(logging.INFO if ok else logging.ERROR, ("OK     " if ok else "FAILED ") + text, *values)
    return ok


def verify(joint, args, nodes, value, epsilon, counted):
    """Compare the outcomes of a circuit with the theory.

    Args:
        joint (collections.Counter): Number of times that each number was measured.
        args (argparse.Namespace): Arguments of the program.
        nodes (int): Nodes used.
        value (float): Number encoded in the input.
        epsilon (float): Tolerance.
        counted (list[tuple[int, int]]): Result of :func:`count_operations` in each rank.

    Returns:
        tuple[bool, dict]: Whether all the checks pass, and the data to draw: ``epsilon``, ``t``,
        ``measured``, ``theory``, ``margin``, ``bound`` and ``pairs``.
    """
    total, shots, t = nodes * args.qubits, sum(joint.values()), plan.threshold(epsilon)
    removed = plan.removed_rotations(nodes, args.qubits, t, args.pruning)
    reach = plan.horizon(args.qubits, t)
    log.info("--- Tolerance %g: %s, %d of %d rotations removed", epsilon,
             "exact transform" if math.isinf(t) else f"threshold t = {t}, communication horizon = {reach}",
             len(removed), total * (total - 1) // 2)
    good = True
    if args.input == "basis":
        expected, theory = 0, plan.basis_fidelity(int(value), total, removed)
    else:
        distribution = plan.outcome_distribution(value, total, removed)
        expected = round(value) % 2 ** total
        theory = distribution.get(expected, 0)
        # The whole distribution, which shows the correlations between the nodes. The limit is the
        # mean distance of a sample plus a margin that is only exceeded once in 10000 times
        distance = (sum(abs(joint[v] / shots - p) for v, p in distribution.items())
                    + sum(c for v, c in joint.items() if v not in distribution) / shots) / 2
        limit = sum(math.sqrt(p * (1 - p) / shots) for p in distribution.values() if p < 1) / 2 + math.sqrt(math.log(1e4) / 2 / shots)
        good &= report(distance <= limit, "distance to the theoretical distribution: %.3f (limit: %.3f)", distance, limit)
    measured, margin = joint[expected] / shots, 4 * math.sqrt(max(theory * (1 - theory), 0) / shots) + 1 / shots
    good &= report(abs(measured - theory) <= margin, "probability of %d: %.3f (theory: %.3f +- %.3f)", expected, measured, theory, margin)
    bound = plan.fidelity_bound(total, t)
    if value == int(value):
        good &= report(theory >= bound - 1e-9, "fidelity of the theory: %.4f, not below the bound of the paper, %.4f", theory, bound)
    pairs, remote, local = plan.cost(nodes, args.qubits, t, args.pruning)
    seen = tuple(map(sum, zip(*counted)))
    good &= report(seen == (pairs, remote + local), "Bell pairs in each shot: %d (%.1f per node), and %d rotations between nodes and %d inside them",
                   seen[0], seen[0] / nodes, remote, seen[1] - remote)
    return good, {"epsilon": epsilon, "t": t, "measured": measured, "theory": theory, "margin": margin, "bound": bound, "pairs": seen[0]}


def main(env=None):
    """Run the transform with each tolerance, check it and plot it. Every rank runs this function.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.

    Raises:
        SystemExit: With code 1 if a check fails, or 2 if the QPUs are not enough.
    """
    args, comm = parse_args(), env.comm
    nodes = args.nodes or comm.size
    value = 2 ** (nodes * args.qubits) - 1 if args.value is None else args.value % 2 ** (nodes * args.qubits)
    running = hasattr(comm, "mpi")      # False if the circuit is only being drawn with netQMPIVis
    if running:
        if comm.rank == 0:
            log.info("Inverse Fourier transform of %d qubits in %d nodes. Input: %s, number %s. Pruning by %s",
                     nodes * args.qubits, nodes, args.input, f"{value:.15g}", args.pruning)
        check_infrastructure(comm, nodes, args.qubits)

    with comm:
        circuits = [env.create_circuit(num_qubits=args.qubits, num_clbits=args.qubits) for _ in args.epsilon]
        for circuit, epsilon in zip(circuits, args.epsilon):
            build_iqft(comm, circuit, args, nodes, value, plan.threshold(epsilon))
    if not running:
        return

    # Each node only has the outcomes of its own QPU. Qubit 0 is the rightmost bit, and the nodes
    # are joined with the last one on the left, as it has the most significant qubits
    memory = comm.memory[comm.rank]
    memory = [memory] if len(circuits) == 1 else memory
    sequences = comm.mpi.gather([[shot.split()[0][-args.qubits:] for shot in m] for m in memory], root=0)
    counted = comm.mpi.gather([count_operations(c) for c in circuits], root=0)

    good = True
    if comm.rank == 0:
        rows = []
        for i, epsilon in enumerate(args.epsilon):
            joint = Counter(int("".join(reversed(shot)), 2) for shot in zip(*(s[i] for s in sequences[:nodes])))
            passed, row = verify(joint, args, nodes, value, epsilon, [c[i] for c in counted])
            good &= passed
            rows.append(row)
        # Not needed by the other processes
        from iqft_plot import draw_tolerances
        draw_tolerances(rows, nodes, args.qubits, args.output)
        log.info("Figure saved to %s", args.output)
    if not comm.mpi.bcast(good, root=0):        # same exit code everywhere
        sys.exit(1)
