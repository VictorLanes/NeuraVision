"""Armazenamento de dispositivos e preferências.

Os dados ficam em %APPDATA%\\NeuraVision\\config.json. No Windows a senha de
cada equipamento é protegida com DPAPI (só o próprio usuário do Windows
consegue ler); em outros sistemas é apenas codificada em base64.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

# ----------------------------------------------------------------- pastas


def app_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    d = base / "NeuraVision"
    d.mkdir(parents=True, exist_ok=True)
    return d


def default_media_dir() -> Path:
    for name in ("Videos", "Vídeos"):
        p = Path.home() / name
        if p.exists():
            return p / "NeuraVision"
    return Path.home() / "NeuraVision"


# ----------------------------------------------------------- proteção senha

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _blob(data: bytes) -> _Blob:
        buf = ctypes.create_string_buffer(data, len(data))
        return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))

    def _dpapi(data: bytes, encrypt: bool) -> bytes:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        src, out = _blob(data), _Blob()
        fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
        if encrypt:
            ok = fn(ctypes.byref(src), "NeuraVision", None, None, None, 0, ctypes.byref(out))
        else:
            ok = fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out))
        if not ok:
            raise OSError("DPAPI falhou")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            kernel32.LocalFree(out.pbData)

    def protect(text: str) -> str:
        if not text:
            return ""
        return "dpapi:" + base64.b64encode(_dpapi(text.encode("utf-8"), True)).decode()

    def unprotect(value: str) -> str:
        if not value:
            return ""
        if value.startswith("dpapi:"):
            try:
                return _dpapi(base64.b64decode(value[6:]), False).decode("utf-8")
            except Exception:  # noqa: BLE001 - config copiada de outro PC
                log.warning("Não foi possível descriptografar uma senha (config de outro usuário?)")
                return ""
        if value.startswith("b64:"):
            return base64.b64decode(value[4:]).decode("utf-8")
        return value
else:
    def protect(text: str) -> str:
        return "b64:" + base64.b64encode(text.encode("utf-8")).decode() if text else ""

    def unprotect(value: str) -> str:
        if value.startswith("b64:"):
            return base64.b64decode(value[4:]).decode("utf-8")
        return value


# ----------------------------------------------------------------- modelos

MODE_LOCAL = "local"
MODE_PUBLIC = "publico"
MODE_DDNS = "ddns"

MODE_LABELS = {
    MODE_LOCAL: "Rede local (IP privado)",
    MODE_PUBLIC: "Internet — IP público",
    MODE_DDNS: "Internet — DDNS (domínio)",
}


@dataclass
class Device:
    name: str = "Novo DVR"
    mode: str = MODE_LOCAL
    host: str = ""
    rtsp_port: int = 554
    http_port: int = 80
    https: bool = False
    user: str = "admin"
    password: str = ""
    channels: int = 4
    channel_names: list[str] = field(default_factory=list)
    model: str = ""
    serial: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def channel_name(self, ch: int) -> str:
        """ch é 1-based."""
        if 0 < ch <= len(self.channel_names) and self.channel_names[ch - 1].strip():
            return self.channel_names[ch - 1].strip()
        return f"Câmera {ch:02d}"

    @property
    def address(self) -> str:
        return self.host.strip()

    def to_json(self) -> dict:
        d = asdict(self)
        d["password"] = protect(self.password)
        return d

    @classmethod
    def from_json(cls, d: dict) -> "Device":
        d = dict(d)
        d["password"] = unprotect(d.get("password", ""))
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})


@dataclass
class Settings:
    snapshot_dir: str = ""
    export_dir: str = ""
    live_layout: int = 4
    live_tiles: list = field(default_factory=list)  # [[device_id, canal], ...]
    stretch_video: bool = False
    grid_substream: bool = True

    def snapshots(self) -> Path:
        p = Path(self.snapshot_dir) if self.snapshot_dir else default_media_dir() / "Fotos"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def exports(self) -> Path:
        p = Path(self.export_dir) if self.export_dir else default_media_dir() / "Gravacoes"
        p.mkdir(parents=True, exist_ok=True)
        return p


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or app_data_dir() / "config.json"
        self.devices: list[Device] = []
        self.settings = Settings()
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            log.exception("config.json inválido — fazendo backup e começando do zero")
            self.path.rename(self.path.with_suffix(".json.bak"))
            return
        self.devices = [Device.from_json(d) for d in data.get("devices", [])]
        s = data.get("settings", {})
        known = {f for f in Settings.__dataclass_fields__}
        self.settings = Settings(**{k: v for k, v in s.items() if k in known})

    def save(self) -> None:
        data = {
            "devices": [d.to_json() for d in self.devices],
            "settings": asdict(self.settings),
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def get(self, device_id: str) -> Device | None:
        return next((d for d in self.devices if d.id == device_id), None)

    def upsert(self, dev: Device) -> None:
        for i, d in enumerate(self.devices):
            if d.id == dev.id:
                self.devices[i] = dev
                break
        else:
            self.devices.append(dev)
        self.save()

    def remove(self, device_id: str) -> None:
        self.devices = [d for d in self.devices if d.id != device_id]
        self.settings.live_tiles = [t for t in self.settings.live_tiles if t and t[0] != device_id]
        self.save()
