"""Records the circuits of a netQMPI program without running them.

netQMPI programs describe their circuits by calling methods, and the backend only runs
them when a ``with comm:`` block ends. Here the backend is replaced by one that does
nothing at that point, so the ``main`` function of the program can be called once per rank
to obtain the circuits. The classical code of the program does run.
"""
import importlib.util
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

from netqmpi.sdk.circuit import Circuit
from netqmpi.sdk.communicator import QMPICommunicator
from netqmpi.sdk.environment import Environment

log = logging.getLogger("netqmpivis")


class TraceError(RuntimeError):
    """The circuits of the program could not be obtained."""


@dataclass
class Program:
    """A distributed program: one circuit for each rank that takes part in it.

    Attributes:
        name (str): Name shown in the drawing.
        size (int): Number of ranks.
        circuits (dict[int, netqmpi.sdk.circuit.Circuit]): Circuit of each rank.
        problems (tuple[str, ...]): Errors of the program as a whole.
    """

    name: str
    size: int
    circuits: dict
    problems: tuple = ()


def _not_translated(self, op):
    """Reject the translation of an operation: traced circuits are only recorded.

    Args:
        self (TracedCircuit): Circuit that contains the operation.
        op (netqmpi.sdk.operations.Operation): Operation.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError("a traced circuit cannot be translated to a backend")


class TracedCircuit(Circuit):
    """Circuit that only records its operations."""


# Circuit leaves one translation method per operation to the backends. None is used here.
for _name in getattr(Circuit, "__abstractmethods__", ()):
    setattr(TracedCircuit, _name, _not_translated)
TracedCircuit.__abstractmethods__ = frozenset()


class TracingCommunicator(QMPICommunicator):
    """Communicator of a rank that does not run anything.

    Args:
        rank (int): Rank it represents.
        size (int): Number of ranks.

    Attributes:
        blocks (int): Number of ``with comm:`` blocks completed.
    """

    def __init__(self, rank, size):
        super().__init__(rank, size)
        self.blocks = 0

    def __enter__(self):
        """Start a block. There is nothing to prepare."""

    def __exit__(self, exc_type, exc_val, exc_tb):
        """End a block, where a real backend would run the circuits.

        Args:
            exc_type (type | None): Type of the exception raised in the block, if any.
            exc_val (BaseException | None): The exception, if any.
            exc_tb (types.TracebackType | None): Its traceback, if any.
        """
        if exc_type is None:
            self.blocks += 1


class _TracingExecutor:
    """The minimum that the environment of netQMPI needs to create circuits."""

    def create_circuit(self, num_qubits, num_clbits, comm):
        """Create an empty circuit.

        Args:
            num_qubits (int): Number of qubits.
            num_clbits (int): Number of classical bits.
            comm (TracingCommunicator): Communicator of the rank.

        Returns:
            TracedCircuit: The circuit.
        """
        return TracedCircuit(num_qubits, num_clbits, comm)


def load_main(path):
    """Import a program and get its ``main`` function.

    Args:
        path (str | pathlib.Path): File of the program.

    Returns:
        Callable: Its ``main`` function.

    Raises:
        TraceError: If the file does not exist, cannot be imported or has no ``main``.
    """
    path = Path(path).resolve()
    if not path.is_file():
        raise TraceError(f"the program does not exist: {path}")
    spec = importlib.util.spec_from_file_location("_netqmpivis_program", path)
    if spec is None:
        raise TraceError(f"it is not a Python file: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))    # the program may import files next to it
    try:
        spec.loader.exec_module(module)
    except Exception as error:
        raise TraceError(f"{path.name} cannot be imported: {type(error).__name__}: {error}") from error
    finally:
        sys.path.remove(str(path.parent))
    if not callable(getattr(module, "main", None)):
        raise TraceError(f"{path.name} has no main(env) function")
    return module.main


def _trace_rank(main, rank, size):
    """Call ``main`` as a given rank and collect the circuits it creates.

    After a block there are no results, so a program that needs them may fail. The circuits
    recorded until then are valid and are kept, with a warning.

    Args:
        main (Callable): Function of the program.
        rank (int): Rank to represent.
        size (int): Number of ranks.

    Returns:
        list[TracedCircuit]: Circuits, in order of creation.

    Raises:
        TraceError: If the program fails before completing any block.
    """
    comm = TracingCommunicator(rank, size)
    try:
        main(env=Environment(comm, _TracingExecutor()))
    except Exception as error:
        what = f"rank {rank}: {type(error).__name__}: {error}"
        if not comm.blocks:
            raise TraceError(what) from error
        log.warning("The program stopped after %d block(s), probably because it needs results. "
                    "Later circuits are not drawn. %s", comm.blocks, what)
    return list(comm.circuits)


def trace(program, size, args=(), name=None):
    """Obtain the distributed circuits of a netQMPI program.

    As in netQMPI, the i-th circuit of every rank belongs to the same distributed program.

    Args:
        program (str | pathlib.Path | Callable): File of the program, or its ``main`` function.
        size (int): Number of ranks.
        args (Sequence[str]): Arguments that the program will find in ``sys.argv``.
        name (str | None): Name for the drawing. By default, that of the file or function.

    Returns:
        list[Program]: One element per distributed circuit, in order of creation.

    Raises:
        ValueError: If ``size`` is lower than 1.
        TraceError: If the program fails or creates no circuits.
    """
    if size < 1:
        raise ValueError("the number of ranks must be 1 or more")
    is_function = callable(program)
    name = name or (getattr(program, "__name__", "program") if is_function else Path(program).stem)
    argv = sys.argv
    sys.argv = [name if is_function else str(program), *map(str, args)]
    try:
        main = program if is_function else load_main(program)
        ranks = [_trace_rank(main, rank, size) for rank in range(size)]
    finally:
        sys.argv = argv

    created = [len(circuits) for circuits in ranks]
    if not any(created):
        raise TraceError("the program does not create any circuit")
    problems = ()
    if len(set(created)) != 1:
        counts = ", ".join(f"rank {rank} creates {n}" for rank, n in enumerate(created))
        problems = (f"the ranks do not create the same number of circuits: {counts}",)
    return [Program(name if max(created) == 1 else f"{name} ({i + 1} of {max(created)})", size,
                    {rank: circuits[i] for rank, circuits in enumerate(ranks) if i < len(circuits)}, problems)
            for i in range(max(created))]
