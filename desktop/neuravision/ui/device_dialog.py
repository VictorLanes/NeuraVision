"""Cadastro / edição de equipamento (DVR/NVR Intelbras)."""
from __future__ import annotations

import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

from ..config import MODE_DDNS, MODE_LABELS, MODE_LOCAL, MODE_PUBLIC, Device
from ..intelbras import is_private, test_device
from . import theme
from .tasks import run_task

HINTS = {
    MODE_LOCAL: (
        "<b>Rede local</b> — o computador está na mesma rede do DVR.<br>"
        "Digite o IP do DVR (ex.: <b>192.168.1.108</b>). Veja em Menu ▸ Rede no próprio DVR.<br>"
        "Portas padrão Intelbras: <b>RTSP 554</b> (vídeo) e <b>HTTP 80</b> (busca de gravações)."
    ),
    MODE_PUBLIC: (
        "<b>Acesso pela internet com IP público.</b><br>"
        "No roteador do local, crie o redirecionamento de portas (Port Forwarding / "
        "Servidor Virtual / NAT) para o IP interno do DVR:<br>"
        "• <b>RTSP 554 TCP</b> → vídeo ao vivo e reprodução<br>"
        "• <b>HTTP 80 TCP</b> → busca em borda e download das gravações<br>"
        "Se a operadora bloquear 80/554, use portas externas diferentes (ex.: <b>8080</b> e "
        "<b>5554</b>) apontando para 80/554 do DVR, e informe aqui as portas externas.<br>"
        "Se o roteador recebe IP da faixa <b>100.64.x.x</b> (CGNAT), o redirecionamento não "
        "funciona: peça IP público à operadora ou use o modo DDNS com IP válido."
    ),
    MODE_DDNS: (
        "<b>Acesso pela internet com IP dinâmico (DDNS).</b><br>"
        "No DVR, ative o DDNS em Menu ▸ Rede ▸ DDNS (Intelbras DDNS, No-IP ou DynDNS) e "
        "digite aqui o domínio, ex.: <b>minhaloja.ddns-intelbras.com.br</b>.<br>"
        "O redirecionamento das portas <b>RTSP 554</b> e <b>HTTP 80</b> no roteador continua "
        "necessário (igual ao modo IP público).<br>"
        "Obs.: o acesso via <i>Intelbras Cloud</i> (P2P por número de série) é fechado e não "
        "usa RTSP — por isso o VMS usa DDNS + portas."
    ),
}

ADDR_LABEL = {MODE_LOCAL: "IP do DVR na rede", MODE_PUBLIC: "IP público do local",
              MODE_DDNS: "Domínio DDNS"}
ADDR_PH = {MODE_LOCAL: "192.168.1.108", MODE_PUBLIC: "200.150.10.20",
           MODE_DDNS: "minhaloja.ddns-intelbras.com.br"}


