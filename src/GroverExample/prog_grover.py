"""Distributed Grover's search with a central router, written with netQMPI.

It implements section III-C of I. F. Llovo, G. Diaz-Camacho, N. Costas Lago and A. Gomez Tato,
"Network-Assisted Collective Operations for Efficient Distributed Quantum Computing", IEEE
Transactions on Quantum Engineering 6, 2025, https://doi.org/10.1109/TQE.2025.3619387

The qubits of the search are shared out among several QPUs, the workers, which have no link
between them. All of them are linked to a central QPU, the router, which also takes part in the
computation. Each layer of the algorithm has two multicontrolled Z gates over all the qubits,
one for the oracle and another for the diffuser. :func:`distributed_mcz` applies them with one
Bell pair per worker.

Arguments:

``-t``, ``--target``
    Bit string to find (default: 101101). Its first bits are in the first worker.
``-q``, ``--qubits``
    Data qubits used on each worker (default: 2).
``-g``, ``--gates``
    Version of the circuit: ``mcz`` (default) applies multicontrolled Z gates directly, ``cz`` only
    has CZ gates and gates of 1 qubit, and ``cx`` only has CX gates and gates of 1 qubit.
``-i``, ``--layers``
    Layers of the algorithm. With 0, the default, the number used in the paper.
``-o``, ``--output``
    Image with the histograms (default: ``grover_histogram.png``).

The exit code is 0 if the search works as the theory predicts, 1 if it does not and 2 if the
QPUs are too small.
"""
import argparse
import logging
import math
import sys
from collections import Counter

from netqmpi.sdk.operations import ClassicalControlledGate, ControlledGate, Expose

from decompositions import GATE_SETS, mcz

log = logging.getLogger("netqmpi_mpi.grover")
#: Rank of the central QPU. The workers are the ranks 1, 2...
ROUTER = 0


def bit_string(text):
    """Check a command-line argument that must be a string of bits.

    Args:
        text (str): Value given by the user.

    Returns:
        str: The value.

    Raises:
        argparse.ArgumentTypeError: If it is empty or has other characters.
    """
    if not text or set(text) - {"0", "1"}:
        raise argparse.ArgumentTypeError("must only have zeros and ones")
    return text


def parse_args():
    """Read the arguments of the program.

    Returns:
        argparse.Namespace: ``target``, ``qubits``, ``gates``, ``layers`` and ``output``.
    """
    parser = argparse.ArgumentParser(prog="prog_grover.py", description="Distributed Grover's search with a router.")
    parser.add_argument("-t", "--target", type=bit_string, default="101101", help="bit string to find")
    parser.add_argument("-q", "--qubits", type=int, default=2, help="data qubits used on each worker")
    parser.add_argument("-g", "--gates", choices=GATE_SETS, default="mcz", help="only gate with several qubits (default: mcz)")
    parser.add_argument("-i", "--layers", type=int, default=0, help="layers of the algorithm, or 0 for the best number")
    parser.add_argument("-o", "--output", default="grover_histogram.png", help="output image")
    args = parser.parse_args()
    if args.qubits < 1 or args.layers < 0:
        parser.error("--qubits must be 1 or more, and --layers 0 or more")
    return args


def partition(total, per_worker, workers):
    """Share out the qubits among as few workers as possible, which minimises the Bell pairs.

    Args:
        total (int): Qubits of the search.
        per_worker (int): Most qubits in a worker.
        workers (int): Workers available.

    Returns:
        list[int] | None: Qubits of each worker used, or ``None`` if they do not fit.
    """
    used = math.ceil(total / per_worker)
    if used > workers:
        return None
    return [per_worker] * (used - 1) + [total - per_worker * (used - 1)]


def best_layers(total):
    """Compute the number of layers used in the implementation of the paper.

    Args:
        total (int): Qubits of the search.

    Returns:
        int: Number of layers, at least 1.
    """
    return max(1, math.floor(math.pi / 4 * math.sqrt(2 ** total) - .5))


def success_probability(total, layers):
    """Compute the theoretical probability of measuring the target.

    Args:
        total (int): Qubits of the search.
        layers (int): Layers of the algorithm.

    Returns:
        float: Probability.
    """
    return math.sin((2 * layers + 1) * math.asin(2 ** (-total / 2))) ** 2


