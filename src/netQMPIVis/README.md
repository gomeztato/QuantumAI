# netQMPIVis

Draws the distributed quantum circuit of a [netQMPI](https://github.com/NetQIR/netqmpi)
program. It shows the operations of every rank and how qubits move between them.

The circuits are not run, so it works on any computer: no QPU, simulator or cluster is
needed.

![GHZ state shared by 3 ranks](images/ghz.png)

*Drawing of [`examples/ghz.py`](examples/ghz.py) with 3 ranks.*

## Installation

It needs Python 3.10 or later. From the folder of this README:

```bash
pip install .
```

This also installs netQMPI 0.4 and matplotlib.

## Usage

```bash
netqmpivis -n 3 examples/ghz.py
```

It creates `ghz.png` in the current folder.

| Option | Meaning | Default |
|---|---|---|
| `-n`, `--ranks` | Number of ranks | Required |
| `-o`, `--output` | File to create. Its extension sets the [format](#formats) | `<program>.png` |
| `-f`, `--format` | One or more formats, separated by commas, instead of the extension | |
| `-c`, `--columns` | Longest row, in columns. Longer circuits [continue below](#long-circuits); 0 is no limit | 20 |
| `-r`, `--rows` | Most rows in each page. Longer drawings have [several pages](#long-circuits); 0 is no limit | 0 |
| `--name` | Name of the circuit in the drawing | That of the program |
| `--log-level` | `debug`, `info`, `warning` or `error` | `info` |

Anything after the name of the program is passed to it as arguments. If the program creates
several circuits per rank, there is one numbered file for each.

### Formats

| Extension | Use |
|---|---|
| `.png`, `.jpg`, `.jpeg` | Images for the web, notes or slides. PNG is sharper for this kind of drawing |
| `.pdf`, `.svg` | Vector graphics, which can be enlarged without losing quality |
| `.tikz` | TikZ code of the picture, to include it in a LaTeX document |
| `.tex` | Complete LaTeX document with the picture, ready to compile |
| `.html` | [Interactive page](#interactive-page), to explore the circuit in a browser |

For example, `netqmpivis -n 3 -f pdf,jpeg,tikz examples/ghz.py` creates `ghz.pdf`, `ghz.jpeg`
and `ghz.tikz`.

In LaTeX, the picture only needs the `tikz` package and uses the sans serif font of the
document:

```latex
\usepackage{tikz}
...
\begin{figure}
  \centering
  \input{ghz.tikz}
  \caption{GHZ state shared by 3 ranks.}
\end{figure}
```

To change the size, edit `x` and `y` in the first line of the picture: the texts keep theirs.
To scale everything, use `\resizebox{\linewidth}{!}{\input{ghz.tikz}}`, which needs the
`graphicx` package. The colours are defined at the beginning, with names such as `nqExpose`.

From Python, for example in a notebook:

```python
import netqmpivis

figures = netqmpivis.draw("examples/ghz.py", size=3)    # or a main(env) function
figures[0]

(program,) = netqmpivis.trace("examples/ghz.py", size=3)
netqmpivis.save(program, "ghz.pdf")
code = netqmpivis.to_tikz(program)
page = netqmpivis.to_html(program)
```

## Interactive page

```bash
netqmpivis -n 2 -o teleport.html examples/teleport.py
```

![Interactive page with a communication chosen](images/web.png)

*Page of the teleportation written by hand shown [below](#classical-bits), with a transfer of bits
chosen.*

The page is a single file that works without a server or a connection, so it can be sent by
email or added to any website. It lets you:

- **See the details** of an operation by pointing at it: ranks, qubits, angles and direction.
- **Go step by step**, column by column, with the buttons or the arrow keys.
- **Highlight a rank**, to see only what it does.
- **Enlarge and move** the circuit. The names of the ranks and qubits are always visible.
- **Find operations in a list**, with all of them or only the communications between ranks.

The circuit is always in a single row, so `--columns` and `--rows` are not used. The page
follows the light or dark theme of the system.

## Reading the drawings

Each band is a rank, and time runs from left to right.

| Symbol | Meaning |
|---|---|
| Blue arrow | A qubit is sent from one rank to another (`qsend` and `qrecv`, also inside `qscatter` and `qgather`) |
| Orange solid arrows | A rank lends a qubit to others as a control (`expose`): from the owner (dot) to the receivers (squares) |
| Orange dotted arrows | End of the loan (`unexpose`): each receiver returns a classical bit to the owner, which uses it to correct its qubit |
| White box | Gate, or reset to the state 0 if it contains `\|0⟩` |
| Green double arrow | Classical bits sent to another rank while the circuit runs (`send_bits`) |
| `comm` wire | Communication qubit, in orange while it holds a lent qubit |
| Green box, `M` with `c0` | Measurement into classical bit 0 |
| `if c0` in or above a gate | Gate that is only applied if classical bit 0 is 1 |
| Red | Communication with an error |

Each communication has its name and direction next to it: `expose 0→1,2` means that rank 0
lends a qubit to ranks 1 and 2. To get them as a list, use `--log-level debug`.

Only the communication qubits that the program can use are shown, not those that netQMPI
uses internally to send a qubit.

## Long circuits

Circuits with more than 20 columns are split into rows of similar length, one below the other. All the
ranks are repeated in each row, and a loan that goes on in the next one is drawn up to the
edge. Use `--columns` to choose the maximum length, for example to fit the width of a page:

```bash
netqmpivis -n 3 --columns 15 examples/qft.py
```

![Quantum Fourier transform in several rows](images/qft.png)

This example accepts the number of qubits on each rank, 2 by default. With 9 qubits in total,
`netqmpivis -n 3 examples/qft.py 3` has 96 columns, in 5 rows.

Drawings with many rows do not fit in a page. Use `--rows` to share them out among several:

```bash
netqmpivis -n 4 --rows 2 -f pdf,png examples/qft.py
```

- **PDF and `.tex`:** a single file with all the pages.
- **Other formats:** one file per page, such as `qft_page1.png`, `qft_page2.png`...

Each page has its number in the title and its own legend.

## Finding errors

Programs with communication errors are also drawn, with the errors in red. It detects a
qubit that is sent but not received, or the opposite, a rank that does not call a collective
operation, ranks that wait for each other, and ranks that create a different number of
circuits.

```text
$ netqmpivis -n 2 examples/missing_recv.py
INFO: missing_recv: qubits sent: 0, qubits lent: 0, bit transfers: 0, columns: 3. Saved to missing_recv.png
WARNING: rank 0 sends qubit 0 to rank 1, which does not receive it
```

![Program with a qubit that is not received](images/missing_recv.png)

The exit code is 0 if everything is correct, 1 if the program has any of these errors and 2 if
it cannot be drawn.

## Classical bits

netQMPIVis also draws programs in which a rank measures a qubit and another one applies a
gate that depends on the outcome:

![Teleportation written by hand](images/classical_bits.png)

*Teleportation written by hand: rank 0 measures two qubits and rank 1 uses the outcomes to
correct its own.*

The operations `send_bits`, `recv_bits` and `c_if` belong to a prototype: netQMPI 0.4.0 does
not include them. Bits that two ranks send and receive in a different order are also
reported as an error.

## Limitations

- **The classical code of the program does run**, once per rank. Only draw programs that you
  trust.
- **There are no results.** If a program uses its outcomes to decide what to do next, only the
  circuits created until then are drawn, with a warning.
- Programs that need `comm.mpi`, such as the [GHZ example](../GHZExample/README.md) of this
  project, are not supported, because it is not part of netQMPI.

## Tests

```bash
pip install ".[test]"
pytest
```

## Licence

Part of QuantumAI, distributed under the [EUPL 1.2](../../LICENSE).
