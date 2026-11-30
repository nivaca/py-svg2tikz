"""La ventana de py-svg2tikz: los ajustes a la izquierda; a la derecha, el SVG y el TikZ dibujados lado a lado, y
debajo el código y los avisos.

Cada cambio de un ajuste vuelve a convertir (tras una pausa breve) y, si la vista previa está encendida, a
compilar con LaTeX. El SVG abierto se vigila: si otro programa lo guarda (Inkscape, por ejemplo), se vuelve a leer.
Los ajustes pueden guardarse como los de siempre, en el archivo de configuración que también lee la línea de
órdenes.
"""

from __future__ import annotations

import webbrowser
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (QAction, QDesktopServices, QFontDatabase, QGuiApplication, QIcon, QImage, QKeySequence,
                           QPainter, QPixmap)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter,
                               QTabWidget, QToolBar, QVBoxLayout, QWidget)

from .. import __version__, interface, settings
from ..interface import tr
from . import options as opt
from .work import Worker

ICON = Path(__file__).resolve().parent.parent / "icons" / "py-svg2tikz.svg"
ROOT = Path(__file__).resolve().parent.parent.parent.parent
RECENT = 8


def qt_svg(data: bytes, width: int) -> QImage:
    """The SVG drawn by Qt itself (SVG Tiny: no clipping paths, few markers), on white: the quick first look,
    and the only one when no other renderer is installed."""
    renderer = QSvgRenderer(data)
    if not renderer.isValid():
        return QImage()
    size = renderer.defaultSize()
    if size.isEmpty():
        size = QSize(300, 150)
    height = max(1, round(width * size.height() / size.width()))
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.white)
    p = QPainter(image)
    renderer.render(p, QRectF(0, 0, width, height))
    p.end()
    return image