def distributed_mcz(comm, circuit, sizes, gates="mcz"):
    """Apply a Z gate controlled by the data qubits of all the workers.

    This is algorithm 1 of the paper. All the ranks that take part must call this function.

    Args:
        comm (netqmpi.sdk.communicator.QMPICommunicator): Communicator of this rank.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit of this rank.
        sizes (list[int]): Data qubits of each worker.
        gates (str): Gates used for the local parts, one of :data:`decompositions.GATE_SETS`.
    """
    if comm.rank == ROUTER:
        for r in range(len(sizes)):     # one qubit of the router for each worker
            # Step 1. Lending a qubit in |+> leaves a Bell pair shared with the worker
            circuit.h(r)
            comm.expose(circuit, r, [r + 1], root=ROUTER)
            # Step 2 is done by the worker. Ending the loan measures its half of the pair in
            # the X basis, sends the outcome and corrects the half of the router
            comm.unexpose(circuit, [r + 1], root=ROUTER)
            # Step 3. Now this qubit is 1 if all the data qubits of the worker are 1
            circuit.h(r)
        mcz(circuit, range(len(sizes)), gates)
        for r in range(len(sizes)):
            circuit.h(r)                # H + measurement = measurement in the X basis
            circuit.measure(r, r)
            comm.send_bits(circuit, [r], r + 1)
            circuit.c_if([r]).x(r)      # back to |0>, to be used again
    else:
        data = range(sizes[comm.rank - 1])
        correction = len(data)          # classical bit after those of the data
        # Steps 1 and 2. Local gate on the data and on the half of the Bell pair
        half = comm.expose(circuit, None, [comm.rank], root=ROUTER)
        mcz(circuit, [half, *data], gates)
        comm.unexpose(circuit, [comm.rank], root=ROUTER)
        # Step 4. Correction, which is only needed half of the times
        comm.recv_bits(circuit, [correction], ROUTER)
        mcz(circuit, data, gates, condition=correction)


def build_grover(comm, circuit, target, sizes, layers, gates="mcz"):
    """Write the part of Grover's algorithm that belongs to this rank.

    Args:
        comm (netqmpi.sdk.communicator.QMPICommunicator): Communicator of this rank.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit of this rank.
        target (str): Bit string to find.
        sizes (list[int]): Data qubits of each worker.
        layers (int): Layers of the algorithm.
        gates (str): Version of the circuit, as in :func:`distributed_mcz`.
    """
    if comm.rank > len(sizes):
        circuit.measure(0, 0)           # this QPU is not needed, but CUNQA does not accept empty circuits
        return
    first = sum(sizes[:comm.rank - 1]) if comm.rank != ROUTER else 0
    data = range(sizes[comm.rank - 1]) if comm.rank != ROUTER else ()
    zeros = [q for q in data if target[first + q] == "0"]

    for q in data:                      # every string with the same probability
        circuit.x(q)
        circuit.h(q)
    for _ in range(layers):
        # Oracle: change the sign of the target. The X gates turn it into 11...1
        for q in zeros:
            circuit.x(q)
        distributed_mcz(comm, circuit, sizes, gates)
        for q in zeros:
            circuit.x(q)
        # Diffuser: reflection over the initial state
        for q in data:
            circuit.h(q)
        distributed_mcz(comm, circuit, sizes, gates)
        for q in data:
            circuit.h(q)
    for q in data:
        circuit.measure(q, q)


def count_gates(circuit):
    """Count the gates of a circuit that act on several qubits.

    Those that ``expose`` uses internally to share entanglement are not included.

    Args:
        circuit (netqmpi.sdk.circuit.Circuit): Circuit.

    Returns:
        tuple[collections.Counter, collections.Counter]: Gates that are always applied and gates
        that depend on a classical bit, by name: ``CZ``, ``CCZ``, ``CX``...
    """
    always, conditional = Counter(), Counter()
    for op in circuit.ops.flatten():
        found = op.targets if isinstance(op, ClassicalControlledGate) else [op]
        for gate in found:
            if isinstance(gate, ControlledGate):
                name = "C" * len(gate.controls) + gate.targets[0].name
                (conditional if isinstance(op, ClassicalControlledGate) else always)[name] += 1
    return always, conditional


