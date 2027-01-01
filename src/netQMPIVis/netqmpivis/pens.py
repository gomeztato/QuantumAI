"""Pens: the basic shapes of a drawing, for matplotlib and for TikZ.

The drawing is described once, in terms of these shapes, so that all the formats are the
same. Coordinates are in columns, with the vertical axis pointing up, and line widths and
font sizes in points. Shapes with a higher layer cover the others.
"""
import re
from abc import ABC, abstractmethod

from matplotlib.figure import Figure
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle

#: Size of a column, in inches.
INCHES = .62


class Pen(ABC):
    """Draws basic shapes."""

    @abstractmethod
    def line(self, points, color, width, style="-", layer=3):
        """Draw a line through several points.

        Args:
            points (list[tuple[float, float]]): Points.
            color (str): Colour, as ``#rrggbb``.
            width (float): Width.
            style (str): ``"-"`` solid, ``"--"`` dashed, ``":"`` dotted or ``"."`` sparsely dotted.
            layer (int): Layer.
        """

    @abstractmethod
    def circle(self, x, y, radius, fill, edge=None, width=0, layer=5):
        """Draw a circle.

        Args:
            x (float): Horizontal coordinate of the centre.
            y (float): Vertical coordinate of the centre.
            radius (float): Radius.
            fill (str): Colour of the inside.
            edge (str | None): Colour of the border, if it has one.
            width (float): Width of the border.
            layer (int): Layer.
        """

    @abstractmethod
    def rectangle(self, x, y, width, height, fill, edge=None, border=0, rounded=0, layer=5):
        """Draw a rectangle.

        Args:
            x (float): Left side.
            y (float): Bottom side.
            width (float): Width.
            height (float): Height.
            fill (str): Colour of the inside.
            edge (str | None): Colour of the border, if it has one.
            border (float): Width of the border.
            rounded (float): Radius of the corners.
            layer (int): Layer.
        """

    @abstractmethod
    def polygon(self, points, fill, layer=5):
        """Draw a filled polygon.

        Args:
            points (list[tuple[float, float]]): Corners.
            fill (str): Colour.
            layer (int): Layer.
        """

    @abstractmethod
    def text(self, x, y, text, size, color, align="center", valign="center", bold=False, vertical=False,
             background=False, layer=6):
        """Write a text.

        Args:
            x (float): Horizontal coordinate of the reference point.
            y (float): Vertical coordinate of the reference point.
            text (str): Text.
            size (float): Size of the font.
            color (str): Colour.
            align (str): Part of the text at the reference point: ``"left"``, ``"center"`` or ``"right"``.
            valign (str): ``"top"``, ``"center"`` or ``"bottom"``.
            bold (bool): Whether it is in bold.
            vertical (bool): Whether it is turned 90 degrees.
            background (bool): Whether it has a white background.
            layer (int): Layer.
        """

    def triangle(self, x, y, up, color, size=.16, layer=5):
        """Draw the head of a vertical arrow.

        Args:
            x (float): Horizontal coordinate of the centre.
            y (float): Vertical coordinate of the centre.
            up (bool): Whether it points up, or down otherwise.
            color (str): Colour.
            size (float): Height.
            layer (int): Layer.
        """
        tip = size / 2 if up else -size / 2
        self.polygon([(x, y + tip), (x - size / 2, y - tip), (x + size / 2, y - tip)], color, layer)


