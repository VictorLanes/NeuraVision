from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from . import APP_NAME, APP_VERSION, COMPANY
from .config import Store, app_data_dir


def setup_logging() -> None:
    logdir = app_data_dir() / "logs"
    logdir.mkdir(exist_ok=True)
    h = RotatingFileHandler(logdir / "neuravision.log", maxBytes=2_000_000, backupCount=3,
                            encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(h)
    if sys.stderr:
        root.addHandler(logging.StreamHandler())


def selftest() -> int:
    """Usado no build (CI): confirma que Qt, FFmpeg e a janela abrem no executável."""
    import tempfile
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    tmp = tempfile.mkdtemp()
    os.environ["APPDATA"] = tmp
    os.environ["XDG_CONFIG_HOME"] = tmp
    import av
    from PySide6.QtWidgets import QApplication

    from .ui import theme
    from .ui.main_window import MainWindow
    app = QApplication(sys.argv)
    app.setStyleSheet(theme.QSS)
    w = MainWindow(Store())
    w.show()
    app.processEvents()
    ok = bool(av.codec.Codec("h264", "r")) and bool(av.codec.Codec("hevc", "r"))
    ok = ok and "dhav" in av.formats_available
    with open(os.path.join(tmp, "selftest.txt"), "w") as f:
        f.write(f"ok={ok} av={av.__version__}\n")
    print(f"selftest ok={ok} av={av.__version__}")
    return 0 if ok else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    setup_logging()
    logging.info("Iniciando %s %s", APP_NAME, APP_VERSION)
    if sys.platform == "win32":
        try:  # ícone próprio na barra de tarefas
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NeuraVision.VMS")
        except Exception:  # noqa: BLE001
            pass

    from PySide6.QtWidgets import QApplication

    from .ui import theme
    from .ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(COMPANY)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.QSS)
    app.setWindowIcon(theme.logo_icon())

    win = MainWindow(Store())
    win.show()
    code = app.exec()
    logging.info("Encerrando")
    logging.shutdown()
    # conexões RTSP presas em timeout não devem segurar o fechamento
    os._exit(code)


if __name__ == "__main__":
    sys.exit(main())