def check_infrastructure(comm, sizes):
    """Exit from all the processes if any QPU is too small.

    Each process only queries the QPU of its own node. The answer is shared so that all of
    them take the same decision and none is left waiting.

    Args:
        comm (netqmpi_mpi.MPICommunicator): Communicator of this rank.
        sizes (list[int] | None): Data qubits of each worker, or ``None`` if they do not fit.

    Raises:
        SystemExit: With code 2, if the circuit cannot be run.
    """
    if sizes is None:
        if comm.rank == ROUTER:
            log.error("The target does not fit in %d workers with those qubits", comm.size - 1)
        sys.exit(2)
    data, communication = comm.qpu_qubits
    used = comm.rank <= len(sizes)
    need = (len(sizes) if comm.rank == ROUTER else sizes[comm.rank - 1]) if used else 0
    fits = data >= need and communication >= 1
    if not fits:
        log.error("The QPU of this node has %d data and %d communication qubits; %d and 1 are needed", data, communication, need)
    if not all(comm.mpi.allgather(fits)):
        if comm.rank == ROUTER:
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


def verify(joint, target, layers, pairs, workers):
    """Compare the outcomes with the theory.

    Args:
        joint (collections.Counter): Counts of the strings measured, without separators.
        target (str): Bit string to find.
        layers (int): Layers of the algorithm.
        pairs (int): Bell pairs used in each shot.
        workers (int): Workers used.

    Returns:
        bool: Whether all the checks pass.
    """
    shots, expected = sum(joint.values()), success_probability(len(target), layers)
    found, measured = joint.most_common(1)[0][0], joint[target] / shots
    margin = 4 * math.sqrt(expected * (1 - expected) / shots) + 1 / shots       # 4 standard deviations
    good = report(found == target, "most frequent string: %s (target: %s)", found, target)
    good &= report(abs(measured - expected) <= margin, "probability of the target: %.3f (theory: %.3f +- %.3f)", measured, expected, margin)
    good &= report(pairs == 2 * workers * layers, "Bell pairs in each shot: %d (2 x %d workers x %d layers)", pairs, workers, layers)
    log.info("Trying strings at random would find it with probability %.3f", 2 ** -len(target))
    return good


def main(env=None):
    """Run the search, check it and plot it. Every rank runs this function.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.

    Raises:
        SystemExit: With code 1 if a check fails, or 2 if some QPU is too small.
    """
    args, comm = parse_args(), env.comm
    target = args.target
    sizes = partition(len(target), args.qubits, comm.size - 1)
    layers = args.layers or best_layers(len(target))
    running = hasattr(comm, "mpi")      # False if the circuit is only being drawn with netQMPIVis
    if running:
        if comm.rank == ROUTER and sizes:
            log.info("Search of %s among %d strings: %d layers, a router and %d workers with %s qubits, version %s",
                     target, 2 ** len(target), layers, len(sizes), sizes, args.gates)
        check_infrastructure(comm, sizes)

    width = len(sizes) if comm.rank == ROUTER else max(sizes)
    with comm:
        circuit = env.create_circuit(num_qubits=width, num_clbits=width + 1)
        build_grover(comm, circuit, target, sizes, layers, args.gates)
    if not running:
        return

    # Each worker only has the outcomes of its own QPU. Qubit 0 is the rightmost bit: the
    # string is reversed to read it in the order of the target
    mine = []
    if 0 < comm.rank <= len(sizes):
        mine = [shot.split()[0][-sizes[comm.rank - 1]:][::-1] for shot in comm.memory[comm.rank]]
        log.info("Most frequent outcomes of my QPU: %s", dict(Counter(mine).most_common(4)))
    sequences = comm.mpi.gather(mine, root=ROUTER)
    counted = comm.mpi.gather(count_gates(circuit), root=ROUTER)

    good = True
    if comm.rank == ROUTER:
        sequences = sequences[1:len(sizes) + 1]
        joint = Counter("".join(shot) for shot in zip(*sequences))
        pairs = sum(isinstance(op, Expose) for op in circuit.ops.flatten())
        good = verify(joint, target, layers, pairs, len(sizes))
        always, conditional = (sum(side, Counter()) for side in zip(*counted))
        allowed = {"cz": {"CZ"}, "cx": {"CX"}}.get(args.gates)
        good &= report(allowed is None or set(always) | set(conditional) <= allowed,
                       "gates with several qubits: %s always applied and %s conditional", dict(always), dict(conditional))
        # Not needed by the other processes
        from histogram import draw_histograms
        names = [f"Worker {i + 1}" for i in range(len(sizes))]
        draw_histograms(Counter("|".join(shot) for shot in zip(*sequences)), [Counter(s) for s in sequences], args.output,
                        f"Grover's search of {target} ({args.gates}): found in {100 * joint[target] / sum(joint.values()):.1f}% of the shots", names)
        log.info("Histograms saved to %s", args.output)
    if not comm.mpi.bcast(good, root=ROUTER):   # same exit code everywhere
        sys.exit(1)
