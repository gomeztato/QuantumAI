"""Pens: the basic shapes of a drawing, for matplotlib, TikZ and web pages.

The drawing is described once, in terms of these shapes, so that all the formats are the
same. Coordinates are in columns, with the vertical axis pointing up, and line widths and
font sizes in points. Shapes with a higher layer cover the others.
"""
import re
from abc import ABC, abstractmethod
from html import escape

from matplotlib.figure import Figure
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle

#: Size of a column, in inches.
INCHES = .62


class Pen(ABC):
    """Draws basic shapes.

    Attributes:
        tag (int | None): Number of the operation being drawn, for the formats that can use it.
    """

    tag = None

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


class SvgPen(Pen):
    """Writes an SVG drawing to be part of a web page.

    Colours are CSS variables, so that the page can change them. Each shape has the number of
    its operation in the attribute ``data-e``.

    Args:
        box (tuple[float, float, float, float]): Left, right, bottom and top of the drawing.
        colors (dict[str, str]): Name of the CSS variable of each colour, given as ``#rrggbb``.

    Attributes:
        width (float): Width, in columns.
        height (float): Height, in columns.
    """

    _STYLES = {"-": "", "--": ".08 .05", ":": ".04 .06", ".": ".02 .06"}

    def __init__(self, box, colors):
        self._left, right, bottom, self._top = box
        self.width, self.height = right - self._left, self._top - bottom
        self._colors, self._items = colors, []

    def _add(self, layer, element, content=None, **attributes):
        """Keep an element.

        Args:
            layer (int): Layer.
            element (str): Name of the element.
            content (str | None): Text inside it.
            **attributes: Its attributes. Underscores are changed to hyphens, and those that
                are ``None`` are left out. Numbers are rounded.
        """
        if self.tag is not None:
            attributes["data_e"] = str(self.tag)
        written = "".join(f' {name.strip("_").replace("_", "-")}="{value if isinstance(value, str) else self._number(value)}"'
                          for name, value in attributes.items() if value is not None)
        self._items.append((layer, f"<{element}{written}" + ("/>" if content is None else f">{escape(content)}</{element}>")))

    @staticmethod
    def _number(value):
        """Write a number with few decimals.

        Args:
            value (float): Number.

        Returns:
            str: The number.
        """
        return f"{round(value, 3) + 0:.6g}"

    def _color(self, color):
        """Get the CSS code of a colour.

        Args:
            color (str | None): Colour.

        Returns:
            str | None: A variable, or ``None`` if there is no colour.
        """
        return color and f"var(--{self._colors[color]})"

    @staticmethod
    def _points(width):
        """Change points to columns.

        Args:
            width (float): Size in points.

        Returns:
            float: Size in columns.
        """
        return width / 72 / INCHES

    def line(self, points, color, width, style="-", layer=3):
        """Draw a line. See :meth:`Pen.line`.

        Args:
            points (list[tuple[float, float]]): Points.
            color (str): Colour.
            width (float): Width.
            style (str): Style.
            layer (int): Layer.
        """
        path = " ".join(f"{self._number(x)},{self._number(-y)}" for x, y in points)
        self._add(layer, "polyline", points=path, fill="none", stroke=self._color(color), stroke_width=self._points(width),
                  stroke_dasharray=self._STYLES[style] or None)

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
        self._add(layer, "circle", cx=x, cy=-y, r=radius, fill=self._color(fill), stroke=self._color(edge),
                  stroke_width=self._points(width) if edge else None)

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
        self._add(layer, "rect", x=x, y=-y - height, width=width, height=height, rx=rounded or None, fill=self._color(fill),
                  stroke=self._color(edge), stroke_width=self._points(border) if edge else None)

    def polygon(self, points, fill, layer=5):
        """Draw a polygon. See :meth:`Pen.polygon`.

        Args:
            points (list[tuple[float, float]]): Corners.
            fill (str): Colour.
            layer (int): Layer.
        """
        path = " ".join(f"{self._number(x)},{self._number(-y)}" for x, y in points)
        self._add(layer, "polygon", points=path, fill=self._color(fill))

    def text(self, x, y, text, size, color, align="center", valign="center", bold=False, vertical=False,
             background=False, layer=6):
        """Write a text. See :meth:`Pen.text`. Those that begin out of the drawing are left out.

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
            background (bool): Whether it has a background, which is drawn as an outline.
            layer (int): Layer.
        """
        if x < self._left:
            return
        if vertical:        # its left side is the top of the letters
            align, valign = valign, {"left": "top", "right": "bottom", "center": "center"}[align]
        anchor = {"left": "start", "top": "start", "center": "middle", "right": "end", "bottom": "end"}[align]
        down = {"top": ".8em", "center": ".35em", "bottom": None}[valign]
        self._add(layer, "text", text, x=x, y=-y, dy=down, font_size=self._points(size), text_anchor=anchor,
                  font_weight="bold" if bold else None, fill=self._color(color),
                  transform=f"rotate(-90 {self._number(x)} {self._number(-y)})" if vertical else None,
                  stroke=self._color("white") if background else None, stroke_width=.06 if background else None,
                  paint_order="stroke" if background else None, stroke_linejoin="round" if background else None)

    def area(self, x, bottom, top, layer=9, **attributes):
        """Add an invisible rectangle, one column wide, that the page can use.

        Args:
            x (float): Left side.
            bottom (float): Bottom side.
            top (float): Top side.
            layer (int): Layer.
            **attributes: Attributes of the element.
        """
        self._add(layer, "rect", x=x, y=-top, width=1, height=top - bottom, **attributes)

    def code(self, attributes=""):
        """Get the result.

        Args:
            attributes (str): More attributes for the ``svg`` element.

        Returns:
            str: An ``svg`` element.
        """
        box = " ".join(map(self._number, (self._left, -self._top, self.width, self.height)))
        size = [round(v * INCHES * 96, 2) for v in (self.width, self.height)]
        shapes = "".join(code for _, code in sorted(self._items, key=lambda item: item[0]))
        return f'<svg {attributes} viewBox="{box}" width="{size[0]}" height="{size[1]}">{shapes}</svg>'


def latex_document(pictures):
    """Write a LaTeX document in which each picture is a page of its size.

    Args:
        pictures (list[str]): Code of each ``tikzpicture``.

    Returns:
        str: LaTeX code.
    """
    return "\n".join([r"\documentclass[tikz]{standalone}", r"\begin{document}", *(p.rstrip() for p in pictures),
                      r"\end{document}", ""])
