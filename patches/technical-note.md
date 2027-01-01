# Technical note: proposals for CUNQA and netQMPI

| | |
|---|---|
| **For** | The authors of [CUNQA](https://github.com/CESGA-Quantum/cunqa) and [netQMPI](https://github.com/NetQIR/netqmpi) |
| **From** | Andrés Gómez, CESGA |
| **Date** | 1 January 2027 |
| **Status** | Draft for discussion, version 6. It adds proposal 9, and a bug in the Qsim simulator of CUNQA |
| **Versions** | CUNQA 3.2.0, netQMPI 0.4.0, on QMIO |

## Summary

We propose letting a netQMPI program run on CUNQA as it would on real hardware: one
classical process next to each QPU, which receives only the outcomes of that QPU and
shares anything else through classical communication. Two things are missing today:

1. **CUNQA returns aggregated counts only.** With separate counts per QPU, a program
   cannot recover correlations between QPUs, such as those of a distributed GHZ state.
2. **netQMPI runs every rank in a single process.** On the CUNQA backend, ranks are traced
   one after another and the circuits run when the last one finishes. A rank therefore
   cannot use its outcomes to decide what to run next.

A third limitation appeared later: **in netQMPI, a rank cannot apply a gate that depends on a
measurement made by another rank**, although CUNQA supports it.

All three can be solved with small changes, and we have tested patches or prototypes. We also
found a bug in CUNQA that affects results today and is independent of the proposals. What we
ask from you:

| # | Project | Proposal | Status | Decision needed |
|---|---|---|---|---|
| – | CUNQA | **Bug:** bits of a circuit appear in the next one | Patch, tested | An option, or always? |
| – | CUNQA | **Bug:** wrong outcomes with Qsim | Reproduced, cause unknown | Fix it |
| 1 | CUNQA | `run(..., memory=True)` and `Result.memory` | Patch, tested | Accept the interface? |
| 2 | CUNQA | Submit one circuit of a distributed program | Prototype outside CUNQA | Where should it live? |
| 3 | CUNQA | Per-circuit halves of the telegate helpers | Prototype outside CUNQA | Where should they live? |
| 4 | CUNQA | One vQPU per node with quantum communication | Workaround outside CUNQA | Should `qraise` support it? |
| 9 | CUNQA | Independent programs in the QPUs of a family | Patch, tested | Accept the behaviour? |
| 5 | netQMPI | `comm.memory` in the current backend | Patch, tested | Accept the interface? |
| 6 | netQMPI | Backend with one MPI process per rank | Prototype, tested | Is it in scope? |
| 7 | netQMPI | Classical collectives in the SDK | Idea | Is it in scope? |
| 8 | netQMPI | Classical bits between ranks and conditional gates | Patch, tested | Accept the interface? |

We also present [netQMPIVis](#related-tool-netqmpivis), a tool that draws netQMPI programs and
finds communication errors without running them, in case it is useful to the project.

Proposal 8 is what netQMPI lacks to express a published algorithm: the
[distributed Grover's search](#a-published-algorithm-that-needs-it) of Llovo et al., in IEEE
Transactions on Quantum Engineering (2025).

Proposals 1 and 8 are useful on their own. Proposals 5 and 6 need proposal 1, and proposal 6
also benefits from 2, 3 and 4.

## Design principle

CUNQA emulates a real infrastructure, so it should not return information that a real QPU
would not have. For that reason we ruled out a joint histogram computed by the executor,
even though the executor has the data. Each QPU returns only its own sequence of outcomes,
and the program correlates them by shot index.

## Bug in CUNQA: bits left over from previous circuits

When several dynamic circuits run one after another on the same vQPUs, the results of a
circuit can include classical bits measured by a previous one. For example, after a circuit
that measures two bits, another that measures only one returns `{'11': 10}` instead of
`{'1': 10}`.

| Simulator | Result |
|---|---|
| Munich, Cunqa, Qulacs, Maestro, Qsim, Quest | Wrong |
| Aer | Correct |

It happens without communications, with classical and with quantum communications. In the last
case, **a QPU can also return bits measured by another one**: they share the register, and the part
of each QPU depends on the sizes of the circuits. It also happens between the shots of a circuit:
if a measurement is conditional, the shots that skip it return the outcome of an earlier shot.

**Cause.** The classical register of the simulator, `creg`, outlives the circuit. Of all the
adapters, only the one for Aer empties it in `clear()`; the others only reset the quantum
state. This is also the case in `main` at `d29bf83`.

**Proposed patch.** [`cunqa-reset-clbits.patch`](cunqa-reset-clbits.patch) does not change the
current behaviour. It adds two ways of cleaning the classical bits:

```python
run(circuits, qpus, shots=1000, reset_clbits=True)   # forget them after every shot

circuit.reset_clbits()          # set all of them to zero while the circuit runs
circuit.reset_clbits("c0")      # or a register, by its name
circuit.reset_clbits([0, 2])    # or some bits
```

- With the option, each QPU forgets its own bits before the first shot and after every shot.
  The bits that the circuit does not measure are not returned, as with Aer. With quantum
  communications, each QPU only cleans its part of the register, and only if it was asked to.
- The operation gives the bits a value, so they are returned as zeros if they are not written
  again. It makes the circuit dynamic and does not change the qubits.

netQMPI cannot use the option yet: its CUNQA backend only passes `shots` to `run`.

The patch changes 12 files, including 7 new unit tests. It applies to 3.2.0 and to `main` at
`d29bf83`, alone or after `cunqa-memory.patch`.

**Decision needed.** Whether the option should be off by default, as in the patch, or the bits
should always be forgotten. The first one keeps the results of existing programs, but those who do
not know the option will still get wrong bits.

**Without the patch**, programs can read only the rightmost bits, those that the circuit measures, if
they are the lowest-numbered ones.

The attached `stale_bits.py` reproduces it with CUNQA alone:
`python stale_bits.py <family> Munich`.

## Bug in CUNQA: wrong outcomes with Qsim

With quantum communications, teleporting a qubit that is 1 should always give 1. In 3.2.0 without
patches, and with 50 shots, Qsim gives 0 in 13 to 21 of them, in every one of 30 runs. Munich
gives none.

```python
a, b = CunqaCircuit((4, 1), 3, id="a"), CunqaCircuit((4, 1), 3, id="b")     # QPUs of 4 + 1 qubits
a.x(0)
qsend(a, 0, 4, [0, 1], b)
qrecv(b, 0, 4, [0, 1], a)
b.measure(0, 2)
```

We have not found the cause. The number of errors changes if the memory that the program reserves
is filled with other values (`MALLOC_PERTURB_=165`), which suggests that something is used without
being initialised. Besides, Qsim always uses the seed 0 if none is given, so it repeats the same
outcomes each time that the QPUs are raised; the patch of proposal 9 corrects only this.

## CUNQA

### 1. Shot-by-shot outcomes of each QPU

This addresses the first point of
[issue #570](https://github.com/CESGA-Quantum/cunqa/issues/570), *Get each shot
individually*. It does not cover the other two: stopping from the client and an indefinite
number of shots.

```python
qjobs = run(circuits, qpus, shots=1000, memory=True)
sequences = [result.memory for result in gather(qjobs)]   # one list per QPU
joint = Counter(zip(*sequences))                          # correlated by the program
```

- **Opt-in.** Without `memory=True`, messages and results do not change. The name follows
  the Qiskit convention.
- **Format.** `Result.memory` is a list of bit strings in execution order, with the same
  format as `Result.counts`.
- **Alignment.** Position *i* is shot *i* on every QPU run together with communications. An
  empty outcome is also stored, so that the positions never shift.
- **Scope.** The change covers the three executors that run dynamic circuits: no
  communication, classical and quantum. `RunConfig` reads the option, and each QPU only
  receives its own sequence.
- **Cost.** The result message grows linearly: about 7 bytes per shot for 4 measured bits,
  or some 7 MB for a million shots. We have not measured the effect on run time.

**Not covered:** circuits without communications or classical control, which go through
`native_execute` in each simulator, and the real QPU. For the former, `Result.memory` raises
an error that explains it.

Patch: [`cunqa-memory.patch`](cunqa-memory.patch), 6 files,
+79/−12, with 3 new unit tests. It applies to 3.2.0 and to `main` at `d29bf83`.

### 2. Submitting one circuit of a distributed program

`cunqa.qpu.run` needs all the circuits of the program in order to replace the circuit names
in the remote instructions with QPU identifiers. A process that only has its own circuit
cannot call it, although each vQPU already receives its circuit separately.

A directory of the other participants would be enough. For example:

```python
run(my_circuit, my_qpu, peers={"rank_1": qpu_id_1, "rank_2": qpu_id_2}, shots=1000)
```

The prototype does this with about 15 lines that replicate part of `run`, which would
break if the internal format changed.

### 3. Per-circuit halves of the telegate helpers

`cat_entangler` and `cat_disentangler` write into every participating circuit in one call.
However, the instructions of each circuit only depend on the names of the others and on a
shared tag. Exposing each half separately, as `qsend` and `qrecv` already do for teledata,
would let each process build its own.

A related detail: `cat_disentangler` is annotated as accepting `list[str]`, but it calls
circuit methods on every element, so passing names cannot work.

### 4. One vQPU per node with quantum communication

To place each classical process next to its QPU, each vQPU has to be on a different node.
From reading the code, `qraise` does not allow this with `--quantum_comm`:

- **In 3.2.0**, the executor step asks for `n_qpus * (cores_per_qpu - 1)` cores on one node.
  With 4 vQPUs on 4 nodes, no value of `cores_per_qpu` leaves enough cores on any node. We
  did not test it.
- **In `main`**, since pull request
  [#663](https://github.com/CESGA-Quantum/cunqa/pull/663), jobs with quantum communication
  always request `-N 1`.

`setup_qpus` and `setup_executor` themselves work across nodes. We launch them with our own
allocation: one task per node, with
enough cores on each for one vQPU and the executor.

### 9. Independent programs in the QPUs of a family

**Problem.** With quantum communications, the executor waits for a circuit from every QPU of the
family, one after another, before running anything. Therefore:

- If a QPU has no code, the rest are blocked forever. netQMPI avoids it by sending circuits that
  do nothing to the QPUs without a rank.
- Independent programs in different QPUs are simulated together: none ends before the slowest one,
  and all need the same number of shots.
- An error in a circuit ends the executor, and all the QPUs stop answering.

In a real infrastructure, a QPU without work does not affect the others, and several users can
use different QPUs at the same time.

**Proposed patch.** [`cunqa-programs.patch`](cunqa-programs.patch). A *program* is the group of QPUs
whose circuits communicate with each other, or a single QPU if its circuit does not communicate.

- The executor listens to all the QPUs at once, and starts each program as soon as all its QPUs
  have sent their circuits. The rest can be idle or running other programs.
- Each program runs in its own process, with only the qubits of its QPUs. Programs do not share any
  state, and an error, or even the death of the process, is reported only to its QPUs.
- Each program uses the part of the cores that corresponds to its QPUs.
- `run` names the program of each circuit, so that circuits of different clients are not mixed.
  Clients that do not use `run` still work: the program is obtained from the instructions.

Existing programs do not need any change.

**What to know before accepting it:**

- Each program takes between 3 and 16 ms more, the time to create its process and the state of the
  simulator. It matters only in loops with many very short runs.
- As the processes are new, the bits left over from previous circuits disappear with quantum
  communications. Those of previous shots remain, and so do all of them in the other modes.
- If two clients send programs to the same QPUs at the same moment, their circuits can arrive in
  different order and wait for each other. The executor detects it and cancels one of them, with an
  error. Before, it mixed them.
- It has not been tested with GPUs or with MPI instead of ZMQ between QPUs. With MPI it does not
  compile, as the new function of the channel is only written for ZMQ.

The patch changes 11 files, one of them new, and adds 3 unit tests. It applies to 3.2.0 and to
`main` at `d29bf83`, after `cunqa-memory.patch` and `cunqa-reset-clbits.patch`.

## netQMPI

### 5. `comm.memory` in the current CUNQA backend

With `memory: true` in the `cunqa` block of the configuration, the sequences are available
in `comm.memory`, keyed by rank like `comm.results`. It requires proposal 1.

Patch: [`netqmpi-memory.patch`](netqmpi-memory.patch), 3 files, +21. It applies to 0.4.0 and
to `main` at `aff6412`.

### 6. A backend with one MPI process per rank

Each rank is an MPI process on the node of its vQPU. The current backend would not change.

1. At startup, the processes exchange the identifiers of their vQPUs.
2. On leaving `with comm:`, each process translates **its own** circuit and submits it to
   **its own** vQPU.
3. Each process receives only its own counts and sequence.

**Collectives do not need the joint translation.** `translate_group` exists because the
telegate helpers of CUNQA write into every circuit at once. Since `expose` already derives
the same tag on every rank, each one can emit its half. For the 5 examples shipped with
netQMPI, the instructions obtained this way are identical to those of `translate_group`.

**Errors are still detected before running.** The processes exchange the list of
communication calls of each rank, not the circuits. A `qsend` without its `qrecv` produces
an error naming the missing rank instead of a hang.

**It enables programs that are not possible today.** A variational loop can use the outcomes
of one iteration to choose the next circuit, with one `with comm:` block per iteration.

Points to agree on:

- **Meaning of `comm.results`.** In this mode it holds only the results of the calling rank.
  Programs that read those of every rank would have to gather them.
- **Launching.** The prototype uses `srun`. An option such as `--cunqa-mpi` would need to
  fit with the current `netqmpi -n N`.
- **Program arguments.** The prototype passes them in `sys.argv`. This should follow
  whatever is decided in [issue #18](https://github.com/NetQIR/netqmpi/issues/18).

### 7. Classical collectives in the SDK

Programs need to gather sequences and broadcast decisions. The prototype exposes the mpi4py
communicator as `comm.mpi`, which ties the program to MPI. Operations such as `comm.gather`
and `comm.bcast` in the SDK would keep programs independent of the backend.

### 8. Classical bits between ranks and conditional gates

CUNQA lets a vQPU send a measured bit to another one, which applies a gate depending on its
value while the circuit runs (`send`, `recv` and `cif`). netQMPI has no way to express it:
there is no classical transfer between ranks, and although `ClassicalControlledGate` exists
and the CUNQA backend translates it, no method of `Circuit` creates it.

Today the alternative is to lend the qubit with `expose` and measure it later. The outcomes
have the same probabilities, but it spends entanglement where one classical bit is enough.

```python
if comm.rank == 0:
    circuit.measure(0, 0)
    comm.send_bits(circuit, [0], 1)      # bit 0, to rank 1
elif comm.rank == 1:
    comm.recv_bits(circuit, [1], 0)      # into bit 1, from rank 0
    circuit.c_if([1]).x(0)               # only if it is 1
```

- **It follows the design principle.** The decision is taken while the circuit runs, as the
  control electronics of a real QPU would do, and not by the program.
- **The order matters.** CUNQA keeps one queue of bits per ordered pair of vQPUs, without
  tags, and the corrections of `qsend` and `expose` use the same queue. If two ranks
  communicated in a different order, each would silently read the wrong bits. The patch
  checks the order before running and explains the mismatch.
- **Gates with several qubits can also be conditioned**, as in `circuit.c_if([1]).mcz([0, 1, 2])`. The
  patch adds `mcz`, a Z gate with any number of controls. `c_if` accepts most gates of `Circuit`.
- **Reading a bit without a value is an error**, as CUNQA would silently take it as 0.
- **Other backends are not affected.** They refuse the operations with a clear message.

Limitations: the condition is always that all the given bits are 1, it only applies to the next
gate, and the received bits do not appear in the results of the receiver, because CUNQA does not
report them. In addition, the `mcz` gate needs a simulator that supports it: Aer does, and Munich
does not.

Patch: [`netqmpi-classical.patch`](netqmpi-classical.patch), 7 files, +677/−9, including 21 tests. It applies to 0.4.0,
with or without the patch of proposal 5, and to `main` at `aff6412`. Names are open to
discussion.

#### A published algorithm that needs it

I. F. Llovo, G. Díaz-Camacho, N. Costas Lago and A. Gómez Tato propose a Grover's search shared out
among several QPUs that are only linked to a central one, the router
([doi.org/10.1109/TQE.2025.3619387](https://doi.org/10.1109/TQE.2025.3619387)). It uses one Bell pair
per QPU for each multicontrolled Z gate. In each of them, the router measures its qubits and sends
the outcomes, and each QPU applies **a multicontrolled Z gate that depends on the bit it receives**.

netQMPI 0.4.0 already has what the first half needs: `expose` and `unexpose` create the Bell pair
and return the first outcome. The second half needs `send_bits`, `recv_bits` and a conditional gate
with several qubits. Without them, the alternative is to repeat the first half, with twice as many
Bell pairs, or to use auxiliary qubits.

With the patch, the protocol takes about 20 lines of netQMPI, in the function `distributed_mcz` of
`src/GroverExample/prog_grover.py`. It was run on QMIO with a router and up to 3 QPUs on different
nodes, and it found the string with the probability that the theory predicts:

| String | Layers | Probability | Theory | Bell pairs |
|---|---|---|---|---|
| `011` | 1 | 0.788 | 0.781 | 6 |
| `1011` | 2 | 0.910 | 0.908 | 8 |
| `10110` | 3 | 0.904 | 0.897 | 18 |
| `101101` | 5 | 0.965 | 0.964 | 30 |
| `110100101` | 17 | 1.000 | 0.999 | 102 |

The number of Bell pairs is that of the paper, 2 per QPU in each layer. Two more versions, which
only have CZ gates or only CX gates, gave the same results.

## Related tool: netQMPIVis

netQMPIVis is a Python package that draws the distributed circuit of a netQMPI program: the
operations of each rank and the qubits that they exchange, with their direction. It records
the circuits without running them, so it does not need CUNQA, a simulator or a cluster.

![A program of the collection of frequent errors of netQMPI](netqmpivis-error.png)

*`frequent_errors/partial_expose_group.py`, from the netQMPI repository: rank 2 does not take
part in an `expose` that names it.*

- **Output:** PNG, JPEG, PDF, SVG, TikZ and an interactive web page. The attached
  `netqmpivis-example.html` is the page of `5_qft_expose.py`. It is a single file that opens in
  any browser and loads nothing.
- **Errors:** it marks in red, and explains, qubits that are not received, ranks that do not
  join a collective and ranks that wait for each other.
- **Proposal 8:** it also draws classical bits and conditional gates, and detects ranks that
  exchange bits in a different order.

We tried it with netQMPI 0.4.0 and the programs in its repository. It draws the 5 examples.
Of the 16 programs in `frequent_errors`, it reports the error in 14. The other two,
`exceeds_qpu_qubits.py` and `unsupported_gate.py`, depend on the backend, which it does not know.

**What could be useful from netQMPI:**

- **A public way to trace a program without a backend.** netQMPIVis defines its own
  communicator and a circuit whose translation methods do nothing. A "dry run" in netQMPI
  would avoid it, and would let users check a program before asking for resources.
- **Your opinion** on whether to mention the tool in the documentation of netQMPI.

Limitations: the classical code of the program does run, and circuits that depend on previous
results are not drawn.

## Evidence

All the runs use ideal, noiseless simulation with Munich, unless stated otherwise. The GHZ and
the tests with one process per rank use 4 vQPUs on 4 different nodes, with 4 data qubits and
1 communication qubit each.

| Test | Expected | Result |
|---|---|---|
| CUNQA unit tests with patch 1 | All pass | 350 passed (347 without the patch) |
| Same, adding the patch for the bug | All pass | 357 passed |
| Checks of that patch: 7 simulators, each without, with classical and with quantum communications | All pass | 245 of 245 |
| CUNQA unit tests, with patch 9 too | All pass | 360 passed |
| Checks of patch 9: 19 on each of 7 simulators | All pass | 133 of 133 |
| netQMPI with 3 ranks on 5 QPUs, without circuits for the spare ones | It ends | Blocked without patch 9; correct with it, with Munich and Aer |
| The distributed GHZ and Grover's search (`cz`, `mcz` and `cx`), with patch 9 | As without it | As without it |
| Two programs of 2.4 s at once in different QPUs | About 2.4 s | 2.3 to 2.9 s |
| A short program while another takes 2.4 s | It does not wait | 0.01 to 0.03 s |
| Classical communication, bit sent and bit received | Equal in every shot | 500 of 500 |
| 16-qubit GHZ, patches 1 and 5, 2000 shots: Z basis | Only all 0 or all 1 | 946 and 1054 |
| Same: average parity in the X basis | +1 | +1.000 |
| Same, coherence destroyed on purpose | 0 | −0.002 |
| 16-qubit GHZ, one process per rank, 1000 shots: Z basis | Only all 0 or all 1 | 493 and 507 |
| Same: average parity in the X basis | +1 | +1.000 |
| Same, coherence destroyed on purpose | 0 | −0.072 |
| Variational loop, one process per rank | ⟨Z⟩ = −1 | −1.000 |
| `qsend` without `qrecv`, one process per rank | Clear error | Error naming the rank |

Proposal 8 was tested with 3 vQPUs and 1000 shots on each of four simulators: Munich, Aer,
Cunqa and Qulacs. All of them gave the expected outcomes:

| Test of proposal 8 | Expected | Result |
|---|---|---|
| A random bit goes through 3 ranks | Equal in every shot | 1000 of 1000 |
| Gate that depends on bits of 2 ranks | AND of both bits | 1000 of 1000 |
| Teleportation written by hand: P(1) | 0.75 | 0.736 to 0.759 |
| Same, undoing the state on the receiver | 0 | 0.000 |
| Same, without using the bits | 0.5 | 0.477 to 0.512 |
| Bits and qubits alternated between the same ranks | `00` | `00` in every shot |

The checks of patch 9 include a teleportation, which failed with Qsim in some earlier runs because of
its bug. The classical communication test of the first table used Aer. The parity in the X basis is what distinguishes
the GHZ from a classical mixture, which gives the same outcomes in the Z basis.

## Limitations of the prototype with one process per rank

- Every rank must execute the same number of `with comm:` blocks; otherwise the program hangs.
- It needs exactly one vQPU per node and none to spare.
- The quantum simulation is still centralised in the CUNQA executor.
- It has not been tested with noise, with other MPI libraries or outside QMIO, and its
  performance has not been measured.

## Suggested order

1. The two bugs in CUNQA, which affect current results.
2. Proposal 1, which is self-contained and answers an open issue.
3. Proposal 9, which avoids the blocked QPUs without changing any program.
4. Proposal 8, which does not need any change in CUNQA.
5. Proposal 5, once a CUNQA release includes proposal 1.
6. Proposals 2 and 3, which remove the duplicated code from the prototype.
7. Proposals 4, 6 and 7, after agreeing on the design.

## Attached files

- `cunqa-memory.patch`: proposal 1, for CUNQA 3.2.0.
- `cunqa-reset-clbits.patch`: the bug in CUNQA 3.2.0. Apply it after `cunqa-memory.patch` if both
  are used.
- `cunqa-programs.patch`: proposal 9, for CUNQA 3.2.0. It needs the other two patches of CUNQA.
- `netqmpi-memory.patch`: proposal 5, for netQMPI 0.4.0.
- `netqmpi-classical.patch`: proposal 8, for netQMPI 0.4.0.
- `stale_bits.py`: reproduces the bug in CUNQA.
- `netqmpivis-example.html` and `netqmpivis-error.png`: samples of netQMPIVis.

Apply each patch from the root of its project with `git apply <file>`.

The repository <https://github.com/gomeztato/QuantumAI> contains netQMPIVis, in
`src/netQMPIVis`; the prototype of proposal 6, with the scripts that install and run the GHZ on
QMIO, in `src/GHZExample`; and the distributed Grover's search, in `src/GroverExample`. Please ask the author for access if you cannot open it. The variational loop and the error test are not included
there yet.
