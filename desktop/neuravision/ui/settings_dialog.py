from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget)

from .. import APP_NAME, APP_VERSION
from ..config import Store, app_data_dir
from . import theme


class SettingsDialog(QDialog):
    def __init__(self, store: Store, parent=None):
        super().__init__(parent)
        self.store = store
        s = store.settings
        self.setWindowTitle("Configurações")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.snap = self._folder_row(form, "Pasta das fotos", str(s.snapshots()))
        self.exp = self._folder_row(form, "Pasta das gravações", str(s.exports()))
        self.sub = QCheckBox("Usar stream extra (mais leve) no mosaico — recomendado")
        self.sub.setChecked(s.grid_substream)
        form.addRow("", self.sub)
        self.stretch = QCheckBox("Esticar imagem para preencher o quadro")
        self.stretch.setChecked(s.stretch_video)
        form.addRow("", self.stretch)
        lay.addLayout(form)
        info = QLabel(f"{APP_NAME} {APP_VERSION}\nDados e registros (logs): {app_data_dir()}")
        info.setObjectName("Muted")
        lay.addWidget(info)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Save).setText("Salvar")
        bb.button(QDialogButtonBox.StandardButton.Save).setProperty("primary", True)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _folder_row(self, form: QFormLayout, label: str, value: str) -> QLineEdit:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        le = QLineEdit(value)
        b = QPushButton(theme.icon("folder"), "")
        b.setFixedWidth(40)
        b.clicked.connect(lambda: self._pick(le))
        h.addWidget(le, 1)
        h.addWidget(b)
        form.addRow(label, w)
        return le

    def _pick(self, le: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Escolher pasta", le.text())
        if d:
            le.setText(d)

    def _save(self) -> None:
        s = self.store.settings
        s.snapshot_dir = self.snap.text().strip()
        s.export_dir = self.exp.text().strip()
        s.grid_substream = self.sub.isChecked()
        s.stretch_video = self.stretch.isChecked()
        self.store.save()
        self.accept()
