# GHZ state across 4 virtual QPUs

This example prepares a 16-qubit GHZ state shared by 4 virtual QPUs, each on a different
node of the QMIO supercomputer at CESGA, and checks that the QPUs are really entangled.

It uses [netQMPI](https://github.com/NetQIR/netqmpi) to write the distributed program and
[CUNQA](https://github.com/CESGA-Quantum/cunqa) to emulate the QPUs. As in a real
infrastructure, there is one classical (MPI) process next to each QPU. It receives only the
outcomes of that QPU, and the outcomes are combined through MPI.

![Histograms of the global outcome and of each QPU](images/ghz_n4.png)

*Outcomes of the run documented [below](#example-run). Top: the 4 QPUs combined shot by
shot. Bottom: each QPU separately.*

## Requirements

- An account on QMIO (`qmio.cesga.es`) that can submit jobs to the `ilk` partition.
- The `STORE` environment variable, which QMIO defines. CUNQA keeps its files in
  `$STORE/.cunqa`.
- About 1.5 GB free in `$STORE` during the installation, and 170 MB afterwards.
- Access to GitHub and PyPI from the compute nodes, which QMIO provides.

The scripts depend on the modules and Slurm partitions of QMIO. To use another cluster,
adapt `modules.sh` and the `#SBATCH` lines of the `.sbatch` files.

## Installation

Only needed once. On QMIO, get the repository and go to the folder of the example:

```bash
cd $STORE
git clone https://github.com/gomeztato/QuantumAI.git
cd QuantumAI/src/GHZExample
sbatch --wait install.sbatch
```

The job took about 8 minutes in our test. The last lines of `install-<job>.log` must include
`== INSTALLATION OK`. Everything is installed in the `env` folder:

- CUNQA 3.2.0, built with [`cunqa-memory.patch`](../../patches/README.md).
- A Python environment with netQMPI 0.4.0 and mpi4py 4.1.2.

MPI, Boost, Eigen, Qiskit 1.2.4 and matplotlib come from the QMIO modules. To reinstall,
delete `env` and submit the job again.

**Why the patch is needed.** CUNQA 3.2.0 returns only the aggregated counts of each QPU,
which do not show the correlations between QPUs. The patch adds the option `memory=True`,
with which each QPU also returns its own sequence of outcomes, shot by shot. The modules of
CUNQA installed on QMIO do not include it.

## Running

```bash
./run.sh
```

The script launches the 4 QPUs, runs the program and releases the QPUs, even if something
fails. It usually takes under a minute, or several if Slurm has to power up the nodes.

| Option | Meaning | Default |
|---|---|---|
| `-n` | Data qubits used on each QPU | 4 |
| `-l` | Logging level: `debug`, `info`, `warning` or `error` | `info` |
| `-s` | Number of shots | 1000 |
| `-b` | CUNQA simulator. Only Munich has been tested with this example | `Munich` |

For example, `./run.sh -n 2 -l debug -s 5000`. The histograms are saved in
`results/ghz_n<N>.png`.

| Exit code | Meaning |
|---|---|
| 0 | The GHZ state has been verified |
| 1 | A check has failed, or there was an error |
| 2 | Invalid option, or some QPU does not support the requested number of qubits |

### Using more qubits

The QPUs are launched with 4 data qubits and 1 communication qubit, so `-n 5` fails:

```text
ERROR   [rank 0 c7-7] The QPU of this node has 4 data qubits and 1 communication qubits; 5 and 1 are needed
ERROR   [rank 0 c7-7] Cannot run with N = 5. No circuit has been launched
```

To use more, change the first value of `num_qubits` in `vqpu_4q.json`. The simulator handles
the qubits of all the QPUs together, so the cost can grow quickly.

## Example run

Output of `./run.sh` on 1 January 2027, after a clean installation:

```text
Job 635082 submitted (nodes that are powered down take a few minutes to start)
  QPU 0: node c7-3, qubits [data, communication] = [4, 1]
  QPU 1: node c7-4, qubits [data, communication] = [4, 1]
  QPU 2: node c7-5, qubits [data, communication] = [4, 1]
  QPU 3: node c7-6, qubits [data, communication] = [4, 1]
Each QPU on a different node: YES
19:37:15 INFO    [rank 0 c7-3] GHZ of 16 qubits: 4 QPUs with 4 qubits each
19:37:15 INFO    [rank 3 c7-6] Outcomes of my QPU: {'0000': 513, '1111': 487}
19:37:15 INFO    [rank 2 c7-5] Outcomes of my QPU: {'0000': 513, '1111': 487}
19:37:15 INFO    [rank 1 c7-4] Outcomes of my QPU: {'0000': 513, '1111': 487}
19:37:15 INFO    [rank 0 c7-3] Outcomes of my QPU: {'0000': 513, '1111': 487}
19:37:16 INFO    [rank 0 c7-3] Global outcome: {'0000|0000|0000|0000': 513, '1111|1111|1111|1111': 487}
19:37:16 INFO    [rank 0 c7-3] OK     Z basis: 100.0 % of the shots are all 0 or all 1
19:37:16 INFO    [rank 0 c7-3] OK     X basis: average parity +1.000 (GHZ: +1)
19:37:16 INFO    [rank 0 c7-3] OK     fidelity with the GHZ >= 1.000 (above 0.5: entangled)
19:37:16 INFO    [rank 0 c7-3] OK     control without coherence: average parity -0.032 (expected: 0)
19:37:16 INFO    [rank 0 c7-3] Histograms saved to results/ghz_n4.png
```

The outcomes are random: the two counts will vary around 500, and the parity of the control
around 0. The job number, the nodes and the order of the ranks will also change. The
simulation has no noise, so the other values should be the same.

## How it works

**Preparing the state.** QPU 0 puts its first qubit in superposition and lends it to the
other QPUs as a control (`expose` in netQMPI). Each QPU copies it into its own first qubit
with a CNOT, and then extends the state to its remaining qubits. The result is
(|00…0⟩ + |11…1⟩)/√2 over the 16 qubits.

**Checking the state.** Seeing only "all 0" and "all 1" is not enough, because a classical
mixture of the two gives the same outcomes. The circuit is therefore run three times:

1. **Z basis:** every shot must be all 0 or all 1.
2. **X basis:** the number of ones must always be even (average parity +1). A classical
   mixture gives even and odd equally often (average parity 0).
3. **Control:** a measurement destroys the superposition on purpose. The parity must drop
   to about 0, which shows that the previous check can tell both cases apart.

The first two give a lower bound of the fidelity with the ideal GHZ state. A value above 0.5
means that the state is entangled.

**Combining the outcomes.** Each process only knows the sequence of its own QPU. Process 0
gathers the 4 sequences with MPI and joins them by shot number, since shot *i* is the same
one on every QPU.

## Files

| File | Purpose |
|---|---|
| `run.sh` | Runs the whole example |
| `install.sbatch` | Installs CUNQA and the Python environment |
| `prog_ghz.py` | The netQMPI program: GHZ, checks and results |
| `netqmpi_mpi.py` | Runs netQMPI programs with one MPI process per QPU (prototype) |
| `histogram.py` | Draws the histograms |
| `launch_qpus.sh`, `vqpus.sbatch` | Launch the 4 QPUs, one per node |
| `vqpu_4q.json` | Qubits of each QPU |
| `modules.sh`, `activate.sh` | Load the modules and activate the environment |

The change to CUNQA 3.2.0 is in the folder of [patches](../../patches/README.md) of the repository.

## Limitations

- The QPUs run on different nodes, but CUNQA computes their joint quantum state in a single
  process on one of them.
- CUNQA keeps the list of active QPUs in `$STORE/.cunqa`. Avoid using other versions of CUNQA
  at the same time.
- `netqmpi_mpi.py` is a prototype. netQMPI 0.4.0 itself runs all the ranks in one process.

## Troubleshooting

- **The launch takes several minutes.** Check `squeue -u $USER`: the state `CF` means that
  the nodes are starting. The script waits for at least 12 minutes.
- **Slurm rejects the job.** You may need to choose an account: run
  `export SBATCH_ACCOUNT=<account>` first. List yours with
  `sacctmgr show assoc user=$USER format=account,partition`.
- **The QPUs do not start.** See `logs/vqpus-<job>.log`.
- **QPUs left running after an abrupt interruption.** Release them with `scancel <job>`. They
  also stop on their own after 20 minutes.

## Licence

This example is part of QuantumAI and is distributed under the
[EUPL 1.2](../../LICENSE). CUNQA and netQMPI are distributed by their authors under the
Apache 2.0 licence; the patch modifies CUNQA, and `netqmpi_mpi.py` follows parts of its code.
