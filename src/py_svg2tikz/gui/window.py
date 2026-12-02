"""La ventana de py-svg2tikz: los ajustes a la izquierda; a la derecha, el SVG y el TikZ dibujados lado a lado, y
debajo el código y los avisos.

Cada cambio de un ajuste vuelve a convertir (tras una pausa breve) y, si la vista previa está encendida, a
compilar con LaTeX. El SVG abierto se vigila: si otro programa lo guarda (Inkscape, por ejemplo), se vuelve a leer.
Los ajustes pueden guardarse como los de siempre, en el archivo de configuración que también lee la línea de
comandos. Las vistas se acercan con la rueda y se arrastran; un clic en el SVG elige el elemento que se convierte
(--id). El código se puede editar, y la vista previa sigue lo editado. Una carpeta entera se convierte de una vez.
"""

from __future__ import annotations

import webbrowser
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QDesktopServices, QFontDatabase, QGuiApplication, QIcon, QImage,
                           QKeySequence, QPainter, QPen, QPixmap)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGraphicsScene,
                               QGraphicsView, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton, QScrollArea, QSizePolicy,
                               QSpinBox, QSplitter, QStackedWidget, QTabWidget, QToolBar, QToolButton, QVBoxLayout,
                               QWidget)

from .. import __version__, interface, settings
from ..interface import N_, tr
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


class ImageView(QGraphicsView):
    """A drawing (the SVG, or the TikZ as LaTeX draws it), or a message. The wheel zooms in and out around the
    pointer, a drag moves the drawing, a double click fits it again; a click (without dragging) gives the point,
    as parts of the width and the height, by clicked."""

    clicked = Signal(float, float)
    wants = Signal(int)  # el ancho, en píxeles de la pantalla, con el que el dibujo se vería nítido

    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.setMinimumSize(160, 120)
        # (la imagen no debe agrandar su panel: el panel manda, la imagen se ajusta)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QBrush(Qt.GlobalColor.white))
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.pixmap = self.scene().addPixmap(QPixmap())
        # (sin esto, la imagen se agranda o se achica sin suavizar: se ve pixelada)
        self.pixmap.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.base = QSize()  # el tamaño del dibujo en la escena (el de su primera imagen)
        # Tras acercar o agrandar, una pausa y se pide el dibujo más grande
        self.sharpen = QTimer(self, singleShot=True, interval=300, timeout=self.ask_sharper)
        pen = QPen(QColor("#e53935"), 2)
        pen.setCosmetic(True)
        self.mark = self.scene().addRect(QRectF(), pen)
        self.mark.setVisible(False)
        self.note = QLabel(self)
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setWordWrap(True)
        self.note.setStyleSheet("background: white; color: #555;")
        self.fitted = True  # (ajustada a la vista, hasta que se acerque o se aleje)
        self.press = None

    def text(self) -> str:
        return self.note.text() if self.note.isVisible() or self.image.isNull() else ""

    def show_image(self, image: QImage, same: bool = False):
        """IMAGE in place of the drawing; SAME: it is the same drawing, only sharper (the zoom stays)."""
        if not same or self.base.isEmpty() or self.image.isNull():
            self.base = image.size()
        self.image = image
        self.note.hide()
        self.pixmap.setPixmap(QPixmap.fromImage(image))
        # (en la escena, el dibujo mide siempre lo mismo, sea cual sea la resolución de la imagen)
        self.pixmap.setScale(self.base.width() / max(1, image.width()))
        self.scene().setSceneRect(QRectF(0, 0, self.base.width(), self.base.height()))
        if self.fitted:
            self.fit()
        self.sharpen.start()

    def needed_width(self) -> int:
        """How many pixels wide the drawing is on the screen, as it is shown now."""
        return round(self.base.width() * self.transform().m11() * self.devicePixelRatioF())

    def ask_sharper(self):
        if self.image.isNull():
            return
        need = self.needed_width()
        # (solo si la imagen se queda corta, y sin pasar de un tamaño razonable)
        if need > self.image.width() * 1.1 and self.image.width() < 8000:
            self.wants.emit(min(8000, need))

    def show_message(self, text: str):
        self.image = QImage()
        self.pixmap.setPixmap(QPixmap())
        self.mark.setVisible(False)
        self.note.setText(text)
        self.note.setGeometry(self.rect())
        self.note.show()

    def set_mark(self, box):
        """A frame around BOX (x0, y0, x1, y1, parts of the drawing), or none."""
        if box is None or self.image.isNull():
            self.mark.setVisible(False)
            return
        w, h = self.base.width(), self.base.height()
        self.mark.setRect(QRectF(box[0] * w, box[1] * h, (box[2] - box[0]) * w, (box[3] - box[1]) * h))
        self.mark.setVisible(True)

    def fit(self):
        self.fitted = True
        if not self.image.isNull():
            self.fitInView(self.scene().sceneRect().adjusted(-8, -8, 8, 8), Qt.AspectRatioMode.KeepAspectRatio)
            self.sharpen.start()

    def zoom(self, factor: float):
        self.fitted = False
        self.scale(factor, factor)
        self.sharpen.start()

    def wheelEvent(self, event):
        if self.image.isNull():
            return
        self.zoom(1.2 ** (event.angleDelta().y() / 120))

    def mouseDoubleClickEvent(self, event):
        self.fit()

    def mousePressEvent(self, event):
        self.press = event.position()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.press is None or self.image.isNull():
            return
        moved = (event.position() - self.press).manhattanLength()
        self.press = None
        if moved < 4 and event.button() == Qt.MouseButton.LeftButton:
            p = self.mapToScene(event.position().toPoint())
            self.clicked.emit(p.x() / self.base.width(), p.y() / self.base.height())

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom(1.25)
        elif key == Qt.Key.Key_Minus:
            self.zoom(0.8)
        elif key == Qt.Key.Key_0:
            self.fit()
        else:
            super().keyPressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.note.setGeometry(self.rect())
        if self.fitted:
            self.fit()


