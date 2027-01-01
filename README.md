# QuantumAI

This project explores the use of AI to program and investigate new quantum computing algorithms.

## Examples

| Example | Description |
|---|---|
| [GHZExample](src/GHZExample/README.md) | Prepares a 16-qubit GHZ state shared by 4 virtual QPUs on 4 nodes of the QMIO supercomputer, and verifies that the QPUs are entangled. It uses netQMPI and CUNQA, with one MPI process per QPU. |

Each example has its own requirements and instructions.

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

## Structure

```
src/quantumai/    Source code of the package
src/GHZExample/   Example: GHZ state across 4 virtual QPUs
tests/            Tests
docs/images/      Documentation images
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
