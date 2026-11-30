"""Cliente do motor: o Replay GC aberto neste PC (127.0.0.1:8771). O código antigo é quem faz o trabalho.

- Lista FECHADA de rotas (`ROTAS`): nada de caminho ou corpo livre; o corpo é montado pela `api.py` com campos conferidos.
- Fora da lista de propósito (são ação real ou apagam): planilha (`/api/gravar`), Drive (`/api/link_prova`, `/api/smurf/drive`
  e o campo `drive`), limpar/excluir (`/api/limpeza*`, `/api/voz/apagar`, `/api/smurf/apagar`), chave da IA e `/api/sair`.
- `http.client` direto: não usa proxy do ambiente e não segue redirect.
- Replay fechado = 503 `replay_fechado`. Antes de escrever, confere que quem escuta a porta é o Replay.
"""
import http.client
import json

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
}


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
            raise ErroDeRota(503, "replay_fechado") from None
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
    caminho, prazo = ROTAS[nome]                  # nome fora da lista: KeyError (erro de programação)
    estado()                                      # só escreve se for mesmo o Replay
    status, obj = _pedir("POST", caminho, corpo, prazo)
    if status != 200:                             # o texto do erro pode ter nick ou caminho: só o código
        raise ErroDeRota(409, "replay_recusou") if status < 500 else ErroDeRota(502, "replay_falhou")
    return obj if isinstance(obj, dict) else {}          # o Replay responde "ok" na maioria das rotas
