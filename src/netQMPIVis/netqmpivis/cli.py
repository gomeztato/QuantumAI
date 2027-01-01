"""Command line of netQMPIVis."""
import argparse
import logging
import sys
from pathlib import Path

from netqmpivis.drawing import COLUMNS, FORMATS, output_paths, save
from netqmpivis.layout import arrange
from netqmpivis.tracer import TraceError, trace

log = logging.getLogger("netqmpivis")
#: Logging levels that can be chosen with ``--log-level``.
LEVELS = ("debug", "info", "warning", "error")


def formats(text):
    """Read a list of formats separated by commas.

    Args:
        text (str): List, such as ``"pdf,tikz"``.

    Returns:
        list[str]: Extensions, such as ``[".pdf", ".tikz"]``.

    Raises:
        argparse.ArgumentTypeError: If any of them is unknown.
    """
    found = ["." + item.strip().lower().lstrip(".") for item in text.split(",")]
    unknown = [item[1:] for item in found if item not in FORMATS]
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown format: {', '.join(unknown)}. Use: {', '.join(f[1:] for f in FORMATS)}")
    return found


def parse_args(argv=None):
    """Read the command-line arguments.

    Args:
        argv (list[str] | None): Arguments. By default, those of the process.

    Returns:
        argparse.Namespace: ``ranks``, ``output``, ``format``, ``columns``, ``rows``, ``name``, ``log_level``, ``script`` and ``args``.
    """
    parser = argparse.ArgumentParser(prog="netqmpivis", description="Draws the distributed circuit of a netQMPI program. "
                                     "The quantum part is not run, but the classical code of the program is.")
    parser.add_argument("-n", "--ranks", type=int, required=True, help="number of ranks")
    parser.add_argument("-o", "--output", help="file to create; its extension sets the format (default: <program>.png)")
    parser.add_argument("-f", "--format", type=formats, default=[], metavar="FORMAT[,FORMAT...]",
                        help="formats to create, instead of the extension of the output: " + ", ".join(f[1:] for f in FORMATS))
    parser.add_argument("-c", "--columns", type=int, default=COLUMNS,
                        help=f"longest row; longer circuits continue below, and 0 is no limit (default: {COLUMNS})")
    parser.add_argument("-r", "--rows", type=int, default=0,
                        help="most rows in each page; longer drawings have several pages (default: 0, no limit)")
    parser.add_argument("--name", help="name of the circuit in the drawing (default: that of the program)")
    parser.add_argument("--log-level", choices=LEVELS, default="info", help="amount of information (default: info)")
    parser.add_argument("script", help="netQMPI program with a main(env) function")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="arguments of the program")
    return parser.parse_args(argv)


def main(argv=None):
    """Draw the program given by the user.

    Args:
        argv (list[str] | None): Arguments. By default, those of the process.

    Returns:
        int: Exit code: 0 if everything is correct, 1 if the program has errors (it
        is drawn anyway) and 2 if the program cannot be drawn.
    """
    args = parse_args(argv)
    logging.basicConfig(format="%(levelname)s: %(message)s")
    log.setLevel(args.log_level.upper())
    try:
        programs = trace(args.script, args.ranks, args.args, args.name)
        paths = output_paths(args.output or Path(args.script).stem + ".png", len(programs))
        problems = []
        for program, path in zip(programs, paths):
            outputs = [path.with_suffix(suffix) for suffix in args.format] or [path]
            files = [file for output in outputs for file in save(program, output, args.columns, args.rows)]
            layout = arrange(program)
            kinds = [event.kind for event in layout.events if not event.problem]
            log.info("%s: qubits sent: %d, qubits lent: %d, bit transfers: %d, columns: %d. Saved to %s", program.name,
                     kinds.count("transfer"), kinds.count("expose"), kinds.count("bits"), layout.columns, ", ".join(map(str, files)))
            for event in layout.events:
                if event.kind != "local":
                    log.debug("column %d: %s%s", event.column, event.describe().replace("→", "->"), " (cannot take place)" if event.problem else "")
            problems += layout.problems
    except (TraceError, ValueError, OSError) as error:
        log.error("%s", error)
        return 2
    for problem in dict.fromkeys(problems):
        log.warning("%s", problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
