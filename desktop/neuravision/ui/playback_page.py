"""Tela 'Reprodução': busca de gravações em borda + linha do tempo + exportação."""
from __future__ import annotations

import logging
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, QTime, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDateEdit, QDateTimeEdit, QDialog,
                               QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QListWidget, QListWidgetItem, QMessageBox, QProgressDialog,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTimeEdit,
                               QVBoxLayout, QWidget)

from ..config import Device
from ..intelbras import IntelbrasClient, Recording, playback_url
from ..video import dav_to_mp4, export_rtsp
from . import theme
from .live_page import side_panel, tool
from .state import AppState
from .tasks import run_task
from .timeline import TimelineWidget
from .video_widgets import VideoGrid

log = logging.getLogger(__name__)
MAX_SYNC = 4


def fmt_size(n: int) -> str:
    if n <= 0:
        return "—"
    # o DVR informa Length em bytes
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def safe_name(s: str) -> str:
    return "".join(c if c.isalnum() or c in " _-" else "_" for c in s).strip()[:50] or "camera"


class ExportDialog(QDialog):
    def __init__(self, dev: Device, channels: list[int], start: datetime, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Exportar trecho")
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.channel = QComboBox()
        for c in channels:
            self.channel.addItem(dev.channel_name(c), c)
        form.addRow("Câmera", self.channel)
        self.start = QDateTimeEdit(QDateTime(start))
        self.start.setDisplayFormat("dd/MM/yyyy HH:mm:ss")
        self.start.setCalendarPopup(True)
        self.end = QDateTimeEdit(QDateTime(start + timedelta(minutes=5)))
        self.end.setDisplayFormat("dd/MM/yyyy HH:mm:ss")
        self.end.setCalendarPopup(True)
        form.addRow("Início", self.start)
        form.addRow("Fim", self.end)
        lay.addLayout(form)
        note = QLabel("O trecho é gravado em MP4 enquanto o DVR transmite, então leva "
                      "aproximadamente o mesmo tempo do trecho escolhido. Para arquivos "
                      "inteiros, use 'Baixar' na lista (mais rápido).")
        note.setObjectName("Hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Exportar")
        bb.button(QDialogButtonBox.StandardButton.Ok).setProperty("primary", True)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        s, e = self.values()[1:]
        if e <= s:
            QMessageBox.warning(self, "Exportar", "O fim precisa ser depois do início.")
            return
        if (e - s) > timedelta(hours=2):
            QMessageBox.warning(self, "Exportar", "Escolha um trecho de até 2 horas.")
            return
        self.accept()

    def values(self) -> tuple[int, datetime, datetime]:
        return (self.channel.currentData(), self.start.dateTime().toPython(),
                self.end.dateTime().toPython())


class PlaybackPage(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.results: dict[int, list[Recording]] = {}
        self.view_channels: list[int] = []
        self.view_device: Device | None = None
        self.view_day: date = date.today()
        self.position: datetime | None = None
        self.playing = False
        self._task = None

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        split = QSplitter()
        root.addWidget(split)

        # ---------------------------------------------------- painel busca
        panel, pl = side_panel("Busca em borda", [])
        form = QFormLayout()
        form.setVerticalSpacing(8)
        self.device = QComboBox()
        self.device.currentIndexChanged.connect(self._device_changed)
        form.addRow("Equipamento", self.device)
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd/MM/yyyy")
        form.addRow("Data", self.date)
        times = QWidget()
        tl = QHBoxLayout(times)
        tl.setContentsMargins(0, 0, 0, 0)
        self.t_from = QTimeEdit(QTime(0, 0))
        self.t_to = QTimeEdit(QTime(23, 59, 59))
        for t in (self.t_from, self.t_to):
            t.setDisplayFormat("HH:mm")
        tl.addWidget(self.t_from)
        tl.addWidget(QLabel("até"))
        tl.addWidget(self.t_to)
        form.addRow("Horário", times)
        self.kind = QComboBox()
        self.kind.addItem("Todas as gravações", "all")
        self.kind.addItem("Somente movimento/evento", "motion")
        self.kind.addItem("Somente alarme", "alarm")
        self.kind.currentIndexChanged.connect(self._apply_filter)
        form.addRow("Tipo", self.kind)
        pl.addLayout(form)

        lbl = QLabel(f"Câmeras (até {MAX_SYNC} sincronizadas)")
        lbl.setObjectName("Muted")
        pl.addWidget(lbl)
        self.ch_list = QListWidget()
        self.ch_list.setMaximumHeight(170)
        self.ch_list.itemChanged.connect(self._limit_checks)
        pl.addWidget(self.ch_list)

        self.search_btn = QPushButton(theme.icon("search", "#04202C"), "Buscar gravações")
        self.search_btn.setProperty("primary", True)
        self.search_btn.clicked.connect(self.search)
        pl.addWidget(self.search_btn)
        self.search_status = QLabel("")
        self.search_status.setObjectName("Muted")
        self.search_status.setWordWrap(True)
        pl.addWidget(self.search_status)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Câmera", "Início", "Fim", "Tipo", "Tamanho"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(lambda r, _c: self._play_row(r))
        pl.addWidget(self.table, 1)

        rb = QHBoxLayout()
        play_rec = QPushButton(theme.icon("play", theme.ACCENT), "Reproduzir")
        play_rec.clicked.connect(lambda: self._play_row(self.table.currentRow()))
        dl = QPushButton(theme.icon("download"), "Baixar MP4")
        dl.setToolTip("Baixa os arquivos selecionados direto do HD do DVR e converte para MP4")
        dl.clicked.connect(self.download_selected)
        rb.addWidget(play_rec)
        rb.addWidget(dl)
        pl.addLayout(rb)
        panel.setMinimumWidth(360)
        panel.setMaximumWidth(460)
        split.addWidget(panel)

        # --------------------------------------------------- vídeo + controles
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 0, 0, 0)
        self.grid = VideoGrid(MAX_SYNC)
        self.grid.set_layout(1)
        for t in self.grid.tiles:
            t.stretch = state.store.settings.stretch_video
            t.setAcceptDrops(False)
            t.idle_hint = "Selecione câmeras e clique em Buscar"
        rl.addWidget(self.grid, 1)

        ctrl = QFrame()
        ctrl.setObjectName("Panel")
        cl = QVBoxLayout(ctrl)
        cl.setContentsMargins(10, 8, 10, 8)
        bar = QHBoxLayout()
        self.back_btn = tool("back", "Voltar 30 s")
        self.back_btn.clicked.connect(lambda: self.jump(-30))
        self.play_btn = tool("play", "Reproduzir / Pausar (Espaço)", theme.ACCENT)
        self.play_btn.clicked.connect(self.toggle_play)
        self.fwd_btn = tool("fwd", "Avançar 30 s")
        self.fwd_btn.clicked.connect(lambda: self.jump(30))
        self.stop_btn = tool("stop", "Parar")
        self.stop_btn.clicked.connect(self.stop)
        for b in (self.back_btn, self.play_btn, self.fwd_btn, self.stop_btn):
            bar.addWidget(b)
        bar.addSpacing(10)
        self.clock = QLabel("--/--/---- --:--:--")
        self.clock.setStyleSheet("font-size: 13pt; font-weight: 600;")
        bar.addWidget(self.clock)
        bar.addStretch(1)
        for kind, label in (("regular", "Contínua"), ("motion", "Movimento"), ("alarm", "Alarme")):
            sw = QLabel()
            sw.setFixedSize(12, 12)
            sw.setStyleSheet(f"background: {theme.KIND_COLORS[kind].name()}; border-radius: 3px;")
            bar.addWidget(sw)
            l_ = QLabel(label)
            l_.setObjectName("Muted")
            bar.addWidget(l_)
            bar.addSpacing(6)
        bar.addSpacing(10)
        day = tool("refresh", "Ver o dia inteiro na linha do tempo")
        day.clicked.connect(lambda: self.timeline.reset_zoom())
        snap = tool("snapshot", "Foto do quadro selecionado")
        snap.clicked.connect(self.snapshot)
        exp = tool("export", "Exportar trecho em MP4")
        exp.clicked.connect(self.export_clip)
        folder = tool("folder", "Abrir pasta de gravações exportadas")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.state.store.settings.exports()))))
        for b in (day, snap, exp, folder):
            bar.addWidget(b)
        cl.addLayout(bar)
        self.timeline = TimelineWidget()
        self.timeline.seek.connect(self.play_at)
        cl.addWidget(self.timeline)
        hint = QLabel("Clique na linha do tempo para reproduzir daquele horário · roda do mouse "
                      "= zoom · arraste = mover")
        hint.setObjectName("Muted")
        cl.addWidget(hint)
        rl.addWidget(ctrl)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([380, 1000])

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(250)

        state.devices_changed.connect(self.reload_devices)
        self.reload_devices()

    # -------------------------------------------------------- equipamentos
    def reload_devices(self) -> None:
        cur = self.device.currentData()
        self.device.blockSignals(True)
        self.device.clear()
        for d in self.state.store.devices:
            self.device.addItem(theme.icon("dvr", theme.ACCENT), d.name, d.id)
        idx = self.device.findData(cur)
        self.device.setCurrentIndex(idx if idx >= 0 else 0)
        self.device.blockSignals(False)
        self._device_changed()

    def current_device(self) -> Device | None:
        return self.state.store.get(self.device.currentData()) if self.device.count() else None

    def _device_changed(self) -> None:
        dev = self.current_device()
        self.ch_list.blockSignals(True)
        self.ch_list.clear()
        if dev:
            for c in range(1, dev.channels + 1):
                it = QListWidgetItem(theme.icon("cctv", theme.MUTED), dev.channel_name(c))
                it.setData(Qt.ItemDataRole.UserRole, c)
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(Qt.CheckState.Checked if c == 1 else Qt.CheckState.Unchecked)
                self.ch_list.addItem(it)
        self.ch_list.blockSignals(False)
        self.search_btn.setEnabled(dev is not None)

    def _checked(self) -> list[int]:
        return [self.ch_list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.ch_list.count())
                if self.ch_list.item(i).checkState() == Qt.CheckState.Checked]

    def _limit_checks(self, item: QListWidgetItem) -> None:
        if item.checkState() == Qt.CheckState.Checked and len(self._checked()) > MAX_SYNC:
            self.ch_list.blockSignals(True)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.ch_list.blockSignals(False)
            self.state.notify(f"Selecione no máximo {MAX_SYNC} câmeras para reprodução sincronizada.")

    # ---------------------------------------------------------------- busca
    def search(self) -> None:
        dev = self.current_device()
        chans = self._checked()
        if not dev:
            return
        if not chans:
            self.search_status.setText("Marque pelo menos uma câmera.")
            return
        day = self.date.date().toPython()
        start = datetime.combine(day, self.t_from.time().toPython())
        end = datetime.combine(day, self.t_to.time().toPython().replace(second=59))
        if end <= start:
            self.search_status.setText("O horário final precisa ser depois do inicial.")
            return
        self.stop()
        self.view_device, self.view_channels, self.view_day = dev, chans, day
        self.results = {}
        self.search_btn.setEnabled(False)
        self.search_status.setText("Buscando no HD do equipamento…")
        self.timeline.set_day(day)
        self.grid.set_layout(len(chans) if len(chans) <= 2 else 4)
        for i, t in enumerate(self.grid.tiles):
            t.stop()
            if i < len(chans):
                t.title = dev.channel_name(chans[i])
        self.grid.select(self.grid.tiles[0])

        def work(task):
            cli = IntelbrasClient(dev, timeout=15)
            out = {}
            for c in chans:
                if task.cancelled:
                    break
                task.progress.emit(f"Buscando {dev.channel_name(c)}…")
                out[c] = cli.find_recordings(c, start, end, cancel=lambda: task.cancelled)
            return out

        self._task = run_task(work, self._search_done, self._search_fail,
                              self.search_status.setText)

    def _search_done(self, res: dict) -> None:
        self.search_btn.setEnabled(True)
        self.results = res
        total = sum(len(v) for v in res.values())
        if total == 0:
            self.search_status.setText("Nenhuma gravação encontrada nesse período. Você ainda "
                                       "pode clicar na linha do tempo para tentar reproduzir.")
        else:
            self.search_status.setText(f"{total} gravações encontradas.")
        self._apply_filter()
        allrecs = [r for v in res.values() for r in v]
        if allrecs:
            first = min(r.start for r in allrecs)
            self.position = first
            self.timeline.set_cursor(first)
            self.clock.setText(first.strftime("%d/%m/%Y %H:%M:%S"))

    def _search_fail(self, msg: str) -> None:
        self.search_btn.setEnabled(True)
        self.search_status.setText("✖ " + msg)
        self._apply_filter()

    def _filtered(self, recs: list[Recording]) -> list[Recording]:
        k = self.kind.currentData()
        if k == "all":
            return recs
        return [r for r in recs if r.kind == k]

    def _apply_filter(self) -> None:
        dev = self.view_device
        rows = []
        flat: list[Recording] = []
        for c in self.view_channels:
            recs = self._filtered(self.results.get(c, []))
            rows.append((dev.channel_name(c) if dev else f"Canal {c}", recs))
            flat.extend(recs)
        self.timeline.set_rows(rows)
        flat.sort(key=lambda r: (r.start, r.channel))
        self.table.setRowCount(len(flat))
        for i, r in enumerate(flat):
            vals = [dev.channel_name(r.channel) if dev else str(r.channel),
                    r.start.strftime("%H:%M:%S"), r.end.strftime("%H:%M:%S"),
                    r.kind_label, fmt_size(r.size)]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j == 3:
                    it.setForeground(theme.KIND_COLORS[r.kind])
                if j == 0:
                    it.setData(Qt.ItemDataRole.UserRole, r)
                self.table.setItem(i, j, it)

    def _row_rec(self, row: int) -> Recording | None:
        it = self.table.item(row, 0) if row >= 0 else None
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    # ----------------------------------------------------------- reprodução
    def _play_row(self, row: int) -> None:
        rec = self._row_rec(row)
        if rec:
            self.timeline.zoom_to(rec.start, rec.end)
            self.play_at(rec.start)

    def play_at(self, when: datetime) -> None:
        dev = self.view_device
        if not dev or not self.view_channels:
            self.state.notify("Faça uma busca primeiro (escolha equipamento, data e câmeras).")
            return
        end = datetime.combine(when.date(), time(23, 59, 59))
        if end <= when:
            return
        self.position = when
        self.playing = True
        self.play_btn.setIcon(theme.icon("pause", theme.ACCENT))
        for i, c in enumerate(self.view_channels):
            t = self.grid.tiles[i]
            t.play(playback_url(dev, c, when, end), f"{dev.name} · {dev.channel_name(c)}",
                   playback=True, playback_start=when)
        self.timeline.set_cursor(when)

    def toggle_play(self) -> None:
        if self.playing:
            self.pause()
        elif self.position:
            self.play_at(self.position)
        elif self.results:
            allrecs = [r for v in self.results.values() for r in v]
            if allrecs:
                self.play_at(min(r.start for r in allrecs))

    def pause(self) -> None:
        pos = self._current_pos()
        self.playing = False
        self.play_btn.setIcon(theme.icon("play", theme.ACCENT))
        for t in self.grid.tiles:
            if t.is_active:
                t.freeze("Pausado")
        if pos:
            self.position = pos
            self.clock.setText(pos.strftime("%d/%m/%Y %H:%M:%S"))

    def stop(self) -> None:
        self.playing = False
        self.play_btn.setIcon(theme.icon("play", theme.ACCENT))
        for t in self.grid.tiles:
            title = t.title
            t.stop()
            t.title = title

    def jump(self, secs: int) -> None:
        pos = self._current_pos() or self.position
        if pos:
            self.play_at(pos + timedelta(seconds=secs))

    def _current_pos(self) -> datetime | None:
        sel = self.grid.selected if self.grid.selected in self.grid.visible_tiles() else None
        for t in ([sel] if sel else []) + self.grid.visible_tiles():
            if t and t.position and t.state == "playing":
                return t.position
        return self.position if not self.playing else None

    def _tick(self) -> None:
        if not self.playing:
            return
        pos = self._current_pos()
        if pos:
            self.position = pos
            self.timeline.set_cursor(pos)
            self.clock.setText(pos.strftime("%d/%m/%Y %H:%M:%S"))
        tiles = self.grid.tiles[: len(self.view_channels)]
        if tiles and all(t.state in ("ended", "error") for t in tiles):
            self.playing = False
            self.play_btn.setIcon(theme.icon("play", theme.ACCENT))

    def snapshot(self) -> None:
        t = self.grid.selected
        path = t.snapshot(self.state.store.settings.snapshots()) if t else None
        self.state.notify(f"Foto salva em {path}" if path else "Sem imagem para fotografar.")

    # ------------------------------------------------------------ exportação
    def export_clip(self) -> None:
        dev = self.view_device
        if not dev or not self.view_channels:
            self.state.notify("Faça uma busca primeiro.")
            return
        start = self._current_pos() or self.position or datetime.combine(self.view_day, time(12))
        dlg = ExportDialog(dev, self.view_channels, start.replace(microsecond=0), self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        ch, s, e = dlg.values()
        dur = (e - s).total_seconds()
        out = self.state.store.settings.exports() / (
            f"{safe_name(dev.name)}_{safe_name(dev.channel_name(ch))}_"
            f"{s.strftime('%Y%m%d_%H%M%S')}.mp4")
        url = playback_url(dev, ch, s, e)
        prog = QProgressDialog("Exportando trecho…", "Cancelar", 0, 1000, self)
        prog.setWindowTitle("Exportar")
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(0)

        def work(task):
            return export_rtsp(url, out, dur, lambda f: task.progress.emit(f),
                               cancel=lambda: task.cancelled)

        task = run_task(work, lambda p: self._export_done(prog, p),
                        lambda m: self._export_fail(prog, m, out),
                        lambda f: prog.setValue(int(f * 1000)))
        prog.canceled.connect(task.cancel)
        self._task = task

    def _export_done(self, prog: QProgressDialog, path: Path) -> None:
        prog.close()
        self.state.notify(f"Exportado: {path}")
        self._offer_open(path)

    def _export_fail(self, prog: QProgressDialog, msg: str, path: Path) -> None:
        prog.close()
        if path.exists() and path.stat().st_size > 0 and "cancel" in msg.lower():
            self.state.notify(f"Exportação interrompida — parte salva em {path}")
            return
        QMessageBox.warning(self, "Exportar", msg)

    def _offer_open(self, path: Path) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("Concluído")
        box.setText(f"Arquivo salvo:\n{path}")
        open_btn = box.addButton("Abrir pasta", QMessageBox.ButtonRole.ActionRole)
        box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def download_selected(self) -> None:
        dev = self.view_device
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        recs = [r for r in (self._row_rec(x) for x in rows) if r]
        if not dev or not recs:
            self.state.notify("Selecione uma ou mais gravações na lista.")
            return
        folder = self.state.store.settings.exports()
        prog = QProgressDialog("Baixando do DVR…", "Cancelar", 0, 1000, self)
        prog.setWindowTitle("Baixar gravações")
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(0)

        def work(task):
            cli = IntelbrasClient(dev, timeout=20)
            saved, kept_dav = [], []
            tmpdir = Path(tempfile.mkdtemp(prefix="neuravision_"))
            for n, rec in enumerate(recs):
                base = (f"{safe_name(dev.name)}_{safe_name(dev.channel_name(rec.channel))}_"
                        f"{rec.start.strftime('%Y%m%d_%H%M%S')}")
                dav = tmpdir / (base + ".dav")

                def prog_cb(done, total, n=n):
                    frac = (done / total) if total else 0
                    task.progress.emit(((n + frac * 0.9) / len(recs),
                                        f"Arquivo {n + 1} de {len(recs)}"))

                cli.download_dav(rec, dav, prog_cb, cancel=lambda: task.cancelled)
                task.progress.emit(((n + 0.92) / len(recs), "Convertendo para MP4…"))
                mp4 = folder / (base + ".mp4")
                try:
                    dav_to_mp4(dav, mp4, cancel=lambda: task.cancelled)
                    saved.append(mp4)
                    dav.unlink(missing_ok=True)
                except Exception as e:  # noqa: BLE001
                    log.warning("Conversão .dav→mp4 falhou (%s); mantendo .dav", e)
                    final = folder / dav.name
                    dav.replace(final)
                    kept_dav.append(final)
            return saved, kept_dav

        def on_prog(v):
            frac, text = v
            prog.setValue(int(frac * 1000))
            prog.setLabelText(text)

        def on_done(res):
            prog.close()
            saved, kept = res
            msg = f"{len(saved)} arquivo(s) salvos em MP4 em {folder}"
            if kept:
                msg += (f"\n{len(kept)} arquivo(s) ficaram no formato original .dav "
                        f"(abra no Intelbras Player).")
            self.state.notify(msg.splitlines()[0])
            self._offer_open((saved or kept)[0])

        def on_fail(m):
            prog.close()
            QMessageBox.warning(self, "Baixar gravações", m)

        task = run_task(work, on_done, on_fail, on_prog)
        prog.canceled.connect(task.cancel)
        self._task = task

    def shutdown(self) -> None:
        for t in self.grid.tiles:
            t.stop()

    def keyPressEvent(self, e):  # noqa: N802
        if e.key() == Qt.Key.Key_Space:
            self.toggle_play()
        else:
            super().keyPressEvent(e)


__all__ = ["PlaybackPage"]
