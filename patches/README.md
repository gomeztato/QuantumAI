# Patches

Changes to other projects that the tools and examples of this repository need, or that are
proposed to their authors. **None of them is an official part of those projects.**

| Patch | For | What it adds | Proposal | Used by |
|---|---|---|---|---|
| [`cunqa-memory.patch`](cunqa-memory.patch) | [CUNQA](https://github.com/CESGA-Quantum/cunqa) 3.2.0 | `run(..., memory=True)`: each QPU returns its outcomes shot by shot | 1 | [GHZExample](../src/GHZExample/README.md), [GroverExample](../src/GroverExample/README.md) |
| [`cunqa-reset-clbits.patch`](cunqa-reset-clbits.patch) | [CUNQA](https://github.com/CESGA-Quantum/cunqa) 3.2.0 | `run(..., reset_clbits=True)`: each QPU forgets its classical bits after every shot. `circuit.reset_clbits()`: sets all the classical bits, a register or some bits to zero | Bug | |
| [`cunqa-programs.patch`](cunqa-programs.patch) | [CUNQA](https://github.com/CESGA-Quantum/cunqa) 3.2.0 | With quantum communications, QPUs without code no longer block the rest, and several programs can run at once in different QPUs. It needs the other two patches of CUNQA | 9 | |
| [`netqmpi-memory.patch`](netqmpi-memory.patch) | [netQMPI](https://github.com/NetQIR/netqmpi) 0.4.0 | `comm.memory`, with the previous outcomes, in its CUNQA backend | 5 | |
| [`netqmpi-classical.patch`](netqmpi-classical.patch) | [netQMPI](https://github.com/NetQIR/netqmpi) 0.4.0 | Classical bits between ranks (`send_bits`, `recv_bits`), conditional gates (`c_if`) and `mcz` | 8 | [GroverExample](../src/GroverExample/README.md) |

The two patches of netQMPI can be used together, in any order. Those of CUNQA have
to be applied in the order of the table, and `cunqa-programs.patch` needs the other two. To apply a patch, from the root of
the project that it changes:

```bash
git apply /path/to/the.patch
```

The [technical note](technical-note.md) explains the proposals to the authors of CUNQA and netQMPI:
why each one is useful, how it was tested and what has to be decided. It refers to these files:

| File | Purpose |
|---|---|
| [`stale_bits.py`](stale_bits.py) | Reproduces a bug of CUNQA 3.2.0, in which bits of a circuit appear in the next one |
| [`netqmpivis-example.html`](netqmpivis-example.html), [`netqmpivis-error.png`](netqmpivis-error.png) | Samples of [netQMPIVis](../src/netQMPIVis/README.md) |

## Adding a patch

1. Create it from the original version of the project, with its tests: `git diff <version>`.
2. Name it `<project>-<what it adds>.patch` and add it to the table above.
3. Check that it applies to that version, and to the main branch of the project if it is going to
   be proposed.
4. If an example needs it, its installation script must take it from this folder.

## Licence

Each patch is a modification of its project, CUNQA or netQMPI, both distributed by their authors
under the Apache 2.0 licence.
