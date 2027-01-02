# QuantumAI

This project explores the use of AI to program and investigate new quantum computing
algorithms. It is developed at [CESGA](https://www.cesga.es/), the Galicia Supercomputing
Center, and its code is available on [GitHub](https://github.com/gomeztato/QuantumAI).

- [](ghz_example.md): a GHZ state shared by 4 virtual QPUs on the QMIO supercomputer.
- [](grover_example.md): a search shared out among several QPUs linked to a router.
- [](iqft_example.md): a Fourier transform shared out among several QPUs, with less communication.
- [](qpe_example.md): a phase estimation whose state is teleported from one QPU to the next.
- [](netqmpivis.md): draws the distributed circuit of a netQMPI program.
- [](api/index.md): reference of the code, generated from its docstrings.

```{toctree}
:hidden:
:caption: Examples

ghz_example
grover_example
iqft_example
qpe_example
```

```{toctree}
:hidden:
:caption: Tools

netqmpivis
```

```{toctree}
:hidden:
:caption: Reference

api/index
```
