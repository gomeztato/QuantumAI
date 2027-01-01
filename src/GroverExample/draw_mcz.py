"""A single distributed multicontrolled Z gate, to be drawn with netQMPIVis.

It is figure 6 of the paper, with a router and 3 workers of 2 qubits::

    netqmpivis -n 4 -c 14 -o distributed_mcz.png draw_mcz.py

Its only argument is the version of the circuit: ``mcz``, the default, ``cz`` or ``cx``.
"""
import sys

from prog_grover import distributed_mcz


def main(env=None):
    """Create the circuit of each rank.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.
    """
    comm = env.comm
    with comm:
        circuit = env.create_circuit(num_qubits=3 if comm.rank == 0 else 2, num_clbits=3)
        distributed_mcz(comm, circuit, [2, 2, 2], *sys.argv[1:2])
