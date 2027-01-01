"""Command line of netQMPIVis."""
import argparse
import logging
import sys
from pathlib import Path

from netqmpivis.drawing import draw_program, output_paths, save
from netqmpivis.layout import arrange
from netqmpivis.tracer import TraceError, trace

log = logging.getLogger("netqmpivis")
#: Logging levels that can be chosen with ``--log-level``.
LEVELS = ("debug", "info", "warning", "error")


def parse_args(argv=None):
    """Read the command-line arguments.

    Args:
        argv (list[str] | None): Arguments. By default, those of the process.

    Returns:
        argparse.Namespace: ``ranks``, ``output``, ``log_level``, ``script`` and ``args``.
    """
    parser = argparse.ArgumentParser(prog="netqmpivis", description="Draws the distributed circuit of a netQMPI program. "
                                     "The quantum part is not run, but the classical code of the program is.")
    parser.add_argument("-n", "--ranks", type=int, required=True, help="number of ranks")
    parser.add_argument("-o", "--output", help="image to create: .png, .svg or .pdf (default: <program>.png)")
    parser.add_argument("--log-level", choices=LEVELS, default="info", help="amount of information (default: info)")
    parser.add_argument("script", help="netQMPI program with a main(env) function")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="arguments of the program")
    return parser.parse_args(argv)


def main(argv=None):
    """Draw the program given by the user.

    Args:
        argv (list[str] | None): Arguments. By default, those of the process.

    Returns:
        int: Exit code: 0 if everything is correct, 1 if some communication cannot take
        place (it is drawn anyway) and 2 if the program cannot be drawn.
    """
    args = parse_args(argv)
    logging.basicConfig(format="%(levelname)s: %(message)s")
    log.setLevel(args.log_level.upper())
    try:
        programs = trace(args.script, args.ranks, args.args)
        paths = output_paths(args.output or Path(args.script).stem + ".png", len(programs))
        problems = []
        for program, path in zip(programs, paths):
            save(draw_program(program), path)
            layout = arrange(program)
            kinds = [event.kind for event in layout.events if not event.problem]
            log.info("%s: qubits sent: %d, qubits lent: %d, bit transfers: %d, columns: %d. Saved to %s", program.name,
                     kinds.count("transfer"), kinds.count("expose"), kinds.count("bits"), layout.columns, path)
            for event in layout.events:
                if event.kind != "local":
                    log.debug("column %d: %s%s", event.column, event.describe().replace("→", "->"), " (cannot take place)" if event.problem else "")
            problems += layout.problems
    except (TraceError, ValueError, OSError) as error:
        log.error("%s", error)
        return 2
    for problem in problems:
        log.warning("%s", problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
