# Distributed Grover's search with a router

This example searches for a bit string with Grover's algorithm, sharing out its qubits among
several virtual QPUs on different nodes of the QMIO supercomputer at CESGA. It implements the
distributed version presented in section III-C of:

> I. F. Llovo, G. Díaz-Camacho, N. Costas Lago and A. Gómez Tato, "Network-Assisted Collective
> Operations for Efficient Distributed Quantum Computing", *IEEE Transactions on Quantum
> Engineering*, vol. 6, 2025.
> [doi.org/10.1109/TQE.2025.3619387](https://doi.org/10.1109/TQE.2025.3619387)

It is written with [netQMPI](https://github.com/NetQIR/netqmpi) and runs on
[CUNQA](https://github.com/CESGA-Quantum/cunqa), with one MPI process per QPU. The authors also
published an implementation in Q# and Qiskit, in which the whole circuit is a single program:
[doi.org/10.5281/zenodo.17376198](https://doi.org/10.5281/zenodo.17376198).

![Histograms of the global outcome and of each worker](images/grover_101101.png)

*Search of `101101` among 64 strings, in the run documented [below](#example-run).*

## The algorithm

The QPUs form a star. The **workers** hold the qubits of the search and have no link between
them. They are only linked to the **router**, which also takes part in the computation.

Each layer of Grover's algorithm needs two Z gates controlled by all the qubits (MCZ): one for
the oracle, which marks the string, and another for the diffuser. Everything else is local.
Each MCZ is distributed with algorithm 1 of the paper, which uses **one Bell pair per worker**:

| Step | In the paper | In this program |
|---|---|---|
| 1 | The router and each worker share a Bell pair | The router prepares \|+⟩ and lends it with `expose` |
| 2 | Each worker applies a local MCZ on its data and its half of the pair, measures that half in the X basis and sends the outcome | `mcz`, and `unexpose` to end the loan |
| 3 | The router corrects its qubits, applies an MCZ on them, measures them in the X basis and sends the outcomes | `unexpose`, `mcz`, `measure` and `send_bits` |
| 4 | Each worker applies a local MCZ on its data if it receives a 1 | `recv_bits` and `c_if(...).mcz(...)` |

![One distributed MCZ gate](images/distributed_mcz.png)

*One distributed MCZ gate with 3 workers of 2 qubits, as in figure 6 of the paper. Rank 0 is the
router. Drawn with [netQMPIVis](../netQMPIVis/README.md) from [`draw_mcz.py`](draw_mcz.py).*

With *k* workers and *L* layers, the algorithm uses 2*kL* Bell pairs. The number of layers is that
of the implementation of the authors, ⌊π/4·√(2ⁿ) − 1/2⌋ for strings of *n* bits. As there, the
qubits are shared out among as few workers as possible.

**A difference with the paper:** the router attends to the workers one by one instead of all at
the same time, so that it only needs one communication qubit. The result and the number of Bell
pairs are the same, but the circuit is deeper.

## Three versions of the circuit

The workers and the router apply MCZ gates on their own qubits, which real QPUs cannot usually do
directly. There are three versions of the same algorithm, which only differ in those local gates:

| Version | Gates with several qubits | How |
|---|---|---|
| `mcz` | CZ, CCZ, CCCZ... | Applied directly |
| `cz` | Only CZ | The MCZ gates are decomposed, and the rest are gates of 1 qubit |
| `cx` | Only CX | The same, also for the CZ gates |

The decomposition, in [`decompositions.py`](decompositions.py), is exact and does not need more
qubits. A gate on *m* qubits becomes 2*ᵐ* − 2 gates of 2 qubits and 2*ᵐ* − 1 rotations. This is 6 for a
CCZ, as usual, but it grows exponentially: with many qubits in each QPU, a decomposition with
auxiliary qubits would be better.

![A CCZ gate with CX gates](images/ccz_with_cx.png)

*A CCZ gate in the version `cx`.*

![A CCZ gate with CZ gates](images/ccz_with_cz.png)

*The same in the version `cz`: each CX gate becomes a CZ gate between two H gates.*

The communication is the same in the three versions, with the same number of Bell pairs. The gates
that CUNQA uses internally in `expose` to share entanglement, which include a CX gate, are part of
the communication protocol and are not counted here.

| Target | Version | Gates of several qubits | Conditional ones | Probability | Theory | Simulation |
|---|---|---|---|---|---|---|
| `101101` | `mcz` | 40 CCZ | 30 CZ | 0.961 | 0.964 | 43 s (Aer) |
| `101101` | `cz` | 240 CZ | 30 CZ | 0.967 | 0.964 | 5 s (Munich) |
| `101101` | `cx` | 240 CX | 30 CX | 0.957 | 0.964 | 3 s (Munich) |
| `110100101` | `cz` | 1632 CZ | 612 CZ | 0.998 | 0.999 | 406 s (Munich) |
| `110100101` | `cx` | 1632 CX | 612 CX | 1.000 | 0.999 | 68 s (Munich) |

*Gates in the 4 QPUs in each shot, and time of 1000 shots. The times depend on the simulator and
say nothing about a real QPU.*

### Interactive circuits

These pages contain one layer of the search of `101101`, with its oracle and its diffuser, so they
show every step of the algorithm. They can be explored step by step or one QPU at a time:

| Version | Page | Operations | Columns |
|---|---|---|---|
| `mcz` | [grover_layer_mcz.html](html/grover_layer_mcz.html) | 96 | 53 |
| `cz` | [grover_layer_cz.html](html/grover_layer_cz.html) | 288 | 150 |
| `cx` | [grover_layer_cx.html](html/grover_layer_cx.html) | 204 | 115 |

GitHub shows the code of these files instead of the page: download them and open them in a browser.
They were created with [netQMPIVis](../netQMPIVis/README.md), which also works without a cluster.
After running `git clone` and `git apply` as in `install.sh`:

```bash
PYTHONPATH=netqmpi netqmpivis -n 4 --name "One layer of distributed Grover, version cz" \
    -o html/grover_layer_cz.html prog_grover.py --gates cz --layers 1
```

## Requirements and installation

This example uses the environment of the [GHZ example](../GHZExample/README.md), with the same
requirements. Install that one first, and then this one, which takes a few seconds:

```bash
cd GHZExample
sbatch --wait install.sbatch
cd ../GroverExample
./install.sh
```

`install.sh` downloads netQMPI 0.4.0 to the folder `netqmpi` and applies
[`netqmpi-classical.patch`](../../patches/README.md). The patch is a prototype,
not an official part of netQMPI. It adds the operations that steps 3 and 4 need, which netQMPI
0.4.0 does not have: sending classical bits to another QPU while the circuit runs (`send_bits`,
`recv_bits`), gates that depend on them (`c_if`) and Z gates with any number of controls (`mcz`).

## Running

```bash
./run.sh
```

It launches 4 QPUs on 4 nodes, the router and 3 workers, runs the search and releases them. The
default search takes about a minute, or several if Slurm has to power up the nodes.

| Option | Meaning | Default |
|---|---|---|
| `-g` | [Version of the circuit](#three-versions-of-the-circuit): `mcz`, `cz` or `cx` | `mcz` |
| `-t` | Bit string to find. Its first bits are in worker 1 | `101101` |
| `-q` | Data qubits of each worker. The string can have up to 3 times as many bits | 2 |
| `-i` | Layers of the algorithm, or 0 for the number given above | 0 |
| `-l` | Logging level: `debug`, `info`, `warning` or `error` | `info` |
| `-s` | Number of shots | 1000 |
| `-b` | CUNQA simulator | `Aer` for `mcz`, as Munich does not support Z gates with several controls, and `Munich` for the others, as it is much faster |

For example, `./run.sh -g cx -t 011 -q 1`. The histograms are saved in
`results/grover_<target>_<version>.png`.

**The time grows quickly with the size.** The simulator handles all the qubits of the 4 QPUs
together, one shot at a time. The default search took about 45 s, and another of 9 bits with
`-t 110100101 -q 3 -s 500`, 3 min 34 s.

| Exit code | Meaning |
|---|---|
| 0 | The search works as the theory predicts |
| 1 | A check has failed, or there was an error |
| 2 | Invalid option, or the string does not fit in the workers |

## Example run

Output of `./run.sh` on 1 January 2027:

```text
Job 635134 submitted (nodes that are powered down take a few minutes to start)
  QPU 0: node c7-3, qubits [data, communication] = [3, 1]
  QPU 1: node c7-4, qubits [data, communication] = [2, 1]
  QPU 2: node c7-5, qubits [data, communication] = [2, 1]
  QPU 3: node c7-6, qubits [data, communication] = [2, 1]
Each QPU on a different node: YES
22:37:46 INFO    [rank 0 c7-3] Search of 101101 among 64 strings: 5 layers, a router and 3 workers with [2, 2, 2] qubits, version mcz
22:38:29 INFO    [rank 1 c7-4] Most frequent outcomes of my QPU: {'10': 972, '00': 12, '11': 10, '01': 6}
22:38:29 INFO    [rank 0 c7-3] OK     most frequent string: 101101 (target: 101101)
22:38:29 INFO    [rank 0 c7-3] OK     probability of the target: 0.965 (theory: 0.964 +- 0.025)
22:38:29 INFO    [rank 0 c7-3] OK     Bell pairs in each shot: 30 (2 x 3 workers x 5 layers)
22:38:29 INFO    [rank 0 c7-3] Trying strings at random would find it with probability 0.016
22:38:29 INFO    [rank 0 c7-3] OK     gates with several qubits: {'CCZ': 40} always applied and {'CZ': 30} conditional
22:38:29 INFO    [rank 2 c7-5] Most frequent outcomes of my QPU: {'11': 976, '01': 15, '10': 6, '00': 3}
22:38:29 INFO    [rank 3 c7-6] Most frequent outcomes of my QPU: {'01': 972, '10': 12, '00': 11, '11': 5}
22:38:29 INFO    [rank 0 c7-3] Histograms saved to results/grover_101101_mcz.png
```

The program makes four checks: that the most frequent string is the target, that its
probability agrees with the theory, sin²((2*L*+1)·arcsin(2^(−*n*/2))), within 4 standard
deviations, that the number of Bell pairs is that of the paper, and that only the gates of the
chosen version are used. Other searches that were tried with the version `mcz`:

| Target | Qubits of the workers | Layers | Probability | Theory | Bell pairs |
|---|---|---|---|---|---|
| `011` | 1, 1, 1 | 1 | 0.788 | 0.781 | 6 |
| `1011` | 2, 2 | 2 | 0.910 | 0.908 | 8 |
| `10110` | 2, 2, 1 | 3 | 0.904 | 0.897 | 18 |
| `110100101` | 3, 3, 3 | 17 | 1.000 | 0.999 | 102 |

## Files

| File | Purpose |
|---|---|
| `run.sh` | Runs the whole example |
| `install.sh` | Gets netQMPI and applies the patch |
| `prog_grover.py` | The netQMPI program. `distributed_mcz` is algorithm 1 of the paper |
| `decompositions.py` | MCZ gates for each version of the circuit |
| `draw_mcz.py` | Circuit of a single distributed MCZ, to be drawn |

The patch is in the folder of [patches](../../patches/README.md) of the repository. The launcher of the QPUs, the one that runs one process per QPU and the histograms are in
[GHZExample](../GHZExample/README.md), where their limitations are also explained.

## Licence

This example is part of QuantumAI and is distributed under the [EUPL 1.2](../../LICENSE). The
patch modifies netQMPI, distributed by its authors under the Apache 2.0 licence. The paper and
the implementation of its authors, whose number of layers and sharing of qubits are followed
here, have a CC BY 4.0 licence.
