# NeuraVision VMS — Desktop (Windows)

VMS para DVR/NVR Intelbras: ao vivo via RTSP, busca de gravações em borda (API CGI do
equipamento), reprodução sincronizada com linha do tempo, download/exportação em MP4.

Stack: Python 3.12 · PySide6 (Qt 6) · PyAV (FFmpeg) · requests.

## Rodar em desenvolvimento

```bat
cd desktop
pip install -r requirements.txt
python run.py
```

## Gerar o executável e o instalador

Automático: cada push que altera `desktop/` roda o workflow
`.github/workflows/desktop-windows.yml`, que gera e publica em **Releases**:

- `NeuraVision_Setup_<versão>.exe` (instalador)
- `NeuraVision_<versão>_Completa.zip` (portátil)

Manual (no Windows): `pip install pyinstaller` → `pyinstaller --noconfirm neuravision.spec`
→ `iscc installer.iss` (Inno Setup 6).

## Comunicação com o equipamento

| Função | Protocolo | Porta padrão | Caminho |
|---|---|---|---|
| Ao vivo | RTSP/TCP | 554 | `/cam/realmonitor?channel=N&subtype=0\|1` |
| Reprodução | RTSP/TCP | 554 | `/cam/playback?channel=N&starttime=AAAA_MM_DD_hh_mm_ss&endtime=…` |
| Info / nomes das câmeras | HTTP (Digest) | 80 | `magicBox.cgi`, `configManager.cgi?name=ChannelTitle` |
| Busca em borda | HTTP (Digest) | 80 | `mediaFileFind.cgi` (factory.create → findFile → findNextFile) |
| Download | HTTP (Digest) | 80 | `RPC_Loadfile/<arquivo .dav>` → convertido para MP4 (demuxer `dhav` do FFmpeg) |

Versão em `neuravision/__init__.py`. Configuração do usuário em
`%APPDATA%\NeuraVision\config.json` (senhas com DPAPI); logs em `%APPDATA%\NeuraVision\logs`.
