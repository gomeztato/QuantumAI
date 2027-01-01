"""Tests of tools/check_docstrings.py."""
import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).parent.parent / "tools" / "check_docstrings.py"
_SPEC = importlib.util.spec_from_file_location("check_docstrings", _PATH)
checker = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(checker)


@pytest.mark.parametrize("code, expected", [
    ("def f(): pass", ["has no docstring"]),
    ("def _f(): pass", ["has no docstring"]),
    ("class C: pass", ["has no docstring"]),
    ("def f(a, *b):\n  '''F.\n\n  Args:\n      a (int): A.\n  '''", ["parameter 'b' is not in Args"]),
    ("def f():\n  '''F.'''\n  return 1", ["has no Returns section"]),
    ("def f():\n  '''F.'''\n  yield 1", ["has no Yields section"]),
    ("def f():\n  '''F.'''\n  raise ValueError", ["has no Raises section"]),
    ("def f():\n  '''F.'''\n  try: raise ValueError\n  except ValueError: pass", []),
    ("def f():\n  '''F.'''\n  try: pass\n  except ValueError: raise KeyError", ["has no Raises section"]),
    ("def f():\n  '''F.'''\n  def g(): return 1", ["has no docstring"]),
    ("class C:\n  '''C.'''\n  def __init__(self, a): pass", ["parameter 'a' is not in Args"]),
    ("class C:\n  '''C.\n\n  Args:\n      a (int): A.\n  '''\n  def __init__(self, a): pass", []),
    ("class C:\n  '''C.'''\n  @property\n  def p(self):\n    '''int: P.'''\n    return 1", []),
    ("def f(a, *b):\n  '''F.\n\n  Args:\n      a (int): A.\n      *b: B.\n\n  Returns:\n      int: R.\n  '''\n  return a", []),
])
def test_problems(code, expected):
    """Each omission is reported, and complete docstrings are accepted.

    Args:
        code (str): Code to check, without the docstring of the module.
        expected (list[str]): Problems that must be found.
    """
    assert [p for _, _, p in checker.check_source("'''M.'''\n" + code)] == expected
