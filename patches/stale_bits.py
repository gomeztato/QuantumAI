"""Shows that outcomes of a circuit appear in the next one. CUNQA alone. Usage: FAMILY SIMULATOR"""
import sys
from cunqa.circuit import CunqaCircuit
from cunqa.qjob import gather
from cunqa.qpu import get_QPUs, qdrop, qraise, run


def circuits(bits):
    """Create two circuits that set some qubits to 1 and measure only those.

    Args:
        bits (list[int]): Qubits.

    Returns:
        list[cunqa.circuit.CunqaCircuit]: The circuits.
    """
    pair = []
    for _ in range(2):
        c = CunqaCircuit((2, 0), 2)
        c.is_dynamic = True
        for b in bits:
            c.x(b); c.measure(b, b)
        pair.append(c)
    return pair


fam = qraise(2, "00:05:00", simulator=sys.argv[2], quantum_comm=True, co_located=True, family=sys.argv[1])
try:
    qpus = get_QPUs(co_located=True, family=fam)
    gather(run(circuits([0, 1]), qpus, shots=10))
    second = [r.counts for r in gather(run(circuits([0]), qpus, shots=10))]
    ok = all(c == {"1": 10} for c in second)
    print("OK  " if ok else "BAD ", sys.argv[2], "second circuit, one measured bit:", second, "expected {'1': 10}")
finally:
    qdrop(fam)
