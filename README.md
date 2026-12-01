py-svg2tikz
===========

*(Español: [README_es.md](README_es.md))*

py-svg2tikz converts SVG drawings into TikZ code for LaTeX. It is a
command-line program, with a window too (`py-svg2tikz-gui`), and it tries
to write the code a person would write by hand, not a heap of Bézier curves: a rectangle in the SVG becomes a
`rectangle`, a circle a `circle`, an arc an `arc`, text a `\node`, and
options that repeat become named styles.

I am Nicolas Vaughan (<nicolasvaughan@proton.me>), and I wrote it in 2026.
It is free software, under the GNU General Public License, version 3 or
later (see "Licensing").

[Nicolas Vaughan](https://artehum.uniandes.edu.co/profesores/nicolas-vaughan/)
is Associate Professor of Literature at the School of Arts and Humanities of
the Universidad de los Andes, Bogotá, Colombia.

An example
----------

`tests/data/showcase.svg` drawn by Inkscape (left) and its TikZ drawn by
LuaLaTeX (right):

![An SVG and its TikZ](docs/img/showcase.png)

A part of the code it gives:

```latex
\definecolor{steelblue}{HTML}{4682B4}
\definecolor{lightsteelblue}{HTML}{B0C4DE}
\begin{tikzpicture}[
    line width=0.75pt,
    miter limit=4,
    every node/.style={inner sep=0pt, outer sep=0pt, font={\fontsize{9.03}{10.84}\selectfont\sffamily}},
    box/.style={draw=steelblue, fill=lightsteelblue},
    star/.pic={
      \filldraw[draw=black, fill=gold, line width=1.13pt] (0,0.397) -- (0.115,0.159) -- ... -- cycle;
    },
  ]
  \filldraw[box, line width=1.51pt] (0,5.821) rectangle (2.117,7.144);
  \filldraw[box, line width=1.51pt, rounded corners=0.265cm] (2.646,5.821) rectangle (4.763,7.144);
  \shadedraw[shading=svgshade1] (1.058,4.498) circle[radius=0.794];
  \draw[violet, dash pattern=on 4.52pt off 2.26pt, rotate around={-30:(3.704,4.498)}]
      (3.704,4.498) ellipse[x radius=1.058, y radius=0.529];
  \pic at (7.276,3.043) {star};
  \node[anchor=base] at (4.763,1.058) {Centred {\bfseries bold} and \textcolor{blue}{{\itshape blue italic}}};
\end{tikzpicture}
```

The picture is made by `uv run python tools/compare.py tests/data/showcase.svg
-o docs/img/showcase.png`, which does the same for any SVG (it needs
Inkscape, LaTeX, pdftoppm and ImageMagick).

What it converts
----------------

* **Shapes.** `<rect>`, `<circle>`, `<ellipse>`, `<line>`, `<polyline>`,
  `<polygon>` and `<path>` (every command of the path data, arcs
  included). After all the transforms are applied, a closed path of four
  lines along the axes becomes a `rectangle`; with four equal quarter
  circles at the corners, a `rectangle` with `rounded corners`; a closed
  curve that stays on an ellipse (as Inkscape writes circles, with four
  Béziers) becomes a `circle` or an `ellipse`, with `rotate around` if it
  is turned. Elliptical arcs whose axes are horizontal and vertical are
  written as `arc`; the others as Béziers. Straight Béziers become lines,
  and lines that go on in the same direction are joined.
* **Styles.** Fill, stroke, line width, dashes, caps, joins, miter limit,
  opacities and the even-odd rule, from presentation attributes, the
  `style` attribute and `<style>` sheets (type, class and id selectors,
  descendant and child combinators, specificity, `!important`). The most
  common line width, cap, join and font go once to the `tikzpicture`
  (if two or more commands use them, and more than any other value);
  option lists used three times or more become named styles, named after
  their CSS class when they have one; when only their colours and dashes
  repeat, those become the style and the rest stays. Defaults are left out.
* **Colours.** The base colours of xcolor by their names (`red`, `teal`);
  CSS colours by their CSS names (`steelblue`), with `\definecolor`; any
  other colour by its code (`cFF8800`). `--colors inline` writes them in
  the options instead.
* **Text.** `<text>` and `<tspan>` become `\node`s, placed on the
  baseline, with the anchor of `text-anchor`, the rotation of the
  transform, the size (`\fontsize`, or the nearest `\small`, `\large`...)
  and the family (`\rmfamily`, `\sffamily`, `\ttfamily`). Bold, italic,
  colour, size and superscripts inside a line are written with LaTeX
  commands. LaTeX's special characters are escaped, but `$...$` is kept as
  mathematics. With `--text path` the letters are drawn as outlines, with
  fontTools. Text on a path (`textPath`) follows its path, with
  `decorations.text`; Inkscape's flowed text (`flowRoot`) becomes a node as
  wide as its frame, where LaTeX breaks the lines.
* **Gradients.** Linear and radial gradients become PGF shadings, declared
  once, with the stops in their places and the angle of the gradient. When
  the box of a shape can't hold its gradient exactly (a radial gradient off
  its centre, a gradient in user units at an angle), the shape clips a
  rectangle with the gradient's own proportions, which is shaded instead.
  Stops of different opacity become a PGF fading, so what lies behind
  shows through.
