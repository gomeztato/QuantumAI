"""Quantum Fourier transform: a long circuit.

Its only argument is the number of qubits on each rank, 2 by default.
"""
import math
import sys


def main(env=None):
    """Create the circuit of each rank.

    Args:
        env (netqmpi.sdk.environment.Environment): Environment of this rank.
    """
    comm = env.comm
    qubits = int(sys.argv[1]) if len(sys.argv) > 1 else 2       # on each rank
    total = qubits * comm.size
    with comm:
        circuit = env.create_circuit(num_qubits=qubits, num_clbits=qubits)
        for target in range(total):
            owner, qubit = divmod(target, qubits)
            if comm.rank == owner:
                circuit.h(qubit)
            for control in range(target + 1, total):
                lender, lent = divmod(control, qubits)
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