# Las dos direcciones de la conversión, con su nombre en la barra
MODES = {"svg2tikz": N_("SVG → TikZ"), "tikz2svg": N_("TikZ → SVG")}


class Section(QWidget):
    """A group of settings that opens and closes with a click on its title."""

    toggled = Signal(bool)

    def __init__(self, title: str, opened: bool = True):
        super().__init__()
        # (su alto, el que necesita: cerrada no deja un hueco)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.head = QToolButton()
        self.head.setText(title)
        self.head.setCheckable(True)
        self.head.setChecked(opened)
        self.head.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.head.setAutoRaise(True)
        self.head.setStyleSheet("QToolButton { font-weight: bold; border: none; }")
        self.head.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.head.toggled.connect(self.set_open)
        lay.addWidget(self.head)
        # (el cuerpo, con un marco como el de un QGroupBox)
        self.body = QGroupBox()
        lay.addWidget(self.body)
        self.set_open(opened, emit=False)

    def is_open(self) -> bool:
        return self.head.isChecked()

    def set_open(self, opened: bool, emit: bool = True):
        self.head.setArrowType(Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow)
        if self.head.isChecked() != opened:
            self.head.setChecked(opened)
            return  # (toggled vuelve a llamar aquí)
        self.body.setVisible(opened)
        # (el panel vuelve a medirse ya, sin el cuerpo cerrado)
        self.layout().invalidate()
        self.updateGeometry()
        if emit:
            self.toggled.emit(opened)


