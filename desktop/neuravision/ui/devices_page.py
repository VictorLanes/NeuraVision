"""Tela 'Equipamentos': lista, cadastro e teste de conexão."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..config import MODE_LABELS
from . import theme
from .state import AppState

SHORT_MODE = {"local": "Rede local", "publico": "IP público", "ddns": "DDNS"}


class DevicesPage(QWidget):
    request_add = Signal()
    request_edit = Signal(str)
    request_remove = Signal(str)
    request_open_live = Signal(str)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        panel = QFrame()
        panel.setObjectName("Panel")
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(14, 14, 14, 14)

        head = QHBoxLayout()
        t = QLabel("Equipamentos cadastrados")
        t.setObjectName("Title")
        head.addWidget(t)
        head.addStretch(1)
        add = QPushButton(theme.icon("plus", "#04202C"), "Adicionar")
        add.setProperty("primary", True)
        add.clicked.connect(self.request_add)
        self.edit_btn = QPushButton(theme.icon("edit"), "Editar / testar")
        self.edit_btn.clicked.connect(lambda: self._with_sel(self.request_edit.emit))
        self.live_btn = QPushButton(theme.icon("live"), "Ver ao vivo")
        self.live_btn.clicked.connect(lambda: self._with_sel(self.request_open_live.emit))
        self.rm_btn = QPushButton(theme.icon("trash", theme.ERR), "Remover")
        self.rm_btn.setProperty("danger", True)
        self.rm_btn.clicked.connect(lambda: self._with_sel(self.request_remove.emit))
        for b in (self.live_btn, self.edit_btn, self.rm_btn, add):
            head.addWidget(b)
        pl.addLayout(head)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Nome", "Conexão", "Endereço", "RTSP", "HTTP", "Canais", "Modelo"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(lambda *_: self._with_sel(self.request_edit.emit))
        self.table.itemSelectionChanged.connect(self._sel_changed)
        pl.addWidget(self.table, 1)

        self.empty = QLabel(
            "Nenhum equipamento ainda. Clique em <b>Adicionar</b> e informe o IP (ou DDNS), "
            "portas, usuário e senha do DVR/NVR Intelbras.")
        self.empty.setObjectName("Hint")
        self.empty.setWordWrap(True)
        pl.addWidget(self.empty)

        guide = QLabel(
            "<b>Portas que o NeuraVision usa</b><br>"
            "• <b>RTSP 554/TCP</b> — vídeo ao vivo e reprodução das gravações<br>"
            "• <b>HTTP 80/TCP</b> — busca de gravações em borda, nomes das câmeras e download<br>"
            "Para acesso pela internet, libere essas portas no roteador do local "
            "(redirecionamento para o IP interno do DVR). Com IP dinâmico, use o DDNS do DVR.")
        guide.setObjectName("Hint")
        guide.setWordWrap(True)
        guide.setTextFormat(Qt.TextFormat.RichText)
        pl.addWidget(guide)
        root.addWidget(panel)

        state.devices_changed.connect(self.reload)
        self.reload()

    def reload(self) -> None:
        devs = self.state.store.devices
        self.table.setRowCount(len(devs))
        for i, d in enumerate(devs):
            vals = [d.name, SHORT_MODE.get(d.mode, d.mode), d.host, str(d.rtsp_port),
                    f"{d.http_port}{' (HTTPS)' if d.https else ''}", str(d.channels),
                    d.model or "—"]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j == 0:
                    it.setIcon(theme.icon("dvr", theme.ACCENT))
                    it.setData(Qt.ItemDataRole.UserRole, d.id)
                if j == 1:
                    it.setToolTip(MODE_LABELS.get(d.mode, ""))
                self.table.setItem(i, j, it)
        self.empty.setVisible(not devs)
        self._sel_changed()

    def _selected_id(self) -> str | None:
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _with_sel(self, fn) -> None:
        dev_id = self._selected_id()
        if dev_id:
            fn(dev_id)

    def _sel_changed(self) -> None:
        on = self._selected_id() is not None and bool(self.table.selectedItems())
        for b in (self.edit_btn, self.rm_btn, self.live_btn):
            b.setEnabled(on)