class MatplotlibPen(Pen):
    """Draws on a matplotlib figure.

    Args:
        box (tuple[float, float, float, float]): Left, right, bottom and top of the drawing.

    Attributes:
        figure (matplotlib.figure.Figure): The drawing.
    """

    _STYLES = {"-": "-", "--": "--", ":": ":", ".": (0, (1, 3))}

    def __init__(self, box):
        left, right, bottom, top = box
        self.figure = Figure(figsize=((right - left) * INCHES, (top - bottom) * INCHES), facecolor="white")
        self._ax = self.figure.add_axes((0, 0, 1, 1))
        self._ax.set_xlim(left, right)
        self._ax.set_ylim(bottom, top)
        self._ax.axis("off")

    def line(self, points, color, width, style="-", layer=3):
        """Draw a line. See :meth:`Pen.line`.

        Args:
            points (list[tuple[float, float]]): Points.
            color (str): Colour.
            width (float): Width.
            style (str): Style.
            layer (int): Layer.
        """
        self._ax.plot(*zip(*points), color=color, lw=width, ls=self._STYLES[style], zorder=layer)

    def circle(self, x, y, radius, fill, edge=None, width=0, layer=5):
        """Draw a circle. See :meth:`Pen.circle`.

        Args:
            x (float): Horizontal coordinate.
            y (float): Vertical coordinate.
            radius (float): Radius.
            fill (str): Colour of the inside.
            edge (str | None): Colour of the border.
            width (float): Width of the border.
            layer (int): Layer.
        """
        self._ax.add_patch(Circle((x, y), radius, fc=fill, ec=edge or "none", lw=width, zorder=layer))

    def rectangle(self, x, y, width, height, fill, edge=None, border=0, rounded=0, layer=5):
        """Draw a rectangle. See :meth:`Pen.rectangle`.

        Args:
            x (float): Left side.
            y (float): Bottom side.
            width (float): Width.
            height (float): Height.
            fill (str): Colour of the inside.
            edge (str | None): Colour of the border.
            border (float): Width of the border.
            rounded (float): Radius of the corners.
            layer (int): Layer.
        """
        style = dict(fc=fill, ec=edge or "none", lw=border, zorder=layer)
        if rounded:
            shape = FancyBboxPatch((x, y), width, height, boxstyle=f"round,pad=0,rounding_size={rounded}", **style)
        else:
            shape = Rectangle((x, y), width, height, **style)
        self._ax.add_patch(shape)

    def polygon(self, points, fill, layer=5):
        """Draw a polygon. See :meth:`Pen.polygon`.

        Args:
            points (list[tuple[float, float]]): Corners.
            fill (str): Colour.
            layer (int): Layer.
        """
        self._ax.add_patch(Polygon(points, fc=fill, ec="none", zorder=layer))

    def text(self, x, y, text, size, color, align="center", valign="center", bold=False, vertical=False,
             background=False, layer=6):
        """Write a text. See :meth:`Pen.text`.

        Args:
            x (float): Horizontal coordinate.
            y (float): Vertical coordinate.
            text (str): Text.
            size (float): Size of the font.
            color (str): Colour.
            align (str): Horizontal alignment.
            valign (str): Vertical alignment.
            bold (bool): Whether it is in bold.
            vertical (bool): Whether it is turned 90 degrees.
            background (bool): Whether it has a white background.
            layer (int): Layer.
        """
        box = dict(fc="white", ec="none", alpha=.75, pad=.6) if background else None
        # parse_math: a $ in the name of a program is not a formula
        self._ax.text(x, y, text, fontsize=size, color=color, ha=align, va=valign, rotation=90 if vertical else 0,
                      fontweight="bold" if bold else "normal", bbox=box, zorder=layer, parse_math=False)


