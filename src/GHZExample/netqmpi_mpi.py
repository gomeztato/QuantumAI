"""Prototype: netQMPI on CUNQA with one MPI process per rank.

Usage::

    srun --mpi=pmix -N 4 -n 4 python netqmpi_mpi.py --family FAMILY \\
        [--shots 1000] [--log-level info] program.py [program arguments]

netQMPI 0.4.0 runs all the ranks in a single process. Here each rank is an MPI
process that, as in a real infrastructure:

1. only uses the virtual QPU located on its own node;
2. only translates its own circuit to CUNQA;
3. only receives the outcomes of its own QPU.

Anything else is shared explicitly through MPI, with ``comm.mpi``.

The program is a regular netQMPI one: a file with ``main(env)``. The arguments that
follow its name are passed to it in ``sys.argv``.

The two halves of expose/unexpose follow cat_entangler and cat_disentangler from
CUNQA, and MPICommunicator._submit follows cunqa.qpu.run (both Apache-2.0).
"""
import argparse
import logging
import os
import sys

import mpi4py
# The MPI of the hpcx-ompi module does not support multiple threads, which mpi4py
# requests by default. This must be set before importing MPI, which initialises it.
mpi4py.rc.thread_level = "funneled"
from mpi4py import MPI

from cunqa.circuit.ir import to_ir
from cunqa.qpu import REMOTE_GATES, get_QPUs
from netqmpi.runtime.adapters.cunqa.cunqa_circuit import CunqaCircuitAdapter
from netqmpi.runtime.adapters.cunqa.cunqa_communicator import CunqaCommunicator
from netqmpi.runtime.adapters.cunqa.cunqa_executor import CunqaRunConfig, load_main
from netqmpi.sdk.environment import Environment
from netqmpi.sdk.operations import Expose, QRecv, QSend, Unexpose

# Programs use child loggers ("netqmpi_mpi.xxx") and inherit the level and format.
log = logging.getLogger("netqmpi_mpi")
#: Logging levels that can be chosen with ``--log-level``.
LEVELS = ("debug", "info", "warning", "error")


def setup_logging(level, rank):
    """Set up our logger only, so that those of other libraries are not enabled.

    Args:
        level (str): One of :data:`LEVELS`.
        rank (int): Rank shown in each message.
    """
    node = os.getenv("SLURMD_NODENAME", "local")
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(
        f"%(asctime)s %(levelname)-7s [rank {rank} {node}] %(message)s", "%H:%M:%S"))
    log.handlers[:] = [handler]
    log.setLevel(level.upper())
    log.propagate = False


# ----------------------------------------------------------------------
# Local translation: each rank only writes its half of each protocol
# ----------------------------------------------------------------------

def _name(rank):
    """Name the circuit of a rank. It is all we need to know about the others.

    Args:
        rank (int): Rank that owns the circuit.

    Returns:
        str: Name of its circuit, the same on every rank.
    """
    return f"rank_{rank}"


def emit_expose(adapter, op):
    """Open an expose: the half of cat_entangler that belongs to this rank.

    The root rank lends a qubit to the others as a control. To do so, all of them
    share a GHZ on their communication qubits and the root links it to its data
    qubit. Every rank computes the same tag (op.tag), which CUNQA uses to match
    the halves at run time.

    Args:
        adapter (CunqaCircuitAdapter): Circuit of this rank.
        op (netqmpi.sdk.operations.Expose): Operation to translate.
    """
    c, comm, rank = adapter.cunqa_circuit, adapter.comm_qubit_of(op.comm_slot), adapter.comm.rank
    clbit = adapter._cl(op.clbits[0])
    root, receivers = op.ranks[0], op.ranks[1:]
    # Entanglement shared by all the participants
    c.gen_ent(comm, [_name(r) for r in op.ranks], op.tag)
    if rank == root:
        # The root copies its control into the GHZ and measures its communication qubit
        c.cx(adapter._q(op.data_qubit), comm)
        c.measure(comm, clbit, save=False)
    else:
        c.recv(clbit, _name(root))
    # If the outcome is 1, the root returns its qubit to |0> and the others correct theirs
    c.cif(clbit)
    c.x(comm)
    c.endcif()
    if rank == root:
        for r in receivers:
            c.send(clbit, _name(r))


