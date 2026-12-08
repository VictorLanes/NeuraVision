from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from ..config import Store


class AppState(QObject):
    devices_changed = Signal()
    status = Signal(str)

    def __init__(self, store: Store):
        super().__init__()
        self.store = store

    def notify(self, text: str) -> None:
        self.status.emit(text)
