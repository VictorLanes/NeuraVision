"""Comunicação com DVR/NVR Intelbras (linha MHDX/iMHDX/NVD — protocolo Dahua).

* Vídeo ao vivo e reprodução: RTSP (porta padrão 554)
    ao vivo:    rtsp://usr:senha@host:554/cam/realmonitor?channel=1&subtype=0
    reprodução: rtsp://usr:senha@host:554/cam/playback?channel=1&starttime=AAAA_MM_DD_hh_mm_ss&endtime=...
* Busca de gravações em borda, informações e download: API HTTP/CGI (porta padrão 80)
    /cgi-bin/mediaFileFind.cgi  (factory.create → findFile → findNextFile → close/destroy)
    /cgi-bin/RPC_Loadfile/<caminho do arquivo .dav>
"""
from __future__ import annotations

import ipaddress
import logging
import socket
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import requests
from requests.auth import HTTPBasicAuth, HTTPDigestAuth

from .config import Device

log = logging.getLogger(__name__)

CGI_TIME = "%Y-%m-%d %H:%M:%S"
RTSP_TIME = "%Y_%m_%d_%H_%M_%S"

MAIN_STREAM = 0
SUB_STREAM = 1


class DeviceError(Exception):
    """Erro com mensagem já pronta para mostrar ao usuário."""


# ------------------------------------------------------------------- RTSP

def _cred(dev: Device) -> str:
    if not dev.user:
        return ""
    return f"{quote(dev.user, safe='')}:{quote(dev.password, safe='')}@"


def _host(dev: Device) -> str:
    h = dev.address
    if ":" in h and not h.startswith("["):  # IPv6
        h = f"[{h}]"
    return h


def live_url(dev: Device, channel: int, subtype: int = MAIN_STREAM) -> str:
    return (f"rtsp://{_cred(dev)}{_host(dev)}:{dev.rtsp_port}"
            f"/cam/realmonitor?channel={channel}&subtype={subtype}")


def playback_url(dev: Device, channel: int, start: datetime, end: datetime,
                 subtype: int = MAIN_STREAM) -> str:
    return (f"rtsp://{_cred(dev)}{_host(dev)}:{dev.rtsp_port}"
            f"/cam/playback?channel={channel}&subtype={subtype}"
            f"&starttime={start.strftime(RTSP_TIME)}&endtime={end.strftime(RTSP_TIME)}")


def mask_url(url: str) -> str:
    """Esconde usuário/senha para logs."""
    if "@" in url and "://" in url:
        scheme, rest = url.split("://", 1)
        return f"{scheme}://***@{rest.split('@', 1)[1]}"
    return url


# ---------------------------------------------------------- diagnóstico rede

def is_private(addr: str) -> bool:
    try:
        return ipaddress.ip_address(addr).is_private
    except ValueError:
        return False


def resolve(host: str) -> str:
    try:
        return socket.getaddrinfo(host, None)[0][4][0]
    except socket.gaierror as e:
        raise DeviceError(f"Não consegui resolver o endereço '{host}'. "
                          f"Confira o domínio DDNS/IP digitado. ({e.strerror})") from e


