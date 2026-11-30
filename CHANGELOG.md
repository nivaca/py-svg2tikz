# Changelog

All notable changes to py-svg2tikz. The releases, with their wheels,
source packages, ZIPs and RPMs, are on
[Codeberg](https://codeberg.org/nivaca/py-svg2tikz/releases) and
[GitHub](https://github.com/nivaca/py-svg2tikz/releases).

## 0.1.0 (unreleased)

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
  exact gradients where the box of a shape can't hold them,
  `--precision auto`, arc angles with the decimals they need.
- `-j` (files in parallel), `-d` without overwriting inputs of the same
  name, a configuration file, `--picture-options`; `Options.validate()`
  and `convert_file()` for use from Python.
- User manuals in English and Spanish (pdfLaTeX), with real examples.
- Ideas and test drawings from svg2tikz (xyz2tex), credited in
  `docs/THIRD-PARTY.md`.
- Releases signed, on GitHub, Codeberg (through its API), Copr, PyPI and
  Zenodo.
