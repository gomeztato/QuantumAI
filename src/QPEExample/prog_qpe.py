"""Iterative quantum phase estimation that travels through several QPUs, written with netQMPI.

The iterative algorithm obtains the phase of an operator one bit at a time, from the least
significant one, with a single auxiliary qubit. Here each bit is obtained in a different QPU: after
measuring it, the register that holds the state is teleported to the next QPU, together with the
bits measured. After the last QPU, the turn goes back to the first one.

The program runs two cases, one after the other: the initial state is an eigenvector of the
operator, or a superposition of all its eigenvectors. The operator is in :mod:`adder`.

Arguments:

``-m``, ``--bits``
    Bits of the phase, which are also the steps of the algorithm (default: 4).
``-q``, ``--qubits``
    Qubits of the register (default: 4). The operator has 2^QUBITS eigenvectors. With fewer bits than
    qubits, some phases are not exact.
``-k``, ``--eigenvector``
    Eigenvector of the first case, from 0 to 2^QUBITS - 1 (default: 11, or less if there are not so many).
``-o``, ``--output``
    Image with the histograms (default: ``qpe.png``).

The exit code is 0 if the outcomes agree with the theory, 1 if they do not and 2 if the QPUs are
too small.
"""
import argparse
import logging
import math
import sys
from collections import Counter

from netqmpi.sdk.operations import QSend, SendBits

from adder import controlled_add, fourier, joint_distribution, prepare_eigenvector

log = logging.getLogger("netqmpi_mpi.qpe")


def parse_args():
    """Read the arguments of the program.

    Returns:
        argparse.Namespace: ``bits``, ``qubits``, ``eigenvector`` and ``output``.
    """
    parser = argparse.ArgumentParser(prog="prog_qpe.py", description="Iterative phase estimation through several QPUs.")
    parser.add_argument("-m", "--bits", type=int, default=4, help="bits of the phase")
    parser.add_argument("-q", "--qubits", type=int, default=4, help="qubits of the register")
    parser.add_argument("-k", "--eigenvector", type=int, default=None, help="eigenvector of the first case")
    parser.add_argument("-o", "--output", default="qpe.png", help="output image")
    args = parser.parse_args()
    if args.bits < 1 or args.qubits < 1:
        parser.error("--bits and --qubits must be 1 or more")
    if args.eigenvector is None:
        args.eigenvector = 11 % 2 ** args.qubits
    if not 0 <= args.eigenvector < 2 ** args.qubits:
        parser.error(f"--eigenvector must be from 0 to {2 ** args.qubits - 1}")
    return args


def own_steps(rank, size, bits):
    """List the steps of the algorithm that a QPU runs.

    Args:
        rank (int): Rank of the QPU.
        size (int): Number of QPUs.
        bits (int): Bits of the phase.

    Returns:
        list[int]: The steps, which are also the bits of the phase that it measures.
    """
    return list(range(rank, bits, size))


def phase_step(circuit, auxiliary, register, step, bits):
    """Obtain one bit of the phase, with the auxiliary qubit in ``|0>``.

    Args:
        circuit (netqmpi.sdk.circuit.Circuit): Circuit of this rank.
        auxiliary (int): Auxiliary qubit. It ends in ``|0>``.
        register (list[int]): Qubits with the state.
        step (int): Number of the step, from 0. It obtains the bit of weight 2^step, which is saved in
            the classical bit with the same number. The previous ones must have their values.
        bits (int): Bits of the phase.
    """
    circuit.h(auxiliary)
    # The operator, 2^(bits - 1 - step) times: the phase is turned until the bit wanted is the first one
    controlled_add(circuit, auxiliary, register, 2 ** (bits - 1 - step))
    # Remove the part of the phase that is already known, which is that of the following bits
    for known in range(step):
        circuit.c_if([known]).rz(-math.pi / 2 ** (step - known), auxiliary)
    circuit.h(auxiliary)
    circuit.measure(auxiliary, step)
    circuit.c_if([step]).x(auxiliary)       # back to |0>, to be used again


