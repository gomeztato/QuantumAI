"""Check that all the code has the information needed to generate its documentation.

Usage::

    python tools/check_docstrings.py [FILE ...]

Without arguments, it checks all the Python files tracked by git. Every module, class and
function, including private and nested ones, needs a docstring in Google style with:

- ``Args``: every parameter, by name.
- ``Returns`` or ``Yields``: if the function returns or yields a value.
- ``Raises``: if the function raises an exception itself, outside a ``try`` with ``except``.

The parameters of ``__init__`` are documented in the docstring of its class. Properties do
not need ``Returns``. The exit code is 1 if anything is missing.
"""
import ast
import re
import subprocess
import sys

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def own_nodes(function, skip_handled=False):
    """Go through the nodes of a function, without entering nested definitions.

    Args:
        function (ast.FunctionDef): Function to examine.
        skip_handled (bool): Leave out the body of each ``try`` that has an ``except``.

    Yields:
        ast.AST: Each node that belongs to the function itself.
    """
    pending = list(function.body)
    while pending:
        node = pending.pop()
        yield node
        if skip_handled and isinstance(node, ast.Try) and node.handlers:
            pending.extend([*node.handlers, *node.orelse, *node.finalbody])
        elif not isinstance(node, (*FUNCTIONS, ast.ClassDef, ast.Lambda)):
            pending.extend(ast.iter_child_nodes(node))


def parameters(function):
    """List the parameters that have to be documented.

    Args:
        function (ast.FunctionDef): Function to examine.

    Returns:
        list[str]: Names of the parameters, without ``self`` and ``cls``.
    """
    a = function.args
    every = [*a.posonlyargs, *a.args, *a.kwonlyargs, *filter(None, (a.vararg, a.kwarg))]
    return [p.arg for p in every if p.arg not in ("self", "cls")]


def missing_args(names, doc):
    """Find the parameters that a docstring does not describe.

    Args:
        names (list[str]): Parameters of the function.
        doc (str): Docstring.

    Returns:
        list[str]: A message for each parameter missing in the ``Args`` section.
    """
    section = re.search(r"^Args:\n((?:[ \t]+.*\n?|\n)*)", doc, re.M)
    text = section.group(1) if section else ""
    return [f"parameter '{n}' is not in Args" for n in names
            if not re.search(rf"^\s+\*{{0,2}}{re.escape(n)}\s*(\(.*\))?:", text, re.M)]


def check_function(function, owner):
    """Check the docstring of a function.

    Args:
        function (ast.FunctionDef): Function to check.
        owner (ast.ClassDef | None): Class that contains it, if it is a method.

    Returns:
        list[str]: Problems found.
    """
    names = parameters(function)
    if function.name == "__init__" and owner is not None:
        return missing_args(names, ast.get_docstring(owner) or "")
    doc = ast.get_docstring(function)
    if not doc:
        return ["has no docstring"]

    problems = missing_args(names, doc)
    nodes = list(own_nodes(function))
    is_property = any(getattr(d, "id", getattr(d, "attr", "")) in ("property", "cached_property")
                      for d in function.decorator_list)
    returns = any(isinstance(n, ast.Return) and n.value is not None
                  and not (isinstance(n.value, ast.Constant) and n.value.value is None) for n in nodes)
    if any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in nodes):
        if not re.search(r"^Yields:", doc, re.M):
            problems.append("has no Yields section")
    elif returns and not is_property and not re.search(r"^Returns:", doc, re.M):
        problems.append("has no Returns section")
    # A bare "raise" only lets an exception through
    raises = any(isinstance(n, ast.Raise) and n.exc for n in own_nodes(function, skip_handled=True))
    if raises and not re.search(r"^Raises:", doc, re.M):
        problems.append("has no Raises section")
    return problems


def check_source(source):
    """Check all the definitions of a file.

    Args:
        source (str): Python code.

    Returns:
        list[tuple[int, str, str]]: Line, name and problem of each finding.
    """
    tree = ast.parse(source)
    found = [] if ast.get_docstring(tree) else [(1, "module", "has no docstring")]

    def visit(node, prefix, owner):
        """Check the definitions inside a node, at any depth.

        Args:
            node (ast.AST): Node to go through.
            prefix (str): Names of the definitions that contain it.
            owner (ast.ClassDef | None): Class whose body is being visited.
        """
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (*FUNCTIONS, ast.ClassDef)):
                name = prefix + child.name
                if isinstance(child, ast.ClassDef):
                    problems = [] if ast.get_docstring(child) else ["has no docstring"]
                else:
                    problems = check_function(child, owner)
                found.extend((child.lineno, name, p) for p in problems)
                visit(child, name + ".", child if isinstance(child, ast.ClassDef) else None)
            else:
                visit(child, prefix, owner)

    visit(tree, "", None)
    return sorted(found)


def main():
    """Check the files given by the user, or all those in the repository.

    Returns:
        int: Exit code: 0 if everything is documented, 1 otherwise.
    """
    files = sys.argv[1:] or subprocess.run(
        ["git", "ls-files", "*.py"], check=True, capture_output=True, text=True).stdout.splitlines()
    total = 0
    for path in files:
        with open(path, encoding="utf-8") as file:
            for line, name, problem in check_source(file.read()):
                print(f"{path}:{line}: {name} {problem}")
                total += 1
    print(f"{len(files)} files checked, {total} problems")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
