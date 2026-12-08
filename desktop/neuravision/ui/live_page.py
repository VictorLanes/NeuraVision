"""Tela 'Ao vivo': árvore de equipamentos + mosaico de câmeras via RTSP."""
from __future__ import annotations

from PySide6.QtCore import QMimeData, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QDrag
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QSplitter, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ..intelbras import MAIN_STREAM, SUB_STREAM, live_url
from . import theme
from .state import AppState
from .video_widgets import CHANNEL_MIME, VideoGrid, VideoTile

ROLE_DEV = Qt.ItemDataRole.UserRole
ROLE_CH = Qt.ItemDataRole.UserRole + 1


class DeviceTree(QTreeWidget):
    open_channel = Signal(str, int)
    open_device = Signal(str)
    edit_device = Signal(str)
    remove_device = Signal(str)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.setHeaderHidden(True)
        self.setIndentation(16)
        self.setDragEnabled(True)
        self.setIconSize(theme.icon("dvr").actualSize(self.iconSize()))
        self.itemDoubleClicked.connect(self._dbl)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.filter_text = ""

    def reload(self) -> None:
        expanded = {self.topLevelItem(i).data(0, ROLE_DEV)
                    for i in range(self.topLevelItemCount()) if self.topLevelItem(i).isExpanded()}
        first = self.topLevelItemCount() == 0
        self.clear()
        ft = self.filter_text.lower()
        for dev in self.state.store.devices:
            names = [dev.channel_name(c) for c in range(1, dev.channels + 1)]
            dev_match = ft in dev.name.lower() or ft in dev.host.lower()
            if ft and not dev_match and not any(ft in n.lower() for n in names):
                continue
            it = QTreeWidgetItem([dev.name])
            it.setIcon(0, theme.icon("dvr", theme.ACCENT))
            it.setToolTip(0, f"{dev.host}  ·  RTSP {dev.rtsp_port}  ·  HTTP {dev.http_port}")
            it.setData(0, ROLE_DEV, dev.id)
            it.setData(0, ROLE_CH, 0)
            for c, n in enumerate(names, 1):
                if ft and not dev_match and ft not in n.lower():
                    continue
                ch = QTreeWidgetItem([n])
                ch.setIcon(0, theme.icon("cctv", theme.MUTED))
                ch.setData(0, ROLE_DEV, dev.id)
                ch.setData(0, ROLE_CH, c)
                ch.setToolTip(0, f"Canal {c} — duplo clique ou arraste para o mosaico")
                it.addChild(ch)
            self.addTopLevelItem(it)
            it.setExpanded(first or bool(ft) or dev.id in expanded)

    def startDrag(self, actions):  # noqa: N802
        it = self.currentItem()
        if not it or not it.data(0, ROLE_CH):
            return
        mime = QMimeData()
        mime.setData(CHANNEL_MIME, f"{it.data(0, ROLE_DEV)}:{it.data(0, ROLE_CH)}".encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(theme.icon("cctv", theme.ACCENT, 28).pixmap(28, 28))
        drag.exec(Qt.DropAction.CopyAction)

    def _dbl(self, it: QTreeWidgetItem) -> None:
        ch = it.data(0, ROLE_CH)
        if ch:
            self.open_channel.emit(it.data(0, ROLE_DEV), ch)

    def _menu(self, pos) -> None:
        it = self.itemAt(pos)
        if not it:
            return
        dev_id, ch = it.data(0, ROLE_DEV), it.data(0, ROLE_CH)
        m = QMenu(self)
        if ch:
            m.addAction(theme.icon("live"), "Abrir no quadro selecionado",
                        lambda: self.open_channel.emit(dev_id, ch))
        m.addAction(theme.icon("openall"), "Abrir todas as câmeras",
                    lambda: self.open_device.emit(dev_id))
        m.addSeparator()
        m.addAction(theme.icon("edit"), "Editar equipamento", lambda: self.edit_device.emit(dev_id))
        m.addAction(theme.icon("trash", theme.ERR), "Remover equipamento",
                    lambda: self.remove_device.emit(dev_id))
        m.exec(self.viewport().mapToGlobal(pos))


def side_panel(title: str, actions: list[QToolButton]) -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame()
    panel.setObjectName("Panel")
    lay = QVBoxLayout(panel)
    lay.setContentsMargins(10, 10, 10, 10)
    head = QHBoxLayout()
    lbl = QLabel(title)
    lbl.setObjectName("Title")
    head.addWidget(lbl)
    head.addStretch(1)
    for a in actions:
        head.addWidget(a)
    lay.addLayout(head)
    return panel, lay


def tool(icon_name: str, tip: str, color: str = theme.TEXT, checkable=False) -> QToolButton:
    b = QToolButton()
    b.setIcon(theme.icon(icon_name, color))
    b.setToolTip(tip)
    b.setCheckable(checkable)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


class LivePage(QWidget):
    request_add_device = Signal()
    request_edit_device = Signal(str)
    request_remove_device = Signal(str)
    request_fullscreen = Signal()

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        st = state.store.settings

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        split = QSplitter()
        root.addWidget(split)

        add = tool("plus", "Adicionar equipamento", theme.ACCENT)
        add.clicked.connect(self.request_add_device)
        panel, pl = side_panel("Equipamentos", [add])
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Buscar câmera…")
        self.filter.setClearButtonEnabled(True)
        pl.addWidget(self.filter)
        self.tree = DeviceTree(state)
        pl.addWidget(self.tree, 1)
        tip = QLabel("Duplo clique ou arraste a câmera para o mosaico.")
        tip.setObjectName("Muted")
        tip.setWordWrap(True)
        pl.addWidget(tip)
        panel.setMinimumWidth(230)
        panel.setMaximumWidth(380)
        split.addWidget(panel)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 0, 0, 0)
        bar = QHBoxLayout()
        self.layout_group = QButtonGroup(self)
        for n, ic in ((1, "grid1"), (4, "grid4"), (9, "grid9"), (16, "grid16")):
            b = tool(ic, f"Mosaico {n}", checkable=True)
            self.layout_group.addButton(b, n)
            bar.addWidget(b)
        self.layout_group.idClicked.connect(self.set_layout)
        bar.addSpacing(12)
        self.sel_label = QLabel()
        self.sel_label.setObjectName("Muted")
        bar.addWidget(self.sel_label)
        bar.addStretch(1)
        snap = tool("snapshot", "Foto do quadro selecionado (salva JPG)")
        snap.clicked.connect(self.snapshot)
        bar.addWidget(snap)
        full = tool("fullscreen", "Tela cheia (F11)")
        full.clicked.connect(self.request_fullscreen)
        bar.addWidget(full)
        close = tool("close", "Fechar câmera selecionada")
        close.clicked.connect(self.close_selected)
        bar.addWidget(close)
        closeall = tool("stopall", "Fechar todas", theme.ERR)
        closeall.clicked.connect(self.close_all)
        bar.addWidget(closeall)
        rl.addLayout(bar)

        self.grid = VideoGrid(16)
        self.grid.on_layout_changed = self.refresh_streams
        self.grid.selection_changed.connect(self._selection)
        for t in self.grid.tiles:
            t.dropped.connect(self._dropped)
            t.menu_requested.connect(self._tile_menu)
            t.stretch = st.stretch_video
        rl.addWidget(self.grid, 1)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([260, 1100])

        self.filter.textChanged.connect(self._filter)
        self.tree.open_channel.connect(self.open_channel)
        self.tree.open_device.connect(self.open_device)
        self.tree.edit_device.connect(self.request_edit_device)
        self.tree.remove_device.connect(self.request_remove_device)
        state.devices_changed.connect(self.on_devices_changed)
        self.tree.reload()

        # restaura o último mosaico
        n = st.live_layout if st.live_layout in (1, 4, 9, 16) else 4
        for i, a in enumerate(st.live_tiles[:16]):
            if a and state.store.get(a[0]):
                self.grid.tiles[i].assignment = (a[0], int(a[1]))
        self.set_layout(n)

    # ---------------------------------------------------------------- ações
    def _filter(self, text: str) -> None:
        self.tree.filter_text = text.strip()
        self.tree.reload()

    def set_layout(self, n: int) -> None:
        b = self.layout_group.button(n)
        if b:
            b.setChecked(True)
        self.grid.set_layout(n)
        self.state.store.settings.live_layout = n

    def _wanted_kind(self, tile: VideoTile) -> int:
        single = self.grid.count == 1 or self.grid.maximized is tile
        if single or not self.state.store.settings.grid_substream:
            return MAIN_STREAM
        return tile.force_stream if tile.force_stream is not None else SUB_STREAM

    def refresh_streams(self) -> None:
        visible = set(self.grid.tiles[: self.grid.count])
        for t in self.grid.tiles:
            if t not in visible:
                if t.is_active:
                    t.stop(clear=False)
                continue
            if t.assignment is None:
                continue
            kind = self._wanted_kind(t)
            label = "principal" if kind == MAIN_STREAM else "extra"
            if not t.is_active or t.stream_kind != label:
                self._start(t, kind)
        self.save_tiles()

    def _start(self, t: VideoTile, kind: int) -> None:
        dev = self.state.store.get(t.assignment[0])
        if not dev:
            t.assignment = None
            t.stop()
            return
        ch = t.assignment[1]
        t.play(live_url(dev, ch, kind), f"{dev.name} · {dev.channel_name(ch)}",
               stream_kind="principal" if kind == MAIN_STREAM else "extra")

    def assign(self, tile: VideoTile, dev_id: str, ch: int) -> None:
        tile.assignment = (dev_id, ch)
        tile.force_stream = None
        self._start(tile, self._wanted_kind(tile))
        self.save_tiles()

    def open_channel(self, dev_id: str, ch: int) -> None:
        # se já está aberta, só seleciona
        for t in self.grid.visible_tiles():
            if t.assignment == (dev_id, ch):
                self.grid.select(t)
                return
        target = self.grid.selected
        if target is None or target not in self.grid.tiles[: self.grid.count] or target.assignment:
            target = self.grid.next_free() or target or self.grid.tiles[0]
        self.assign(target, dev_id, ch)
        self.grid.select(target)
        nxt = self.grid.next_free()
        if nxt:
            self.grid.select(nxt)

    def open_device(self, dev_id: str) -> None:
        dev = self.state.store.get(dev_id)
        if not dev:
            return
        n = min(16, dev.channels)
        layout = next(x for x in (1, 4, 9, 16) if x >= n)
        for t in self.grid.tiles:
            t.assignment = None
            t.stop()
        for i in range(n):
            self.grid.tiles[i].assignment = (dev_id, i + 1)
        self.set_layout(layout)
        if dev.channels > 16:
            self.state.notify(f"{dev.name}: exibindo as 16 primeiras de {dev.channels} câmeras.")

    def _dropped(self, tile: VideoTile, dev_id: str, ch: int) -> None:
        self.assign(tile, dev_id, ch)
        self.grid.select(tile)

    def _selection(self, tile: VideoTile) -> None:
        self.sel_label.setText(f"Quadro {tile.index + 1}" + (f" — {tile.title}" if tile.title else ""))

    def close_tile(self, t: VideoTile) -> None:
        t.assignment = None
        t.stop()
        self.save_tiles()

    def close_selected(self) -> None:
        if self.grid.selected:
            self.close_tile(self.grid.selected)

    def close_all(self) -> None:
        self.grid.stop_all()
        self.save_tiles()

    def snapshot(self, tile: VideoTile | None = None) -> None:
        t = tile or self.grid.selected
        if not t:
            return
        path = t.snapshot(self.state.store.settings.snapshots())
        if path:
            self.state.notify(f"Foto salva em {path}")
        else:
            self.state.notify("Sem imagem no quadro selecionado.")

    def _tile_menu(self, t: VideoTile, pos) -> None:
        m = QMenu(self)
        if t.assignment:
            m.addAction(theme.icon("snapshot"), "Tirar foto", lambda: self.snapshot(t))
            m.addAction(theme.icon("folder"), "Abrir pasta de fotos", lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(self.state.store.settings.snapshots()))))
            m.addSeparator()
            main = t.stream_kind == "principal"
            m.addAction("Usar stream extra (leve)" if main else "Usar stream principal (HD)",
                        lambda: self._switch_stream(t, SUB_STREAM if main else MAIN_STREAM))
            m.addAction("Reconectar", lambda: self._start(t, self._wanted_kind(t)))
        a = m.addAction("Esticar imagem")
        a.setCheckable(True)
        a.setChecked(t.stretch)
        a.toggled.connect(self._set_stretch)
        m.addAction(theme.icon("fullscreen"),
                    "Restaurar mosaico" if self.grid.maximized is t else "Maximizar",
                    lambda: self.grid.toggle_maximize(t))
        if t.assignment:
            m.addSeparator()
            m.addAction(theme.icon("close", theme.ERR), "Fechar câmera", lambda: self.close_tile(t))
        m.exec(pos)

    def _switch_stream(self, t: VideoTile, kind: int) -> None:
        t.force_stream = kind
        self._start(t, kind)

    def _set_stretch(self, on: bool) -> None:
        self.state.store.settings.stretch_video = on
        for t in self.grid.tiles:
            t.stretch = on
            t.update()
        self.state.store.save()

    # ------------------------------------------------------------- estado
    def save_tiles(self) -> None:
        self.state.store.settings.live_tiles = [
            list(t.assignment) if t.assignment else None for t in self.grid.tiles]

    def on_devices_changed(self) -> None:
        self.tree.reload()
        ids = {d.id for d in self.state.store.devices}
        for t in self.grid.tiles:
            if t.assignment and t.assignment[0] not in ids:
                t.assignment = None
                t.stop()
            elif t.assignment and t.is_active:
                self._start(t, self._wanted_kind(t))  # dados podem ter mudado
        self.save_tiles()

    def shutdown(self) -> None:
        self.save_tiles()
        for t in self.grid.tiles:
            t.stop(clear=False)

