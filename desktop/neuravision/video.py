"""Decodificação de vídeo RTSP (PyAV / FFmpeg) e exportação de gravações."""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Callable

import av
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from .intelbras import mask_url

log = logging.getLogger(__name__)

# Sem callback de log em Python: com decodificação multithread ele causa deadlock no GIL.
av.logging.set_level(None)


def rtsp_options(low_latency: bool = True) -> dict[str, str]:
    opts = {
        "rtsp_transport": "tcp",        # TCP atravessa NAT/roteador sem perda de pacotes
        "timeout": "10000000",          # 10 s (microssegundos)
        "allowed_media_types": "video",
    }
    if low_latency:
        opts.update({"fflags": "nobuffer", "flags": "low_delay", "max_delay": "300000"})
    return opts


def explain_av_error(e: Exception) -> str:
    s = str(e)
    low = s.lower()
    if "401" in s or "unauthorized" in low:
        return "Usuário ou senha incorretos"
    if "404" in s or "not found" in low:
        return "Canal inexistente ou sem gravação nesse horário"
    if "connection refused" in low:
        return "Conexão recusada (porta RTSP fechada?)"
    if "timed out" in low or "timeout" in low or "etimedout" in low:
        return "Sem resposta do equipamento (verifique rede/porta RTSP)"
    if "no route" in low or "unreachable" in low:
        return "Equipamento inalcançável"
    if "name or service" in low or "resolve" in low or "getaddrinfo" in low:
        return "Endereço/DDNS não encontrado"
    if "end of file" in low or "eof" in low:
        return "Transmissão encerrada"
    return s[:120]


def probe_rtsp(url: str, timeout: float = 10.0) -> tuple[bool, str]:
    try:
        c = av.open(url, options=rtsp_options(False), timeout=(timeout, timeout))
    except Exception as e:  # noqa: BLE001
        return False, explain_av_error(e)
    try:
        vs = c.streams.video[0]
        for frame in c.decode(vs):
            return True, f"{vs.codec_context.name.upper()} {frame.width}x{frame.height}"
        return False, "Conectou mas não recebeu imagem"
    except Exception as e:  # noqa: BLE001
        return False, explain_av_error(e)
    finally:
        c.close()


