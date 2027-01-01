"""Quantum Fourier transform with 2 qubits on each rank: a long circuit."""
import math

QUBITS = 2      # on each rank


def main(env=None):
    """Create the circuit of each rank.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.
    """
    comm = env.comm
    total = QUBITS * comm.size
    with comm:
        circuit = env.create_circuit(num_qubits=QUBITS, num_clbits=QUBITS)
        for target in range(total):
            owner, qubit = divmod(target, QUBITS)
            if comm.rank == owner:
                circuit.h(qubit)
            for control in range(target + 1, total):
                lender, lent = divmod(control, QUBITS)
                angle = math.pi / 2 ** (control - target)
                if lender == owner:
                    if comm.rank == owner:
                        circuit.cp(lent, qubit, angle)
                elif comm.rank in (owner, lender):
                    # The control is on another rank, which lends it
                    received = comm.expose(circuit, lent, [owner], root=lender)
                    if comm.rank == owner:
                        circuit.cp(received, qubit, angle)
                    comm.unexpose(circuit, [owner], root=lender)
        circuit.measure_all()
