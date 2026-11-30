# Cambios

Los cambios de py-svg2tikz. Las versiones, con sus ruedas, paquetes
fuente, ZIP y RPM, están en
[Codeberg](https://codeberg.org/nivaca/py-svg2tikz/releases) y
[GitHub](https://github.com/nivaca/py-svg2tikz/releases).

## 0.1.0 (sin publicar)

La primera versión.

- Convierte SVG y SVGZ en TikZ: trazados (todos los comandos, arcos
  incluidos), figuras básicas, grupos, `<svg>` anidados, `<switch>`,
  `<use>` y `<symbol>`, texto e imágenes, con las transformaciones
  aplicadas a las coordenadas.
- Reconoce rectángulos, rectángulos redondeados, círculos y elipses
  (también hechos con Béziers) y escribe los arcos elípticos como `arc`.
- Estilos de los atributos, de `style` y de las hojas `<style>`; los
  valores de línea y la letra más frecuentes suben al dibujo; las opciones
  repetidas se vuelven estilos con nombre; los colores toman nombres de
  xcolor o de CSS.
- Texto como nodos (familia, tamaño, ancla, giro, negrita, cursiva, color,
  superíndices), conservando `$...$`; `--text path` dibuja contornos con
  fontTools.
- Degradados como sombreados de PGF, marcadores como puntas de
  arrows.meta, recortes como scopes con `\clip`, opacidad de grupo como
  transparency group, `<use>` repetidos como pics, imágenes con
  `\includegraphics`.
- `--simplify none|low|medium|high|extreme`.
- `--check` compila el resultado; `--code-only`, `--standalone`,
  `--clipboard`, `--id`, `--width`, `--height`, unidades y orígenes.
- Ideas y dibujos de prueba de svg2tikz (xyz2tex), con su crédito en
  `docs/THIRD-PARTY_es.md`.
- Versiones firmadas, en GitHub, Codeberg (por su API), Copr, PyPI y
  Zenodo.
