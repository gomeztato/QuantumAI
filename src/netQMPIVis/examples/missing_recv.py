"""Wrong on purpose: rank 0 sends a qubit that nobody receives."""


def main(env=None):
    """Create the circuit of each rank.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.
    """
    comm = env.comm
    with comm:
        circuit = env.create_circuit(num_qubits=1, num_clbits=1)
        circuit.h(0)
        if comm.rank == 0:
            comm.qsend(circuit, [0], 1)
        circuit.measure(0, 0)
