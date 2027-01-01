"""GHZ state shared by all the QPUs, verified and with histograms.

Arguments:

``-n``, ``--qubits``
    Data qubits used on each QPU (default: 4).
``-o``, ``--output``
    Image with the histograms (default: ``ghz_histogram.png``).

Steps:

1. Each process checks that the QPU of its node supports N qubits. If any of
   them does not, all the processes exit with code 2 without running anything.
2. The GHZ is created and each QPU measures its qubits in the Z basis.
3. It is repeated measuring in the X basis. The Z basis is not enough: a
   classical mixture of "all 0" and "all 1" would give the same outcomes. In
   the X basis only the GHZ has parity +1.
4. Control: coherence is destroyed on purpose and the parity must be about 0.
5. Process 0 gathers the sequences, groups them and draws the histograms.

The amount of information is set with the ``--log-level`` option of
:mod:`netqmpi_mpi`:

``debug``
    Also details of each QPU and the first outcomes.
``info``
    Configuration, results and checks.
``warning``
    Problems only.
``error``
    Failures only.
"""
import argparse
import logging
import math
import sys
from collections import Counter

from histogram import draw_histograms

log = logging.getLogger("netqmpi_mpi.ghz")
#: Rank that starts the GHZ and gathers the results.
ROOT = 0


def positive(text):
    """Convert a command-line argument into a positive integer.

    Args:
        text (str): Value given by the user.

    Returns:
        int: The value.

    Raises:
        argparse.ArgumentTypeError: If it is lower than 1.
    """
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def parse_args():
    """Read the arguments of the program.

    Returns:
        argparse.Namespace: ``qubits`` and ``output``.
    """
    parser = argparse.ArgumentParser(prog="prog_ghz.py", description="GHZ state shared by all the QPUs.")
    parser.add_argument("-n", "--qubits", type=positive, default=4, metavar="N", help="data qubits per QPU")
    parser.add_argument("-o", "--output", default="ghz_histogram.png", help="output image")
    return parser.parse_args()


def check_infrastructure(comm, n):
    """Exit from all the processes if any QPU does not support the circuit.

    Each process only queries the QPU of its own node. The answer is shared so
    that all of them take the same decision and none is left waiting.

    Args:
        comm (netqmpi_mpi.MPICommunicator): Communicator of this rank.
        n (int): Data qubits needed on each QPU.

    Raises:
        SystemExit: With code 2, if any QPU is too small.
    """
    data, communication = comm.qpu_qubits
    need_comm = 1 if comm.size > 1 else 0       # used by expose
    fits = data >= n and communication >= need_comm
    if not fits:
        log.error("The QPU of this node has %d data qubits and %d communication qubits; %d and %d are needed",
                  data, communication, n, need_comm)
    if not all(comm.mpi.allgather(fits)):
        if comm.rank == ROOT:
            log.error("Cannot run with N = %d. No circuit has been launched", n)
        sys.exit(2)
    log.debug("The QPU of this node supports N = %d", n)


def build_ghz(comm, circuit, n, dephase=False):
    """Prepare the GHZ state on the first n qubits of every QPU.

    The state is ``(|00...0> + |11...1>)/sqrt(2)`` over the qubits of all the QPUs.
    All the ranks must call this function.

    Args:
        comm (netqmpi_mpi.MPICommunicator): Communicator of this rank.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit of this rank.
        n (int): Data qubits used on each QPU.
        dephase (bool): If true, destroy the superposition on purpose. It leaves a
            classical mixture, used as a negative control.
    """
    others = [r for r in range(comm.size) if r != ROOT]
    if comm.rank == ROOT:
        circuit.h(0)                    # initial superposition
        if dephase:
            circuit.measure(0, n)       # measuring here destroys the coherence
    if others:
        # The root lends its qubit 0 as a control and each QPU copies it into its own
        control = comm.expose(circuit, 0 if comm.rank == ROOT else None, others, root=ROOT)
        if comm.rank != ROOT:
            circuit.cx(control, 0)
        comm.unexpose(circuit, others, root=ROOT)
    for q in range(1, n):               # extend the GHZ inside the QPU
        circuit.cx(0, q)