def travelling_qpe(comm, circuit, register, auxiliary, bits):
    """Run the iterative phase estimation, with each step in the next QPU.

    All the ranks must call this function. The state starts in rank 0 and ends in the one of the
    last step.

    Args:
        comm (netqmpi.sdk.communicator.QMPICommunicator): Communicator of this rank.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit of this rank.
        register (list[int]): Qubits with the state.
        auxiliary (int): Auxiliary qubit.
        bits (int): Bits of the phase.
    """
    for step in range(bits):
        here, before = step % comm.size, (step - 1) % comm.size
        if step and here != before:
            # Bits that this QPU does not know: those measured since its previous step
            news = list(range(max(0, step - comm.size + 1), step))
            if comm.rank == before:
                for qubit in register:
                    comm.qsend(circuit, [qubit], here)
                comm.send_bits(circuit, news, here)
            elif comm.rank == here:
                for qubit in register:
                    comm.qrecv(circuit, [qubit], before)
                comm.recv_bits(circuit, news, before)
        if comm.rank == here:
            phase_step(circuit, auxiliary, register, step, bits)


def build_qpe(comm, circuit, args, eigenvector):
    """Write the part of the program that belongs to this rank: initial state, estimation and check.

    Args:
        comm (netqmpi.sdk.communicator.QMPICommunicator): Communicator of this rank.
        circuit (netqmpi.sdk.circuit.Circuit): Circuit of this rank.
        args (argparse.Namespace): Arguments of the program.
        eigenvector (int | None): Initial eigenvector, or ``None`` for all of them.
    """
    register, auxiliary = list(range(args.qubits)), args.qubits
    if not own_steps(comm.rank, comm.size, args.bits):
        circuit.measure(0, 0)           # this QPU is not needed, but CUNQA does not accept empty circuits
        return
    if comm.rank == 0 and eigenvector is not None:
        prepare_eigenvector(circuit, register, eigenvector)     # otherwise it stays in |0>, the sum of all
    travelling_qpe(comm, circuit, register, auxiliary, args.bits)
    if comm.rank == (args.bits - 1) % comm.size:
        # Not part of the algorithm: see which eigenvector is in the register after all the journeys
        fourier(circuit, register)
        for qubit in register:
            circuit.measure(qubit, args.bits + qubit)


def check_infrastructure(comm, args):
    """Exit from all the processes if any QPU is too small.

    Each process only queries the QPU of its own node. The answer is shared so that all of
    them take the same decision and none is left waiting.

    Args:
        comm (netqmpi_mpi.MPICommunicator): Communicator of this rank.
        args (argparse.Namespace): Arguments of the program.

    Raises:
        SystemExit: With code 2, if the circuit cannot be run.
    """
    data, communication = comm.qpu_qubits
    fits = data >= args.qubits + 1 and communication >= 1
    if not fits:
        log.error("The QPU of this node has %d data and %d communication qubits; %d and 1 are needed", data, communication, args.qubits + 1)
    if not all(comm.mpi.allgather(fits)):
        if comm.rank == 0:
            log.error("Some QPUs are too small. No circuit has been launched")
        sys.exit(2)


def read_outcomes(memory, rank, size, args):
    """Separate the bits measured by a QPU in each shot.

    Args:
        memory (list[str]): Outcomes of the QPU. They only have the bits measured in it, with the
            lowest one on the right.
        rank (int): Rank of the QPU.
        size (int): Number of QPUs.
        args (argparse.Namespace): Arguments of the program.

    Returns:
        list[tuple[int, int]]: In each shot, the part of the phase measured here, as an integer, and
        the eigenvector found in the register, which is 0 except in the last QPU.

    Raises:
        ValueError: If the number of bits is not the one expected.
    """
    steps, outcomes = own_steps(rank, size, args.bits), []
    if not steps:
        return [(0, 0)] * len(memory)
    last = rank == (args.bits - 1) % size
    for shot in memory:
        values = [int(b) for b in reversed(shot.replace(" ", ""))]
        if len(values) != len(steps) + last * args.qubits:
            raise ValueError(f"Unexpected outcome {shot!r} in the QPU of rank {rank}")
        phase = sum(value << step for value, step in zip(values, steps))
        # The Fourier transform leaves the bits in reverse order
        state = sum(value << args.qubits - 1 - q for q, value in enumerate(values[len(steps):]))
        outcomes.append((phase, state))
    return outcomes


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