class DeviceDialog(QDialog):
    def __init__(self, device: Device | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Equipamento" if device else "Adicionar equipamento")
        self.setMinimumWidth(760)
        self.device = copy.deepcopy(device) if device else Device()
        self._task = None
        self._closed = False

        root = QHBoxLayout(self)
        root.setSpacing(16)
        left = QVBoxLayout()
        root.addLayout(left, 3)

        title = QLabel("Dados de acesso do DVR / NVR Intelbras")
        title.setObjectName("Title")
        left.addWidget(title)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(9)

        self.name = QLineEdit(self.device.name)
        self.name.setPlaceholderText("Ex.: Loja Centro")
        form.addRow("Nome", self.name)

        self.mode = QComboBox()
        for k, v in MODE_LABELS.items():
            self.mode.addItem(v, k)
        self.mode.setCurrentIndex(max(0, self.mode.findData(self.device.mode)))
        form.addRow("Conexão", self.mode)

        self.addr_label = QLabel()
        self.host = QLineEdit(self.device.host)
        form.addRow(self.addr_label, self.host)

        ports = QWidget()
        pl = QHBoxLayout(ports)
        pl.setContentsMargins(0, 0, 0, 0)
        self.rtsp_port = QSpinBox()
        self.rtsp_port.setRange(1, 65535)
        self.rtsp_port.setValue(self.device.rtsp_port)
        self.http_port = QSpinBox()
        self.http_port.setRange(1, 65535)
        self.http_port.setValue(self.device.http_port)
        self.https = QCheckBox("HTTPS")
        self.https.setChecked(self.device.https)
        self.https.setToolTip("Marque se a porta informada for HTTPS (ex.: 443)")
        for w, lbl in ((self.rtsp_port, "RTSP"), (self.http_port, "HTTP")):
            l_ = QLabel(lbl)
            l_.setProperty("muted", True)
            pl.addWidget(l_)
            pl.addWidget(w, 1)
        pl.addWidget(self.https)
        form.addRow("Portas", ports)

        self.user = QLineEdit(self.device.user)
        form.addRow("Usuário", self.user)

        pw = QWidget()
        pwl = QHBoxLayout(pw)
        pwl.setContentsMargins(0, 0, 0, 0)
        self.password = QLineEdit(self.device.password)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_pw = QPushButton()
        self.show_pw.setIcon(theme.icon("eye", theme.MUTED))
        self.show_pw.setCheckable(True)
        self.show_pw.setFixedWidth(38)
        self.show_pw.setToolTip("Mostrar senha")
        self.show_pw.toggled.connect(lambda on: self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        pwl.addWidget(self.password, 1)
        pwl.addWidget(self.show_pw)
        form.addRow("Senha", pw)

        self.channels = QSpinBox()
        self.channels.setRange(1, 128)
        self.channels.setValue(self.device.channels)
        self.channels.setToolTip("Preenchido automaticamente ao testar a conexão")
        form.addRow("Canais", self.channels)
        left.addLayout(form)

        self.model_lbl = QLabel(self._model_text())
        self.model_lbl.setProperty("muted", True)
        left.addWidget(self.model_lbl)

        btns = QHBoxLayout()
        self.test_btn = QPushButton(theme.icon("test", theme.ACCENT), "Testar conexão")
        self.test_btn.clicked.connect(self.run_test)
        btns.addWidget(self.test_btn)
        btns.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Salvar")
        save.setProperty("primary", True)
        save.setDefault(True)
        save.clicked.connect(self.on_save)
        btns.addWidget(cancel)
        btns.addWidget(save)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("O resultado do teste aparece aqui.")
        self.log.setMaximumHeight(150)
        left.addWidget(self.log)
        left.addLayout(btns)

        self.hint = QLabel()
        self.hint.setObjectName("Hint")
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.TextFormat.RichText)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.hint.setMinimumWidth(270)
        root.addWidget(self.hint, 2)

        self.mode.currentIndexChanged.connect(self._mode_changed)
        self._mode_changed()

    def _model_text(self) -> str:
        if self.device.model or self.device.serial:
            return f"Modelo: {self.device.model or '?'}   ·   Série: {self.device.serial or '?'}"
        return ""

    def _mode_changed(self) -> None:
        m = self.mode.currentData()
        self.addr_label.setText(ADDR_LABEL[m])
        self.host.setPlaceholderText(ADDR_PH[m])
        self.hint.setText(HINTS[m])

    def _collect(self) -> Device:
        d = self.device
        d.name = self.name.text().strip() or "DVR"
        d.mode = self.mode.currentData()
        host = self.host.text().strip()
        for pre in ("http://", "https://", "rtsp://"):
            if host.lower().startswith(pre):
                host = host[len(pre):]
        d.host = host.split("/")[0]
        d.rtsp_port = self.rtsp_port.value()
        d.http_port = self.http_port.value()
        d.https = self.https.isChecked()
        d.user = self.user.text().strip()
        d.password = self.password.text()
        d.channels = self.channels.value()
        return d

    def run_test(self) -> None:
        dev = copy.deepcopy(self._collect())
        if not dev.host:
            self.host.setFocus()
            return
        self.log.clear()
        self.test_btn.setEnabled(False)
        self.test_btn.setText("Testando…")

        def work(task):
            return test_device(dev, lambda s: task.progress.emit(s))

        self._task = run_task(work, self._test_done, self._test_fail, self._test_line)

    def _test_line(self, s: str) -> None:
        if not self._closed:
            self.log.appendPlainText(s)

    def _test_done(self, res) -> None:
        if self._closed:
            return
        self.test_btn.setEnabled(True)
        self.test_btn.setText("Testar conexão")
        if res.titles:
            self.device.channel_names = res.titles
            self.channels.setValue(len(res.titles))
        if res.info:
            self.device.model = res.info.get("deviceType") or res.info.get("type", "")
            self.device.serial = res.info.get("serialNumber", "")
            self.model_lbl.setText(self._model_text())
        self.log.appendPlainText("\nConexão OK ✔" if res.ok else "\nNão foi possível conectar.")

    def _test_fail(self, msg: str) -> None:
        if self._closed:
            return
        self.test_btn.setEnabled(True)
        self.test_btn.setText("Testar conexão")
        self.log.appendPlainText("✖ " + msg)

    def on_save(self) -> None:
        d = self._collect()
        if not d.host:
            QMessageBox.warning(self, "Equipamento", "Informe o IP ou domínio do equipamento.")
            return
        if d.mode != MODE_LOCAL and is_private(d.host):
            r = QMessageBox.question(
                self, "IP privado",
                f"{d.host} é um IP de rede interna e não funciona pela internet.\n"
                "Deseja mudar para 'Rede local'?")
            if r == QMessageBox.StandardButton.Yes:
                d.mode = MODE_LOCAL
        self.device = d
        self.accept()

    def done(self, r):  # noqa: D401
        self._closed = True
        if self._task and self._task.isRunning():
            self._task.cancel()
        super().done(r)
