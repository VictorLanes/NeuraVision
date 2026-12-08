"""Linha do tempo das gravações (24 h, com zoom e arraste)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ..intelbras import Recording
from . import theme

DAY = 86400
LABEL_W = 120
RULER_H = 26
ROW_H = 26


class TimelineWidget(QWidget):
    seek = Signal(object)  # datetime

    def __init__(self, parent=None):
        super().__init__(parent)
        self.day = date.today()
        self.rows: list[tuple[str, list[Recording]]] = []
        self.cursor: datetime | None = None
        self.view_start = 0.0
        self.view_span = float(DAY)
        self._drag_x: float | None = None
        self._dragged = False
        self._hover_x: float | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(RULER_H + ROW_H + 12)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    # ------------------------------------------------------------- dados
    def set_day(self, d: date) -> None:
        self.day = d
        self.update()

    def set_rows(self, rows: list[tuple[str, list[Recording]]]) -> None:
        self.rows = rows
        self.setMinimumHeight(RULER_H + ROW_H * max(1, len(rows)) + 12)
        self.updateGeometry()
        self.update()

    def set_cursor(self, dt: datetime | None) -> None:
        self.cursor = dt
        if dt is not None and dt.date() == self.day:
            s = self._secs(dt)
            if not (self.view_start <= s <= self.view_start + self.view_span):
                self.view_start = max(0.0, min(DAY - self.view_span, s - self.view_span / 2))
        self.update()

    def zoom_to(self, start: datetime, end: datetime) -> None:
        a, b = self._secs(start), self._secs(end)
        span = max(600.0, (b - a) * 1.15)
        self.view_span = min(float(DAY), span)
        self.view_start = max(0.0, min(DAY - self.view_span, (a + b) / 2 - self.view_span / 2))
        self.update()

    def reset_zoom(self) -> None:
        self.view_start, self.view_span = 0.0, float(DAY)
        self.update()

    # ---------------------------------------------------------- conversões
    def _secs(self, dt: datetime) -> float:
        base = datetime.combine(self.day, time())
        return max(0.0, min(float(DAY), (dt - base).total_seconds()))

    def _area(self) -> QRectF:
        return QRectF(LABEL_W, 0, max(10, self.width() - LABEL_W - 26), self.height())

    def _x(self, secs: float) -> float:
        a = self._area()
        return a.left() + (secs - self.view_start) / self.view_span * a.width()

    def _t(self, x: float) -> float:
        a = self._area()
        return self.view_start + (x - a.left()) / a.width() * self.view_span

    def _dt(self, secs: float) -> datetime:
        return datetime.combine(self.day, time()) + timedelta(seconds=max(0, min(DAY - 1, secs)))

    # ------------------------------------------------------------- mouse
    def wheelEvent(self, e):  # noqa: N802
        x = e.position().x()
        if x < LABEL_W:
            return
        anchor = self._t(x)
        factor = 0.8 if e.angleDelta().y() > 0 else 1.25
        span = min(float(DAY), max(300.0, self.view_span * factor))
        rel = (anchor - self.view_start) / self.view_span
        self.view_span = span
        self.view_start = max(0.0, min(DAY - span, anchor - rel * span))
        self.update()

    def mousePressEvent(self, e):  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and e.position().x() >= LABEL_W:
            self._drag_x = e.position().x()
            self._dragged = False

    def mouseMoveEvent(self, e):  # noqa: N802
        x = e.position().x()
        self._hover_x = x if x >= LABEL_W else None
        if self._drag_x is not None:
            dx = x - self._drag_x
            if abs(dx) > 3 or self._dragged:
                self._dragged = True
                a = self._area()
                self.view_start = max(0.0, min(DAY - self.view_span,
                                               self.view_start - dx / a.width() * self.view_span))
                self._drag_x = x
        self.update()

    def mouseReleaseEvent(self, e):  # noqa: N802
        if self._drag_x is not None and not self._dragged:
            self.seek.emit(self._dt(self._t(e.position().x())))
        self._drag_x = None

    def leaveEvent(self, _):  # noqa: N802
        self._hover_x = None
        self.update()

    # ------------------------------------------------------------ pintura
    def _tick_step(self) -> int:
        for step in (60, 120, 300, 600, 900, 1800, 3600, 7200, 10800):
            if self.view_span / step <= 14:
                return step
        return 10800

    def paintEvent(self, _):  # noqa: N802, C901
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.PANEL))
        a = self._area()
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        p.setFont(f)

        # régua
        step = self._tick_step()
        first = int(self.view_start // step) * step
        s = first
        while s <= self.view_start + self.view_span + step:
            x = self._x(s)
            if a.left() - 1 <= x <= a.right() + 1:
                p.setPen(QPen(QColor(theme.BORDER), 1))
                p.drawLine(QPointF(x, RULER_H - 6), QPointF(x, self.height()))
                p.setPen(QColor(theme.MUTED))
                h, m = divmod(int(s) // 60, 60)
                p.drawText(QRectF(x - 30, 2, 60, RULER_H - 8), Qt.AlignmentFlag.AlignCenter,
                           f"{h % 24:02d}:{m:02d}" if s < DAY else "24:00")
            s += step

        # linhas dos canais
        rows = self.rows or [("Sem busca", [])]
        for i, (label, recs) in enumerate(rows):
            y = RULER_H + i * ROW_H
            p.setPen(QColor(theme.TEXT if self.rows else theme.MUTED))
            fm = p.fontMetrics()
            p.drawText(QRectF(8, y, LABEL_W - 14, ROW_H),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       fm.elidedText(label, Qt.TextElideMode.ElideRight, LABEL_W - 16))
            track = QRectF(a.left(), y + 5, a.width(), ROW_H - 10)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE))
            p.drawRoundedRect(track, 3, 3)
            p.save()
            p.setClipRect(track)
            for kind in ("regular", "motion", "alarm"):  # eventos por cima
                p.setBrush(theme.KIND_COLORS[kind])
                for r in recs:
                    if r.kind != kind:
                        continue
                    x1, x2 = self._x(self._secs(r.start)), self._x(self._secs(r.end))
                    if x2 < track.left() or x1 > track.right():
                        continue
                    p.drawRect(QRectF(x1, track.top(), max(1.5, x2 - x1), track.height()))
            p.restore()

        # hover
        if self._hover_x is not None and self._drag_x is None:
            p.setPen(QPen(QColor(255, 255, 255, 90), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(self._hover_x, RULER_H), QPointF(self._hover_x, self.height()))
            t = self._dt(self._t(self._hover_x)).strftime("%H:%M:%S")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE_2))
            box = QRectF(self._hover_x + 6, RULER_H + 2, 62, 18)
            if box.right() > self.width():
                box.moveRight(self._hover_x - 6)
            p.drawRoundedRect(box, 4, 4)
            p.setPen(QColor(theme.TEXT))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, t)

        # cursor de reprodução
        if self.cursor is not None and self.cursor.date() == self.day:
            x = self._x(self._secs(self.cursor))
            if a.left() <= x <= a.right():
                p.setPen(QPen(QColor("#FFFFFF"), 2))
                p.drawLine(QPointF(x, RULER_H - 4), QPointF(x, self.height()))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFFFFF"))
                p.drawPolygon(QPolygonF([QPointF(x - 6, RULER_H - 10), QPointF(x + 6, RULER_H - 10),
                                         QPointF(x, RULER_H - 3)]))
        p.end()
