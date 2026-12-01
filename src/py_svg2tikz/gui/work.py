"""El trabajo de fondo de la ventana: convertir el SVG y compilar el TikZ, sin trabar la ventana.

Cada pedido lleva un número; la ventana solo usa la respuesta del último, así que un pedido que llega tarde (porque
se cambió un ajuste mientras se hacía) se descarta. La compilación de LaTeX es un proceso aparte, y uno nuevo
detiene al anterior.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QImage

from .. import convert
from ..cli import ImageWriter
from ..document import SVGError, read_file


class Signals(QObject):
    converted = Signal(int, str, list, str)  # pedido, código, avisos, error
    compiled = Signal(int, QImage, str)  # pedido, imagen, error
    svg_drawn = Signal(int, QImage, str)  # pedido, imagen, quién la dibujó
    progress = Signal(int, int, str)  # una carpeta: hechos, cuántos, el que sigue
    batch_done = Signal(list)  # una carpeta: (nombre, avisos, error) de cada archivo


class _Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.setAutoDelete(True)

    def run(self):
        self.fn()


class Worker:
    """Runs conversions and compilations on Qt's thread pool."""

    def __init__(self):
        self.signals = Signals()
        # Las conversiones no esperan detrás de LaTeX ni de Inkscape: cada clase de trabajo tiene sus hilos
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.slow = QThreadPool()
        self.slow.setMaxThreadCount(2)
        self.number = 0
        self.process: subprocess.Popen | None = None
        self.folder = Path(tempfile.mkdtemp(prefix="py-svg2tikz-gui-"))
        self.batch_stopped = False
        self.last_pdf: tuple[int, Path] | None = None  # (pedido, PDF) de la última compilación

    def draw_svg(self, number: int, path: Path, width: int):
        """The SVG drawn by a full renderer (rsvg-convert or Inkscape), if there is one; by signals.svg_drawn."""
        def job():
            image, who = draw_svg(path, width, self.folder)
            if not image.isNull():
                self.signals.svg_drawn.emit(number, image, who)

        self.slow.start(_Job(job))

    def close(self):
        self.stop_compiling()
        self.pool.waitForDone(5000)
        self.slow.waitForDone(5000)
        shutil.rmtree(self.folder, ignore_errors=True)

    # ------------------------------------------------------------- convertir

    def convert(self, path: Path, options) -> int:
        """Converts PATH with OPTIONS in the background; the answer comes by signals.converted."""
        self.number += 1
        number = self.number

        def job():
            try:
                images = self.folder / "images"
                notes: list[str] = []
                code, warnings = convert(read_file(path), options, str(path),
                                         ImageWriter(images, path.stem, self.folder), notes)
                # (las notas van con los avisos, al final)
                self.signals.converted.emit(number, code, list(warnings) + notes, "")
            except (OSError, SVGError, ValueError) as e:
                self.signals.converted.emit(number, "", [], str(e))

        self.pool.start(_Job(job))
        return number

    # ------------------------------------------------------------- una carpeta

    def stop_batch(self):
        self.batch_stopped = True

    def convert_batch(self, files: list[Path], options):
        """Converts FILES with OPTIONS, each to a .tex beside it; progress and the end come by signals."""
        from .. import convert_file

        self.batch_stopped = False

        def job():
            results = []
            for i, path in enumerate(files):
                if self.batch_stopped:
                    break
                self.signals.progress.emit(i, len(files), path.name)
                try:
                    _code, warnings = convert_file(path, options, output=path.with_suffix(".tex"))
                    results.append((path.name, list(warnings), ""))
                except (OSError, SVGError, ValueError) as e:
                    results.append((path.name, [], str(e)))
            self.signals.batch_done.emit(results)

        self.slow.start(_Job(job))

    # ------------------------------------------------------------- compilar

    def stop_compiling(self):
        p = self.process
        if p is not None and p.poll() is None:
            p.kill()

    def redraw(self, number: int, width: int):
        """The last PDF of request NUMBER drawn again, WIDTH pixels wide (by signals.compiled), if it is kept."""
        last = self.last_pdf
        if last is None or last[0] != number:
            return

        def job():
            if last[1].is_file():
                image, error = render(last[1], width)
                if not image.isNull():
                    self.signals.compiled.emit(number, image, error)

        self.slow.start(_Job(job))

    def compile(self, number: int, code: str, engine: str, width: int):
        """Compiles CODE (a standalone document) with ENGINE and draws its first page WIDTH pixels wide."""
        self.stop_compiling()

        def job():
            from .. import programs

            program = programs.find(engine)
            if not program:
                self.signals.compiled.emit(number, QImage(), programs.missing(engine))
                return
            work = self.folder / f"compile-{number}"
            work.mkdir(parents=True, exist_ok=True)
            (work / "doc.tex").write_text(code, encoding="utf-8")
            env = None
            import os

            env = dict(os.environ)
            # Las imágenes incrustadas están en la carpeta de trabajo
            env["TEXINPUTS"] = f"{self.folder}{os.pathsep}{env.get('TEXINPUTS', '')}"
            try:
                self.process = subprocess.Popen([program, "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
                                                cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                text=True, errors="replace", env=env)
                out, _ = self.process.communicate(timeout=300)
            except (OSError, subprocess.TimeoutExpired) as e:
                self.stop_compiling()
                self.signals.compiled.emit(number, QImage(), str(e))
                return
            pdf = work / "doc.pdf"
            if self.process.returncode != 0 or not pdf.is_file():
                if self.process.returncode is not None and self.process.returncode < 0:
                    return  # (detenido por un pedido más nuevo)
                lines = out.splitlines()
                errors = [i for i, line in enumerate(lines) if line.startswith("!")]
                text = "\n".join(lines[errors[0]:errors[0] + 4]) if errors else "\n".join(lines[-6:])
                self.signals.compiled.emit(number, QImage(), text)
                shutil.rmtree(work, ignore_errors=True)
                return
            image, error = render(pdf, width)
            # El PDF se guarda (solo el último), para dibujarlo más grande si se acerca la vista
            kept = self.folder / f"last-{number}.pdf"
            shutil.copyfile(pdf, kept)
            for old in self.folder.glob("last-*.pdf"):
                if old != kept:
                    old.unlink(missing_ok=True)
            self.last_pdf = (number, kept)
            shutil.rmtree(work, ignore_errors=True)
            self.signals.compiled.emit(number, image, error)

        self.slow.start(_Job(job))


def svg_renderers() -> list[tuple[str, list[str]]]:
    """The programs that draw SVG fully, best first: (name, command before the file)."""
    from .. import programs

    out = []
    rsvg = programs.find("rsvg-convert")
    if rsvg:
        out.append(("rsvg-convert", [rsvg]))
    inkscape = programs.find("inkscape")
    if inkscape:
        out.append(("Inkscape", [inkscape]))
    return out


def draw_svg(path: Path, width: int, folder: Path) -> tuple[QImage, str]:
    """PATH drawn WIDTH pixels wide on white, by the first renderer that works: (image, its name)."""
    out = folder / "svg-preview.png"
    for name, command in svg_renderers():
        if name == "rsvg-convert":
            args = command + ["-w", str(width), "-b", "white", "-o", str(out), str(path)]
        else:
            args = command + [str(path), "--export-type=png", f"--export-filename={out}", f"--export-width={width}",
                              "--export-background=white", "--export-background-opacity=1"]
        try:
            done = subprocess.run(args, capture_output=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            continue
        image = QImage(str(out))
        if done.returncode == 0 and not image.isNull():
            return image, name
    return QImage(), ""


def render(pdf: Path, width: int) -> tuple[QImage, str]:
    """The first page of PDF as an image WIDTH pixels wide: with QtPdf if Qt has it, else with pdftoppm."""
    try:
        from PySide6.QtCore import QSize
        from PySide6.QtPdf import QPdfDocument
    except ImportError:
        QPdfDocument = None
    if QPdfDocument is not None:
        doc = QPdfDocument()
        if doc.load(str(pdf)) == QPdfDocument.Error.None_ and doc.pageCount():
            size = doc.pagePointSize(0)
            height = max(1, round(width * size.height() / max(size.width(), 1e-6)))
            image = doc.render(0, QSize(width, height))
            doc.close()
            if not image.isNull():
                return image, ""
    from .. import programs

    pdftoppm = programs.find("pdftoppm")
    if not pdftoppm:
        return QImage(), programs.missing("pdftoppm")
    out = pdf.with_suffix("")
    done = subprocess.run([pdftoppm, "-png", "-singlefile", "-scale-to-x", str(width), "-scale-to-y", "-1",
                           str(pdf), str(out)], capture_output=True)
    image = QImage(str(out) + ".png")
    if done.returncode != 0 or image.isNull():
        return QImage(), "the PDF could not be drawn"
    return image, ""
