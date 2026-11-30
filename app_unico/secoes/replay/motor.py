"""Cliente do motor: o Replay GC aberto neste PC (127.0.0.1:8771). O código antigo é quem faz o trabalho.

- Lista FECHADA de rotas (`ROTAS`): nada de caminho ou corpo livre; o corpo é montado pela `api.py` com campos conferidos.
- Ação real (planilha, Drive, excluir) fica em `ROTAS_REAIS`, que só o `agir` alcança e só `app_unico/caminho_replay.py` chama
  (dois passos, desligado). `mandar` não chega nelas. Chave da IA e `/api/sair` não existem aqui.
- `http.client` direto: não usa proxy do ambiente e não segue redirect.
- Replay fechado = 503 `replay_fechado`. Antes de escrever, confere que quem escuta a porta é o Replay.
"""
import http.client
import json
import os
import re
import urllib.parse

from app_unico import replay_exe
from app_unico.contrato import ErroDeRota

HOST = "127.0.0.1"
PORTA_PADRAO = 8771
LIMITE_RESPOSTA = 8 * 1024 * 1024
PRAZO_S = 15
PRAZO_LONGO_S = 60

# nome -> (caminho no Replay, prazo)
ROTAS = {
    "gerar": ("/api/gerar", PRAZO_S), "preparar": ("/api/preparar", PRAZO_LONGO_S), "extrair": ("/api/extrair", PRAZO_S),
    "veredito": ("/api/veredito", PRAZO_LONGO_S), "final": ("/api/final", PRAZO_LONGO_S),
    "parar": ("/api/parar", PRAZO_LONGO_S), "cancelar": ("/api/cancelar", PRAZO_LONGO_S), "pausa": ("/api/pausa", PRAZO_S),
    "frente": ("/api/frente", PRAZO_S), "abrir": ("/api/abrir", PRAZO_S), "pasta": ("/api/pasta", PRAZO_LONGO_S),
    "smurf_nova": ("/api/smurf/nova", PRAZO_S), "smurf_mais": ("/api/smurf/mais", PRAZO_S),
    "smurf_refazer": ("/api/smurf/refazer", PRAZO_S), "smurf_reler": ("/api/smurf/reler", PRAZO_S),
    "smurf_parar": ("/api/smurf/parar", PRAZO_LONGO_S), "smurf_pasta": ("/api/smurf/pasta", PRAZO_S),
    "voz_extrair": ("/api/voz/extrair", PRAZO_S), "voz_transcrever": ("/api/voz/transcrever", PRAZO_S),
    "voz_da_demo": ("/api/voz/da_demo", PRAZO_LONGO_S), "voz_prova": ("/api/voz/prova", 10 * 60),    # corta o áudio no ffmpeg
    "voz_abrir_prova": ("/api/voz/prova_arquivo", PRAZO_S), "chat_ler": ("/api/chat/ler", PRAZO_S),
    "chat_prova": ("/api/chat/prova", 15 * 60),                                  # pode esperar o login no admin
    # marcação do replay (voz e chat juntos; momentos), sem Drive
    "prova_partida": ("/api/prova_partida", 15 * 60), "prova_momentos": ("/api/prova_momentos", 10 * 60),
}
# ação real: só `app_unico/caminho_replay.py`
ROTAS_REAIS = {
    "planilha": ("/api/gravar", PRAZO_S), "drive_prova": ("/api/link_prova", 5 * 60), "drive_smurf": ("/api/smurf/drive", 10 * 60),
    "apagar_semana": ("/api/limpeza/semana", 5 * 60), "apagar_voz": ("/api/voz/apagar", PRAZO_LONGO_S),
    "apagar_smurf": ("/api/smurf/apagar", PRAZO_LONGO_S),
    "drive_prova_pronta": ("/api/prova_drive", 5 * 60), "nome": ("/api/nome", PRAZO_LONGO_S),
}
# nome -> (caminho de leitura, formato de cada pedaço que entra nele)
LEITURAS = {
    "smurf": ("/api/smurf", ()), "vozes": ("/api/voz", ()), "report": ("/api/report", ()), "drives": ("/api/drives", ()),
    "voz_item": ("/api/voz/item/{}", (r"voz_[0-9a-f]{8}",)),
    "voz_partida": ("/api/voz/partida/{}", (r"[0-9]{5,12}",)),
    "chat_partida": ("/api/chat/partida/{}", (r"[0-9]{5,12}",)),
}
AUDIOS = {
    "smurf": ("/smurf/audio/{}/{}/{}.mp3", (r"smurf_[0-9a-f]{8}", r"[0-9]{1,12}", r"[0-9]{5,12}|perfil")),
    "voz_partida": ("/voz/audio/{}/{}.mp3", (r"[0-9]{5,12}", r"[0-9]{15,20}")),
    "voz_avulsa": ("/voz/audio/{}.mp3", (r"voz_[0-9a-f]{8}",)),
}
LIMITE_AUDIO = 200 * 1024 * 1024


