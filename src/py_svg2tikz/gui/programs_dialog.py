"""Ajustes > Programas: dónde está cada programa de fuera (LaTeX, rsvg-convert, Inkscape, pdftoppm, fc-match).

Cada fila muestra en gris dónde se halló el programa (en el PATH, completado por searchpath.py) o que no se halló; un
campo vacío usa ese, y una ruta, la escrita. «Buscar otra vez» pregunta de nuevo a los intérpretes de órdenes por su
PATH. Lo elegido va a la tabla [programs] del archivo de configuración, que también lee la línea de comandos.
"""

from __future__ import annotations

import os

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout)

from .. import programs, searchpath
from ..interface import tr


class ProgramsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Programs"))
        self.setMinimumWidth(640)
        lay = QVBoxLayout(self)
        intro = QLabel(tr("The outside programs py-svg2tikz uses. Leave a field empty to use the one found (shown "
                          "in grey), or choose another."))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        given = programs.chosen()
        self.edits: dict[str, QLineEdit] = {}
        for ident, (name, _names, use) in programs.PROGRAMS.items():
            edit = QLineEdit(given.get(ident, ""))
            edit.setToolTip(tr(use))
            edit.setClearButtonEnabled(True)
            choose = QPushButton(tr("Choose…"))
            choose.clicked.connect(lambda _=False, e=edit, n=name: self.choose(e, n))
            row = QHBoxLayout()
            row.addWidget(edit, 1)
            row.addWidget(choose)
            form.addRow(f"{name}:", row)
            self.edits[ident] = edit
        lay.addLayout(form)
        again = QPushButton(tr("Look again"))
        again.setToolTip(tr("Ask the shells (fish, zsh, bash) for their PATH again, and look in the usual "
                            "folders of TeX Live"))
        again.clicked.connect(self.look_again)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.addButton(again, QDialogButtonBox.ButtonRole.ResetRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.show_found()

    def show_found(self):
        """Each field's grey text: where the program was found, or that it wasn't."""
        for ident, edit in self.edits.items():
            edit.setPlaceholderText(programs.found(ident) or tr("not found"))

    def look_again(self):
        searchpath.add(searchpath.known())
        added = searchpath.refresh()
        self.show_found()
        QMessageBox.information(self, tr("Programs"), tr("Folders added to the search: {folders}",
                                                         folders=", ".join(added)) if added else
                                tr("No new folders: the search already had them all."))

    def choose(self, edit: QLineEdit, name: str):
        start = edit.text() or edit.placeholderText()
        path, _ = QFileDialog.getOpenFileName(self, tr("Where {name} is", name=name),
                                              start if os.path.sep in start else os.path.expanduser("~"))
        if path:
            edit.setText(path)

    def accept(self):
        values = {k: e.text() for k, e in self.edits.items()}
        # (una ruta escrita que no lleva a un programa: se avisa antes de guardarla)
        wrong = [programs.PROGRAMS[k][0] for k, v in values.items()
                 if v.strip() and not (programs._runs(os.path.expanduser(v.strip())) or __import__("shutil").which(v))]
        if wrong:
            answer = QMessageBox.question(self, tr("Programs"), tr(
                "There is no program at the path given for {names}. Save it anyway?", names=", ".join(wrong)))
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            programs.save(values)
        except OSError as e:
            QMessageBox.warning(self, tr("Programs"), str(e))
            return
        super().accept()
