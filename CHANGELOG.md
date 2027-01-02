# Changelog

All notable changes to py-svg2tikz. The releases, with their wheels,
source packages, ZIPs and RPMs, are on
[GitHub](https://github.com/nivaca/py-svg2tikz/releases).

## 0.5.4 — 2027-01-01

- The documentation was revised, in English and in Spanish: plainer wording,
  no contractions, and curly quotes in the Spanish.
- The help of the command line and the messages of the program have no
  contractions either.
- `pyproject.toml` takes uv_build 0.14 too (`<0.15`, was `<0.14`): Fedora
  Rawhide has uv-build 0.14.0, and an RPM build there found nothing to
  build with; 0.14.0 makes the same wheel and source package as 0.13.

## 0.5.3 — 2026-12-17

- The AppImage opens its window on systems without the X11 libraries that
  Qt 6.5 and later needs (a new Ubuntu 22.04 has no `libxcb-cursor`,
  `libxkbcommon-x11` and six others, and the AppImage ended with "no Qt
  platform plugin could be initialized"): it carries them, from Debian 10,
  in `opt/x11-libs/`, with their copyright notices, and
  `packaging/appimage/x11_libs.py`, at the end of the `sitecustomize.py` of
  its Python, loads each one only when the system lacks it
  (`libxkbcommon` and its x11 library together). `docs/THIRD-PARTY.md`
  lists them.
- The Zenodo deposit holds the source of the tag as a `.zip`
  (`py-svg2tikz-VERSION-source.zip`, made by `git archive`, manuals
  included), with its signature, a signed `SHA256SUMS` and the public key;
  before, it was a `.tar.gz`. `tools/zenodo.py` still takes a deposit with a
  `.tar.gz`, as older drafts have.
- The release script (`tools/release.py`) makes the tag with the address of
  the signing key as the tagger's, so that GitHub shows the tag as verified.
- `tests/test_visual.py` compares again with Inkscape's drawing of each
  SVG, the one its baseline was measured with: `tools/visual.py` took
  rsvg-convert first, once it was installed, and rsvg-convert 2.63 ignores
  the `width` and `height` of a `<symbol>`, so three drawings seemed worse.
  With only rsvg-convert, the comparison is skipped.

## 0.5.2 — 2026-12-01

- Releases are published on GitHub only; the Codeberg repository is no
  longer kept up to date.
- The installers for Windows and macOS are no longer published with the
  releases. Whoever needs one builds it on that system from the source,
  with `tools/bundle-installer.py` (see "Installation" in the README); it
  carries no signature of mine. `tools/release.py --installers` is gone,
  and the workflow that builds them, run only by hand, keeps them as
  artifacts and no longer adds them to a release.
- Spanish: “línea de comandos”, not “línea de órdenes”, for the command
  line, in the interface and the documentation.

## 0.5.1 (2026-12-01)

- The window converts both ways in itself: the direction is chosen at the
  left end of its toolbar (SVG → TikZ or TikZ → SVG; Ctrl+T switches, a
  `.tex` file sets it), and the layout changes, instead of a second window
  opening. The direction is remembered.
- The installers for Windows and macOS are no longer made with every
  release, only when wanted (`tools/release.py --installers` has GitHub
  make them for a release, then signs them). This release has none; 0.5.0's
  work with it.

## 0.5.0 (2026-12-01)

- TikZ to SVG, the other way (`py-tikz2svg`, `py-svg2tikz tikz2svg`, or
  `py-svg2tikz` given `.tex` or `.tikz` files; in the window, File > TikZ
  to SVG, or a LaTeX file opened or dropped): the code, a whole document, a
  `tikzpicture` or just TikZ commands, is compiled by LaTeX with PGF's
  dvisvgm driver and written as SVG by dvisvgm, so anything TikZ draws
  comes out right. Each picture gives an SVG. Options: the engine, letters
  as outlines or as embedded fonts, the margin, the zoom, the decimals, the
  shortest SVG, more libraries and preamble, a title; presets of their own
  (`web`, `inkscape`, `text`, `large` come with it) and saved defaults (a
  `[tikz2svg]` table of the configuration). Its window has the code,
  editable, beside the SVG, which follows the edits.

- The window's settings panel, narrowed by dragging its border, no longer
  cuts off what it holds: its buttons have a row of their own, the long
  lists shrink, and the panel stops at the width it needs.

- Markers become arrows.meta tips only where a tip has their shape (a
  straight triangle, a dot, a square, a bar, an open barb, without an
  outline of their own): `--markers auto`, the new default. Inkscape's
  darts (`Arrow1`, `Arrow2`...), which a `Latex` tip only resembled, are
  drawn exactly; `--markers arrows` keeps the old behaviour, and `--markers
  shapes` draws every marker exactly.
- The window: changing the preset or the language no longer leaves the
  SVG's drawing empty; both drawings are put back.
- `--color-model gray` (and `cmyk`) left xcolor's base colours (`blue`,
  `purple`, `teal`...) in colour, since they were written by name, without
  `\definecolor`; in those models every colour is now defined, with a
  prefix where the name is xcolor's (`svgblue`).
- The window's groups of settings open and close with a click on their
  title, and stay as they were left (in the configuration file); all start
  closed.

## 0.4.1 (2026-12-01)

- Outside programs are found where a terminal would find them. Opened from
  the desktop's menu, the window got the session's PATH, without what the
  shell's configuration adds (such as `/opt/texlive/.../bin`), and said that
  LuaLaTeX was not installed. Now the usual folders of TeX Live are added
  at once, and each shell installed (fish, zsh, bash) is asked for its
  PATH in the background, which is kept for the next start; `--check` adds
  the folders too, and Inkscape's AppImage in `~/AppImages` is found.
- Settings > Programs says where each outside program was found (LuaLaTeX,
  pdfLaTeX, XeLaTeX, pdftoppm, rsvg-convert, Inkscape, fc-match), lets
  another be chosen, and looks again; the paths go to a `[programs]` table
  of the configuration file, which `--check` and `--text path` use too.

## 0.4.0 (2026-11-30)

- Visual checks in the tests (`tools/visual.py`, `tests/test_visual.py`): each
  drawing of `examples/` and `tests/data/`, and some simplified, is drawn by
  Inkscape (or rsvg-convert) and its TikZ by LuaLaTeX, without text, and the
  difference between the two pictures must not grow beyond its recorded
  value (`tests/data/visual-baseline.toml`, remade by `--baseline`). The
  bugs fixed in 0.3.0 would each have failed it.
- Pattern fills become TikZ patterns (`patterns.meta`): the content of the
  SVG's tile is converted like the rest and drawn as the tile, with its
  size, transform and starting point (`--patterns flat` gives one colour,
  as before).
- Masks become TikZ fadings: the mask's content is drawn in grey (the
  luminance of each colour, gradients included) on black, over the mask's
  region (`maskUnits`, `maskContentUnits`), and fades the masked element or
  group (`--masks ignore` leaves them out, as before).
