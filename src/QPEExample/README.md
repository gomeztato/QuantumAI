# Iterative phase estimation that travels through several QPUs

This example estimates the phase of the eigenvalues of an operator, one bit at a time, in several
virtual QPUs on different nodes of the QMIO supercomputer at CESGA. Each QPU measures one bit, and
then **teleports the state to the next QPU**, which measures the following one.

It is written with [netQMPI](https://github.com/NetQIR/netqmpi) and runs on
[CUNQA](https://github.com/CESGA-Quantum/cunqa), with one MPI process per QPU.

![Phases measured in both cases](images/qpe.png)

*The two cases of the example, with 4 bits: an eigenvector always gives its phase, and the
superposition of all the eigenvectors gives any of the phases, at random.*

## The algorithm

If *U*|ψ⟩ = exp(2π*i*φ)|ψ⟩, phase estimation obtains *m* bits of φ. The iterative version only needs one
auxiliary qubit, besides the register with |ψ⟩, and obtains the bits from the last one to the
first one. In step *j* = 0, 1, … *m* − 1, the QPU number *j* mod 4:

1. receives the register from the previous QPU, by teleportation, and the bits that it does not know;
2. prepares its auxiliary qubit with a Hadamard gate, and applies with it a controlled *U* to the power
   2ᵐ⁻¹⁻ʲ;
3. turns the auxiliary qubit to remove the part of the phase that is already known. Each rotation
   depends on a bit measured before, usually in another QPU;
4. measures the auxiliary qubit after another Hadamard gate: this is the new bit.

With more bits than QPUs, the state goes back to the first one and continues.

![Two steps of the algorithm](images/qpe_circuit.png)

*Two steps, in 2 QPUs, with a register of 2 qubits (q0 and q1) in an eigenvector. At the end, the
register is measured to check it. Drawn with [netQMPIVis](../netQMPIVis/README.md).*

Each journey teleports the register with one Bell pair per qubit. In total there are (*m* − 1)*s*, for a
register of *s* qubits. Before leaving, the auxiliary qubit has been measured, so it does not travel.

### The operator

*U* adds 1 to the register, modulo *N* = 2ˢ: *U*|*y*⟩ = |*y* + 1⟩. It is a good test because everything about it is
known, and it is not diagonal:

- It has *N* eigenvectors, the Fourier states, and the phase of the number *k* is *k*/*N*.
- |0⟩ is the sum of all of them with the same weight, so it is the **superposition of all the
  eigenvectors**.
- Applying it 2ʲ times is the same as adding 2ʲ, which costs as much as adding 1. It is done with Draper's
  adder: a Fourier transform, controlled phases, and the inverse transform.

It is in [`adder.py`](adder.py), with the theory. To use another operator, change `controlled_add`.

### The two cases

| Initial state | What must happen |
|---|---|
| An eigenvector, number 11 by default | All the shots give its phase, 11/16 = 0.1011 in binary |
| The superposition of the 16 eigenvectors | Each shot gives one of the 16 phases, all equally likely |

In the second case the state changes on the way: each bit measured discards half of the eigenvectors, and in
the end only that of the phase measured remains. To check it, the last QPU measures
which eigenvector is in the register. It must be **that of the phase in every shot**, although the bits of the phase
were measured in 4 different QPUs.

### Interactive circuits

These pages show the whole circuit of each case step by step, or one QPU at a time:

| Initial state | Page |
|---|---|
| Eigenvector | [qpe_eigenvector.html](html/qpe_eigenvector.html) |
| Superposition | [qpe_superposition.html](html/qpe_superposition.html) |

GitHub shows the code of these files instead of the page: download them and open them in a browser.

## Installation

This example uses the environment of the [GHZ example](../GHZExample/README.md), with the same
requirements. Install that one first, and then this one, which takes a few seconds:

```bash
cd GHZExample
sbatch --wait install.sbatch
cd ../QPEExample
./install.sh
```

`install.sh` downloads netQMPI 0.4.0 to the folder `netqmpi` and applies
[`netqmpi-classical.patch`](../../patches/README.md), a prototype that is not an official part of netQMPI.
It is needed to send the bits measured to another QPU while the circuit runs (`send_bits`, `recv_bits`) and
for the gates that depend on them (`c_if`).

## Running

```bash
./run.sh
```

It launches 4 QPUs on 4 nodes, runs both cases and releases the QPUs. It takes less than a minute, or several
if Slurm has to power up the nodes.

| Option | Meaning | Default |
|---|---|---|
| `-m` | Bits of the phase, which are also the steps | 4 |
| `-q` | Qubits of the register. There are 2 to this power eigenvectors | 4 |
| `-k` | Eigenvector of the first case | 11, or its last bits if there are fewer eigenvectors |
| `-l` | Logging level: `debug`, `info`, `warning` or `error` | `info` |
| `-s` | Number of shots | 1000 |
| `-b` | CUNQA simulator: `Munich` or `Aer`. [Others do not work](#simulators) | `Munich` |

With fewer bits than qubits, some phases cannot be written exactly and several outcomes are possible. The figure
is saved in the folder `results`.

| Exit code | Meaning |
|---|---|
| 0 | The outcomes agree with the theory |
| 1 | A check has failed, or there was an error |
| 2 | Invalid option, or the QPUs are too small |

## Example run

Output of `./run.sh` on 2 January 2027:

```text
02:13:38 INFO    [rank 0 c7-3] Phase estimation with 4 bits, a register of 4 qubits and 4 QPUs
02:13:39 INFO    [rank 0 c7-3] --- Initial state: eigenvector 11, of phase 11/16 = 0.6875
02:13:39 INFO    [rank 0 c7-3] Most frequent phases: 0.1011 = 0.6875 (1000)
02:13:39 INFO    [rank 0 c7-3] OK     distance to the theoretical distribution: 0.000 (limit: 0.068)
02:13:39 INFO    [rank 0 c7-3] OK     the register ends in the eigenvector of the phase measured: 1000 of 1000 shots
02:13:39 INFO    [rank 0 c7-3] OK     in each shot: 12 qubits teleported (journeys: 3, qubits of the register: 4) and 6 classical bits sent
02:13:39 INFO    [rank 0 c7-3] --- Initial state: superposition of the 16 eigenvectors
02:13:39 INFO    [rank 0 c7-3] Most frequent phases: 0.0001 = 0.0625 (72), 0.0110 = 0.375 (71), 0.0011 = 0.1875 (71), 0.1111 = 0.9375 (67)
02:13:39 INFO    [rank 0 c7-3] OK     distance to the theoretical distribution: 0.044 (limit: 0.129)
02:13:39 INFO    [rank 0 c7-3] OK     the register ends in the eigenvector of the phase measured: 1000 of 1000 shots
02:13:39 INFO    [rank 0 c7-3] OK     in each shot: 12 qubits teleported (journeys: 3, qubits of the register: 4) and 6 classical bits sent
02:13:40 INFO    [rank 0 c7-3] Histograms saved to results/qpe_1798852409_937277.png
```

For each case, the program compares the distribution of the phase and the final eigenvector, together, with the
theoretical one; checks that both agree in every shot, if the phases are exact; and counts the
qubits teleported. Other cases that were tried, all of them with the right result:

| Options | What it shows |
|---|---|
| `-m 6 -q 3 -k 5` | 6 steps: the state goes through the first two QPUs twice |
| `-m 3 -q 4` | The phase 0.1011 does not fit in 3 bits: 0.110 in 438 shots and 0.101 in 410. In theory, 410.5 each |
| `-m 2 -q 2 -k 1 -b Aer` | With Aer. Only two QPUs take part |
| `-m 5 -q 2 -k 3` | More bits than needed: the ones left over are 0 |

## Simulators

In CUNQA 3.2.0, some simulators cannot run this example:

- **Qulacs** gives wrong phases, and the program reports it. It applies the gates `rx`, `ry` and `rz` with the
  opposite sign.
- **Qsim** applies the controlled phase, `cp`, with the opposite sign when the circuit is run shot by shot, as
  here.
- **Cunqa** does not have the controlled phase gate, and stops.

## Files

| File | Purpose |
|---|---|
| `run.sh` | Runs the whole example |
| `install.sh` | Gets netQMPI and applies the patch |
| `prog_qpe.py` | The netQMPI program. `travelling_qpe` is the algorithm |
| `adder.py` | The operator, its eigenvectors and the theory. It only needs Python |
| `qpe_plot.py` | Histograms |

The operator and the theory are tested in [`test_qpe_adder.py`](../../tests/test_qpe_adder.py). The launcher of
the QPUs and the one that runs one process per QPU are in [GHZExample](../GHZExample/README.md), where
their limitations are also explained.

## Licence

This example is part of QuantumAI and is distributed under the [EUPL 1.2](../../LICENSE). The
patch modifies netQMPI, distributed by its authors under the Apache 2.0 licence.
