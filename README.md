# QuantumAI

This project explores the use of AI to program and investigate new quantum computing algorithms.

## Examples

| Example | Description |
|---|---|
| [GHZExample](src/GHZExample/README.md) | Prepares a 16-qubit GHZ state shared by 4 virtual QPUs on 4 nodes of the QMIO supercomputer, and verifies that the QPUs are entangled. It uses netQMPI and CUNQA, with one MPI process per QPU. |
| [GroverExample](src/GroverExample/README.md) | Searches for a bit string with Grover's algorithm shared out among several virtual QPUs linked to a router, as in [Llovo et al., IEEE TQE 2025](https://doi.org/10.1109/TQE.2025.3619387). |
| [IQFTExample](src/IQFTExample/README.md) | Applies the inverse quantum Fourier transform to a register shared out among 4 virtual QPUs, with less communication in exchange for a small error, as in [Cardama et al., 2026](https://arxiv.org/abs/2605.10710). |
| [QPEExample](src/QPEExample/README.md) | Estimates the phase of an operator one bit at a time. After measuring each bit, the state is teleported to the next of 4 virtual QPUs. |

## Tools

| Tool | Description |
|---|---|
| [netQMPIVis](src/netQMPIVis/README.md) | Draws the distributed quantum circuit of a netQMPI program, without running it. |

## Patches

[`patches`](patches/README.md) gathers the changes to other projects that the examples need, and the
technical note that proposes them to their authors.

Each example and tool has its own requirements and instructions.

## Requirements

- Python 3.11 or later

## Installation

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

On Linux or macOS, activate the environment with `source .venv/bin/activate`.

## Tests

```
pytest
```

netQMPIVis has its own tests: run the same command in `src/netQMPIVis`. On GitHub, the
[Tests](.github/workflows/tests.yml) action runs both on every change to `main`.

## Documentation

Generated from the docstrings of the code with [Sphinx](https://www.sphinx-doc.org/):

```
pip install -e ".[docs]"
sphinx-build -W docs docs/_build/html
```

Every module, class and function, including private ones, must have a docstring in Google
style that describes its arguments, results and exceptions. Check it with:

```
python tools/check_docstrings.py
```

To see the documentation, open `docs/_build/html/index.html`. On GitHub, the
[Documentation](.github/workflows/docs.yml) action runs this check and generates it on every change to `main`
and keeps it as a downloadable artifact of the run.

## Structure

```
src/quantumai/    Source code of the package
src/GHZExample/   Example: GHZ state across 4 virtual QPUs
src/GroverExample/ Example: distributed Grover's search
src/IQFTExample/  Example: distributed inverse Fourier transform
src/QPEExample/   Example: iterative phase estimation through 4 virtual QPUs
src/netQMPIVis/   Tool: drawings of netQMPI programs
patches/          Changes to CUNQA and netQMPI
tests/            Tests
tools/            Scripts to maintain the project
docs/             Documentation site and images
.github/          GitHub actions
pyproject.toml    Metadata, dependencies and configuration
```

## Licence

Copyright © 2027 CESGA

Licensed under the EUPL

This project is distributed under the European Union Public Licence (EUPL),
version 1.2. See the full text in [LICENSE](LICENSE).

---

<p align="center">
  <a href="https://www.cesga.es/">
    <img src="docs/images/logo-cesga.png" alt="CESGA, Galicia Supercomputing Center" width="300">
  </a>
</p>
