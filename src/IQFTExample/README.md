# Distributed inverse quantum Fourier transform

This example applies the inverse quantum Fourier transform (iQFT) to a register shared out among
several virtual QPUs on different nodes of the QMIO supercomputer at CESGA. It implements the
algorithm of:

> F. J. Cardama, J. Vázquez-Pérez, T. F. Pena and A. Gómez, "Communication-Efficient Distributed
> Inverse Quantum Fourier Transform", 2026. [arXiv:2605.10710](https://arxiv.org/abs/2605.10710)

It is written with [netQMPI](https://github.com/NetQIR/netqmpi) and runs on
[CUNQA](https://github.com/CESGA-Quantum/cunqa), with one MPI process per QPU.

![Probability and Bell pairs with each tolerance](images/iqft_4x2.png)

*8 qubits in 4 QPUs, with `./run.sh -q 2 -e 0,0.1,0.25`. A tolerance of 0.1 saves some
communication with almost no error; 0.25 is too much for so few qubits.*

## The algorithm

The register has *n* = *PQ* qubits, in *P* nodes of *Q* qubits. Each qubit receives a phase
rotation of −π/2ᵏ from every previous qubit, where *k* is the distance between both, and then a
Hadamard gate. In the distributed version, each node:

1. receives the rotations controlled by the previous nodes, from the most distant to the closest one;
2. applies a **local iQFT** to its own qubits;
3. lends its qubits to the following nodes, as controls.

![The transform in 3 QPUs of 2 qubits](images/iqft_circuit.png)

*The exact transform of 6 qubits in 3 nodes, as in figure 6 of the paper, after preparing the input.
Drawn with [netQMPIVis](../netQMPIVis/README.md).*

Each control qubit is lent once to each node, with `expose`, for all its rotations there. This is
the *telegate* protocol of the paper, and uses **one Bell pair**. The exact transform needs
*QP*(*P* − 1)/2 pairs, which grows with the square of the number of nodes.

**The communication horizon.** The rotations become smaller very quickly with the distance. With a
tolerance ε, those with *k* > *t* = ⌈−log₂ ε⌉ are not needed. Two nodes only communicate if
some of their qubits are closer than that, so each node only needs the closest
*d*ₘₐₓ = ⌊(*t* − 1)/*Q*⌋ + 1. The number of pairs is then proportional to the number of nodes.

![Error and communication of the algorithm](images/scaling.png)

*Computed with [`iqft_plan.py`](iqft_plan.py), without simulating the circuit. Left: error of the approximate
transform, as in figure 9 of the paper. Right: Bell pairs, removing whole blocks.*

As is usual, the final swap of the qubits is not applied: the input has its qubits in reverse
order with respect to the output.

### Which rotations are removed

The option `-p` chooses among three ways of pruning. The first one is that of section 3.2.1 of the paper,
and the default.

| `-p` | Removes | Why |
|---|---|---|
| `block` | All the rotations between two nodes, or none | The links beyond the horizon are not needed |
| `qubit` | All the rotations of a control qubit in a node, or none | Each qubit that is not lent saves a Bell pair |
| `gate` | Each rotation with *k* > *t*, also inside the nodes | It is the usual approximate transform |

Theoretical results with 4 nodes of 4 qubits, for the number most affected by pruning. Each cell has the Bell
pairs in each shot and the probability of the right outcome:

| ε | *t* | `block` | `qubit` | `gate` |
|---|---|---|---|---|
| 0 | | 24, 1.000 | 24, 1.000 | 24, 1.000 |
| 0.02 | 6 | 20, 1.000 | 16, 0.999 | 16, 0.996 |
| 0.1 | 4 | 12, 0.976 | 12, 0.976 | 12, 0.914 |
| 0.25 | 2 | 12, 0.976 | 6, 0.555 | 6, 0.167 |

Once a qubit has been lent, removing some of its rotations does not save any communication, and
only adds error: `gate` is never better than `qubit`.

**The figures of the paper do not use pruning by blocks.** The numbers of figure 12 (Bell pairs)
are those of `qubit`. Figures 13 and 15 are those of `gate`, except that the rotations inside the nodes are
removed from *k* = *t* instead of *k* > *t*. In this way, all the numbers of the three figures
are reproduced. The pairs are the same with `qubit` and with `gate`.

### Interactive circuits

These pages show the transform in 3 QPUs of 2 qubits, step by step or one QPU at a time:

| Version | Page | Bell pairs |
|---|---|---|
| Exact | [iqft_exact.html](html/iqft_exact.html) | 6 |
| Horizon of 1 node (ε = 0.25) | [iqft_horizon.html](html/iqft_horizon.html) | 4 |

GitHub shows the code of these files instead of the page: download them and open them in a browser.

## Installation

This example uses the environment of the [GHZ example](../GHZExample/README.md), with the same
requirements, and does not need anything else:

```bash
cd GHZExample
sbatch --wait install.sbatch
```

## Running

```bash
./run.sh
```

It launches 4 QPUs on 4 nodes, runs the transform with three tolerances and releases the QPUs. It takes
about a minute, or several if Slurm has to power up the nodes.

| Option | Meaning | Default |
|---|---|---|
| `-e` | Tolerances from 0 to 1, separated by commas. With 0, the transform is exact | `0,0.02,0.1` |
| `-q` | Qubits of the transform on each QPU | 4 |
| `-n` | QPUs used, from 1 to 4 | 4 |
| `-x` | Number encoded in the input. It can have decimals with `-i fourier` | The largest one |
| `-i` | [Input](#how-it-is-checked): `fourier` or `basis` | `fourier` |
| `-p` | [Rotations removed](#which-rotations-are-removed): `block`, `qubit` or `gate` | `block` |
| `-l` | Logging level: `debug`, `info`, `warning` or `error` | `info` |
| `-s` | Number of shots | 1000 |
| `-b` | CUNQA simulator. With these circuits, Munich is much faster than Aer | `Munich` |

The figure is saved in the folder `results`.

| Exit code | Meaning |
|---|---|
| 0 | The outcomes agree with the theory |
| 1 | A check has failed, or there was an error |
| 2 | Invalid option, or the QPUs are not enough |

## How it is checked

The input can be prepared in two ways, in both cases without communication:

- **`fourier`**, as in the paper: the Fourier transform of a number. The outcome must be that number. If it
  has decimals, as in a phase estimation whose result is not exact, several outcomes are possible
  and the QPUs are correlated.
- **`basis`**: the number itself. All the outcomes are then equally likely, and the result is in the
  phases. Each QPU undoes the phases that it should have and the outcome must be 0. This detects errors of phase,
  which the other input does not show.

For each tolerance, the program checks that the probability of the right outcome agrees with the
theory within 4 standard deviations; with `fourier`, that the whole distribution does too; that
the error is within the bound of theorem 1 of the paper; and that the Bell pairs and the rotations
are those expected. The theory is computed for the circuit with the rotations removed, and
is tested against an independent simulation in [`test_iqft_plan.py`](../../tests/test_iqft_plan.py), which also checks that
the exact version is the inverse of the Fourier matrix.

## Example run

Output of `./run.sh` on 2 January 2027, without the lines about the bound:

```text
00:58:19 INFO    [rank 0 c7-3] Inverse Fourier transform of 16 qubits in 4 nodes. Input: fourier, number 65535. Pruning by block
00:58:21 INFO    [rank 0 c7-3] --- Tolerance 0: exact transform, 0 of 120 rotations removed
00:58:21 INFO    [rank 0 c7-3] OK     distance to the theoretical distribution: 0.000 (limit: 0.068)
00:58:21 INFO    [rank 0 c7-3] OK     probability of 65535: 1.000 (theory: 1.000 +- 0.001)
00:58:21 INFO    [rank 0 c7-3] OK     Bell pairs in each shot: 24 (6.0 per node), and 96 rotations between nodes and 24 inside them
00:58:21 INFO    [rank 0 c7-3] --- Tolerance 0.02: threshold t = 6, communication horizon = 2, 16 of 120 rotations removed
00:58:21 INFO    [rank 0 c7-3] OK     distance to the theoretical distribution: 0.000 (limit: 0.068)
00:58:21 INFO    [rank 0 c7-3] OK     probability of 65535: 1.000 (theory: 1.000 +- 0.002)
00:58:21 INFO    [rank 0 c7-3] OK     Bell pairs in each shot: 20 (5.0 per node), and 80 rotations between nodes and 24 inside them
00:58:21 INFO    [rank 0 c7-3] --- Tolerance 0.1: threshold t = 4, communication horizon = 1, 48 of 120 rotations removed
00:58:21 INFO    [rank 0 c7-3] OK     distance to the theoretical distribution: 0.009 (limit: 0.086)
00:58:21 INFO    [rank 0 c7-3] OK     probability of 65535: 0.976 (theory: 0.976 +- 0.020)
00:58:21 INFO    [rank 0 c7-3] OK     Bell pairs in each shot: 12 (3.0 per node), and 48 rotations between nodes and 24 inside them
```

With a tolerance of 0.1, **half of the Bell pairs** give the right number in 97.6 % of the shots.
Other cases that were tried:

| Options | Tolerance | Bell pairs | Probability | Theory |
|---|---|---|---|---|
| `-i basis` | 0.1 | 12 | 0.979 | 0.976 |
| `-q 3 -x 1234.4` | 0 | 18 | 0.570 | 0.573 |
| `-q 3 -x 1234.4` | 0.25 | 9 | 0.602 | 0.568 |
| `-q 2` | 0.25 | 6 | 0.737 | 0.754 |
| `-q 2 -p qubit -i basis` | 0.5 | 3 | 0.174 | 0.155 |
| `-q 2 -p gate` | 0.25 | 6 | 0.601 | 0.586 |
| `-n 3 -q 2 -b Aer` | 0.25 | 4 | 0.895 | 0.896 |

## Differences with the paper

- The paper simulates a single circuit with Qiskit. Here, each QPU has its own circuit and its own
  process, and the Bell pairs, the measurements of the protocol and its corrections are also simulated.
- The simulation has no noise, so the results with the noise of real computers (figure 10) are not
  reproduced.
- Each QPU only needs one communication qubit, as the control qubits are lent one by one.

## Files

| File | Purpose |
|---|---|
| `run.sh` | Runs the whole example |
| `prog_iqft.py` | The netQMPI program. `distributed_iqft` is the algorithm of the paper |
| `iqft_plan.py` | Rotations, communication and theory. It only needs Python |
| `iqft_plot.py` | Figures. `python iqft_plot.py FILE` draws that of the scaling |

The launcher of the QPUs and the one that runs one process per QPU are in
[GHZExample](../GHZExample/README.md), where their limitations are also explained.

## Licence

This example is part of QuantumAI and is distributed under the [EUPL 1.2](../../LICENSE).