def verify(joint, theory, args, sent, size):
    """Compare the outcomes of a case with the theory.

    Args:
        joint (collections.Counter): Times that each phase and final eigenvector were measured together.
        theory (dict[tuple[int, int], float]): Their probabilities.
        args (argparse.Namespace): Arguments of the program.
        sent (tuple[int, int]): Qubits teleported and classical bits sent in each shot.
        size (int): Number of QPUs.

    Returns:
        bool: Whether all the checks pass.
    """
    shots, total = sum(joint.values()), 2 ** args.bits
    phases = Counter()
    for (outcome, _), count in joint.items():
        phases[outcome] += count
    log.info("Most frequent phases: %s", ", ".join(
        f"0.{outcome:0{args.bits}b} = {outcome / total:g} ({count})" for outcome, count in phases.most_common(4)))
    # Mean distance of a sample plus a margin that is only exceeded once in 10000 times
    distance = (sum(abs(joint[case] / shots - p) for case, p in theory.items())
                + sum(count for case, count in joint.items() if case not in theory) / shots) / 2
    limit = sum(math.sqrt(p * (1 - p) / shots) for p in theory.values() if p < 1) / 2 + math.sqrt(math.log(1e4) / 2 / shots)
    good = report(distance <= limit, "distance to the theoretical distribution: %.3f (limit: %.3f)", distance, limit)
    if args.bits >= args.qubits:        # every phase is exact
        same = sum(count for (outcome, k), count in joint.items() if outcome * 2 ** args.qubits == k * total)
        good &= report(same == shots, "the register ends in the eigenvector of the phase measured: %d of %d shots", same, shots)
    journeys = args.bits - 1 if size > 1 else 0
    good &= report(sent[0] == journeys * args.qubits, "in each shot: %d qubits teleported (journeys: %d, qubits of the register: %d) and %d classical bits sent",
                   sent[0], journeys, args.qubits, sent[1])
    return good


def main(env=None):
    """Run both cases, check them and plot them. Every rank runs this function.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.

    Raises:
        SystemExit: With code 1 if a check fails, or 2 if some QPU is too small.
    """
    args, comm = parse_args(), env.comm
    size = 2 ** args.qubits
    cases = [(f"Initial state: eigenvector {args.eigenvector}, of phase {args.eigenvector}/{size} = {args.eigenvector / size:g}",
              args.eigenvector, {args.eigenvector: 1.0}),
             (f"Initial state: superposition of the {size} eigenvectors", None, {k: 1 / size for k in range(size)})]
    running = hasattr(comm, "mpi")      # False if the circuit is only being drawn with netQMPIVis
    if running:
        if comm.rank == 0:
            log.info("Phase estimation with %d bits, a register of %d qubits and %d QPUs", args.bits, args.qubits, comm.size)
        check_infrastructure(comm, args)

    with comm:
        circuits = [env.create_circuit(num_qubits=args.qubits + 1, num_clbits=args.bits + args.qubits) for _ in cases]
        for circuit, (_, eigenvector, _) in zip(circuits, cases):
            build_qpe(comm, circuit, args, eigenvector)
    if not running:
        return

    # Each QPU only has the bits that it measured. They are joined shot by shot
    mine = [read_outcomes(memory, comm.rank, comm.size, args) for memory in comm.memory[comm.rank]]
    everyone = comm.mpi.gather(mine, root=0)
    sent = [(sum(isinstance(op, QSend) for op in c.ops.flatten()), sum(len(op.cbits) for op in c.ops.flatten() if isinstance(op, SendBits)))
            for c in circuits]
    sent = comm.mpi.gather(sent, root=0)

    good = True
    if comm.rank == 0:
        panels = []
        for i, (title, _, weights) in enumerate(cases):
            log.info("--- %s", title)
            joint = Counter((sum(p for p, _ in shot), sum(k for _, k in shot)) for shot in zip(*(rank[i] for rank in everyone)))
            theory = joint_distribution(weights, args.qubits, args.bits)
            good &= verify(joint, theory, args, tuple(map(sum, zip(*(rank[i] for rank in sent)))), comm.size)
            panels.append((title, joint, theory))
        # Not needed by the other processes
        from qpe_plot import draw_phases
        draw_phases(panels, args.bits, args.output)
        log.info("Histograms saved to %s", args.output)
    if not comm.mpi.bcast(good, root=0):        # same exit code everywhere
        sys.exit(1)