ao_nao_conectar = None          # o app liga aqui o "subir o Replay de novo" (`replay_servidor.iniciar`)


def _fechado() -> ErroDeRota:
    if ao_nao_conectar is not None:
        ao_nao_conectar()
    return ErroDeRota(503, "replay_fechado")


def sair() -> None:
    """Pede ao Replay para fechar. Só o `replay_servidor` chama, e só para o processo que o próprio app subiu."""
    _pedir("POST", "/api/sair", {}, PRAZO_S)


def porta():
    valor = replay_exe.variavel("APP_UNICO_REPLAY_PORTA")        # só em desenvolvimento/teste
    return int(valor) if valor else PORTA_PADRAO


def _pedir(metodo, caminho, corpo, prazo):
    """(status, objeto). `replay_fechado` só quando nem conectou; falha depois de conectar é `motor_sem_resposta`."""
    p = porta()
    con = http.client.HTTPConnection(HOST, p, timeout=prazo)
    try:
        try:
            con.connect()
        except OSError:
            raise _fechado() from None
        try:
            cab = {} if corpo is None else {"Content-Type": "application/json", "Origin": f"http://{HOST}:{p}"}
            con.request(metodo, caminho, None if corpo is None else json.dumps(corpo).encode("utf-8"), cab)
            r = con.getresponse()
            dados = r.read(LIMITE_RESPOSTA + 1)
            if len(dados) > LIMITE_RESPOSTA:
                raise ValueError("resposta grande")
            return r.status, json.loads(dados.decode("utf-8"))
        except (OSError, ValueError, http.client.HTTPException):
            raise ErroDeRota(502, "motor_sem_resposta") from None
    finally:
        con.close()


def estado():
    status, obj = _pedir("GET", "/api/estado", None, PRAZO_S)
    if status != 200 or not (isinstance(obj, dict) and isinstance(obj.get("fila"), list)
                             and isinstance(obj.get("biblioteca"), list) and {"atual", "pausada", "versao"} <= set(obj)):
        raise ErroDeRota(502, "nao_e_o_replay")
    return obj


def mandar(nome, corpo):
    return _escrever(ROTAS, nome, corpo)


def agir(nome, corpo):
    """AÇÃO REAL. Só o `caminho_replay`, depois da reserva no registro."""
    return _escrever(ROTAS_REAIS, nome, corpo)


def previa_limpeza(semana, jogador=""):
    """O que o "Limpar demos da semana" do Replay apagaria. Só leitura."""
    if not (re.fullmatch(r"Semana [0-9]{1,3}(?:_[0-9]{1,2})?", semana) and re.fullmatch(r"[0-9]{0,12}", jogador)):
        raise ErroDeRota(400, "pedido_invalido")
    consulta = urllib.parse.urlencode({"semana": semana, "jogador": jogador} if jogador else {"semana": semana})
    status, obj = _pedir("GET", "/api/limpeza/semana?" + consulta, None, PRAZO_LONGO_S)
    if status != 200 or not (isinstance(obj, dict) and isinstance(obj.get("partidas"), list)):
        raise ErroDeRota(409, "replay_recusou") if status < 500 else ErroDeRota(502, "replay_falhou")
    return obj


def _escrever(tabela, nome, corpo):
    caminho, prazo = tabela[nome]                 # nome fora da lista: KeyError (erro de programação)
    estado()                                      # só escreve se for mesmo o Replay
    status, obj = _pedir("POST", caminho, corpo, prazo)
    if status != 200:                             # o texto do erro pode ter nick ou caminho: só o código
        raise ErroDeRota(409, "replay_recusou") if status < 500 else ErroDeRota(502, "replay_falhou")
    return obj if isinstance(obj, dict) else {}          # o Replay responde "ok" na maioria das rotas