def emit_unexpose(adapter, op):
    """Close an expose: the half of cat_disentangler that belongs to this rank.

    Each receiver measures its communication qubit in the X basis and sends the
    bit. The root corrects the phase of its qubit if it receives an odd number of ones.

    Args:
        adapter (CunqaCircuitAdapter): Circuit of this rank.
        op (netqmpi.sdk.operations.Unexpose): Operation to translate.
    """
    c, comm, rank = adapter.cunqa_circuit, adapter.comm_qubit_of(op.comm_slot), adapter.comm.rank
    root, receivers = op.ranks[0], op.ranks[1:]
    clbits = [adapter._cl(b) for b in op.clbits]
    if rank == root:
        for r, clbit in zip(receivers, clbits):
            c.recv(clbit, _name(r))
        c.cif(clbits, operation="xor")
        c.z(adapter._q(op.data_qubit))
        c.endcif()
    else:
        # H + measurement = measurement in the X basis
        c.h(comm)
        c.measure(comm, clbits[0], save=False)
        # Leave the communication qubit in |0> so that it can be reused
        c.cif(clbits[0])
        c.x(comm)
        c.endcif()
        c.send(clbits[0], _name(root))


def translate_local(adapter):
    """Translate the circuit of a single rank, without seeing the others.

    Args:
        adapter (CunqaCircuitAdapter): Circuit recorded by netQMPI.

    Returns:
        cunqa.circuit.CunqaCircuit: The circuit, ready to be submitted.
    """
    adapter.prepare()       # reserves communication qubits and protocol bits
    for op in adapter.ops.flatten():
        if isinstance(op, Expose):
            emit_expose(adapter, op)
        elif isinstance(op, Unexpose):
            emit_unexpose(adapter, op)
        else:
            adapter.translate(op)
    return adapter.cunqa_circuit


def communication_calls(adapter):
    """List the calls of a circuit that need a counterpart on other ranks.

    Args:
        adapter (CunqaCircuitAdapter): Circuit recorded by netQMPI.

    Returns:
        dict[tuple[str, str], set[int]]: For each call, given by its type and tag, the
        ranks that have to make it.
    """
    rank, calls = adapter.comm.rank, {}
    for op in adapter.ops.flatten():
        if isinstance(op, QSend):
            calls[("transfer", op.tag)] = {rank, op.dest_rank}
        elif isinstance(op, QRecv):
            calls[("transfer", op.tag)] = {rank, op.src_rank}
        elif isinstance(op, (Expose, Unexpose)):
            calls[(type(op).__name__.lower(), op.tag)] = set(op.ranks)
    return calls


# ----------------------------------------------------------------------
# Communicator and execution
# ----------------------------------------------------------------------

