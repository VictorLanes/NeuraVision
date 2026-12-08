from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .. import APP_NAME, APP_VERSION
from ..config import Store
from . import theme
from .device_dialog import DeviceDialog
from .devices_page import DevicesPage
from .live_page import LivePage, tool
from .playback_page import PlaybackPage
from .settings_dialog import SettingsDialog
from .state import AppState
from .video_widgets import all_workers_stopped

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, store: Store):
        super().__init__()
        self.state = AppState(store)
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.setWindowIcon(theme.logo_icon())
        self.resize(1440, 860)

        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)

        # ------------------------------------------------------- cabeçalho
        self.header = QWidget()
        self.header.setObjectName("Header")
        self.header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(14, 8, 14, 8)
        logo = QLabel()
        logo.setPixmap(theme.logo_pixmap(34))
        hl.addWidget(logo)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        b1 = QLabel("NEURAVISION")
        b1.setObjectName("Brand")
        b2 = QLabel("VMS · DVR/NVR Intelbras")
        b2.setObjectName("BrandSub")
        brand.addWidget(b1)
        brand.addWidget(b2)
        hl.addLayout(brand)
        hl.addSpacing(30)

        self.nav = QButtonGroup(self)
        self.stack = QStackedWidget()
        self.live = LivePage(self.state)
        self.playback = PlaybackPage(self.state)
        self.devices = DevicesPage(self.state)
        for i, (name, ic, page) in enumerate((("Ao vivo", "live", self.live),
                                              ("Reprodução", "playback", self.playback),
                                              ("Equipamentos", "devices", self.devices))):
            b = QToolButton()
            b.setObjectName("NavButton")
            b.setText(f"  {name}")
            b.setIcon(theme.icon(ic, theme.ACCENT))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav.addButton(b, i)
            hl.addWidget(b)
            self.stack.addWidget(page)
        self.nav.idClicked.connect(self.stack.setCurrentIndex)
        hl.addStretch(1)
        self.clock = QLabel()
        self.clock.setObjectName("Muted")
        hl.addWidget(self.clock)
        gear = tool("settings", "Configurações")
        gear.clicked.connect(self.open_settings)
        hl.addWidget(gear)
        cl.addWidget(self.header)
        cl.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.statusBar().showMessage("Pronto.")
        self.state.status.connect(lambda t: self.statusBar().showMessage(t, 8000))

        # ------------------------------------------------------------ sinais
        self.live.request_add_device.connect(self.add_device)
        self.live.request_edit_device.connect(self.edit_device)
        self.live.request_remove_device.connect(self.remove_device)
        self.live.request_fullscreen.connect(self.toggle_fullscreen)
        self.devices.request_add.connect(self.add_device)
        self.devices.request_edit.connect(self.edit_device)
        self.devices.request_remove.connect(self.remove_device)
        self.devices.request_open_live.connect(self._open_live)

        QShortcut(QKeySequence("F11"), self, self.toggle_fullscreen)
        QShortcut(QKeySequence("Esc"), self, self._exit_fullscreen)

        t = QTimer(self)
        t.timeout.connect(lambda: self.clock.setText(datetime.now().strftime("%d/%m/%Y  %H:%M:%S")))
        t.start(1000)
        self.clock.setText(datetime.now().strftime("%d/%m/%Y  %H:%M:%S"))

        start = 0 if store.devices else 2
        self.nav.button(start).setChecked(True)
        self.stack.setCurrentIndex(start)
        if not store.devices:
            QTimer.singleShot(400, self.add_device)

    # ------------------------------------------------------- equipamentos
    def add_device(self) -> None:
        dlg = DeviceDialog(None, self)
        if dlg.exec():
            self.state.store.upsert(dlg.device)
            self.state.devices_changed.emit()
            self.state.notify(f"Equipamento '{dlg.device.name}' adicionado.")
            self._open_live(dlg.device.id)

    def edit_device(self, dev_id: str) -> None:
        dev = self.state.store.get(dev_id)
        if not dev:
            return
        dlg = DeviceDialog(dev, self)
        if dlg.exec():
            self.state.store.upsert(dlg.device)
            self.state.devices_changed.emit()
            self.state.notify(f"Equipamento '{dlg.device.name}' atualizado.")

    def remove_device(self, dev_id: str) -> None:
        dev = self.state.store.get(dev_id)
        if not dev:
            return
        r = QMessageBox.question(self, "Remover", f"Remover o equipamento '{dev.name}'?")
        if r == QMessageBox.StandardButton.Yes:
            self.state.store.remove(dev_id)
            self.state.devices_changed.emit()

    def _open_live(self, dev_id: str) -> None:
        self.nav.button(0).setChecked(True)
        self.stack.setCurrentIndex(0)
        self.live.open_device(dev_id)

    def open_settings(self) -> None:
        if SettingsDialog(self.state.store, self).exec():
            st = self.state.store.settings
            for grid in (self.live.grid, self.playback.grid):
                for t in grid.tiles:
                    t.stretch = st.stretch_video
                    t.update()
            self.live.refresh_streams()

    # --------------------------------------------------------- tela cheia
    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self._exit_fullscreen()
        else:
            self.header.hide()
            self.statusBar().hide()
            self.showFullScreen()

    def _exit_fullscreen(self) -> None:
        if self.isFullScreen():
            self.header.show()
            self.statusBar().show()
            self.showNormal()

    def closeEvent(self, e):  # noqa: N802
        self.live.shutdown()
        self.playback.shutdown()
        self.state.store.save()
        all_workers_stopped(800)
        super().closeEvent(e)