class Window(QMainWindow):
    def __init__(self, path: str | None = None):
        super().__init__()
        self.setWindowIcon(QIcon(str(ICON)))
        self.setAcceptDrops(True)
        self.path: Path | None = None
        self.saved_to: Path | None = None
        self.code = ""  # el código convertido
        self.edited = False  # si el código de la vista se editó a mano
        self.filling = False  # (mientras la ventana pone el código: no es una edición)
        self.warnings: list[str] = []
        self.number = 0  # el último pedido de conversión
        self.shown_number = -1  # el pedido cuyo dibujo de LaTeX se ve
        # Los últimos dibujos (el del SVG, con quién lo dibujó, y el de LaTeX), para ponerlos de nuevo si la
        # ventana se rehace
        self.svg_shown: tuple[QImage, str] = (QImage(), "")
        self.tikz_shown = QImage()
        config = settings.read()
        self.values = opt.from_config(config)
        # Lo que dio los valores puestos: None (los propios guardados), "" (los habituales) o un conjunto
        self.preset: str | None = None
        g = config.get("gui", {}) if isinstance(config.get("gui"), dict) else {}
        self.engine = g.get("engine") if g.get("engine") in opt.ENGINES else "lualatex"
        self.auto_preview = bool(g.get("preview", True))
        self.recent = [r for r in g.get("recent", []) if isinstance(r, str)][:RECENT]
        # Las secciones de ajustes cerradas (por su título en inglés); la primera vez, todas
        closed = g.get("closed", list(opt.CLOSED))
        self.closed = {c for c in closed if isinstance(c, str)} if isinstance(closed, list) else set(opt.CLOSED)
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
        self.edit_timer = QTimer(self, singleShot=True, interval=700, timeout=self.preview_now)
        self.worker.signals.progress.connect(self.on_batch_progress)
        self.worker.signals.batch_done.connect(self.on_batch_done)
        self.batch_dialog: QProgressDialog | None = None
        # La dirección de la conversión: svg2tikz o tikz2svg (la última usada; un archivo de LaTeX la decide)
        self.mode = g.get("mode") if g.get("mode") in MODES else "svg2tikz"
        latex = bool(path) and str(path).lower().endswith((".tex", ".tikz"))
        if latex:
            self.mode = "tikz2svg"
        self.reverse = None
        self.build()
        self.resize(1280, 820)
        if latex:
            self.reverse.load(Path(path))
        elif path:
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
        # Primero, la dirección: cambiarla cambia lo que la ventana muestra, no abre otra
        self.mode_box = QComboBox()
        for mode, text in MODES.items():
            self.mode_box.addItem(tr(text), mode)
        self.mode_box.setToolTip(tr("Which way to convert (Ctrl+T switches)"))
        self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(self.mode)))
        self.mode_box.currentIndexChanged.connect(lambda _i: self.set_mode(self.mode_box.currentData()))
        tools.addWidget(self.mode_box)
        # (lo que vale solo de SVG a TikZ: se esconde en la otra dirección, que tiene su propia barra; Abrir, en el
        # menú, sirve a las dos)
        self.svg_tools = [tools.addSeparator()]
        open_tool = QAction(self.a_open.icon(), self.a_open.text(), self)
        open_tool.triggered.connect(self.ask_open)
        tools.addAction(open_tool)
        self.svg_tools.append(open_tool)
        for a in (self.a_reload, self.a_save, self.a_copy, self.a_preview):
            tools.addAction(a)
            self.svg_tools.append(a)
        self.svg_tools.append(tools.addSeparator())
        self.svg_tools.append(tools.addWidget(QLabel(tr("LaTeX:") + " ")))
        self.engine_box = QComboBox()
        self.engine_box.addItems(opt.ENGINES)
        self.engine_box.setCurrentText(self.engine)
        self.engine_box.currentTextChanged.connect(self.set_engine)
        self.svg_tools.append(tools.addWidget(self.engine_box))
        self.auto_box = QCheckBox(tr("Preview as I change"))
        self.auto_box.setChecked(self.auto_preview)
        self.auto_box.toggled.connect(self.set_auto)
        self.svg_tools.append(tools.addWidget(self.auto_box))

        # Izquierda: los ajustes; derecha: las dos vistas, y debajo el código y los avisos
        self.panel = self.make_panel()
        scroll = QScrollArea()
        scroll.setWidget(self.panel)
        scroll.setWidgetResizable(True)
        # Sin barra horizontal: el panel se acomoda al ancho, nunca queda tapado a la derecha; y no puede ser más
        # estrecho que lo que necesita (más la barra vertical)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        bar = scroll.verticalScrollBar().sizeHint().width()
        scroll.setMinimumWidth(self.panel.minimumSizeHint().width() + bar + 2 * scroll.frameWidth())
        self.svg_view = ImageView()
        self.svg_view.setToolTip(tr("Click an element to convert only it; the wheel zooms, a drag moves, a "
                                    "double click fits"))
        self.svg_view.clicked.connect(self.pick)
        self.svg_view.wants.connect(self.sharper_svg)
        self.tikz_view = ImageView()
        self.tikz_view.setToolTip(tr("The wheel zooms, a drag moves, a double click fits"))
        self.tikz_view.wants.connect(self.sharper_tikz)
        views = QSplitter(Qt.Orientation.Horizontal)
        self.svg_title = QLabel()
        views.addWidget(self.boxed(self.svg_title, self.svg_view))
        views.addWidget(self.boxed(QLabel(f"<b>{tr('TikZ, drawn by LaTeX')}</b>"), self.tikz_view))
        views.setSizes([1, 1])
        self.svg_title.setText(f"<b>{tr('SVG')}</b>")
        self.code_view = QPlainTextEdit()
        self.code_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.code_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.code_view.textChanged.connect(self.on_code_edited)
        self.warnings_view = QPlainTextEdit(readOnly=True)
        self.tabs = QTabWidget()
        code_box = QWidget()
        code_lay = QVBoxLayout(code_box)
        code_lay.setContentsMargins(0, 0, 0, 0)
        code_lay.addWidget(self.code_view, 1)
        edit_row = QHBoxLayout()
        self.edited_label = QLabel()
        edit_row.addWidget(self.edited_label, 1)
        self.revert_button = QPushButton(tr("Back to the converted code"))
        self.revert_button.clicked.connect(self.revert_code)
        edit_row.addWidget(self.revert_button)
        code_lay.addLayout(edit_row)
        self.tabs.addTab(code_box, tr("TikZ code"))
        self.tabs.addTab(self.warnings_view, tr("Warnings"))
        right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(views)
        right.addWidget(self.tabs)
        right.setSizes([480, 320])
        main = QSplitter(Qt.Orientation.Horizontal)
        main.addWidget(scroll)
        main.addWidget(right)
        main.setSizes([max(360, scroll.minimumWidth()), 920])
        main.setCollapsible(0, False)
        main.setCollapsible(1, False)
        # Las dos direcciones, una sobre otra: se ve la elegida. El panel de TikZ a SVG, rehecho, conserva lo que
        # tenía (el archivo, el código, los ajustes)
        from .reverse import ReversePage

        state = {}
        if self.reverse is not None:
            state = {"path": self.reverse.path, "text": self.reverse.editor.toPlainText(),
                     "options": self.reverse.read()}
            self.reverse.close_down()
        self.reverse = ReversePage(**state)
        self.reverse.title_changed.connect(lambda _name: self.setWindowTitle(self.title()))
        self.stack = QStackedWidget()
        self.stack.addWidget(main)
        self.stack.addWidget(self.reverse)
        self.setCentralWidget(self.stack)
        # (la etiqueta del tamaño, una sola aunque la ventana se rehaga)
        if getattr(self, "size_label", None) is not None:
            self.statusBar().removeWidget(self.size_label)
            self.size_label.deleteLater()
        self.size_label = QLabel()
        self.statusBar().addPermanentWidget(self.size_label)
        self.set_mode(self.mode, store=False)
        self.show_result()
        if not self.path:
            self.tikz_view.show_message(tr("Open an SVG file (File > Open, or drop it here)."))
        # Rehecha la ventana (otro conjunto de ajustes, otra lengua), las vistas son nuevas: vuelven sus dibujos
        if self.path and not self.svg_shown[0].isNull():
            self.svg_view.show_image(self.svg_shown[0])
            who = self.svg_shown[1]
            self.svg_title.setText(f"<b>{tr('SVG')}</b> <small>(" + (tr("drawn by {name}", name=who) if who else
                                   tr("drawn by Qt, simplified")) + ")</small>")
        if self.path and not self.tikz_shown.isNull():
            self.tikz_view.show_image(self.tikz_shown)

    @staticmethod
    def boxed(label: QLabel, widget: QWidget) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.addWidget(label)
        lay.addWidget(widget, 1)
        return box

    def title(self) -> str:
        if self.mode == "tikz2svg" and self.reverse is not None:
            return f"{self.reverse.file_title()} — " + tr("TikZ to SVG") + " — py-svg2tikz"
        name = self.path.name if self.path else tr("no file")
        return f"{name} — py-svg2tikz"

    def set_mode(self, mode: str, store: bool = True):
        """Shows the side of MODE (svg2tikz or tikz2svg) in the same window: its panels, its tools, its menus."""
        if mode not in MODES:
            return
        self.mode = mode
        svg = mode == "svg2tikz"
        self.stack.setCurrentIndex(0 if svg else 1)
        for a in self.svg_tools:
            a.setVisible(svg)
        self.size_label.setVisible(svg)
        # (las órdenes de la otra dirección, en gris en los menús)
        for a in (self.a_reload, self.a_save, self.a_save_as, self.a_folder, self.a_copy, self.a_preview,
                  self.a_whole, self.a_fit, self.a_defaults, self.a_forget, self.a_reset, self.a_save_preset):
            a.setEnabled(svg)
        self.a_delete_preset.setEnabled(svg and self.user_preset())
        self.presets_menu.setEnabled(svg and bool(settings.presets()))
        self.a_reverse.setChecked(not svg)
        if self.mode_box.currentData() != mode:
            self.mode_box.blockSignals(True)
            self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(mode)))
            self.mode_box.blockSignals(False)
        self.setWindowTitle(self.title())
        if store:
            self.store_gui(mode=mode)

    def switch_mode(self):
        self.set_mode("tikz2svg" if self.mode == "svg2tikz" else "svg2tikz")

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
        self.a_folder = act(tr("Convert a folder…"), self.convert_folder, None, "folder")
        self.a_reverse = act(tr("TikZ to SVG"), self.switch_mode, "Ctrl+T", "document-import")
        self.a_reverse.setCheckable(True)
        self.a_whole = act(tr("Convert the whole drawing"), self.whole_drawing, "Esc")
        self.a_fit = act(tr("Fit the drawings"), self.fit_views, "Ctrl+0", "zoom-fit-best")
        self.a_copy = act(tr("Copy the code"), self.copy, "Ctrl+Shift+C", "edit-copy")
        self.a_preview = act(tr("Draw the preview"), self.preview_now, "F5", "view-preview")
        self.a_quit = act(tr("Quit"), self.close, QKeySequence.StandardKey.Quit, "application-exit")
        self.a_defaults = act(tr("Save as my defaults"), self.save_defaults)
        self.a_forget = act(tr("Forget my saved defaults"), self.forget_defaults)
        self.a_reset = act(tr("Back to the usual values"), self.reset)
        self.a_programs = act(tr("Programs…"), self.edit_programs, None, "preferences-system")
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
        m.addAction(self.a_folder)
        m.addAction(self.a_reverse)
        m.addSeparator()
        m.addAction(self.a_quit)
        m = self.menuBar().addMenu(tr("&Edit"))
        m.addAction(self.a_copy)
        m.addAction(self.a_preview)
        m.addAction(self.a_whole)
        m.addAction(self.a_fit)
        m = self.menuBar().addMenu(tr("&Settings"))
        m.addAction(self.a_defaults)
        m.addAction(self.a_forget)
        m.addAction(self.a_reset)
        m.addSeparator()
        presets = self.presets_menu = m.addMenu(tr("Use a preset"))
        for name in settings.presets():
            a = presets.addAction(name)
            a.triggered.connect(lambda _=False, n=name: self.use_preset(n))
        presets.setEnabled(bool(settings.presets()))
        m.addAction(self.a_save_preset)
        m.addAction(self.a_delete_preset)
        self.a_delete_preset.setEnabled(self.user_preset())
        m.addSeparator()
        m.addAction(self.a_programs)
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
        self.preset_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.preset_box.setMinimumContentsLength(12)
        self.preset_box.addItem(tr("(my saved defaults)"), None)
        self.preset_box.addItem(tr("(the usual values)"), "")
        for name, (path, builtin) in settings.presets().items():
            self.preset_box.addItem(name if not builtin else f"{name} ({tr('built in')})", name)
            self.preset_box.setItemData(self.preset_box.count() - 1, settings.preset_description(path),
                                        Qt.ItemDataRole.ToolTipRole)
        self.preset_box.setCurrentIndex(max(0, self.preset_box.findData(self.preset)))
        self.preset_box.activated.connect(lambda i: self.use_preset(self.preset_box.itemData(i)))
        row.addWidget(self.preset_box, 1)
        lay.addLayout(row)
        # (los botones, en una fila aparte: junto a la lista no cabían en un panel estrecho)
        row = QHBoxLayout()
        row.addStretch(1)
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
        self.sections: dict[str, Section] = {}
        for title, group in opt.GROUPS:
            section = Section(tr(title), title not in self.closed)
            section.toggled.connect(lambda on, t=title: self.section_toggled(t, on))
            self.sections[title] = section
            box = section.body
            form = QFormLayout(box)
            # (sin WrapLongRows: la altura que depende del ancho hacía que el área de desplazamiento midiera mal el
            # panel, y el sobrante quedaba como huecos entre las secciones; el panel ya no baja de su ancho mínimo)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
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
            lay.addWidget(section)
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
            # (una lista larga no ensancha el panel)
            w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            w.setMinimumContentsLength(8)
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

    def section_toggled(self, title: str, opened: bool):
        """A section opened or closed: kept for the next time."""
        if opened:
            self.closed.discard(title)
        else:
            self.closed.add(title)
        self.store_gui(closed=sorted(self.closed))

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

    def edit_programs(self):
        """Settings > Programs: where each outside program is."""
        from .programs_dialog import ProgramsDialog

        dialog = ProgramsDialog(self)
        if dialog.exec():
            self.statusBar().showMessage(tr("The programs are saved."), 4000)
            # (con LaTeX o Inkscape ahora a mano: los dos dibujos otra vez)
            self.reload()
            self.preview_now()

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
        if self.mode == "tikz2svg":
            self.reverse.ask_open()
            return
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
        # Primero el dibujo rápido de Qt; después, si lo hay, el de un programa que dibuja SVG entero (al doble
        # de los píxeles de la pantalla: nítido aunque se agrande la vista o se acerque un poco)
        width = self.view_pixels(self.svg_view)
        first = qt_svg(data, width)
        self.svg_shown = (first, "")
        self.svg_view.show_image(first)
        self.svg_title.setText(f"<b>{tr('SVG')}</b> <small>({tr('drawn by Qt, simplified')})</small>")
        self.svg_number += 1
        self.worker.draw_svg(self.svg_number, path, width)
        if self.values.get("id") and path != getattr(self, "loaded", None):
            # (otro archivo: el elemento elegido era del anterior)
            self.set_value("id", "")
        self.loaded = path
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
        if any(u.toLocalFile().lower().endswith((".svg", ".svgz", ".tex", ".tikz")) for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        for u in event.mimeData().urls():
            name = u.toLocalFile()
            if name.lower().endswith((".svg", ".svgz")):
                self.load(Path(name))
                return
            if name.lower().endswith((".tex", ".tikz")):
                # (un archivo de LaTeX: la ventana pasa a la otra dirección y lo abre)
                self.set_mode("tikz2svg")
                self.reverse.load(Path(name))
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
        self.filling = True
        try:
            self.code_view.setPlainText(self.code)
        finally:
            self.filling = False
        self.edited = False
        self.show_edited()
        self.warnings_view.setPlainText("\n".join(self.warnings) if self.warnings else tr("No warnings."))
        self.tabs.setTabText(1, tr("Warnings ({count})", count=len(self.warnings)))
        lines = self.code.count("\n")
        self.size_label.setText(tr("{lines} lines, {chars} characters", lines=lines, chars=len(self.code))
                                if self.code else "")

    def current_code(self) -> str:
        """The code as it is shown: the converted one, or the one edited by hand."""
        return self.code_view.toPlainText() if self.edited else self.code

    def preview_now(self):
        code = self.current_code()
        if not code.strip():
            return
        if not code.lstrip().startswith("\\documentclass"):
            # Para dibujarlo: un documento entero, con las bibliotecas que el código pueda pedir, y \only de Beamer
            # (las capas con --overlays) que muestra todo
            code = ("\\documentclass[tikz,border=2pt]{standalone}\n"
                    "\\usetikzlibrary{arrows.meta,bending,fadings,patterns.meta,decorations.text}\n"
                    "\\providecommand\\only{}\\def\\only<#1>#2{#2}\n"
                    "\\begin{document}\n" + code + "\\end{document}\n")
        width = self.view_pixels(self.tikz_view)
        self.tikz_view.show_message(tr("Compiling with {engine}…", engine=self.engine))
        self.worker.compile(self.number, code, self.engine, width)

    def view_pixels(self, view: ImageView) -> int:
        """The width to draw a preview at: twice the view's width in pixels of the screen."""
        return max(800, min(8000, int(view.width() * view.devicePixelRatioF() * 2)))

    def sharper_svg(self, width: int):
        if self.path:
            self.worker.draw_svg(self.svg_number, self.path, width)

    def sharper_tikz(self, width: int):
        self.worker.redraw(self.number, width)

    def on_svg_drawn(self, number: int, image: QImage, who: str):
        if number != self.svg_number:
            return
        # (el mismo SVG: el de Qt primero y luego el de Inkscape, o uno más nítido; la vista no se mueve)
        self.svg_shown = (image, who)
        self.svg_view.show_image(image, same=True)
        self.svg_title.setText(f"<b>{tr('SVG')}</b> <small>({tr('drawn by {name}', name=who)})</small>")

    def on_compiled(self, number: int, image: QImage, error: str):
        if number != self.number:
            return
        if error:
            self.tikz_view.show_message(tr("LaTeX could not draw it:") + "\n\n" + error)
        else:
            # (el mismo pedido otra vez: solo más nítido, sin mover la vista)
            self.tikz_shown = image
            self.tikz_view.show_image(image, same=number == self.shown_number)
            self.shown_number = number

    # ----------------------------------------------------------------- guardar y copiar

    def copy(self):
        if self.current_code():
            QGuiApplication.clipboard().setText(self.current_code())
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
            if self.edited:
                # (lo editado, en lugar de lo convertido; las imágenes que escribió la conversión quedan)
                target.write_text(self.code_view.toPlainText(), encoding="utf-8")
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, tr("Save TikZ"), tr("{path} could not be written: {error}",
                                                          path=str(target), error=str(e)))
            return
        self.saved_to = target
        self.statusBar().showMessage(tr("Saved {path}", path=str(target)), 5000)

    # ----------------------------------------------------------------- el código, editado

    def on_code_edited(self):
        if self.filling or self.code_view.toPlainText() == self.code:
            if not self.filling and self.edited:
                self.edited = False
                self.show_edited()
            return
        self.edited = True
        self.show_edited()
        if self.auto_preview:
            self.edit_timer.start()

    def show_edited(self):
        self.edited_label.setText(tr("Edited by hand: the preview shows your code; a new conversion replaces it.")
                                  if self.edited else "")
        self.revert_button.setEnabled(self.edited)

    def revert_code(self):
        self.show_result()
        if self.auto_preview:
            self.preview_now()

    # ----------------------------------------------------------------- elegir un elemento

    def set_value(self, key: str, value):
        """Sets a setting and its control (without converting)."""
        self.values[key] = value
        w = self.controls.get(key)
        if isinstance(w, QLineEdit):
            w.setText(str(value))

    def pick(self, fx: float, fy: float):
        """A click on the SVG: the element there is converted alone (--id), framed in red."""
        if not self.path:
            return
        from ..document import SVGError, read_file
        from ..pick import pick

        try:
            found = pick(read_file(self.path), fx, fy)
        except (OSError, SVGError, ValueError):
            found = None
        if found is None:
            self.statusBar().showMessage(tr("Nothing with an id there: the whole drawing is converted."), 5000)
            self.whole_drawing()
            return
        ident, box = found
        self.svg_view.set_mark(box)
        self.set_value("id", ident)
        self.statusBar().showMessage(tr("Converting only #{id} (Esc: the whole drawing).", id=ident), 8000)
        self.timer.start()

    def whole_drawing(self):
        self.svg_view.set_mark(None)
        if self.values.get("id"):
            self.set_value("id", "")
            self.timer.start()

    def fit_views(self):
        self.svg_view.fit()
        self.tikz_view.fit()

    # ----------------------------------------------------------------- una carpeta entera

    def convert_folder(self):
        start = str(self.path.parent) if self.path else str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, tr("Convert a folder"), start)
        if not folder:
            return
        files = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in (".svg", ".svgz") and p.is_file())
        if not files:
            QMessageBox.information(self, tr("Convert a folder"), tr("There are no SVG files in {path}.",
                                                                      path=folder))
            return
        try:
            values = dict(self.values, id="")
            options = opt.options(values)
        except ValueError as e:
            QMessageBox.warning(self, tr("Convert a folder"), tr("A setting is wrong: {error}", error=str(e)))
            return
        existing = [p for p in files if p.with_suffix(".tex").exists()]
        if existing:
            answer = QMessageBox.question(self, tr("Convert a folder"), tr(
                "{count} of the {total} files already have a .tex beside them. Replace them?",
                count=len(existing), total=len(files)))
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.batch_dialog = QProgressDialog(tr("Converting {total} files…", total=len(files)), tr("Stop"), 0,
                                            len(files), self)
        self.batch_dialog.setWindowTitle(tr("Convert a folder"))
        self.batch_dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self.batch_dialog.canceled.connect(self.worker.stop_batch)
        self.batch_dialog.show()
        self.worker.convert_batch(files, options)

    def on_batch_progress(self, done: int, total: int, name: str):
        if self.batch_dialog is not None:
            self.batch_dialog.setValue(done)
            self.batch_dialog.setLabelText(tr("Converting {name} ({done} of {total})…", name=name,
                                              done=done + 1, total=total))

    def on_batch_done(self, results: list):
        if self.batch_dialog is not None:
            self.batch_dialog.close()
            self.batch_dialog = None
        good = [r for r in results if not r[2]]
        bad = [r for r in results if r[2]]
        warned = sum(1 for r in good if r[1])
        text = tr("Converted {good} of {total} files; {warned} with warnings.", good=len(good),
                  total=len(results), warned=warned)
        if bad:
            text += "\n\n" + tr("Not converted:") + "\n" + "\n".join(f"{n}: {e}" for n, _w, e in bad)
        QMessageBox.information(self, tr("Convert a folder"), text)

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
        self.store_gui(engine=self.engine, preview=self.auto_preview, recent=self.recent, mode=self.mode)
        self.worker.close()
        if self.reverse is not None:
            self.reverse.close_down()
        super().closeEvent(event)

