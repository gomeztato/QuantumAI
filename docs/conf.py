"""Sphinx configuration. Build locally with: sphinx-build -W docs docs/_build/html"""
import re
import sys
import tomllib
from pathlib import Path

DOCS = Path(__file__).parent.resolve()
ROOT = DOCS.parent
# Pages written in the README of each subproject
READMES = {"ghz_example": ROOT / "src" / "GHZExample", "grover_example": ROOT / "src" / "GroverExample",
           "iqft_example": ROOT / "src" / "IQFTExample", "qpe_example": ROOT / "src" / "QPEExample",
           "netqmpivis": ROOT / "src" / "netQMPIVis"}
REPOSITORY = "https://github.com/gomeztato/QuantumAI"

# The code is imported to read its docstrings
sys.path[:0] = [str(ROOT / "src"), *map(str, READMES.values()), str(ROOT / "tools")]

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

# Replaced by stand-ins: some are only available on QMIO, and they are not needed to read docstrings
autodoc_mock_imports = ["cunqa", "matplotlib", "mpi4py", "netqmpi"]
autodoc_member_order = "bysource"
# Nothing is left undocumented: tools/check_docstrings.py makes sure of it
autodoc_default_options = {"members": True, "show-inheritance": True}
napoleon_use_ivar = True        # attributes are described once, with their class
intersphinx_mapping = {"python": ("https://docs.python.org/3", None)}

html_theme = "furo"
html_title = f"QuantumAI {release}"
html_static_path = ["_static", "images"]
html_extra_path = [str(ROOT / "src" / name / "html") for name in ("GroverExample", "IQFTExample", "QPEExample")]   # interactive pages
html_css_files = ["custom.css"]
html_theme_options = {
    # CESGA logo, at the top of the left sidebar
    "light_logo": "logo-cesga.png",
    "dark_logo": "logo-cesga-dark.png",
    "source_repository": REPOSITORY,
    "source_branch": "main",
    "source_directory": "docs/",
    "top_of_page_buttons": [],     # the guides are written in the READMEs
}


def include_readme(app, docname, source):
    """Use the README of a subproject as a page, so that it is written only once.

    Links to files of the repository are changed to their address on GitHub.

    Args:
        app (sphinx.application.Sphinx): The Sphinx application.
        docname (str): Page being read.
        source (list[str]): Its content, in a single element that is replaced.
    """
    if docname not in READMES:
        return
    folder = READMES[docname]
    text = (folder / "README.md").read_text(encoding="utf-8")
    text = text.replace("](images/", f"](../src/{folder.name}/images/")
    # The interactive pages are copied next to this one
    text = re.sub(r"\[([^\]]+)\]\(html/([^)]+)\)", r'<a href="\2">\1</a>', text)
    text = text.replace("GitHub shows the code of these files instead of the page: download them and open them in a browser.\n", "")

    def to_github(match):
        """Change a relative link to its address on GitHub.

        Args:
            match (re.Match): Link found in the README.

        Returns:
            str: The new link.
        """
        path = (folder / match.group(1)).resolve().relative_to(ROOT).as_posix()
        return f"]({REPOSITORY}/blob/main/{path})"

    source[0] = re.sub(r"(?<!!)\]\((?!https?:|#|\.\./src/)([^)]+)\)", to_github, text)


def setup(app):
    """Register the functions of this file in Sphinx, which calls it on starting.

    Args:
        app (sphinx.application.Sphinx): The Sphinx application.
    """
    app.connect("source-read", include_readme)