* **Patterns.** A pattern fill becomes a TikZ pattern (`patterns.meta`)
  whose tile is the pattern's own content, converted like the rest, with
  its size, its transform and where its first tile starts.
* **Markers.** Arrow heads become arrows.meta tips (`Latex`, `Stealth`,
  `Triangle`, `Straight Barb`, `Circle`, `Square`, `Bar`, `Kite`), with the
  size, direction, colour and overhang of the marker. Markers in the middle
  of a path (`marker-mid`), and those of closed paths, are drawn as shapes
  at each vertex, turned as the path goes, with `context-stroke`.
* **Masks.** A mask becomes a TikZ fading: its content, in the grey of each
  colour's luminance, fades the masked element (a hole punched in a shape,
  a gradient that fades it out).
* **Shadows and blurs.** `feDropShadow`, and the shadow that Inkscape
  writes (flood, blur, offset), become a shadow under the shape; a
  Gaussian blur, the shape blurred. TikZ has no blur, so both are drawn as
  layers of growing outline whose opacities follow a Gaussian's tail: an
  approximation, close at the sizes shadows usually have. Other filters
  are left out, with a warning.
* **Clipping and groups.** `clip-path` becomes a scope with `\clip`; group
  opacity a `transparency group`. Groups without either are not written
  as scopes (their transforms are already in the coordinates); Inkscape's
  layer names and the ids given by hand stay as comments.
* **Reuse.** An element shown by `<use>` more than once becomes a `pic`,
  drawn once and placed where it goes.
* **Images.** PNG and JPEG images, embedded or not, become
  `\includegraphics` nodes; embedded ones are written beside the output.

* **Slides.** With `--overlays`, each Inkscape layer is shown on slides of
  its own in Beamer (`\only<2->`), from the bottom layer up; a layer named
  like `Arrows <3->` says its own slides.
* **Distortions.** Besides mirroring, turning, slanting and stretching the
  whole drawing, `--perspective`, `--wave` and `--bulge` distort it: each
  segment is cut into short Béziers that follow the distortion, with their
  tangents.

Filters other than shadows and blurs are left out, with a warning, and so
is `foreignObject`. A gradient or a pattern on a stroke is drawn in one
colour.

The window
----------

`py-svg2tikz-gui` shows the settings on the left and, on the right, the
SVG and its TikZ drawn side by side, with the code below: every change of
a setting converts again, and LaTeX draws the result. The SVG on the left
is drawn by rsvg-convert or Inkscape, whichever is installed (Qt's own
drawing, simpler, is the last resort). An SVG open in the window is read
again when another program saves it, so it can be edited in Inkscape and
watched here. The code can be copied or saved; **Settings > Save as my
defaults** keeps the settings in the configuration file that the command
line reads too. The window is in English or Spanish (**Settings >
Language**).

The two drawings zoom in and out with the wheel, move when dragged, and
fit again with a double click. A click on the SVG converts only the
element there (it is framed in red; **Esc** goes back to the whole
drawing). The code can be edited by hand, and the preview follows the
edits; saving and copying take them too. **File > Convert a folder**
converts every SVG of a folder with the settings in use, each to a `.tex`
beside it. **Settings > Programs** shows where LuaLaTeX, Inkscape and the
other outside programs were found, and lets you choose others: opened from
the desktop's menu, the window looks also in the folders that the shell's
configuration adds (TeX Live in `/opt/texlive`, for instance).

![The window](docs/img/window_en.png)

It needs PySide6 (`pipx install "py-svg2tikz[gui]"`, or Fedora's
`python3-pyside6`), and LaTeX for the preview.

From TikZ to SVG
----------------

