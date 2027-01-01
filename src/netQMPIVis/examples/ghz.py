"""GHZ state with 2 qubits on each rank, built with a shared control."""


def main(env=None):
    """Create the circuit of each rank.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.
    """
    comm = env.comm
    others = list(range(1, comm.size))
    with comm:
        circuit = env.create_circuit(num_qubits=2, num_clbits=2)
        if comm.rank == 0:
            circuit.h(0)
        control = comm.expose(circuit, 0, others, root=0)
        if comm.rank != 0:
            circuit.cx(control, 0)
        comm.unexpose(circuit, others, root=0)
        circuit.cx(0, 1)
        circuit.measure_all()