def measure_ghz(env, n, basis="z", dephase=False):
    """Run the GHZ and return the outcomes of the QPU of this rank.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.
        n (int): Data qubits used on each QPU.
        basis (str): Measurement basis, ``"z"`` or ``"x"``.
        dephase (bool): See :func:`build_ghz`.

    Returns:
        list[str]: One string of n bits per shot, in execution order.
    """
    comm = env.comm
    with comm:
        # Classical bit n is only used by the control without coherence
        circuit = env.create_circuit(num_qubits=n, num_clbits=n + 1)
        build_ghz(comm, circuit, n, dephase)
        for q in range(n):
            if basis == "x":
                circuit.h(q)            # H + measurement = measurement in the X basis
            circuit.measure(q, q)
    # Qubit 0 is the rightmost bit. Bit n, if it was measured, is discarded.
    return [shot.split()[0][-n:] for shot in comm.memory[comm.rank]]


def gather_shots(comm, mine):
    """Gather the sequences of all the QPUs on the root and join them shot by shot.

    Shot i is the same one on every QPU: that is why they can be joined by position.

    Args:
        comm (netqmpi_mpi.MPICommunicator): Communicator of this rank.
        mine (list[str]): Outcomes of the QPU of this rank.

    Returns:
        tuple[collections.Counter, list[collections.Counter]] | None: On the root, the
        global counts and those of each QPU. On the other ranks, ``None``.
    """
    sequences = comm.mpi.gather(mine, root=ROOT)
    if comm.rank != ROOT:
        return None
    joint = Counter("|".join(shot) for shot in zip(*sequences))
    return joint, [Counter(s) for s in sequences]


def parity(counts):
    """Compute the average parity of the outcomes.

    Args:
        counts (collections.Counter): Number of times each outcome appears.

    Returns:
        float: +1 if the number of ones is always even, -1 if it is always odd and
        about 0 if it is random.
    """
    return sum(v * (-1) ** k.count("1") for k, v in counts.items()) / sum(counts.values())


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


def main(env=None):
    """Create, verify and plot the GHZ. Every rank runs this function.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.

    Raises:
        SystemExit: With code 1 if a check fails, or 2 if some QPU is too small.
    """
    args, comm = parse_args(), env.comm
    n = args.qubits
    if comm.rank == ROOT:
        log.info("GHZ of %d qubits: %d QPUs with %d qubits each", n * comm.size, comm.size, n)
    check_infrastructure(comm, n)

    # Here each rank only sees the outcomes of its own QPU
    mine = measure_ghz(env, n, "z")
    log.info("Outcomes of my QPU: %s", dict(sorted(Counter(mine).items())))
    log.debug("First shots: %s", mine[:8])

    z = gather_shots(comm, mine)
    x = gather_shots(comm, measure_ghz(env, n, "x"))
    control = gather_shots(comm, measure_ghz(env, n, "x", dephase=True))

    good = True
    if comm.rank == ROOT:
        joint, per_qpu = z
        shots = sum(joint.values())
        log.info("Global outcome: %s", dict(sorted(joint.items())))

        zeros, ones = ("|".join([bit * n] * comm.size) for bit in "01")
        population = (joint[zeros] + joint[ones]) / shots
        px, pc = parity(x[0]), parity(control[0])
        fidelity = population - (1 - px) / 2    # lower bound of the fidelity
        good &= report(population > .99, "Z basis: %.1f %% of the shots are all 0 or all 1", 100 * population)
        good &= report(px > .99, "X basis: average parity %+.3f (GHZ: +1)", px)
        good &= report(fidelity > .5, "fidelity with the GHZ >= %.3f (above 0.5: entangled)", fidelity)
        # 4 standard deviations: a classical mixture hardly ever goes beyond that
        good &= report(abs(pc) < 4 / math.sqrt(shots), "control without coherence: average parity %+.3f (expected: 0)", pc)

        draw_histograms(joint, per_qpu, args.output,
                        f"{n * comm.size}-qubit GHZ on {comm.size} QPUs: {100 * population:.1f}% all 0 or all 1")
        log.info("Histograms saved to %s", args.output)
    if not comm.mpi.bcast(good, root=ROOT):     # same exit code everywhere
        sys.exit(1)