The program goes the other way too. TikZ is a programming language, and
only TeX understands it whole, so the code is compiled by LaTeX with PGF's
dvisvgm driver, and [dvisvgm](https://dvisvgm.de/) (part of TeX Live)
writes the SVG: shadings, transparency, patterns and mathematics come out
as TikZ draws them.

```bash
py-tikz2svg figure.tex -o figure.svg       # or: py-svg2tikz figure.tex -o figure.svg
py-tikz2svg figure.tex --text fonts        # letters as embedded fonts (selectable text)
py-tikz2svg figure.tex --preset web        # also: inkscape, text, large
echo '\draw (0,0) circle (1);' | py-tikz2svg - > circle.svg
```

The input may be a whole document, a `tikzpicture`, or just TikZ commands;
what isn't a document goes into one of the class `standalone`, with the
libraries and packages the code names (also in the `% Needs:` comment that
py-svg2tikz writes). Each picture gives an SVG (`NAME-1.svg`,
`NAME-2.svg`...). The options: `--engine lualatex|pdflatex|xelatex`,
`--text paths|fonts`, `--border PT`, `--zoom`, `--precision N`,
`--no-optimize`, `--libraries LIST`, `--preamble FILE`, `--title`;
`--preset`, `--save-preset`, `--list-presets`, `--delete-preset`, and
`--save-defaults` (a `[tikz2svg]` table of the configuration file). In the
window, the direction is chosen at the left end of the toolbar (**SVG →
TikZ** or **TikZ → SVG**; Ctrl+T switches, and a `.tex` file opened or
dropped sets it): the same window then shows the code, editable, beside
the SVG, which follows the edits.

Installation
------------

The command line needs Python 3.14 or later and nothing else: it uses only
the standard library; the window needs PySide6. `--text path` also needs [fontTools](https://github.com/fonttools/fonttools)
and fontconfig's `fc-match`, and `--check` a LaTeX installation.

* **Fedora** (44 or later), from Copr:

  ```bash
  sudo dnf copr enable nivaca/py-svg2tikz
  sudo dnf install py-svg2tikz
  ```

* **From PyPI**, with [pipx](https://pipx.pypa.io/) or uv:

  ```bash
  pipx install py-svg2tikz            # or: uv tool install py-svg2tikz
  pipx install "py-svg2tikz[text]"    # with fontTools, for --text path
  ```

* **An AppImage** for Linux, with its own Python, the window and
  fontTools: download `py-svg2tikz-VERSION-x86_64.AppImage` from the
  releases, make it executable, and run it. With no arguments (or one SVG)
  it opens the window; with others it is the command line
  (`./py-svg2tikz-0.4.0-x86_64.AppImage drawing.svg -o drawing.tex`).

* **Installers for Windows and macOS**, also with their own Python. They
  are not in the releases: whoever needs one builds it from the source, on
  that same system, with Python 3.14, [uv](https://docs.astral.sh/uv/) and
  an internet connection (the script downloads the Python it puts inside),
  and on Windows also [Inno Setup](https://jrsoftware.org/isinfo.php):

  ```bash
  git clone https://codeberg.org/nivaca/py-svg2tikz.git
  cd py-svg2tikz
  uv run python tools/bundle-installer.py --system windows   # or: --system macos
  ```

  It leaves in `build/installers/` either
  `py-svg2tikz-VERSION-windows-x64-setup.exe` (no administrator rights
  needed; it puts the window in the Start menu and `py-svg2tikz` in the
  PATH) or `py-svg2tikz-VERSION-macos-arm64.dmg` (`-macos-x86_64.dmg` on
  an Intel Mac; macOS 14 or later; the application is dragged to
  Applications). Such an installer carries no signature of mine, nor one
  of Microsoft or Apple, so the system asks before the first run.

* **From the source**, with [uv](https://docs.astral.sh/uv/):

  ```bash
  git clone https://codeberg.org/nivaca/py-svg2tikz.git
  cd py-svg2tikz
  uv run py-svg2tikz drawing.svg
  ```

Every version is in the releases on
[Codeberg](https://codeberg.org/nivaca/py-svg2tikz/releases) and
[GitHub](https://github.com/nivaca/py-svg2tikz/releases): the wheel, the
source package, a ZIP of the source, the RPM, the AppImage and the two
manuals, each signed (see "Signatures").

Use
---

```bash
py-svg2tikz drawing.svg                  # the TikZ on standard output
py-svg2tikz drawing.svg -o drawing.tex   # to a file
py-svg2tikz -s drawing.svg -o fig.tex    # a whole document (standalone class)
py-svg2tikz *.svg -d tikz/               # many files, one .tex each
py-svg2tikz drawing.svg --width 8cm      # scaled to 8 cm wide
py-svg2tikz drawing.svg --check          # compile the result with lualatex
```

Without `-s`, the output is a `tikzpicture` (with the colour definitions
and shadings before it), to be put in a document that loads TikZ; a
comment at the top says which libraries it needs
(`\usetikzlibrary{arrows.meta,bending}` when there are arrows). It can
also be read from standard input (`-`), and SVGZ files are read as well.

The options, by group (`py-svg2tikz --help`, or `man py-svg2tikz`, has
them all):

* **Output**: `-o FILE`, `-d DIR`, `-s` (standalone document),
  `--code-only` (only the drawing commands), `--no-header`,
  `--no-comments`, `--wrap N`, `--clipboard`, `--check [ENGINE]`, `-q`,
  `-j N` (files converted in parallel; all processors by default),
  `--picture-options`.
* **Settings and presets**: `--config FILE`, `--no-config`,
  `--reset-defaults`, `--preset NAME`, `--save-preset NAME`,
  `--list-presets`, `--delete-preset NAME`.
* **Size and coordinates**: `--keep-canvas` (the picture is cropped to
  what is drawn by default; this keeps the SVG's canvas, margins
  included), `--unit cm|mm|pt|bp|in`, `--precision N|auto`
  (decimals; by default as many as the size of the drawing needs),
  `--scale`, `--width`, `--height`, `--origin
  canvas|drawing|center|svg` (where (0,0) is), `--bbox
  drawing|canvas|clip` (the size of the picture), `--no-scale-lines`,
  `--no-scale-text`, `--id ID` (only that element).
* **Shapes and styles**: `--simplify LEVEL`, `--simplify-tolerance`,
  `--corner-angle`, `--despeckle`, `--no-fit-curves`, `--no-merge-paths`,
  `--no-shapes`,
  `--tolerance`, `--no-styles`, `--style-threshold N`, `--no-hoist`,
  `--colors smart|inline`, `--gradients shade|flat|ignore`, `--markers
  auto|arrows|shapes|ignore`, `--patterns tile|flat`, `--masks fade|ignore`,
  `--filters approximate|ignore`, `--no-pics`, `--overlays
  none|accumulate|single` (Inkscape layers as Beamer slides).
* **Colours**: `--color-model HTML|rgb|RGB|cmyk|gray`, `--color-filter
  none|grayscale|sepia|invert|monochrome`, `--brightness`, `--contrast`,
  `--saturation`, `--hue DEGREES`, `--replace-color FROM=TO` (every colour
  of the drawing: fills, strokes, gradients, text, arrow tips).
* **Transformations** (of the whole drawing, before shapes are
  recognised): `--mirror horizontal|vertical|both`, `--rotate DEGREES`,
  `--skew-x`, `--skew-y`, `--stretch-x`, `--stretch-y`, `--transform LIST`
  (any SVG transform list); and, after those, `--perspective F` (the top
  edge narrowed by F; negative, the bottom one), `--wave A[,L]` (a wave A
  times the height high, L times the width long) and `--bulge F` (the
  middle swollen; negative, pinched).
* **Text**: `--unicode latex|keep` (Greek letters and symbols as LaTeX
  commands, or as they are), `--text node|path|ignore`, `--texmode math|escape|raw`,
  `--texmode-attribute NAME` (an attribute, such as `data-texmode`, that
  sets the mode of an element and what it holds), `--subsup text|math`,
  `--font-size exact|latex|none`, `--no-font-family`.
* **Images**: `--images include|ignore`, `--image-dir DIR`.

With `-d`, inputs of the same name (the icons of a theme, in folders of
each size) get the folders they come from in their names, so none is
overwritten.

### The configuration file

The options used every time can be kept in
`~/.config/py-svg2tikz/config.toml` (or a file given with `--config`), with
the long names of the options as keys:

```toml
unit = "mm"
simplify = "low"
no-comments = true
```

The command line goes before the file; `--no-config` reads none, and
`--reset-defaults` forgets what it holds (in the window: **Settings >
Forget my saved defaults**; **Back to the usual values** resets the
window's settings).

### Presets

A preset is a named set of options, kept as a small file of the same kind
in `~/.config/py-svg2tikz/presets/`. It takes the place of the saved
defaults; several are applied in order, and the command line goes above
them all:

```bash
py-svg2tikz --save-preset slides --unit mm --simplify medium --color-model cmyk
py-svg2tikz drawing.svg --preset slides
py-svg2tikz drawing.svg --preset compact --preset grayscale
py-svg2tikz --list-presets
py-svg2tikz --delete-preset slides
```

`--preset` also takes the path of a `.toml` file, to share one. Five come
with the program: `compact` (simplified, two decimals, no comments),
`faithful` (the SVG's canvas, four decimals, nothing simplified),
`print-cmyk`, `grayscale` and `document-fonts` (LaTeX's size commands, no
font families). In the window, the preset in use is chosen at the top of
the settings, beside **Save…** and **Delete**.

### From Python

```python
from py_svg2tikz import Options, convert, convert_file

code, warnings = convert_file("drawing.svg", unit="mm", output="drawing.tex")
code, warnings = convert(svg_bytes, Options(simplify="medium"))
```

### Simplifying

`--simplify` makes the code shorter at the cost of a small difference in
the drawing; nothing moves much farther than a tolerance that grows with
the level, as a part of the drawing's diagonal. Within it, the program
turns nearly straight curves into lines and straightens nearly
axis-aligned ones; fits a few Bézier curves to the smooth stretches of a
path (dense polylines from tracing, data or a hand, and chains of curves:
Schneider's method), keeping the corners, which it tells from noise and
from smooth crests; reduces the polylines that aren't smooth
(Ramer–Douglas–Peucker) and puts the corners of polygons where their
fitted sides cross; merges consecutive commands that draw alike and drops
exact repeats; and removes specks.

| Level | Tolerance | What it does |
|---|---|---|
| `none` (default) | — | Nothing is moved: only exact cleaning and shape recognition |
| `low` | 0.05 % | Nearly straight curves become lines; commands that draw alike are merged |
| `medium` | 0.2 % | Also: curves fitted to smooth stretches, polylines reduced |
| `high` | 0.6 % | Also: two decimals at most, specks under 0.3 % removed |
| `extreme` | 1.5 % | The same, with a larger tolerance (specks under 0.75 %) |

`--simplify-tolerance 0.5mm` (or `0.3%`) sets the tolerance instead;
`--corner-angle`, `--despeckle`, `--no-fit-curves` and `--no-merge-paths`
adjust the rest. Shape recognition uses the same tolerance, so at the
higher levels what is nearly a circle becomes a circle. After
simplifying, the program says what it did (segments and commands before
and after, specks and repeats removed).

Examples
--------

[`examples/`](examples/README.md) holds fourteen SVG drawings, from simple
to intricate (arcs, Bézier art, a flowchart, a chart, transparency,
clipping, symbols, typography, transforms, compound paths, generative
drawings, a traced drawing, an Inkscape document, a drawing program's
export), each shown beside its TikZ, with the command and the code.

The manuals
-----------

The user manuals, in English and Spanish, are `docs/MANUAL_en.pdf` and
`docs/MANUAL_es.pdf` (made with pdfLaTeX; they come with every release and
with the RPM). Their examples are real: each SVG of `docs/manual/` is drawn
by Inkscape beside the TikZ that py-svg2tikz gives for it, drawn by LaTeX
as the manual is compiled. `uv run python tools/manual_examples.py
--pictures --build` remakes the examples and both PDFs.

Testing
-------

```bash
uv run python tools/test.py
```

runs the 359 tests, each test file in a process of its own, all at once.
They check the geometry, the reading of paths, colours and CSS, each
element and option of the conversion, the command line, the window, and
the release tools; every SVG of `tests/data/` is converted with three
levels of simplification and, if LuaLaTeX is installed, compiled. If
Inkscape (or rsvg-convert), LuaLaTeX and ImageMagick are installed, each
drawing of `examples/` and `tests/data/` is also drawn twice, as SVG and
as TikZ, and the difference between the two pictures must not grow beyond
the value recorded in `tests/data/visual-baseline.toml`
(`tools/visual.py`).

Signatures
----------

Every file of a release has a detached signature (`FILE.asc`), and
`SHA256SUMS` lists them all, signed too; the RPM is signed inside, and so
is the git tag. They are checked with the public key published with each
release, `RPM-GPG-KEY-py-svg2tikz`:

```bash
gpg --import RPM-GPG-KEY-py-svg2tikz
gpg --verify SHA256SUMS.asc SHA256SUMS && sha256sum -c SHA256SUMS
```

Licensing
---------

py-svg2tikz is free software: you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the
Free Software Foundation, either version 3 of the License, or (at your
option) any later version. See [LICENSE](LICENSE).

The test drawings in `tests/data/svg2tikz/` come from
[svg2tikz](https://github.com/xyz2tex/svg2tikz), by Kjell Magne Fauske,
Louis Devillez and others (GPL 2 or later), and some of its ideas were
taken; [docs/THIRD-PARTY.md](docs/THIRD-PARTY.md) says what, and lists the
software py-svg2tikz uses. How it was made is told in
[docs/DESCRIPTION.md](docs/DESCRIPTION.md).