class TikzPen(Pen):
    """Writes TikZ code, which only needs the ``tikz`` package.

    Args:
        box (tuple[float, float, float, float]): Left, right, bottom and top of the drawing.
        colors (dict[str, str]): Name of each colour in the code, given as ``#rrggbb``.
    """

    _STYLES = {"-": "", "--": ", dashed", ":": ", densely dotted", ".": ", loosely dotted"}
    # Characters with a meaning in LaTeX, and symbols that not all its fonts have
    _LATEX = {
        "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "%": r"\%", "#": r"\#",
        "_": r"\_", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "π": r"$\pi$", "→": r"$\rightarrow$",
        "†": r"$^{\dagger}$", "√X": r"$\sqrt{\mathrm{X}}$", "|0⟩": r"$|0\rangle$", "✗": r"$\times$",
    }

    def __init__(self, box, colors):
        self._box, self._colors, self._items = box, colors, []

    def _add(self, layer, code):
        """Keep a command.

        Args:
            layer (int): Layer.
            code (str): TikZ command.
        """
        self._items.append((layer, code))

    def _point(self, x, y):
        """Write a point.

        Args:
            x (float): Horizontal coordinate.
            y (float): Vertical coordinate.

        Returns:
            str: The point, such as ``"(1.5,-0.8)"``.
        """
        return "(" + ",".join(f"{round(v, 3) + 0:.6g}" for v in (x, y)) + ")"

    def _style(self, fill, edge, width):
        """Write the colours of a closed shape.

        Args:
            fill (str): Colour of the inside.
            edge (str | None): Colour of the border.
            width (float): Width of the border.

        Returns:
            str: TikZ options.
        """
        border = f", draw={self._colors[edge]}, line width={width:g}bp" if edge else ""
        return f"fill={self._colors[fill]}{border}"

    def line(self, points, color, width, style="-", layer=3):
        """Draw a line. See :meth:`Pen.line`.

        Args:
            points (list[tuple[float, float]]): Points.
            color (str): Colour.
            width (float): Width.
            style (str): Style.
            layer (int): Layer.
        """
        path = " -- ".join(self._point(*p) for p in points)
        self._add(layer, rf"\draw[{self._colors[color]}, line width={width:g}bp{self._STYLES[style]}] {path};")

    def circle(self, x, y, radius, fill, edge=None, width=0, layer=5):
        """Draw a circle. See :meth:`Pen.circle`.

        Args:
            x (float): Horizontal coordinate.
            y (float): Vertical coordinate.
            radius (float): Radius.
            fill (str): Colour of the inside.
            edge (str | None): Colour of the border.
            width (float): Width of the border.
            layer (int): Layer.
        """
        self._add(layer, rf"\path[{self._style(fill, edge, width)}] {self._point(x, y)} circle[radius={radius:g}];")

    def rectangle(self, x, y, width, height, fill, edge=None, border=0, rounded=0, layer=5):
        """Draw a rectangle. See :meth:`Pen.rectangle`.

        Args:
            x (float): Left side.
            y (float): Bottom side.
            width (float): Width.
            height (float): Height.
            fill (str): Colour of the inside.
            edge (str | None): Colour of the border.
            border (float): Width of the border.
            rounded (float): Radius of the corners.
            layer (int): Layer.
        """
        corners = f", rounded corners={rounded * INCHES * 72:.3g}bp" if rounded else ""
        self._add(layer, rf"\path[{self._style(fill, edge, border)}{corners}] {self._point(x, y)} rectangle "
                         f"{self._point(x + width, y + height)};")

    def polygon(self, points, fill, layer=5):
        """Draw a polygon. See :meth:`Pen.polygon`.

        Args:
            points (list[tuple[float, float]]): Corners.
            fill (str): Colour.
            layer (int): Layer.
        """
        path = " -- ".join(self._point(*p) for p in points)
        self._add(layer, rf"\path[fill={self._colors[fill]}] {path} -- cycle;")

    def text(self, x, y, text, size, color, align="center", valign="center", bold=False, vertical=False,
             background=False, layer=6):
        """Write a text. See :meth:`Pen.text`.

        Args:
            x (float): Horizontal coordinate.
            y (float): Vertical coordinate.
            text (str): Text.
            size (float): Size of the font.
            color (str): Colour.
            align (str): Horizontal alignment.
            valign (str): Vertical alignment.
            bold (bool): Whether it is in bold.
            vertical (bool): Whether it is turned 90 degrees.
            background (bool): Whether it has a white background.
            layer (int): Layer.
        """
        # The anchor is given in the axes of the text, so it changes when the text is turned
        if vertical:
            anchor = {"left": "north", "right": "south", "center": ""}[align]
        else:
            anchor = " ".join(filter(None, ({"top": "north", "bottom": "south", "center": ""}[valign],
                                            {"left": "west", "right": "east", "center": ""}[align])))
        weight = r"\bfseries" if bold else ""
        font = rf"\sffamily{weight}\fontsize{{{size:g}bp}}{{{size * 1.2:.3g}bp}}\selectfont"
        options = [f"text={self._colors[color]}", f"font={font}", f"anchor={anchor or 'center'}"]
        if vertical:
            options.append("rotate=90")
        if background:
            options.append("fill=white, fill opacity=.75, text opacity=1")
        self._add(layer, rf"\node[{', '.join(options)}] at {self._point(x, y)} {{{self.escape(text)}}};")

    @classmethod
    def escape(cls, text):
        """Write a text so that LaTeX shows it as it is.

        Args:
            text (str): Text.

        Returns:
            str: LaTeX code.
        """
        symbols = sorted(cls._LATEX, key=len, reverse=True)
        return re.sub("|".join(map(re.escape, symbols)), lambda m: cls._LATEX[m.group()], text)

    def code(self):
        """Get the result.

        Returns:
            str: A ``tikzpicture``.
        """
        left, right, bottom, top = self._box
        ordered = [code for _, code in sorted(self._items, key=lambda item: item[0])]
        used = "\n".join(ordered)
        colors = [rf"  \definecolor{{{name}}}{{HTML}}{{{value[1:].upper()}}}" for value, name in self._colors.items()
                  if value.startswith("#") and name in used]
        return "\n".join([
            r"% Created by netQMPIVis. It needs \usepackage{tikz}. To resize it, change x and y.",
            rf"\begin{{tikzpicture}}[x={INCHES}in, y={INCHES}in, inner sep=1pt]", *colors,
            rf"  \useasboundingbox {self._point(left, bottom)} rectangle {self._point(right, top)};",
            *("  " + line for line in ordered), r"\end{tikzpicture}", ""])


def latex_document(pictures):
    """Write a LaTeX document in which each picture is a page of its size.

    Args:
        pictures (list[str]): Code of each ``tikzpicture``.

    Returns:
        str: LaTeX code.
    """
    return "\n".join([r"\documentclass[tikz]{standalone}", r"\begin{document}", *(p.rstrip() for p in pictures),
                      r"\end{document}", ""])
