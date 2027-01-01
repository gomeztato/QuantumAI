"""Sphinx configuration. Build locally with: sphinx-build -W docs docs/_build/html"""
import re
import sys
import tomllib
from pathlib import Path

DOCS = Path(__file__).parent.resolve()
ROOT = DOCS.parent
EXAMPLE = ROOT / "src" / "GHZExample"
REPOSITORY = "https://github.com/gomeztato/QuantumAI"

# The package, the example and the tools are imported to read their docstrings
sys.path[:0] = [str(ROOT / "src"), str(EXAMPLE), str(ROOT / "tools")]

project = "QuantumAI"
author = "CESGA"
copyright = "2027, CESGA"
release = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]

extensions = [
    "sphinx.ext.autodoc",       # documentation from docstrings
    "sphinx.ext.napoleon",      # Args / Returns / Raises sections
    "sphinx.ext.viewcode",      # links to the source code
    "sphinx.ext.intersphinx",   # links to the Python documentation
    "myst_parser",              # pages in Markdown
]
exclude_patterns = ["_build"]
myst_heading_anchors = 3

# Only available on QMIO: replaced by stand-ins, as they are not needed to read docstrings
autodoc_mock_imports = ["cunqa", "matplotlib", "mpi4py", "netqmpi"]
autodoc_member_order = "bysource"
autodoc_default_options = {"members": True, "undoc-members": True, "show-inheritance": True}
intersphinx_mapping = {"python": ("https://docs.python.org/3", None)}

html_theme = "furo"
html_title = f"QuantumAI {release}"
html_static_path = ["_static", "images"]
html_css_files = ["custom.css"]
html_theme_options = {
    # CESGA logo, at the top of the left sidebar
    "light_logo": "logo-cesga.png",
    "dark_logo": "logo-cesga-dark.png",
    "source_repository": REPOSITORY,
    "source_branch": "main",
    "source_directory": "docs/",
    "top_of_page_buttons": [],     # the guide is written in the README of the example
}


def include_example_readme(app, docname, source):
    """Use the README of the example as a page, so that it is written only once.

    Links to files of the repository are changed to their address on GitHub.

    Args:
        app (sphinx.application.Sphinx): The Sphinx application.
        docname (str): Page being read.
        source (list[str]): Its content, in a single element that is replaced.
    """
    if docname != "ghz_example":
        return
    text = (EXAMPLE / "README.md").read_text(encoding="utf-8")
    text = text.replace("](images/", "](../src/GHZExample/images/")

    def to_github(match):
        """Change a relative link to its address on GitHub.

        Args:
            match (re.Match): Link found in the README.

        Returns:
            str: The new link.
        """
        path = (EXAMPLE / match.group(1)).resolve().relative_to(ROOT).as_posix()
        return f"]({REPOSITORY}/blob/main/{path})"

    source[0] = re.sub(r"(?<!!)\]\((?!https?:|#|\.\./src/)([^)]+)\)", to_github, text)


def setup(app):
    """Register the functions of this file in Sphinx, which calls it on starting.

    Args:
        app (sphinx.application.Sphinx): The Sphinx application.
    """
    app.connect("source-read", include_example_readme)