class MPICommunicator(CunqaCommunicator):
    """Communicator of one process: it only holds the results of its own rank.

    Args:
        mpi (mpi4py.MPI.Comm): MPI communicator with one process per rank.
        qpu (cunqa.qpu.QPU): Virtual QPU of this node.
        config (CunqaRunConfig): Run configuration.

    Attributes:
        mpi (mpi4py.MPI.Comm): For the classical communication of the program.
        results (dict): Counts of this rank, as ``{rank: counts}``.
        memory (dict): Outcomes of this rank shot by shot, as ``{rank: outcomes}``.
    """

    def __init__(self, mpi, qpu, config):
        super().__init__(mpi.Get_rank(), mpi.Get_size(), qpu, config)
        self.mpi, self._qpu = mpi, qpu
        self._qpu_ids = mpi.allgather(qpu.id)       # directory: rank -> QPU
        self._done = 0      # circuits already run in previous "with" blocks
        log.debug("Local QPU %s, qubits [data, communication] = %s", qpu.id, qpu.backend["num_qubits"])

    @property
    def qpu_qubits(self):
        """tuple[int, int]: Data and communication qubits of the QPU of this node."""
        return tuple(self._qpu.backend["num_qubits"])

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Run the circuits created inside the ``with comm:`` block.

        This is a collective operation: all the ranks must get here. If the block
        raised an exception, nothing is run and the exception is let through.

        Args:
            exc_type (type | None): Type of the exception raised in the block, if any.
            exc_val (BaseException | None): The exception, if any.
            exc_tb (types.TracebackType | None): Its traceback, if any.

        Raises:
            RuntimeError: If the ranks have created a different number of circuits,
                or if a communication has no counterpart.
        """
        if exc_type is not None:
            return None
        pending, self._done = self.circuits[self._done:], len(self.circuits)
        counts, memory = [], []
        created = self.mpi.allgather(len(pending))
        if len(set(created)) != 1:
            raise RuntimeError(f"The ranks have created a different number of circuits: {created}")
        for adapter in pending:
            self._check(adapter)
            # .result waits until the QPU finishes
            result = self._submit(translate_local(adapter)).result
            log.debug("Circuit run in %.3f s", result.time_taken)
            counts.append(result.counts)
            memory.append(result.memory)
        if pending:
            one = len(pending) == 1
            self.results = {self.rank: counts[0] if one else counts}
            self.memory = {self.rank: memory[0] if one else memory}
        return None

    def _check(self, adapter):
        """Detect communications without a counterpart before running.

        Otherwise CUNQA would wait forever for the missing half. Only the list of
        calls made by each rank is exchanged, not the circuits.

        Args:
            adapter (CunqaCircuitAdapter): Circuit of this rank.

        Raises:
            RuntimeError: If any call is missing, naming the rank that should make it.
        """
        everyone = self.mpi.allgather(communication_calls(adapter))
        problems = set()
        for calls in everyone:
            for key, ranks in calls.items():
                for r in ranks:
                    if r >= self.size or key not in everyone[r]:
                        problems.add(f"{key[0]} {key[1]}: the call from rank {r} is missing")
        if problems:
            raise RuntimeError("; ".join(sorted(problems)))

    def _submit(self, circuit):
        """Send the circuit to the local QPU.

        Equivalent to cunqa.qpu.run, which needs the circuits of all the ranks to
        know on which QPU each one is. Here the QPU directory provides it.

        Args:
            circuit (cunqa.circuit.CunqaCircuit): Translated circuit of this rank.

        Returns:
            cunqa.qjob.QJob: The submitted job.

        Raises:
            ValueError: If the circuit does not fit in the QPU.
        """
        ids = {_name(r): q for r, q in enumerate(self._qpu_ids)}
        ir = to_ir(circuit)
        for have, need in zip(self._qpu.backend["num_qubits"], ir["num_qubits"]):
            if have < need:
                raise ValueError(f"The QPU has {have} qubits and the circuit needs {need}")
        # Replace the name of each remote circuit with the QPU that runs it
        for instr in ir["instructions"]:
            if instr["name"] in REMOTE_GATES:
                instr["qpus"] = [ids[c] for c in instr.pop("circuits")]
        ir["sending_to"] = [ids[c] for c in ir["sending_to"]]
        ir["id"] = (ir["id"], self._qpu.id)
        log.debug("Submitting a circuit with %d instructions", len(ir["instructions"]))
        # memory=True: each QPU also returns its shot-by-shot outcomes
        return self._qpu.execute(ir, None, shots=self._config.shots, memory=True)


class MPIExecutor:
    """The minimum that Environment needs from an executor."""

    def create_circuit(self, num_qubits, num_clbits, comm):
        """Create an empty circuit for a rank.

        Args:
            num_qubits (int): Data qubits.
            num_clbits (int): Classical bits.
            comm (MPICommunicator): Communicator of the rank.

        Returns:
            CunqaCircuitAdapter: The circuit.
        """
        return CunqaCircuitAdapter(num_qubits, num_clbits, comm)


def parse_args():
    """Read the command-line arguments.

    Returns:
        argparse.Namespace: ``family``, ``shots``, ``log_level``, ``script`` and ``args``.
    """
    parser = argparse.ArgumentParser(description="Runs a netQMPI program with one MPI process per rank.")
    parser.add_argument("--family", required=True, help="family of the virtual QPUs already launched")
    parser.add_argument("--shots", type=int, default=1000, help="number of shots (default: 1000)")
    parser.add_argument("--log-level", choices=LEVELS, default="info", help="amount of information (default: info)")
    parser.add_argument("script", help="netQMPI program with a main(env) function")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="arguments of the program")
    return parser.parse_args()


def main():
    """Run a netQMPI program on the virtual QPU of this node.

    If any rank fails, all the processes are aborted so that none is left waiting.
    """
    args, world = parse_args(), MPI.COMM_WORLD
    setup_logging(args.log_level, world.Get_rank())
    try:
        # co_located=False restricts the search to the QPUs of this node
        local = get_QPUs(co_located=False, family=args.family) or []
        if len(local) != 1:
            raise RuntimeError(f"Expected 1 QPU of family {args.family} on this node, found {len(local)}")
        comm = MPICommunicator(world, local[0], CunqaRunConfig(shots=args.shots, family=args.family))
        sys.argv = [args.script, *args.args]        # what the program will see
        load_main(args.script)(env=Environment(comm, MPIExecutor()))
    except Exception as error:
        log.error("%s: %s", type(error).__name__, error)
        log.debug("Full traceback", exc_info=True)
        sys.stdout.flush()
        world.Abort(1)      # otherwise the other ranks would wait for this one


if __name__ == "__main__":
    main()
