NEURAVISION VMS 2.1 — MANUAL DO USUÁRIO
=======================================

Sistema de monitoramento para computador (Windows 10/11, 64 bits) compatível com
DVR/NVR Intelbras (linhas MHDX, iMHDX, NVD e similares).


1. INSTALAÇÃO
-------------
- Execute "NeuraVision_Setup_2.1.0.exe" e siga o assistente; ou
- Descompacte "NeuraVision_2.1_Completa.zip" e abra "NeuraVision.exe" (versão portátil).
Na primeira abertura o sistema pede o cadastro do primeiro equipamento.


2. CADASTRAR UM EQUIPAMENTO (DVR/NVR)
-------------------------------------
Menu "Equipamentos" > "Adicionar". Preencha:

  Nome ............ como o local vai aparecer (ex.: Loja Centro)
  Conexão ......... Rede local / Internet — IP público / Internet — DDNS
  Endereço ........ IP do DVR, IP público do local ou domínio DDNS
  Porta RTSP ...... padrão 554  (vídeo ao vivo e reprodução)
  Porta HTTP ...... padrão 80   (busca de gravações, nomes das câmeras e download)
  Usuário/Senha ... os mesmos usados no DVR (ex.: admin)

Clique em "Testar conexão": o sistema confere o endereço, as duas portas, o login,
lê o modelo, o número de série e o nome de cada câmera, e abre o vídeo do canal 1.
Depois clique em "Salvar".

  REDE LOCAL — o computador está na mesma rede do DVR. Use o IP do DVR
  (ex.: 192.168.1.108), visto no próprio DVR em Menu > Rede.

  INTERNET COM IP PÚBLICO — no roteador do local, crie o redirecionamento de portas
  (Port Forwarding / Servidor Virtual / NAT) para o IP interno do DVR:
      RTSP 554 TCP  ->  IP do DVR porta 554
      HTTP 80  TCP  ->  IP do DVR porta 80
  Se a operadora bloquear 80 ou 554, use portas externas diferentes
  (ex.: 8080 -> 80 e 5554 -> 554) e informe no NeuraVision as portas EXTERNAS.
  Atenção: se o roteador recebe IP da faixa 100.64.x.x (CGNAT), o redirecionamento não
  funciona; peça IP público à operadora.

  INTERNET COM DDNS (IP dinâmico) — ative o DDNS no DVR (Menu > Rede > DDNS:
  Intelbras DDNS, No-IP ou DynDNS) e use o domínio no campo endereço
  (ex.: minhaloja.ddns-intelbras.com.br). O redirecionamento de portas no roteador
  continua necessário, igual ao modo IP público.

  Observação: o acesso "Intelbras Cloud" (P2P por número de série) é um serviço
  fechado da Intelbras e não usa RTSP; por isso o NeuraVision usa IP/DDNS + portas.

  Em alguns firmwares Intelbras é preciso deixar habilitados o RTSP e o CGI/API em
  Menu > Rede (ou Segurança > Serviços do sistema).


3. AO VIVO
----------
- Escolha o mosaico (1, 4, 9 ou 16 câmeras) nos botões do topo.
- Dê duplo clique numa câmera da lista (ou arraste-a para um quadro).
- Duplo clique no nome do equipamento (ou botão direito > "Abrir todas as câmeras")
  abre todas de uma vez.
- Duplo clique num quadro maximiza / volta ao mosaico.
- Botão direito no quadro: tirar foto, trocar stream principal (HD) / extra (leve),
  reconectar, esticar imagem, fechar.
- F11 = tela cheia (Esc para sair).
- No mosaico o sistema usa o stream extra (mais leve) e, ao maximizar, o principal (HD).
- Se a conexão cair, o quadro reconecta sozinho.
- O último mosaico aberto volta automaticamente na próxima vez.


4. REPRODUÇÃO (BUSCA EM BORDA)
------------------------------
As gravações são buscadas direto no HD do DVR ("em borda"), sem gravar nada no PC.
1. Escolha o equipamento, a data e o horário.
2. Marque até 4 câmeras (reprodução sincronizada).
3. Clique em "Buscar gravações".
4. A lista mostra cada arquivo (início, fim, tipo, tamanho) e a linha do tempo mostra as
   faixas: azul = contínua, amarelo = movimento/evento, vermelho = alarme.
5. Clique na linha do tempo para assistir daquele horário (roda do mouse = zoom,
   arrastar = mover) ou dê duplo clique numa gravação da lista.
Controles: voltar 30 s, reproduzir/pausar (barra de espaço), avançar 30 s, parar, foto.


5. SALVAR GRAVAÇÕES
-------------------
- "Baixar MP4" (lista): baixa os arquivos selecionados direto do DVR e converte para MP4
  (rápido). Se algum arquivo não puder ser convertido, ele fica no formato original .dav
  (abre no Intelbras Player).
- "Exportar trecho" (ícone de seta para cima): grava um trecho escolhido (até 2 h) em MP4;
  leva aproximadamente o mesmo tempo do trecho.
- As fotos ficam em Vídeos\NeuraVision\Fotos e as gravações em Vídeos\NeuraVision\Gravacoes
  (pastas alteráveis em Configurações, ícone de engrenagem).


6. PROBLEMAS COMUNS
-------------------
"Usuário ou senha incorretos" ... confira o login; o DVR bloqueia o usuário após várias
                                   tentativas erradas (aguarde ~30 min ou desbloqueie no DVR).
"Porta RTSP fechada" ............ redirecionamento 554 ausente no roteador ou RTSP
                                   desativado no DVR.
"Porta HTTP fechada" ............ redirecionamento 80 ausente; a busca de gravações não
                                   funciona sem essa porta.
"Comando não reconhecido" ....... habilite o CGI/API no DVR.
"Canal inexistente / sem gravação" o canal não existe ou não há gravação no horário.
Imagem travando pela internet ... use o stream extra (botão direito no quadro) e confira
                                   a velocidade de upload da internet do local.

As senhas ficam salvas criptografadas no computador (Windows DPAPI).
Registros para suporte: %APPDATA%\NeuraVision\logs