class StreamWorker(QThread):
    """Lê um RTSP e entrega QImages já redimensionadas para o tamanho do quadro."""

    frame_ready = Signal(QImage, float)     # imagem, segundos desde o início
    state_changed = Signal(str, str)        # estado, mensagem
    # estados: connecting | playing | error | ended | stopped

    def __init__(self, url: str, *, playback: bool = False, reconnect: bool = True):
        super().__init__()
        self.url = url
        self.playback = playback
        self.reconnect = reconnect and not playback
        self._stop = threading.Event()
        self.target_w = 640
        self.target_h = 360
        self.source_size = (0, 0)
        self.codec = ""

    def set_target(self, w: int, h: int) -> None:
        self.target_w, self.target_h = max(16, w), max(16, h)

    def stop(self) -> None:
        self._stop.set()

    def _fit(self, sw: int, sh: int) -> tuple[int, int]:
        tw, th = self.target_w, self.target_h
        if sw <= 0 or sh <= 0:
            return tw, th
        scale = min(tw / sw, th / sh, 1.0)
        w = max(16, int(sw * scale) // 2 * 2)
        h = max(16, int(sh * scale) // 2 * 2)
        return w, h

    def run(self) -> None:  # noqa: C901
        backoff = 2.0
        while not self._stop.is_set():
            self.state_changed.emit("connecting", "Conectando…")
            container = None
            try:
                container = av.open(self.url, options=rtsp_options(not self.playback),
                                    timeout=(12.0, 15.0))
                vs = container.streams.video[0]
                vs.thread_type = "AUTO"
                self.codec = vs.codec_context.name.upper()
                first_t = None
                announced = False
                for packet in container.demux(vs):
                    if self._stop.is_set():
                        break
                    try:
                        frames = packet.decode()
                    except av.error.InvalidDataError:
                        continue  # quadro corrompido: segue no próximo
                    for frame in frames:
                        if self._stop.is_set():
                            break
                        self.source_size = (frame.width, frame.height)
                        w, h = self._fit(frame.width, frame.height)
                        rgb = frame.reformat(width=w, height=h, format="rgb24")
                        plane = rgb.planes[0]
                        img = QImage(bytes(plane), w, h, plane.line_size,
                                     QImage.Format.Format_RGB888).copy()
                        t = frame.time if frame.time is not None else 0.0
                        if first_t is None:
                            first_t = t
                        if not announced:
                            self.state_changed.emit("playing", f"{self.codec} "
                                                    f"{frame.width}x{frame.height}")
                            announced = True
                            backoff = 2.0
                        self.frame_ready.emit(img, max(0.0, t - first_t))
                if self._stop.is_set():
                    break
                if self.playback:
                    self.state_changed.emit("ended", "Fim da gravação")
                    return
                self.state_changed.emit("error", "Transmissão interrompida")
            except Exception as e:  # noqa: BLE001
                msg = explain_av_error(e)
                log.info("Stream %s: %s", mask_url(self.url), e)
                self.state_changed.emit("error", msg)
                if not self.reconnect:
                    return
            finally:
                if container is not None:
                    try:
                        container.close()
                    except Exception:  # noqa: BLE001
                        pass
            if not self.reconnect:
                return
            # aguarda e reconecta
            end = time.monotonic() + backoff
            while time.monotonic() < end and not self._stop.is_set():
                time.sleep(0.1)
            backoff = min(backoff * 1.5, 20.0)
        self.state_changed.emit("stopped", "")


# ------------------------------------------------------------- exportação

def _remux(inp, out_path: Path, duration: float | None,
           progress: Callable[[float], None] | None, cancel: Callable[[], bool]) -> None:
    vs = inp.streams.video[0]
    out = av.open(str(out_path), "w", format="mp4")
    try:
        ostream = out.add_stream_from_template(vs)
        if ostream.codec_context.name == "hevc":
            ostream.codec_tag = "hvc1"  # reproduz no Windows/Fotos e celulares
        base = None
        last_dts = -1
        for packet in inp.demux(vs):
            if cancel():
                raise InterruptedError("Exportação cancelada")
            if packet.dts is None or packet.pts is None:
                continue
            if base is None:
                if not packet.is_keyframe:
                    continue  # começa sempre num quadro-chave
                base = packet.dts
            packet.dts -= base
            packet.pts -= base
            if packet.dts <= last_dts:
                continue
            last_dts = packet.dts
            packet.stream = ostream
            out.mux(packet)
            if progress and duration:
                t = float(packet.dts * vs.time_base)
                progress(min(1.0, t / duration))
                if t >= duration:
                    break
        if base is None:
            raise RuntimeError("Nenhum quadro de vídeo recebido")
    finally:
        out.close()


def dav_to_mp4(dav: Path, mp4: Path, cancel: Callable[[], bool] = lambda: False) -> Path:
    """Converte o .dav baixado do DVR para .mp4 sem recodificar."""
    inp = av.open(str(dav), format="dhav")
    try:
        _remux(inp, mp4, None, None, cancel)
    finally:
        inp.close()
    return mp4


def export_rtsp(url: str, mp4: Path, duration: float,
                progress: Callable[[float], None] | None = None,
                cancel: Callable[[], bool] = lambda: False) -> Path:
    """Grava um trecho da reprodução RTSP em .mp4 (leva o tempo real do trecho)."""
    inp = av.open(url, options=rtsp_options(False), timeout=(12.0, 20.0))
    try:
        _remux(inp, mp4, duration, progress, cancel)
    finally:
        inp.close()
    return mp4
