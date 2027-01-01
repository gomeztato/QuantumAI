"""Rank 0 prepares a state and sends it to rank 1, which measures it."""
import math


def main(env=None):
    """Create the circuit of each rank.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.
    """
    comm = env.comm
    with comm:
        circuit = env.create_circuit(num_qubits=1, num_clbits=1)
        if comm.rank == 0:
            circuit.ry(math.pi / 3, 0)
            comm.qsend(circuit, [0], 1)
        else:
            comm.qrecv(circuit, [0], 0)
            circuit.measure(0, 0)