def port_open(host: str, port: int, timeout: float = 4.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


# --------------------------------------------------------------- gravações

FLAG_LABELS = {"Event": "Evento", "Timing": "Contínua", "Manual": "Manual",
               "Marker": "Marcada", "Motion": "Movimento", "Alarm": "Alarme"}


@dataclass
class Recording:
    channel: int  # 1-based
    start: datetime
    end: datetime
    path: str = ""
    size: int = 0
    flags: list[str] = field(default_factory=list)
    events: list[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        ev = " ".join(self.events + self.flags).lower()
        if "alarm" in ev:
            return "alarm"
        if "motion" in ev or "videomotion" in ev or "smartmotion" in ev or "ivs" in ev:
            return "motion"
        if "event" in ev:
            return "motion"
        return "regular"

    @property
    def kind_label(self) -> str:
        return {"alarm": "Alarme", "motion": "Movimento", "regular": "Contínua"}[self.kind]

    @property
    def duration(self) -> float:
        return (self.end - self.start).total_seconds()


def parse_kv(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


class IntelbrasClient:
    def __init__(self, dev: Device, timeout: float = 8.0):
        self.dev = dev
        self.timeout = timeout
        scheme = "https" if dev.https else "http"
        self.base = f"{scheme}://{_host(dev)}:{dev.http_port}"
        self.session = requests.Session()
        self.session.verify = False  # DVRs usam certificado autoassinado
        self.session.auth = HTTPDigestAuth(dev.user, dev.password)
        self._basic_tried = False
        requests.packages.urllib3.disable_warnings()  # type: ignore[attr-defined]

    # ------------------------------------------------------------ base
    def _request(self, path: str, params: dict | None = None, stream: bool = False):
        url = self.base + path
        try:
            r = self.session.get(url, params=params, timeout=self.timeout, stream=stream)
            if r.status_code == 401 and not self._basic_tried and "basic" in r.headers.get(
                    "WWW-Authenticate", "").lower():
                self._basic_tried = True
                self.session.auth = HTTPBasicAuth(self.dev.user, self.dev.password)
                r = self.session.get(url, params=params, timeout=self.timeout, stream=stream)
        except requests.exceptions.SSLError as e:
            raise DeviceError("Falha no HTTPS do equipamento. Desmarque 'Usar HTTPS' "
                              "ou confira a porta.") from e
        except requests.exceptions.ConnectTimeout as e:
            raise DeviceError(f"Tempo esgotado conectando em {self.dev.address}:"
                              f"{self.dev.http_port}. Verifique o IP/DDNS e se a porta HTTP "
                              f"está liberada no roteador.") from e
        except requests.exceptions.ConnectionError as e:
            raise DeviceError(f"Não foi possível conectar em {self.dev.address}:"
                              f"{self.dev.http_port} (porta HTTP). Verifique endereço, "
                              f"porta e o redirecionamento no roteador.") from e
        except requests.exceptions.ReadTimeout as e:
            raise DeviceError("O equipamento demorou demais para responder.") from e
        if r.status_code == 401:
            raise DeviceError("Usuário ou senha incorretos (ou usuário bloqueado "
                              "por tentativas no DVR).")
        if r.status_code == 403:
            raise DeviceError("Acesso negado pelo equipamento. Verifique as permissões "
                              "do usuário no DVR.")
        if r.status_code == 404:
            raise DeviceError("O equipamento não reconheceu o comando (API CGI desativada "
                              "ou modelo sem suporte). Em alguns firmwares é preciso "
                              "habilitar o CGI em Segurança > Serviços do sistema.")
        if r.status_code >= 400:
            raise DeviceError(f"O equipamento respondeu com erro HTTP {r.status_code}.")
        return r

    def _get(self, path: str, params: dict | None = None) -> str:
        r = self._request(path, params)
        # DVRs mandam UTF-8 sem declarar charset (nomes com acento: "Portão")
        try:
            text = r.content.decode("utf-8").strip()
        except UnicodeDecodeError:
            text = r.content.decode("latin-1").strip()
        if text.lower().startswith("error"):
            raise DeviceError(f"O equipamento recusou o comando: {text[:120]}")
        return text

    # ------------------------------------------------------------ info
    def device_info(self) -> dict[str, str]:
        info: dict[str, str] = {}
        info.update(parse_kv(self._get("/cgi-bin/magicBox.cgi", {"action": "getSystemInfo"})))
        for action, key in (("getDeviceType", "type"), ("getSoftwareVersion", "version")):
            try:
                kv = parse_kv(self._get("/cgi-bin/magicBox.cgi", {"action": action}))
                if kv:
                    info[key] = next(iter(kv.values()))
            except DeviceError:
                pass
        return info

    def channel_titles(self) -> list[str]:
        text = self._get("/cgi-bin/configManager.cgi",
                         {"action": "getConfig", "name": "ChannelTitle"})
        titles: dict[int, str] = {}
        for k, v in parse_kv(text).items():
            # table.ChannelTitle[0].Name=CAM 1
            if k.endswith(".Name") and "[" in k:
                idx = int(k.split("[", 1)[1].split("]", 1)[0])
                titles[idx] = v
        return [titles[i] for i in sorted(titles)]

    # ------------------------------------------------------------ busca
    def find_recordings(self, channel: int, start: datetime, end: datetime,
                        cancel: Callable[[], bool] = lambda: False) -> list[Recording]:
        obj = parse_kv(self._get("/cgi-bin/mediaFileFind.cgi",
                                 {"action": "factory.create"})).get("result")
        if not obj:
            raise DeviceError("O equipamento não abriu a busca de gravações.")
        results: list[Recording] = []
        try:
            q = (f"action=findFile&object={obj}&condition.Channel={channel}"
                 f"&condition.StartTime={quote(start.strftime(CGI_TIME))}"
                 f"&condition.EndTime={quote(end.strftime(CGI_TIME))}"
                 f"&condition.Types[0]=dav")
            r = self._request("/cgi-bin/mediaFileFind.cgi?" + q)
            if r.text.strip().lower().startswith("error"):
                # Sem gravações no período também retorna Error em vários firmwares
                log.info("findFile retornou erro (provavelmente sem gravações): %s", r.text[:80])
                return []
            while not cancel():
                text = self._get("/cgi-bin/mediaFileFind.cgi",
                                 {"action": "findNextFile", "object": obj, "count": 100})
                kv = parse_kv(text)
                found = int(kv.get("found", "0") or 0)
                for i in range(found):
                    p = f"items[{i}]."
                    try:
                        rec = Recording(
                            channel=channel,
                            start=datetime.strptime(kv[p + "StartTime"], CGI_TIME),
                            end=datetime.strptime(kv[p + "EndTime"], CGI_TIME),
                            path=kv.get(p + "FilePath", ""),
                            size=int(kv.get(p + "Length", "0") or 0),
                            flags=[v for k, v in kv.items() if k.startswith(p + "Flags[")],
                            events=[v for k, v in kv.items() if k.startswith(p + "Events[")],
                        )
                    except (KeyError, ValueError):
                        continue
                    results.append(rec)
                if found < 100:
                    break
        finally:
            for action in ("close", "destroy"):
                try:
                    self._get("/cgi-bin/mediaFileFind.cgi", {"action": action, "object": obj})
                except DeviceError:
                    pass
        results.sort(key=lambda r: r.start)
        return results

    # ---------------------------------------------------------- download
    def download_dav(self, rec: Recording, dest: Path,
                     progress: Callable[[int, int], None] | None = None,
                     cancel: Callable[[], bool] = lambda: False) -> Path:
        if not rec.path:
            raise DeviceError("Gravação sem caminho de arquivo no DVR.")
        saved_timeout = self.timeout
        self.timeout = 30
        try:
            r = self._request("/cgi-bin/RPC_Loadfile" + quote(rec.path), stream=True)
        finally:
            self.timeout = saved_timeout
        total = int(r.headers.get("Content-Length", rec.size or 0) or 0)
        done = 0
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            for chunk in r.iter_content(256 * 1024):
                if cancel():
                    r.close()
                    raise DeviceError("Download cancelado.")
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        if done == 0:
            raise DeviceError("O equipamento não enviou o arquivo.")
        return dest


# ------------------------------------------------------- diagnóstico completo

@dataclass
class TestResult:
    ok: bool
    lines: list[str]
    info: dict = field(default_factory=dict)
    titles: list[str] = field(default_factory=list)


def test_device(dev: Device, log_line: Callable[[str], None] = lambda s: None) -> TestResult:
    """Testa DNS, portas, API e RTSP. Usado no botão 'Testar conexão'."""
    lines: list[str] = []

    def say(s: str):
        lines.append(s)
        log_line(s)

    if not dev.address:
        return TestResult(False, ["Informe o IP ou domínio do equipamento."])

    try:
        ip = resolve(dev.address)
    except DeviceError as e:
        say("✖ " + str(e))
        return TestResult(False, lines)
    if ip != dev.address:
        say(f"✔ Domínio {dev.address} → {ip}")
    if dev.mode != "local" and is_private(ip):
        say(f"⚠ {ip} é um IP privado (rede interna). Pela internet use o IP público "
            f"ou o DDNS do local.")

    http_ok = port_open(ip, dev.http_port)
    say(("✔" if http_ok else "✖") + f" Porta HTTP {dev.http_port} "
        + ("aberta" if http_ok else "fechada / sem resposta"))
    rtsp_ok = port_open(ip, dev.rtsp_port)
    say(("✔" if rtsp_ok else "✖") + f" Porta RTSP {dev.rtsp_port} "
        + ("aberta" if rtsp_ok else "fechada / sem resposta"))

    info: dict = {}
    titles: list[str] = []
    api_ok = False
    if http_ok:
        try:
            cli = IntelbrasClient(dev)
            info = cli.device_info()
            api_ok = True
            model = info.get("deviceType") or info.get("type") or "?"
            say(f"✔ Login OK — modelo {model}, série {info.get('serialNumber', '?')}")
            try:
                titles = cli.channel_titles()
                if titles:
                    say(f"✔ {len(titles)} canais encontrados")
            except DeviceError as e:
                say("⚠ Não li os nomes dos canais: " + str(e))
        except DeviceError as e:
            say("✖ API: " + str(e))

    rtsp_stream_ok = False
    if rtsp_ok:
        from .video import probe_rtsp
        ok, msg = probe_rtsp(live_url(dev, 1, SUB_STREAM))
        rtsp_stream_ok = ok
        say(("✔ Vídeo RTSP canal 1: " if ok else "✖ Vídeo RTSP: ") + msg)

    if not http_ok and not rtsp_ok and dev.mode != "local":
        say("Dica: no roteador do local, redirecione as portas RTSP e HTTP para o IP "
            "interno do DVR (Port Forwarding / Virtual Server).")
    return TestResult(rtsp_stream_ok or api_ok, lines, info, titles)


def wait(seconds: float, cancel: Callable[[], bool]) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cancel():
            return False
        time.sleep(0.1)
    return True
