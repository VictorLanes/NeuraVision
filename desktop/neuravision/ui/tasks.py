"""Execução de tarefas demoradas (rede) fora da thread da interface."""
from __future__ import annotations

import logging
import threading
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QThread, Signal, Slot

from ..intelbras import DeviceError

log = logging.getLogger(__name__)
_running: set["Task"] = set()


class Task(QThread):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(object)

    def __init__(self, fn: Callable[["Task"], Any]):
        super().__init__()
        self.fn = fn
        self._cancel = threading.Event()
        _running.add(self)
        self.finished.connect(lambda: _running.discard(self))

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def run(self) -> None:
        try:
            self.done.emit(self.fn(self))
        except (DeviceError, InterruptedError) as e:
            self.failed.emit(str(e))
        except Exception as e:  # noqa: BLE001
            log.error("Falha em tarefa: %s\n%s", e, traceback.format_exc())
            self.failed.emit(f"Erro inesperado: {e}")


class _Relay(QObject):
    """Recebe os sinais na thread da interface e chama os callbacks Python lá.

    (Conectar sinais de outra thread direto a lambdas/funções faria o callback rodar
    na thread de trabalho e mexer na interface fora da thread principal.)"""

    def __init__(self, on_done, on_fail, on_progress):
        super().__init__()
        self.cbs = (on_done, on_fail, on_progress)

    @Slot(object)
    def done(self, v):
        if self.cbs[0]:
            self.cbs[0](v)

    @Slot(str)
    def failed(self, m):
        if self.cbs[1]:
            self.cbs[1](m)

    @Slot(object)
    def progress(self, v):
        if self.cbs[2]:
            self.cbs[2](v)


def run_task(fn, on_done=None, on_fail=None, on_progress=None) -> Task:
    t = Task(fn)
    relay = _Relay(on_done, on_fail, on_progress)  # criado na thread da interface
    t._relay = relay  # mantém vivo enquanto a tarefa existir
    t.done.connect(relay.done)
    t.failed.connect(relay.failed)
    t.progress.connect(relay.progress)
    t.start()
    return t
