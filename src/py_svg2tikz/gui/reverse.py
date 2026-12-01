"""La conversión al revés, de TikZ a SVG, dentro de la ventana: cuando se cambia de dirección, la ventana muestra
este panel en lugar del otro. Los ajustes a la izquierda; en el centro el código de TikZ, que se puede editar, y a su
lado el SVG dibujado; debajo, el código del SVG y los mensajes.

Cada cambio del código o de un ajuste vuelve a convertir (tras una pausa), en otro hilo: LaTeX y dvisvgm
(tikz2svg.py). El archivo abierto se vigila, como en la otra ventana. Los ajustes tienen sus propios conjuntos y sus
valores propios (la tabla [tikz2svg] del archivo de configuración).
"""

from __future__ import annotations

import tempfile
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QAction, QFontDatabase, QGuiApplication, QIcon, QImage, QKeySequence
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QSplitter, QTabWidget,
                               QToolBar, QVBoxLayout, QWidget)

from .. import tikz2svg
from ..interface import tr
from ..tikz2svg import ReverseOptions

ICON = Path(__file__).resolve().parent.parent / "icons" / "py-svg2tikz.svg"
SAMPLE = r"""\begin{tikzpicture}
  \draw[thick, ->, blue] (0,0) -- (2,1) node[above] {$y = x/2$};
  \fill[orange!60, opacity=0.7] (1,0) circle[radius=0.6];
\end{tikzpicture}
"""


class _Signals(QObject):
    done = Signal(int, list, str)  # pedido, SVG de cada dibujo, error
    drawn = Signal(int, QImage)  # pedido, imagen


class _Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        self.fn()


