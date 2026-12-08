"""Quadro de vídeo e mosaico (grade) de câmeras."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QWidget

from ..video import StreamWorker
from . import theme

CHANNEL_MIME = "application/x-neuravision-channel"
_dying: set[StreamWorker] = set()


def retire_worker(w: StreamWorker | None) -> None:
    """Para o worker sem travar a interface (a conexão pode estar presa no timeout)."""
    if w is None:
        return
    # Não desconectar os sinais aqui: disconnect() enquanto a thread emite causa deadlock
    # no PySide. Os slots ignoram sinais de workers antigos (ver sender()).
    w.stop()
    if w.isRunning():
        _dying.add(w)
        w.finished.connect(lambda: _dying.discard(w))


def all_workers_stopped(timeout_ms: int = 1500) -> bool:
    for w in list(_dying):
        w.wait(timeout_ms)
    return not any(w.isRunning() for w in _dying)


class VideoTile(QWidget):
    clicked = Signal(object)
    double_clicked = Signal(object)
    dropped = Signal(object, str, int)           # tile, device_id, canal
    menu_requested = Signal(object, QPoint)

    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        self.index = index
        self.setAcceptDrops(True)
        self.setMinimumSize(120, 80)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.worker: StreamWorker | None = None
        self.image: QImage | None = None
        self.state = "idle"
        self.message = ""
        self.title = ""
        self.selected = False
        self.stretch = False
        self.assignment: tuple[str, int] | None = None   # (device_id, canal)
        self.stream_kind = ""                           # "principal" | "extra"
        self.force_stream: int | None = None
        self.playback_start: datetime | None = None     # reprodução: início do trecho
        self.position: datetime | None = None
        self._drag_hover = False
        self.idle_hint = "Arraste uma câmera para cá"

    # ---------------------------------------------------------- stream
    def play(self, url: str, title: str, *, playback: bool = False,
             playback_start: datetime | None = None, stream_kind: str = "") -> None:
        self.stop(clear=False)
        self.title = title
        self.stream_kind = stream_kind
        self.playback_start = playback_start
        self.position = playback_start
        self.image = None
        self.state, self.message = "connecting", "Conectando…"
        w = StreamWorker(url, playback=playback)
        w.set_target(int(self.width() * self.devicePixelRatioF()),
                     int(self.height() * self.devicePixelRatioF()))
        w.frame_ready.connect(self._on_frame)
        w.state_changed.connect(self._on_state)
        self.worker = w
        w.start()
        self.update()

    def stop(self, clear: bool = True) -> None:
        retire_worker(self.worker)
        self.worker = None
        if clear:
            self.image = None
            self.title = ""
            self.state, self.message = "idle", ""
            self.position = None
            self.playback_start = None
        self.update()

    def freeze(self, msg: str) -> None:
        """Para o vídeo mantendo a última imagem na tela (pausa)."""
        retire_worker(self.worker)
        self.worker = None
        self.state, self.message = "ended", msg
        self.update()

    @property
    def is_active(self) -> bool:
        return self.worker is not None

    def _on_frame(self, img: QImage, t: float) -> None:
        if self.sender() is not self.worker:
            return
        self.image = img
        if self.playback_start is not None:
            from datetime import timedelta
            self.position = self.playback_start + timedelta(seconds=t)
        if self.state != "playing":
            self.state = "playing"
        self.update()

    def _on_state(self, state: str, msg: str) -> None:
        if self.sender() is not self.worker:
            return
        self.state, self.message = state, msg
        self.update()

    def snapshot(self, folder: Path) -> Path | None:
        if self.image is None:
            return None
        # pega o quadro no tamanho original se possível
        stamp = (self.position or datetime.now()).strftime("%Y%m%d_%H%M%S")
        safe = "".join(c if c.isalnum() or c in " _-" else "_" for c in self.title)[:60]
        path = folder / f"{safe or 'camera'}_{stamp}.jpg"
        self.image.save(str(path), "JPG", 92)
        return path

    # --------------------------------------------------------- eventos
    def resizeEvent(self, e):  # noqa: N802
        if self.worker:
            r = self.devicePixelRatioF()
            self.worker.set_target(int(self.width() * r), int(self.height() * r))
        super().resizeEvent(e)

    def mousePressEvent(self, e):  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self)
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):  # noqa: N802
        self.double_clicked.emit(self)

    def contextMenuEvent(self, e):  # noqa: N802
        self.clicked.emit(self)
        self.menu_requested.emit(self, e.globalPos())

    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasFormat(CHANNEL_MIME):
            self._drag_hover = True
            self.update()
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):  # noqa: N802
        self._drag_hover = False
        self.update()

    def dropEvent(self, e):  # noqa: N802
        self._drag_hover = False
        data = bytes(e.mimeData().data(CHANNEL_MIME)).decode()
        dev_id, ch = data.rsplit(":", 1)
        self.dropped.emit(self, dev_id, int(ch))
        e.acceptProposedAction()
        self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = self.rect()
        p.fillRect(r, QColor("#05090E"))

        if self.image is not None:
            if self.stretch:
                target = r
            else:
                iw, ih = self.image.width(), self.image.height()
                s = min(r.width() / iw, r.height() / ih)
                w, h = int(iw * s), int(ih * s)
                target = QRect(r.x() + (r.width() - w) // 2, r.y() + (r.height() - h) // 2, w, h)
            p.drawImage(target, self.image)

        f = QFont(self.font())
        # estado / placeholder
        if self.image is None or self.state in ("error", "ended", "connecting"):
            if self.image is not None:
                p.fillRect(r, QColor(5, 9, 14, 150))
            p.setPen(QColor(theme.MUTED))
            if self.state == "idle":
                f.setPointSizeF(9.5)
                p.setFont(f)
                hint = self.idle_hint if self.width() > 220 else ""
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, hint)
            else:
                color = {"error": theme.ERR, "ended": theme.MUTED}.get(self.state, theme.ACCENT)
                p.setPen(QColor(color))
                f.setPointSizeF(10)
                p.setFont(f)
                text = self.message or ""
                if self.state == "error":
                    text += "\nTentando reconectar…" if self.worker and self.worker.reconnect else ""
                p.drawText(r.adjusted(10, 10, -10, -10),
                           Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)

        # barra de título
        if self.title:
            bar = QRect(r.x(), r.y(), r.width(), 24)
            p.fillRect(bar, QColor(5, 9, 14, 170))
            dot = {"playing": theme.OK, "error": theme.ERR,
                   "connecting": theme.WARN}.get(self.state, theme.MUTED)
            p.setBrush(QColor(dot))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPoint(bar.x() + 11, bar.center().y() + 1), 4, 4)
            f.setPointSizeF(9)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(theme.TEXT))
            label = self.title
            right = ""
            if self.position is not None:
                right = self.position.strftime("%d/%m/%Y %H:%M:%S")
            elif self.state == "playing" and self.stream_kind:
                right = self.stream_kind
            fm = p.fontMetrics()
            rw = fm.horizontalAdvance(right) + 10 if right else 0
            label = fm.elidedText(label, Qt.TextElideMode.ElideRight, bar.width() - 30 - rw)
            p.drawText(bar.adjusted(22, 0, -rw, 0),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
            if right:
                f.setBold(False)
                p.setFont(f)
                p.setPen(QColor(theme.MUTED if self.position is None else theme.TEXT))
                p.drawText(bar.adjusted(0, 0, -8, 0),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, right)

        # borda
        if self._drag_hover or self.selected:
            pen = QPen(QColor(theme.ACCENT), 2)
        else:
            pen = QPen(QColor(theme.BORDER), 1)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r.adjusted(0, 0, -1, -1))
        p.end()


class VideoGrid(QWidget):
    """Mosaico 1/4/6/9/16 com maximizar por duplo clique."""

    selection_changed = Signal(object)

    def __init__(self, max_tiles: int = 16, parent=None):
        super().__init__(parent)
        self.layout_ = QGridLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(3)
        self.tiles = [VideoTile(i, self) for i in range(max_tiles)]
        for t in self.tiles:
            t.clicked.connect(self.select)
            t.double_clicked.connect(self.toggle_maximize)
        self.count = 4
        self.maximized: VideoTile | None = None
        self.selected: VideoTile | None = None
        self.on_layout_changed: Callable[[], None] | None = None
        self.set_layout(4)
        self.select(self.tiles[0])

    def visible_tiles(self) -> list[VideoTile]:
        if self.maximized:
            return [self.maximized]
        return self.tiles[: self.count]

    def set_layout(self, n: int) -> None:
        self.count = n
        self.maximized = None
        self._relayout()

    def _relayout(self) -> None:
        for t in self.tiles:
            self.layout_.removeWidget(t)
            t.hide()
        if self.maximized:
            self.layout_.addWidget(self.maximized, 0, 0)
            self.maximized.show()
        else:
            cols = math.ceil(math.sqrt(self.count))
            rows = math.ceil(self.count / cols)
            for i in range(self.count):
                self.layout_.addWidget(self.tiles[i], i // cols, i % cols)
                self.tiles[i].show()
            for c in range(4):
                self.layout_.setColumnStretch(c, 1 if c < cols else 0)
                self.layout_.setRowStretch(c, 1 if c < rows else 0)
        if self.on_layout_changed:
            self.on_layout_changed()

    def toggle_maximize(self, tile: VideoTile) -> None:
        self.maximized = None if self.maximized is tile else tile
        self._relayout()

    def select(self, tile: VideoTile) -> None:
        if self.selected:
            self.selected.selected = False
            self.selected.update()
        self.selected = tile
        tile.selected = True
        tile.update()
        self.selection_changed.emit(tile)

    def next_free(self) -> VideoTile | None:
        for t in self.tiles[: self.count]:
            if t.assignment is None and not t.is_active:
                return t
        return None

    def stop_all(self) -> None:
        for t in self.tiles:
            t.assignment = None
            t.stop()