class ImageView(QLabel):
    """The TikZ as LaTeX draws it (an image of the PDF), kept in proportion, or a message."""

    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.setMinimumSize(160, 120)
        # (la imagen no debe agrandar su panel: el panel manda, la imagen se ajusta)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background: white; color: #555;")
        self.setWordWrap(True)

    def show_image(self, image: QImage):
        self.image = image
        self.setText("")
        self.fit()

    def show_message(self, text: str):
        self.image = QImage()
        self.setPixmap(QPixmap())
        self.setText(text)

    def fit(self):
        if self.image.isNull():
            return
        box = self.size() - QSize(16, 16)
        self.setPixmap(QPixmap.fromImage(self.image).scaled(box, Qt.AspectRatioMode.KeepAspectRatio,
                                                            Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class Window(QMainWindow):
    def __init__(self, path: str | None = None):
        super().__init__()
        self.setWindowIcon(QIcon(str(ICON)))
        self.setAcceptDrops(True)
        self.path: Path | None = None
        self.saved_to: Path | None = None
        self.code = ""
        self.warnings: list[str] = []
        self.number = 0  # el último pedido de conversión
        config = settings.read()
        self.values = opt.from_config(config)
        # Lo que dio los valores puestos: None (los propios guardados), "" (los habituales) o un conjunto
        self.preset: str | None = None
        g = config.get("gui", {}) if isinstance(config.get("gui"), dict) else {}
        self.engine = g.get("engine") if g.get("engine") in opt.ENGINES else "lualatex"
        self.auto_preview = bool(g.get("preview", True))
        self.recent = [r for r in g.get("recent", []) if isinstance(r, str)][:RECENT]
        self.worker = Worker()
        self.worker.signals.converted.connect(self.on_converted)
        self.worker.signals.compiled.connect(self.on_compiled)
        self.worker.signals.svg_drawn.connect(self.on_svg_drawn)
        self.svg_number = 0
        self.watcher = QFileSystemWatcher()
        self.watcher.fileChanged.connect(self.on_file_changed)
        # Pausas: varios cambios seguidos dan una sola conversión
        self.timer = QTimer(self, singleShot=True, interval=250, timeout=self.convert_now)
        self.reload_timer = QTimer(self, singleShot=True, interval=400, timeout=self.reload)
        self.build()
        self.resize(1280, 820)
        if path:
            self.load(Path(path))

    # ----------------------------------------------------------------- la ventana

    def build(self):
        """Makes (or remakes, when the language changes) the menus, the toolbar and the panels."""
        self.setWindowTitle(self.title())
        self.menuBar().clear()
        for bar in self.findChildren(QToolBar):
            self.removeToolBar(bar)
            bar.deleteLater()
        self.make_actions()
        self.make_menus()
        tools = self.addToolBar(tr("Main"))
        tools.setObjectName("main")
        for a in (self.a_open, self.a_reload, self.a_save, self.a_copy, self.a_preview):
            tools.addAction(a)
        tools.addSeparator()
        tools.addWidget(QLabel(tr("LaTeX:") + " "))
        self.engine_box = QComboBox()
        self.engine_box.addItems(opt.ENGINES)
        self.engine_box.setCurrentText(self.engine)
        self.engine_box.currentTextChanged.connect(self.set_engine)
        tools.addWidget(self.engine_box)
        self.auto_box = QCheckBox(tr("Preview as I change"))
        self.auto_box.setChecked(self.auto_preview)
        self.auto_box.toggled.connect(self.set_auto)
        tools.addWidget(self.auto_box)

        # Izquierda: los ajustes; derecha: las dos vistas, y debajo el código y los avisos
        self.panel = self.make_panel()
        scroll = QScrollArea()
        scroll.setWidget(self.panel)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(330)
        self.svg_view = ImageView()
        self.tikz_view = ImageView()
        views = QSplitter(Qt.Orientation.Horizontal)
        self.svg_title = QLabel()
        views.addWidget(self.boxed(self.svg_title, self.svg_view))
        views.addWidget(self.boxed(QLabel(f"<b>{tr('TikZ, drawn by LaTeX')}</b>"), self.tikz_view))
        views.setSizes([1, 1])
        self.svg_title.setText(f"<b>{tr('SVG')}</b>")
        self.code_view = QPlainTextEdit(readOnly=True)
        self.code_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.code_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.warnings_view = QPlainTextEdit(readOnly=True)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.code_view, tr("TikZ code"))
        self.tabs.addTab(self.warnings_view, tr("Warnings"))
        right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(views)
        right.addWidget(self.tabs)
        right.setSizes([480, 320])
        main = QSplitter(Qt.Orientation.Horizontal)
        main.addWidget(scroll)
        main.addWidget(right)
        main.setSizes([360, 920])
        self.setCentralWidget(main)
        self.size_label = QLabel()
        self.statusBar().addPermanentWidget(self.size_label)
        self.show_result()
        if not self.path:
            self.tikz_view.show_message(tr("Open an SVG file (File > Open, or drop it here)."))

    @staticmethod
    def boxed(label: QLabel, widget: QWidget) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.addWidget(label)
        lay.addWidget(widget, 1)
        return box

    def title(self) -> str:
        name = self.path.name if self.path else tr("no file")
        return f"{name} — py-svg2tikz"

    def make_actions(self):
        def act(text, slot, shortcut=None, icon=None):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(shortcut)
            if icon:
                a.setIcon(QIcon.fromTheme(icon))
            a.triggered.connect(slot)
            return a

        self.a_open = act(tr("Open…"), self.ask_open, QKeySequence.StandardKey.Open, "document-open")
        self.a_reload = act(tr("Reload"), self.reload, QKeySequence.StandardKey.Refresh, "view-refresh")
        self.a_save = act(tr("Save TikZ"), self.save, QKeySequence.StandardKey.Save, "document-save")
        self.a_save_as = act(tr("Save TikZ as…"), self.save_as, QKeySequence.StandardKey.SaveAs, "document-save-as")
        self.a_copy = act(tr("Copy the code"), self.copy, "Ctrl+Shift+C", "edit-copy")
        self.a_preview = act(tr("Draw the preview"), self.preview_now, "F5", "view-preview")
        self.a_quit = act(tr("Quit"), self.close, QKeySequence.StandardKey.Quit, "application-exit")
        self.a_defaults = act(tr("Save as my defaults"), self.save_defaults)
        self.a_forget = act(tr("Forget my saved defaults"), self.forget_defaults)
        self.a_reset = act(tr("Back to the usual values"), self.reset)
        self.a_save_preset = act(tr("Save as preset…"), self.save_preset)
        self.a_delete_preset = act(tr("Delete this preset"), self.delete_preset)
        self.a_manual = act(tr("User manual"), self.manual, QKeySequence.StandardKey.HelpContents, "help-contents")
        self.a_about = act(tr("About py-svg2tikz"), self.about)

    def make_menus(self):
        m = self.menuBar().addMenu(tr("&File"))
        m.addAction(self.a_open)
        self.recent_menu = m.addMenu(tr("Open recent"))
        self.fill_recent()
        m.addAction(self.a_reload)
        m.addSeparator()
        m.addAction(self.a_save)
        m.addAction(self.a_save_as)
        m.addSeparator()
        m.addAction(self.a_quit)
        m = self.menuBar().addMenu(tr("&Edit"))
        m.addAction(self.a_copy)
        m.addAction(self.a_preview)
        m = self.menuBar().addMenu(tr("&Settings"))
        m.addAction(self.a_defaults)
        m.addAction(self.a_forget)
        m.addAction(self.a_reset)
        m.addSeparator()
        presets = m.addMenu(tr("Use a preset"))
        for name in settings.presets():
            a = presets.addAction(name)
            a.triggered.connect(lambda _=False, n=name: self.use_preset(n))
        presets.setEnabled(bool(settings.presets()))
        m.addAction(self.a_save_preset)
        m.addAction(self.a_delete_preset)
        self.a_delete_preset.setEnabled(self.user_preset())
        m.addSeparator()
        lang = m.addMenu(tr("Language"))
        for code, name in interface.names().items():
            a = lang.addAction(name)
            a.setCheckable(True)
            a.setChecked(code == interface.code())
            a.triggered.connect(lambda _=False, c=code: self.set_language(c))
        m = self.menuBar().addMenu(tr("&Help"))
        m.addAction(self.a_manual)
        m.addAction(self.a_about)

    def fill_recent(self):
        self.recent_menu.clear()
        for r in self.recent:
            a = self.recent_menu.addAction(r)
            a.triggered.connect(lambda _=False, p=r: self.load(Path(p)))
        self.recent_menu.setEnabled(bool(self.recent))

    # ----------------------------------------------------------------- los ajustes

    def make_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        # Arriba: el conjunto de ajustes en uso, y guardar o borrar
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Preset:")))
        self.preset_box = QComboBox()
        self.preset_box.addItem(tr("(my saved defaults)"), None)
        self.preset_box.addItem(tr("(the usual values)"), "")
        for name, (path, builtin) in settings.presets().items():
            self.preset_box.addItem(name if not builtin else f"{name} ({tr('built in')})", name)
            self.preset_box.setItemData(self.preset_box.count() - 1, settings.preset_description(path),
                                        Qt.ItemDataRole.ToolTipRole)
        self.preset_box.setCurrentIndex(max(0, self.preset_box.findData(self.preset)))
        self.preset_box.activated.connect(lambda i: self.use_preset(self.preset_box.itemData(i)))
        row.addWidget(self.preset_box, 1)
        save = QPushButton(tr("Save…"))
        save.setToolTip(tr("Save these settings as a preset"))
        save.clicked.connect(self.save_preset)
        row.addWidget(save)
        delete = QPushButton(tr("Delete"))
        delete.setToolTip(tr("Delete this preset (only yours; the built-in ones stay)"))
        delete.setEnabled(self.user_preset())
        delete.clicked.connect(self.delete_preset)
        row.addWidget(delete)
        lay.addLayout(row)
        self.controls: dict[str, QWidget] = {}
        for title, group in opt.GROUPS:
            box = QGroupBox(tr(title))
            form = QFormLayout(box)
            for s in group:
                w = self.control(s)
                if s.tip:
                    w.setToolTip(tr(s.tip))
                w.setObjectName(s.key)
                self.controls[s.key] = w
                if s.kind == "bool":
                    form.addRow(w)
                else:
                    form.addRow(tr(s.label), w)
            lay.addWidget(box)
        reset = QPushButton(tr("Back to the usual values"))
        reset.clicked.connect(self.reset)
        lay.addWidget(reset)
        lay.addStretch(1)
        return panel

    def control(self, s: opt.Setting) -> QWidget:
        value = self.values[s.key]
        if s.kind == "bool":
            w = QCheckBox(tr(s.label))
            w.setChecked(not value if s.invert else bool(value))
            w.toggled.connect(lambda on, s=s: self.changed(s.key, (not on) if s.invert else on))
        elif s.kind == "choice":
            w = QComboBox()
            for c in s.choices:
                w.addItem(c if c else tr("(as the canvas setting says)"), c)
            w.setCurrentIndex(max(0, w.findData(value)))
            w.currentIndexChanged.connect(lambda _i, s=s, w=w: self.changed(s.key, w.currentData()))
        elif s.kind == "int":
            w = QSpinBox()
            w.setRange(int(s.minimum), int(s.maximum))
            w.setValue(int(value))
            w.valueChanged.connect(lambda v, s=s: self.changed(s.key, int(v)))
        elif s.kind == "float":
            w = QDoubleSpinBox()
            w.setDecimals(5 if s.maximum <= 1 else 3)
            w.setRange(s.minimum, s.maximum)
            w.setSingleStep(0.0005 if s.maximum <= 1 else 0.1)
            w.setValue(float(value))
            w.valueChanged.connect(lambda v, s=s: self.changed(s.key, float(v)))
        else:
            w = QLineEdit(str(value or ""))
            w.editingFinished.connect(lambda s=s, w=w: self.changed(s.key, w.text().strip()))
        return w

    def changed(self, key: str, value):
        if self.values.get(key) == value:
            return
        self.values[key] = value
        self.timer.start()

    def set_engine(self, engine: str):
        self.engine = engine
        self.preview_now()

    def set_auto(self, on: bool):
        self.auto_preview = on
        if on:
            self.preview_now()

    def set_language(self, code: str):
        interface.use(code)
        self.store_gui(interface=code)
        self.build()

    def store_gui(self, **values):
        """Keeps settings of the window in the [gui] table, leaving the rest of the file as it is."""
        data = settings.read()
        g = data.pop("gui", {}) if isinstance(data.get("gui"), dict) else {}
        g.update(values)
        settings.write(data, g)

    def save_defaults(self):
        data = settings.read()
        g = data.get("gui", {}) if isinstance(data.get("gui"), dict) else {}
        g.update(engine=self.engine, preview=self.auto_preview)
        path = settings.write(opt.to_config(self.values), g)
        self.statusBar().showMessage(tr("Saved as your defaults in {path}", path=str(path)), 6000)

    def reset(self):
        self.use_preset("")

    def forget_defaults(self):
        if settings.reset_defaults():
            self.statusBar().showMessage(tr("Your saved defaults are forgotten."), 5000)
        else:
            self.statusBar().showMessage(tr("There were no saved defaults."), 5000)
        if self.preset is None:
            self.use_preset(None)

    # ----------------------------------------------------------------- conjuntos de ajustes

    def use_preset(self, name: str | None):
        """Sets every setting from a preset (those it doesn't name, to the usual values), from the saved
        defaults (None) or to the usual values ("")."""
        if name is None:
            values = opt.from_config(settings.read())
        elif name == "":
            values = opt.defaults()
        else:
            try:
                values = opt.from_config(settings.read(settings.preset_path(name)))
            except ValueError as e:
                QMessageBox.warning(self, tr("Use a preset"), str(e))
                return
        self.values = values
        self.preset = name
        self.build()
        self.timer.start()
        self.statusBar().showMessage(tr("Using the preset {name}.", name=name) if name else
                                     tr("Using the usual values.") if name == "" else
                                     tr("Using your saved defaults."), 4000)

    def user_preset(self) -> bool:
        """Whether the preset in use is one of the user's (which can be deleted)."""
        known = settings.presets()
        return bool(self.preset) and self.preset in known and not known[self.preset][1]

    def save_preset(self):
        name, ok = QInputDialog.getText(self, tr("Save as preset"), tr("Name of the preset:"),
                                        text=self.preset or "")
        if not ok or not name.strip():
            return
        try:
            name = settings.check_name(name)
        except ValueError:
            QMessageBox.warning(self, tr("Save as preset"),
                                tr("A preset's name has letters, digits, spaces, '.', '_' or '-'."))
            return
        known = settings.presets()
        if name in known and not known[name][1]:
            answer = QMessageBox.question(self, tr("Save as preset"),
                                          tr("There is already a preset called {name}. Replace it?", name=name))
            if answer != QMessageBox.StandardButton.Yes:
                return
        settings.save_preset(name, opt.to_config(self.values))
        self.preset = name
        self.build()
        self.statusBar().showMessage(tr("Saved the preset {name}.", name=name), 5000)

    def delete_preset(self):
        if not self.user_preset():
            return
        name = self.preset
        answer = QMessageBox.question(self, tr("Delete this preset"), tr("Delete the preset {name}?", name=name))
        if answer != QMessageBox.StandardButton.Yes:
            return
        settings.delete_preset(name)
        self.preset = None
        self.build()
        self.statusBar().showMessage(tr("Deleted the preset {name}.", name=name), 5000)

    # ----------------------------------------------------------------- archivos

    def ask_open(self):
        start = str(self.path.parent) if self.path else str(Path.home())
        name, _ = QFileDialog.getOpenFileName(self, tr("Open an SVG file"), start,
                                              tr("SVG files (*.svg *.svgz);;All files (*)"))
        if name:
            self.load(Path(name))

    def load(self, path: Path):
        path = Path(path).expanduser().resolve()
        try:
            from ..document import read_file

            data = read_file(path)
        except OSError as e:
            QMessageBox.warning(self, tr("Open an SVG file"), tr("{path} could not be read: {error}",
                                                                 path=str(path), error=e.strerror or str(e)))
            return
        if self.path and str(self.path) in self.watcher.files():
            self.watcher.removePath(str(self.path))
        self.path = path
        self.saved_to = None
        self.watcher.addPath(str(path))
        # Primero el dibujo rápido de Qt; después, si lo hay, el de un programa que dibuja SVG entero
        width = max(400, int(self.svg_view.width() * self.devicePixelRatioF() * 1.5))
        self.svg_view.show_image(qt_svg(data, width))
        self.svg_title.setText(f"<b>{tr('SVG')}</b> <small>({tr('drawn by Qt, simplified')})</small>")
        self.svg_number += 1
        self.worker.draw_svg(self.svg_number, path, width)
        self.recent = [str(path)] + [r for r in self.recent if r != str(path)][: RECENT - 1]
        self.fill_recent()
        self.store_gui(recent=self.recent)
        self.setWindowTitle(self.title())
        self.convert_now()

    def reload(self):
        if self.path:
            self.load(self.path)

    def on_file_changed(self, name: str):
        # Inkscape guarda escribiendo un archivo nuevo: se vuelve a vigilar, y se lee tras una pausa
        if Path(name).exists() and name not in self.watcher.files():
            self.watcher.addPath(name)
        self.reload_timer.start()

    def dragEnterEvent(self, event):
        if any(u.toLocalFile().lower().endswith((".svg", ".svgz")) for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        for u in event.mimeData().urls():
            if u.toLocalFile().lower().endswith((".svg", ".svgz")):
                self.load(Path(u.toLocalFile()))
                return

    # ----------------------------------------------------------------- convertir y dibujar

    def convert_now(self):
        if not self.path:
            return
        try:
            options = opt.options(self.values)
        except ValueError as e:
            self.statusBar().showMessage(tr("A setting is wrong: {error}", error=str(e)), 8000)
            return
        self.statusBar().showMessage(tr("Converting…"))
        self.number = self.worker.convert(self.path, options)

    def on_converted(self, number: int, code: str, warnings: list, error: str):
        if number != self.number:
            return  # (un pedido viejo)
        if error:
            self.code, self.warnings = "", []
            self.code_view.setPlainText("")
            self.warnings_view.setPlainText(error)
            self.tikz_view.show_message(tr("The SVG could not be converted: {error}", error=error))
            self.statusBar().showMessage(tr("The SVG could not be converted: {error}", error=error))
            return
        self.code, self.warnings = code, warnings
        self.show_result()
        self.statusBar().showMessage(tr("Converted."), 3000)
        if self.auto_preview:
            self.preview_now()
        else:
            self.tikz_view.show_message(tr("Press F5 to draw the preview."))

    def show_result(self):
        self.code_view.setPlainText(self.code)
        self.warnings_view.setPlainText("\n".join(self.warnings) if self.warnings else tr("No warnings."))
        self.tabs.setTabText(1, tr("Warnings ({count})", count=len(self.warnings)))
        lines = self.code.count("\n")
        self.size_label.setText(tr("{lines} lines, {chars} characters", lines=lines, chars=len(self.code))
                                if self.code else "")

    def preview_now(self):
        if not self.code:
            return
        code = self.code
        if not code.lstrip().startswith("\\documentclass"):
            # Para dibujarlo: un documento entero (con las bibliotecas que el código pueda pedir)
            code = ("\\documentclass[tikz,border=2pt]{standalone}\n"
                    "\\usetikzlibrary{arrows.meta,bending,fadings}\n\\begin{document}\n" + code + "\\end{document}\n")
        width = max(400, int(self.tikz_view.width() * self.devicePixelRatioF() * 1.5))
        self.tikz_view.show_message(tr("Compiling with {engine}…", engine=self.engine))
        self.worker.compile(self.number, code, self.engine, width)

    def on_svg_drawn(self, number: int, image: QImage, who: str):
        if number != self.svg_number:
            return
        self.svg_view.show_image(image)
        self.svg_title.setText(f"<b>{tr('SVG')}</b> <small>({tr('drawn by {name}', name=who)})</small>")

    def on_compiled(self, number: int, image: QImage, error: str):
        if number != self.number:
            return
        if error:
            self.tikz_view.show_message(tr("LaTeX could not draw it:") + "\n\n" + error)
        else:
            self.tikz_view.show_image(image)

    # ----------------------------------------------------------------- guardar y copiar

    def copy(self):
        if self.code:
            QGuiApplication.clipboard().setText(self.code)
            self.statusBar().showMessage(tr("The code is on the clipboard."), 3000)

    def save(self):
        if self.saved_to:
            self.write(self.saved_to)
        else:
            self.save_as()

    def save_as(self):
        if not self.path:
            return
        start = str((self.saved_to or self.path.with_suffix(".tex")))
        name, _ = QFileDialog.getSaveFileName(self, tr("Save TikZ"), start, tr("LaTeX files (*.tex);;All files (*)"))
        if name:
            self.write(Path(name))

    def write(self, target: Path):
        """Converts again for TARGET (so embedded images are written beside it) and saves it."""
        from .. import convert_file

        try:
            convert_file(self.path, opt.options(self.values), output=target)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, tr("Save TikZ"), tr("{path} could not be written: {error}",
                                                          path=str(target), error=str(e)))
            return
        self.saved_to = target
        self.statusBar().showMessage(tr("Saved {path}", path=str(target)), 5000)

    # ----------------------------------------------------------------- ayuda

    def manual(self):
        lang = "es" if interface.code() == "es" else "en"
        for folder in (Path("/usr/share/doc/py-svg2tikz"), ROOT / "docs"):
            pdf = folder / f"MANUAL_{lang}.pdf"
            if pdf.is_file():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(pdf)))
                return
        webbrowser.open("https://codeberg.org/nivaca/py-svg2tikz/src/branch/main/docs")

    def about(self):
        QMessageBox.about(self, tr("About py-svg2tikz"), tr(
            "<b>py-svg2tikz {version}</b><br>SVG drawings into TikZ code for LaTeX.<br><br>"
            "Nicolas Vaughan &lt;nicolasvaughan@proton.me&gt;<br>"
            "Free software, under the GNU General Public License, version 3 or later.<br>"
            "<a href=\"https://codeberg.org/nivaca/py-svg2tikz\">codeberg.org/nivaca/py-svg2tikz</a>",
            version=__version__))

    def closeEvent(self, event):
        self.store_gui(engine=self.engine, preview=self.auto_preview, recent=self.recent)
        self.worker.close()
        super().closeEvent(event)