class ReversePage(QWidget):
    """The TikZ-to-SVG side of the window. TEXT and PATH: what it had before the window was rebuilt (another
    language), so that nothing is lost."""

    title_changed = Signal(str)

    def __init__(self, path: Path | None = None, text: str | None = None, options: ReverseOptions | None = None):
        super().__init__()
        self.path: Path | None = None
        self.options = options or tikz2svg.defaults()
        self.svgs: list[str] = []
        self.number = 0
        self.signals = _Signals()
        self.signals.done.connect(self.on_done)
        self.signals.drawn.connect(self.on_drawn)
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.folder = Path(tempfile.mkdtemp(prefix="py-tikz2svg-gui-"))
        self.watcher = QFileSystemWatcher()
        self.watcher.fileChanged.connect(lambda _n: self.reload_timer.start())
        self.timer = QTimer(self, singleShot=True, interval=800, timeout=self.convert_now)
        self.reload_timer = QTimer(self, singleShot=True, interval=400, timeout=self.reload)
        self.build()
        if path and text is None:
            self.load(Path(path))
        else:
            if path:
                self.path = Path(path)
                self.watcher.addPath(str(self.path))
            self.editor.setPlainText(SAMPLE if text is None else text)

    # ----------------------------------------------------------------- la ventana

    def build(self):
        from .window import ImageView

        # (su propia barra, dentro del panel: la de la ventana es de la otra dirección)
        tools = QToolBar()

        def act(text, slot, shortcut=None, icon=None):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(shortcut)
            if icon:
                a.setIcon(QIcon.fromTheme(icon))
            a.triggered.connect(slot)
            tools.addAction(a)
            return a

        act(tr("Open…"), self.ask_open, QKeySequence.StandardKey.Open, "document-open")
        act(tr("Save SVG"), self.save, QKeySequence.StandardKey.Save, "document-save")
        act(tr("Copy the SVG"), self.copy, "Ctrl+Shift+C", "edit-copy")
        act(tr("Convert"), self.convert_now, "F5", "view-refresh")
        self.auto_box = QCheckBox(tr("Convert as I type"))
        self.auto_box.setChecked(True)
        tools.addWidget(self.auto_box)
        tools.addWidget(QLabel("  " + tr("Picture:") + " "))
        self.picture_box = QComboBox()
        self.picture_box.currentIndexChanged.connect(self.show_picture)
        tools.addWidget(self.picture_box)

        self.panel = self.make_panel()
        scroll = QScrollArea()
        scroll.setWidget(self.panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(self.panel.minimumSizeHint().width() + scroll.verticalScrollBar().sizeHint().width()
                               + 2 * scroll.frameWidth())
        self.editor = QPlainTextEdit()
        self.editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.textChanged.connect(lambda: self.timer.start() if self.auto_box.isChecked() else None)
        self.view = ImageView()
        self.view.setToolTip(tr("The wheel zooms, a drag moves, a double click fits"))
        self.view.wants.connect(lambda width: self.draw(width, same=True))
        views = QSplitter(Qt.Orientation.Horizontal)
        views.addWidget(self.boxed(QLabel(f"<b>{tr('TikZ')}</b>"), self.editor))
        views.addWidget(self.boxed(QLabel(f"<b>{tr('SVG, made by LaTeX and dvisvgm')}</b>"), self.view))
        views.setSizes([1, 1])
        self.code_view = QPlainTextEdit(readOnly=True)
        self.code_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.code_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.messages = QPlainTextEdit(readOnly=True)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.code_view, tr("SVG code"))
        self.tabs.addTab(self.messages, tr("Messages"))
        right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(views)
        right.addWidget(self.tabs)
        right.setSizes([520, 280])
        main = QSplitter(Qt.Orientation.Horizontal)
        main.addWidget(scroll)
        main.addWidget(right)
        main.setSizes([max(300, scroll.minimumWidth()), 980])
        main.setCollapsible(0, False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(tools)
        lay.addWidget(main, 1)

    @staticmethod
    def boxed(label: QLabel, widget: QWidget) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.addWidget(label)
        lay.addWidget(widget, 1)
        return box

    def make_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Preset:")))
        self.preset_box = QComboBox()
        self.preset_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.preset_box.setMinimumContentsLength(10)
        self.fill_presets()
        self.preset_box.activated.connect(lambda i: self.use_preset(self.preset_box.itemData(i)))
        row.addWidget(self.preset_box, 1)
        lay.addLayout(row)
        row = QHBoxLayout()
        row.addStretch(1)
        save = QPushButton(tr("Save…"))
        save.setToolTip(tr("Save these settings as a preset"))
        save.clicked.connect(self.save_preset)
        row.addWidget(save)
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.setToolTip(tr("Delete this preset (only yours; the built-in ones stay)"))
        self.delete_button.clicked.connect(self.delete_preset)
        self.delete_button.setEnabled(False)  # (solo con un conjunto propio elegido)
        row.addWidget(self.delete_button)
        lay.addLayout(row)
        box = QGroupBox(tr("TikZ to SVG"))
        form = QFormLayout(box)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.engine = QComboBox()
        self.engine.addItems(tikz2svg.ENGINES)
        self.engine.setToolTip(tr("The LaTeX engine that runs the TikZ code"))
        form.addRow(tr("LaTeX:"), self.engine)
        self.text = QComboBox()
        self.text.addItem(tr("as outlines"), "paths")
        self.text.addItem(tr("as embedded fonts"), "fonts")
        self.text.setToolTip(tr("Outlines look the same everywhere; embedded fonts keep the text selectable"))
        form.addRow(tr("Letters:"), self.text)
        self.border = QDoubleSpinBox()
        self.border.setRange(0, 200)
        self.border.setSuffix(" pt")
        form.addRow(tr("Margin:"), self.border)
        self.zoom = QDoubleSpinBox()
        self.zoom.setRange(0.05, 50)
        self.zoom.setSingleStep(0.25)
        form.addRow(tr("Zoom:"), self.zoom)
        self.precision = QSpinBox()
        self.precision.setRange(0, 6)
        self.precision.setSpecialValueText(tr("automatic"))
        form.addRow(tr("Decimals:"), self.precision)
        self.optimize = QCheckBox(tr("The shortest SVG"))
        form.addRow(self.optimize)
        self.libraries = QLineEdit()
        self.libraries.setPlaceholderText("calc, positioning")
        self.libraries.setToolTip(tr("TikZ libraries to load besides the usual ones (those the code names are "
                                     "loaded anyway)"))
        form.addRow(tr("Libraries:"), self.libraries)
        self.title = QLineEdit()
        form.addRow(tr("Title:"), self.title)
        self.preamble = QPlainTextEdit()
        self.preamble.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.preamble.setPlaceholderText("\\usepackage{amssymb}")
        self.preamble.setFixedHeight(90)
        self.preamble.setToolTip(tr("Lines for the preamble (\\usepackage...), when the code is not a whole "
                                    "document"))
        form.addRow(tr("Preamble:"), self.preamble)
        lay.addWidget(box)
        defaults = QPushButton(tr("Save as my defaults"))
        defaults.clicked.connect(self.save_defaults)
        lay.addWidget(defaults)
        usual = QPushButton(tr("Back to the usual values"))
        usual.clicked.connect(lambda: self.use_preset(""))
        lay.addWidget(usual)
        lay.addStretch(1)
        self.put(self.options)
        for w in (self.engine, self.text):
            w.currentIndexChanged.connect(self.changed)
        for w in (self.border, self.zoom):
            w.valueChanged.connect(self.changed)
        self.precision.valueChanged.connect(self.changed)
        self.optimize.toggled.connect(self.changed)
        for w in (self.libraries, self.title):
            w.editingFinished.connect(self.changed)
        self.preamble.textChanged.connect(self.changed)
        return panel

    def fill_presets(self, current=None):
        self.preset_box.clear()
        self.preset_box.addItem(tr("(my saved defaults)"), None)
        self.preset_box.addItem(tr("(the usual values)"), "")
        from ..settings import preset_description

        for name, (p, builtin) in tikz2svg.presets().items():
            self.preset_box.addItem(name if not builtin else f"{name} ({tr('built in')})", name)
            self.preset_box.setItemData(self.preset_box.count() - 1, preset_description(p),
                                        Qt.ItemDataRole.ToolTipRole)
        self.preset_box.setCurrentIndex(max(0, self.preset_box.findData(current)))

    # ----------------------------------------------------------------- los ajustes

    def put(self, o: ReverseOptions):
        """The controls set to O (without converting)."""
        self.filling = True
        try:
            self.engine.setCurrentText(o.engine)
            self.text.setCurrentIndex(max(0, self.text.findData(o.text)))
            self.border.setValue(o.border)
            self.zoom.setValue(o.zoom)
            self.precision.setValue(o.precision)
            self.optimize.setChecked(o.optimize)
            self.libraries.setText(o.libraries)
            self.title.setText(o.title)
            self.preamble.setPlainText(o.preamble)
        finally:
            self.filling = False

    def read(self) -> ReverseOptions:
        return ReverseOptions(engine=self.engine.currentText(), text=self.text.currentData(),
                              border=self.border.value(), zoom=self.zoom.value(), precision=self.precision.value(),
                              optimize=self.optimize.isChecked(), libraries=self.libraries.text().strip(),
                              preamble=self.preamble.toPlainText(), title=self.title.text().strip())

    def changed(self, *_):
        if getattr(self, "filling", False):
            return
        self.options = self.read()
        self.timer.start()

    def use_preset(self, name):
        try:
            if name is None:
                o = tikz2svg.defaults()
            elif name == "":
                o = ReverseOptions()
            else:
                o = tikz2svg.load_preset(name, ReverseOptions())
        except ValueError as e:
            QMessageBox.warning(self, tr("Use a preset"), str(e))
            return
        self.options = o
        self.put(o)
        self.fill_presets(name)
        known = tikz2svg.presets()
        self.delete_button.setEnabled(bool(name) and name in known and not known[name][1])
        self.convert_now()

    def save_preset(self):
        name, ok = QInputDialog.getText(self, tr("Save as preset"), tr("Name of the preset:"))
        if not ok or not name.strip():
            return
        try:
            tikz2svg.save_preset(name.strip(), self.read())
        except ValueError:
            QMessageBox.warning(self, tr("Save as preset"),
                                tr("A preset's name has letters, digits, spaces, '.', '_' or '-'."))
            return
        self.fill_presets(name.strip())
        self.delete_button.setEnabled(True)
        self.status(tr("Saved the preset {name}.", name=name.strip()), 5000)

    def delete_preset(self):
        name = self.preset_box.currentData()
        if not name:
            return
        if QMessageBox.question(self, tr("Delete this preset"), tr("Delete the preset {name}?", name=name)) \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            tikz2svg.delete_preset(name)
        except ValueError as e:
            QMessageBox.warning(self, tr("Delete this preset"), str(e))
            return
        self.fill_presets(None)
        self.delete_button.setEnabled(False)

    def save_defaults(self):
        path = tikz2svg.save_defaults(self.read())
        self.status(tr("Saved as your defaults in {path}", path=str(path)), 6000)

    # ----------------------------------------------------------------- archivos

    def ask_open(self):
        start = str(self.path.parent) if self.path else str(Path.home())
        name, _ = QFileDialog.getOpenFileName(self, tr("Open a TikZ file"), start,
                                              tr("TikZ and LaTeX files (*.tex *.tikz);;All files (*)"))
        if name:
            self.load(Path(name))

    def load(self, path: Path):
        path = Path(path).expanduser().resolve()
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            QMessageBox.warning(self, tr("Open a TikZ file"), str(e))
            return
        if self.path and str(self.path) in self.watcher.files():
            self.watcher.removePath(str(self.path))
        self.path = path
        self.watcher.addPath(str(path))
        self.title_changed.emit(path.name)
        self.editor.setPlainText(text)
        self.convert_now()

    def reload(self):
        if self.path and self.path.exists():
            if str(self.path) not in self.watcher.files():
                self.watcher.addPath(str(self.path))
            self.load(self.path)

    def save(self):
        if not self.svgs:
            return
        start = str(self.path.with_suffix(".svg")) if self.path else str(Path.home() / "drawing.svg")
        name, _ = QFileDialog.getSaveFileName(self, tr("Save SVG"), start, tr("SVG files (*.svg);;All files (*)"))
        if name:
            self.write(Path(name))

    def write(self, target: Path) -> list[Path]:
        """The SVGs written to TARGET (TARGET-1.svg, TARGET-2.svg... if there are several pictures)."""
        targets = [target] if len(self.svgs) == 1 else [target.with_name(f"{target.stem}-{i}.svg")
                                                         for i in range(1, len(self.svgs) + 1)]
        for t, svg in zip(targets, self.svgs):
            t.write_text(svg, encoding="utf-8")
        self.status(tr("Saved {path}", path=", ".join(str(t) for t in targets)), 6000)
        return targets

    def copy(self):
        i = max(0, self.picture_box.currentIndex())
        if self.svgs:
            QGuiApplication.clipboard().setText(self.svgs[i])
            self.status(tr("The SVG is on the clipboard."), 3000)

    # ----------------------------------------------------------------- convertir y dibujar

    def convert_now(self):
        code = self.editor.toPlainText()
        if not code.strip():
            return
        self.number += 1
        number, options = self.number, self.read()
        folder = self.path.parent if self.path else None
        self.status(tr("Compiling with {engine}…", engine=options.engine))

        def job():
            try:
                self.signals.done.emit(number, tikz2svg.convert(code, options, folder), "")
            except (tikz2svg.TikzError, ValueError, OSError) as e:
                self.signals.done.emit(number, [], str(e))

        self.pool.start(_Job(job))

    def on_done(self, number: int, svgs: list, error: str):
        if number != self.number:
            return
        if error:
            self.messages.setPlainText(error)
            self.tabs.setCurrentIndex(1)
            self.view.show_message(tr("LaTeX could not draw it:") + "\n\n" + error)
            self.status(tr("The TikZ could not be converted."), 5000)
            return
        self.svgs = svgs
        self.messages.setPlainText(tr("{count} pictures.", count=len(svgs)) if len(svgs) > 1 else
                                   tr("No messages."))
        current = max(0, self.picture_box.currentIndex())
        self.picture_box.blockSignals(True)
        self.picture_box.clear()
        self.picture_box.addItems([str(i) for i in range(1, len(svgs) + 1)])
        self.picture_box.setCurrentIndex(min(current, len(svgs) - 1))
        self.picture_box.blockSignals(False)
        self.status(tr("Converted."), 3000)
        self.show_picture()

    def show_picture(self, *_):
        i = max(0, self.picture_box.currentIndex())
        if not self.svgs or i >= len(self.svgs):
            return
        svg = self.svgs[i]
        self.code_view.setPlainText(svg)
        lines = svg.count("\n") + 1
        self.status(tr("{lines} lines, {chars} characters", lines=lines, chars=len(svg)), 4000)
        self.draw(max(800, int(self.view.width() * self.view.devicePixelRatioF() * 2)))

    def draw(self, width: int, same: bool = False):
        """The SVG shown, drawn by rsvg-convert or Inkscape (letters as fonts need them), else by Qt."""
        i = max(0, self.picture_box.currentIndex())
        if not self.svgs or i >= len(self.svgs):
            return
        number = self.number
        svg = self.svgs[i]
        path = self.folder / f"shown-{number}-{i}.svg"
        path.write_text(svg, encoding="utf-8")
        self.same = same

        def job():
            from .window import qt_svg
            from .work import draw_svg

            image, _who = draw_svg(path, width, self.folder)
            if image.isNull():
                image = qt_svg(svg.encode("utf-8"), width)
            path.unlink(missing_ok=True)
            self.signals.drawn.emit(number, image)

        QThreadPool.globalInstance().start(_Job(job))

    def on_drawn(self, number: int, image: QImage):
        if number == self.number and not image.isNull():
            self.view.show_image(image, same=getattr(self, "same", False))

    def status(self, text: str, ms: int = 0):
        """A message in the window's status bar."""
        top = self.window()
        if isinstance(top, QMainWindow):
            top.statusBar().showMessage(text, ms)

    def file_title(self) -> str:
        return self.path.name if self.path else tr("no file")

    def close_down(self):
        """Before the window closes, or the panel is made again: the work ended, the temporary folder removed."""
        self.timer.stop()
        self.pool.waitForDone(5000)
        QThreadPool.globalInstance().waitForDone(5000)
        if self.path and str(self.path) in self.watcher.files():
            self.watcher.removePath(str(self.path))
        import shutil

        shutil.rmtree(self.folder, ignore_errors=True)


def options_dict(o: ReverseOptions) -> dict:
    return asdict(o)