- Markers in the middle of paths (`marker-mid`), and markers on closed
  paths, on paths of several parts or without a stroke, are drawn: the
  marker's content is placed at each vertex, turned as the path goes
  (`orient`, `auto-start-reverse`), with `context-stroke` and `context-fill`.
  Tips at the ends of open paths stay arrow tips.
- Text on a path (`textPath`, with `href` or `xlink:href`, `startOffset`
  and `text-anchor`) follows its path, with TikZ's `decorations.text`,
  instead of being set on a straight line. Each LaTeX command in it goes
  in braces, without which the decoration never ends.
- Shadows and blurs are drawn (`--filters approximate`, the default):
  `feDropShadow`, and the chain of offset, blur and flood that Inkscape
  writes, become a shadow under the shape; a plain `feGaussianBlur`, the
  shape blurred. TikZ does not blur, so a blur is made of layers of growing
  outline whose opacities follow a Gaussian's tail. Other filters are left
  out, with a warning (`--filters ignore` leaves out all).
- Inkscape's flowed text (`flowRoot`) becomes a node as wide as its region
  (`text width`), hung from its top left corner, with its paragraphs, its
  spans and its alignment (`text-align`); LaTeX breaks the lines.
- Beamer overlays (`--overlays accumulate` or `single`): each Inkscape
  layer, from the bottom one, is shown from slide k on, or on slide k only
  (`\only<k->`); a layer named like `Arrows <3->` keeps its own slides. The
  picture keeps the size of all its layers, so it does not move from slide
  to slide.
- The window: the two drawings zoom with the wheel (or +, - and 0), move
  when dragged and fit again with a double click; a click on the SVG
  converts only the element there (framed in red; Esc for the whole
  drawing), through the new setting "Only the element with id"; the code
  can be edited, and the preview follows the edits (saving and copying
  take them too, and a button goes back to the converted code); File >
  Convert a folder converts every SVG of a folder with the settings in use,
  each to a `.tex` beside it. The preview knows the libraries of patterns
  and text on paths, and shows every layer of `--overlays`. The previews
  are drawn for the screen's real pixels, scaled smoothly, and drawn again
  sharper (the SVG by Inkscape or rsvg-convert, the PDF of the TikZ
  again) when they are zoomed in or the window grows.
- Distortions that are not affine, after the other transformations:
  `--perspective F` narrows the top edge (or the bottom one), `--wave A[,L]`
  bends the drawing in a wave, `--bulge F` swells or pinches its middle.
  Each segment is cut into short pieces whose ends follow the distortion
  and whose control points follow its derivative, so tangents are kept;
  under perspective, lines stay lines.

## 0.3.0 (2026-11-30)

- `--simplify` rebuilt: curves fitted to smooth stretches (Schneider's
  method), corners told from noise and from smooth crests, polygons' corners
  where their fitted sides cross, nearly axis-aligned lines straightened,
  consecutive commands that draw alike merged and exact repeats dropped,
  specks removed; `--simplify-tolerance`, `--corner-angle`, `--despeckle`,
  `--no-fit-curves`, `--no-merge-paths`; a summary of what was done. Higher
  levels now give shorter and smoother code (the noisy example of the
  manual: 698 → 690 characters at `high`, 498 → 564 at `extreme` but smooth
  instead of a polyline).