def _caminho(tabela, nome, pedacos):
    modelo, regras = tabela[nome]
    if len(pedacos) != len(regras) or not all(re.fullmatch(r, str(p)) for r, p in zip(regras, pedacos)):
        raise ErroDeRota(400, "pedido_invalido")
    return modelo.format(*pedacos)


def ler(nome, *pedacos):
    """Leitura de uma rota da lista. 404 do Replay = `nao_existe`."""
    status, obj = _pedir("GET", _caminho(LEITURAS, nome, pedacos), None, PRAZO_LONGO_S)
    if status == 404:
        raise ErroDeRota(404, "nao_existe")
    if status != 200 or not isinstance(obj, dict):
        raise ErroDeRota(502, "replay_falhou")
    return obj


def baixar_audio(nome, pedacos, destino):
    """Copia um MP3 do Replay para `destino` (pasta de arquivos do app), inteiro ou nada."""
    caminho, p = _caminho(AUDIOS, nome, pedacos), porta()
    con = http.client.HTTPConnection(HOST, p, timeout=PRAZO_LONGO_S)
    temp = destino + ".tmp"
    try:
        try:
            con.connect()
        except OSError:
            raise _fechado() from None
        try:
            con.request("GET", caminho)
            r = con.getresponse()
            if r.status == 404:
                raise ErroDeRota(404, "audio_nao_pronto")
            if r.status != 200 or r.getheader("Content-Type") != "audio/mpeg":
                raise ErroDeRota(502, "replay_falhou")
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            total = 0
            with open(temp, "wb") as f:
                for bloco in iter(lambda: r.read(1 << 16), b""):
                    total += len(bloco)
                    if total > LIMITE_AUDIO:
                        raise ValueError("áudio grande")
                    f.write(bloco)
            if r.length:                                  # a conexão caiu no meio
                raise ValueError("áudio incompleto")
            os.replace(temp, destino)
        except (OSError, ValueError, http.client.HTTPException):
            raise ErroDeRota(502, "motor_sem_resposta") from None
    finally:
        con.close()
        if os.path.exists(temp):
            try:
                os.remove(temp)
            except OSError:
                pass


def enviar_arquivo(caminho, nome, arquivo, partida):
    """O `/api/voz/enviar` do Replay (o "Escolher arquivo" da aba Voz): o conteúdo vai em pedaços, sem passar pela memória."""
    estado()                                      # só escreve se for mesmo o Replay
    p = porta()
    con = http.client.HTTPConnection(HOST, p, timeout=10 * 60)
    try:
        try:
            tamanho = os.path.getsize(caminho)
            f = open(caminho, "rb")
        except OSError:
            raise ErroDeRota(409, "arquivo_ilegivel") from None
        with f:
            try:
                con.connect()
            except OSError:
                raise _fechado() from None
            try:
                con.putrequest("POST", "/api/voz/enviar")
                for chave, valor in (("Origin", f"http://{HOST}:{p}"), ("Content-Type", "application/octet-stream"),
                                     ("Content-Length", str(tamanho)), ("X-Nome", urllib.parse.quote(nome)),
                                     ("X-Arquivo", urllib.parse.quote(arquivo)), ("X-Partida", partida)):
                    con.putheader(chave, valor)
                con.endheaders()
                falta = tamanho
                while falta:
                    bloco = f.read(min(falta, 1 << 20))
                    if not bloco:
                        raise ValueError("arquivo mudou")     # conexão fechada pela metade: o Replay descarta
                    con.send(bloco)
                    falta -= len(bloco)
                r = con.getresponse()
                obj = json.loads(r.read(LIMITE_RESPOSTA).decode("utf-8"))
            except (OSError, ValueError, http.client.HTTPException):
                raise ErroDeRota(502, "motor_sem_resposta") from None
        if r.status != 200 or not isinstance(obj, dict):
            raise ErroDeRota(409, "replay_recusou") if r.status < 500 else ErroDeRota(502, "replay_falhou")
        return obj
    finally:
        con.close()