- Fixed: the cleaning before shape recognition could straighten gentle
  curves (it checked only the last point it merged); Ramer–Douglas–Peucker
  could drop the spikes of a closed shape; shapes with holes made by the
  direction of their parts (the nonzero rule) lost them when recognised as
  `circle` or `rectangle`; a single path that crosses itself (a star) did
  not get `even odd rule`.
- Greek letters and symbols such as ×, ±, ≤, ° are written as LaTeX
  commands, for any engine (`--unicode keep` leaves them).
- `examples/`: fourteen SVG drawings, from simple to intricate, with a
  gallery (`examples/README.md`) showing each beside its TikZ; the tests
  convert and compile them all.

## 0.2.0 (2026-11-30)

- Presets: named sets of options in `~/.config/py-svg2tikz/presets/`
  (`--preset NAME` or a `.toml` file, several in order;
  `--save-preset`, `--list-presets`, `--delete-preset`), five of them
  built in (`compact`, `faithful`, `print-cmyk`, `grayscale`,
  `document-fonts`); in the window, chosen at the top of the settings,
  with **Save…** and **Delete**.
- `--reset-defaults` (and **Settings > Forget my saved defaults**) forgets
  the saved defaults; **Back to the usual values** is also a button at the
  foot of the window's settings.

- Colours: an output model (`--color-model HTML|rgb|RGB|cmyk|gray`, for
  `\definecolor`, inline colours and shadings), a filter
  (`--color-filter grayscale|sepia|invert|monochrome`), adjustments
  (`--brightness`, `--contrast`, `--saturation`, `--hue`) and
  replacements (`--replace-color red=navy`), for every colour of the
  drawing.
- Transformations of the whole drawing: `--mirror`, `--rotate`,
  `--skew-x`, `--skew-y`, `--stretch-x`, `--stretch-y` and `--transform`
  (an SVG transform list), applied before shapes are recognised; mirrored
  text is set to read forward. Both in the window too.

- A window, `py-svg2tikz-gui` (PySide6, optional: the `gui` extra): the
  settings on the left; the SVG (drawn by rsvg-convert or Inkscape) and its
  TikZ (drawn by LaTeX) side by side; the code and the warnings below. It
  converts again at each change, reads the SVG again when another program
  saves it, copies and saves the code, keeps the settings as the defaults
  of the configuration file (shared with the command line, which skips
  its `[gui]` table), and is in English or Spanish. A desktop entry and an
  icon come with the RPM.

- The picture is cropped to what is drawn by default: (0,0) at the lower
  left corner of the drawing, not of the SVG's canvas. `--keep-canvas`
  keeps the canvas, margins included (as `--origin canvas --bbox canvas`).
- Gradients whose stops differ in opacity are no longer drawn opaque: the
  opacities become a PGF fading (library `fadings`), fitted to the shape
  with the same stops and angle as the shading.
- The test of the release signing skips itself where gpg cannot make keys
  (as on Copr's builders).

## 0.1.0 (2026-11-30)

The first version.

- Converts SVG and SVGZ into TikZ: paths (every command, arcs included),
  basic shapes, groups, nested `<svg>`, `<switch>`, `<use>` and
  `<symbol>`, text, images, with transforms applied to the coordinates.
- Recognises rectangles, rounded rectangles, circles and ellipses (also
  when drawn with Béziers) and writes elliptical arcs as `arc`.
- Styles from attributes, `style` and `<style>` sheets; the most common
  line settings and font go to the picture; repeated options become
  named styles; colours get xcolor or CSS names.
- Text as nodes (fonts, sizes, anchors, rotation, bold, italic, colour,
  superscripts), with `$...$` kept; `--text path` draws outlines with
  fontTools.
- Gradients as PGF shadings, markers as arrows.meta tips, clip paths as
  `\clip` scopes, group opacity as transparency groups, repeated `<use>`
  as pics, images as `\includegraphics`.
- `--simplify none|low|medium|high|extreme`.
- `--check` compiles the result; `--code-only`, `--standalone`,
  `--clipboard`, `--id`, `--width`, `--height`, units and origins.
- Faster on large files (CSS rules indexed, path data read in one pass,
  styles factored in one pass), exact bounding boxes of curves and arcs,
  exact gradients where the box of a shape cannot hold them,
  `--precision auto`, arc angles with the decimals they need.
- `-j` (files in parallel), `-d` without overwriting inputs of the same
  name, a configuration file, `--picture-options`; `Options.validate()`
  and `convert_file()` for use from Python.
- User manuals in English and Spanish (pdfLaTeX), with real examples.
- Ideas and test drawings from svg2tikz (xyz2tex), credited in
  `docs/THIRD-PARTY.md`.
- Releases signed, on GitHub, Codeberg (through its API), Copr, PyPI and
  Zenodo.
