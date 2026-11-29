"""Faixa VOZ do Smurf único (passo 2). Preparo e leitura: nada aqui baixa demo nem abre navegador por conta própria.

Reaproveita o `smurf.py` do Replay (comparação de 2 a 4 perfis, 3 listadas/2 baixadas, "Baixar mais uma", demo vencida,
exclusão em 2 h) por adaptador: `adaptador.replay()`. As regras abaixo vêm de lá e só são EXPOSTAS e TESTADAS aqui:
  - 2 h: comparação parada e sem uso há `VALIDADE` (7200 s) é apagada junto com as demos que ela baixou (`limpar_velhas`).
  - 7 dias: a demo vencida vira o estado `vencida` com o código `vencida_7_dias` e o texto "Passou dos 7 dias...".
  - Letras: a tela manda LETRAS ("A", "B"...). O ID da GC de cada letra vem da ficha lida (`emac.gc_id`); qualquer campo de ID
    no pedido é recusado.

Escopos (contrato em app_unico/LEIAME.md):
  ROTAS_LER   só lê o que já existe (estado, regras, ambiente, áudio por ID opaco).
  ROTAS_AGIR  tudo o que cria ou muda a comparação, baixa demo ou apaga arquivo. Até o passo 8 o servidor responde 501 e nem
              chama a função (as funções existem e estão testadas direto). Nada aqui é ação real na GC ou no EMAC: é o trabalho
              de LER o admin e baixar demo, que abre o Chrome do Replay e precisa do Celso logado.

Ligação com a ficha aberta (`da_ficha`): cada conta fica guardada só por PSEUDÔNIMO (HMAC-SHA256 com sal local por instalação),
nunca a Steam solta. É pseudonimização, não anonimização: quem tiver o arquivo e o sal refaz a conta pela Steam.

Dado de jogador: o ID da GC nunca sai nas respostas (só a letra). Log só com tipo de erro e códigos (regras E1 e E2).
"""
import contextlib
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
from datetime import datetime
from importlib.util import find_spec

from app_unico import replay_exe, voz_exe
from app_unico.contrato import ErroDeRota

from . import adaptador

log = logging.getLogger("app_unico.smurf_voz")

PEDIDO_PERMITIDO = {"letras", "partidas"}
CAMPOS_DE_ID = {"gc", "gcs", "steam", "steams", "steam_a", "steam_b", "entradas", "id_gc", "perfis", "jogadores", "contas"}
DIAS_DEMO = 7
ARQ_SAL = "sal_local"
VERSAO_CHAVES = 2
FORMATOS_DATA = ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y", "%d/%m/%y %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")
_indice = None
_iniciado = threading.Event()


def definir_indice(indice):
    """O Atlas liga aqui o `IndiceArquivos` do servidor (rota de arquivos, regra B)."""
    global _indice
    _indice = indice


# ---------------------------------------------------------------- utilidades
def _dict(params):
    if not isinstance(params, dict):
        raise ErroDeRota(400, "pedido_invalido")
    return params


def _backend():
    try:
        return adaptador.replay()
    except FileNotFoundError:
        raise ErroDeRota(503, "replay_ausente") from None
    except Exception as e:
        log.warning("não carregou o Replay (%s)", type(e).__name__)
        raise ErroDeRota(503, "replay_nao_carregou") from None


def _cmp(params, backend):
    cmp = str(_dict(params).get("comparacao", ""))
    if not backend.valido(cmp):
        raise ErroDeRota(400, "comparacao_invalida")
    return cmp


def _ler(backend, cmp):
    try:
        return backend.ler(cmp)
    except (OSError, ValueError):
        raise ErroDeRota(404, "comparacao_inexistente") from None


def _arq_letras(backend, cmp):
    return os.path.join(backend.PASTA, cmp, "letras.json")


def _letras_da(backend, cmp, dados=None):
    """{id da GC: letra}, guardado ao criar. Sem o arquivo, cai na ordem dos perfis (A, B, C...)."""
    try:
        with open(_arq_letras(backend, cmp), encoding="utf-8") as f:
            tabela = json.load(f)
        if isinstance(tabela, dict):
            return {str(k): str(v) for k, v in tabela.items()}
    except (OSError, ValueError):
        pass
    return {p["gc"]: adaptador.LETRAS[i] for i, p in enumerate((dados or {}).get("perfis", []))}


def _arq_chaves(backend, cmp):
    return os.path.join(backend.PASTA, cmp, "chaves.json")


def _sal(backend, criar=False):
    """Sal local da pseudonimização (como o registro de ações do Atlas): 128 bits aleatórios, criados uma vez por instalação em
    `<pasta de trabalho>/sal_local`. Arquivo ilegível ou fora do formato NÃO é refeito (refazer soltaria, calado, a ligação das
    comparações já criadas): devolve None e quem precisa cria falha fechada. Sem `criar`, arquivo ausente também dá None."""
    caminho = os.path.join(backend.PASTA, ARQ_SAL)
    try:
        with open(caminho, encoding="ascii") as f:
            sal = f.read().strip()
        return sal if re.fullmatch(r"[0-9a-f]{32}", sal) else None
    except FileNotFoundError:
        if not criar:
            return None
    except (OSError, ValueError):
        return None
    os.makedirs(backend.PASTA, exist_ok=True)
    novo = secrets.token_hex(16)
    temporario = f"{caminho}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    try:
        with open(temporario, "w", encoding="ascii") as f:          # o conteúdo já está inteiro quando o arquivo "aparece"
            f.write(novo)
        try:
            os.link(temporario, caminho)                            # atômico e exclusivo: só um criador ganha
        except FileExistsError:
            return _sal(backend, False)                             # outro criou antes: vale o dele (completo, nunca pela metade)
    except OSError:
        return None
    finally:
        with contextlib.suppress(OSError):
            os.remove(temporario)
    return novo


def _chave(sal, steam):
    """Pseudônimo da conta (HMAC-SHA256 com o sal local, 64 bits): liga a comparação à ficha aberta sem guardar a Steam solta.
    É PSEUDONIMIZAÇÃO, não anonimato: o Steam64 é enumerável, então quem tiver o arquivo e o sal consegue refazer a conta. Serve só
    para casar comparação com ficha neste PC."""
    return hmac.new(sal.encode("ascii"), ("smurf_voz|" + str(steam)).encode("ascii", "ignore"), hashlib.sha256).hexdigest()[:16]


def _letras_da_ficha(backend, cmp):
    """{id da GC: letra ATUAL} se TODAS as contas da comparação estão na ficha aberta; senão None (a ficha é outra)."""
    sal = _sal(backend)
    if sal is None:
        return None
    try:
        with open(_arq_chaves(backend, cmp), encoding="utf-8") as f:
            guardado = json.load(f)
    except (OSError, ValueError):
        return None
    chaves = guardado.get("contas") if isinstance(guardado, dict) and guardado.get("versao") == VERSAO_CHAVES else None
    atuais = {_chave(sal, s): adaptador.LETRAS[i] for i, s in enumerate((adaptador.ficha() or {}).get("steams") or [])}
    if not isinstance(chaves, dict) or not chaves or not all(h in atuais for h in chaves.values()):
        return None
    return {gc: atuais[h] for gc, h in chaves.items()}


def _tabela(backend, cmp, dados, params):
    """Letras que valem neste pedido: as da ficha aberta (`da_ficha: true`) ou as de quando a comparação foi criada."""
    if isinstance(params, dict) and params.get("da_ficha") is True:
        atuais = _letras_da_ficha(backend, cmp)
        if atuais is None:
            raise ErroDeRota(409, "comparacao_de_outra_ficha")
        return atuais
    return _letras_da(backend, cmp, dados)


def _gc_da_letra(backend, cmp, letra, dados, params=None):
    if not (isinstance(letra, str) and len(letra) == 1):
        raise ErroDeRota(400, "letra_invalida")
    achado = next((gc for gc, l in _tabela(backend, cmp, dados, params).items() if l == letra), None)
    if not achado:
        raise ErroDeRota(404, "letra_inexistente")
    return achado


def _lobby(valor):
    valor = str(valor or "")
    if not re.fullmatch(r"\d{5,12}", valor):
        raise ErroDeRota(400, "partida_invalida")
    return valor


def _data(texto):
    for formato in FORMATOS_DATA:
        try:
            return datetime.strptime(str(texto).strip(), formato)
        except ValueError:
            continue
    return None


def _texto_seguro(msg):
    """Mensagem de erro do Replay pode trazer caminho, URL ou texto de página: não vai para a tela."""
    msg = str(msg or "")
    if len(msg) > 140 or re.search(r"[\\/]|https?:|\.dem\b|\.mp3\b", msg):
        return "Falhou. Veja o registro do Replay."
    return msg


# ---------------------------------------------------------------- visão (o que sai para a tela)
def _visao_partida(backend, x, agora):
    estado = x.get("estado", "")
    saida = {"lobby": x.get("lobby", ""), "data": x.get("data", ""), "mapa": x.get("mapa", ""), "estado": estado,
             "segundos": x.get("segundos", 0)}
    if estado == "vencida":                       # regra dos 7 dias
        saida.update(codigo="vencida_7_dias", msg=backend.VENCIDA)
    elif estado == "erro":
        saida.update(codigo="erro", msg="Falhou. Veja o registro do Replay.")      # o texto do erro pode ter caminho ou página
        if x.get("msg") == replay_exe.AVISO_VOZ:  # texto fixo nosso: pode aparecer
            saida.update(codigo="indisponivel_no_exe", msg=replay_exe.AVISO_VOZ)
        elif x.get("msg") == replay_exe.AVISO_DEMO:
            saida.update(codigo="voz_indisponivel", msg=replay_exe.AVISO_DEMO)
    else:
        saida["msg"] = _texto_seguro(x.get("msg"))
    quando = _data(x.get("data"))
    if quando and estado not in ("pronta", "sem_voz", "vencida"):
        dias = int((agora - quando.timestamp()) // 86400)
        saida["dias_desde_a_partida"] = dias
        saida["pode_estar_vencida"] = dias >= DIAS_DEMO       # só aviso: quem decide é a resposta da GC
    return saida


def _visao(backend, dados, agora=None, letras=None):
    agora = agora if agora is not None else time.time()
    letras = letras or _letras_da(backend, dados["id"], dados)
    ultimo = dados.get("usada", dados.get("criada", 0))
    perfis = []
    for p in dados.get("perfis", []):
        item = {"letra": letras.get(p["gc"], "?"), "estado": p.get("estado", ""), "tem_audio": bool(p.get("audio")),
                "partidas": [_visao_partida(backend, x, agora) for x in p.get("partidas", [])]}
        item["msg"] = "Falhou. Veja o registro do Replay." if p.get("estado") == "erro" else _texto_seguro(p.get("msg"))
        perfis.append(item)
    return {"id": dados["id"], "criada": dados.get("criada", 0), "rodando": bool(dados.get("rodando")),
            "expira_em_s": max(0, int(backend.VALIDADE - (agora - ultimo))),
            "expirada": (agora - ultimo) >= backend.VALIDADE and not dados.get("rodando"), "perfis": perfis}


# ---------------------------------------------------------------- ROTAS_LER
def rota_regras(params):
    b = _backend()
    return {"ok": True, "validade_s": b.VALIDADE, "dias_demo": DIAS_DEMO, "vencida_msg": b.VENCIDA,
            "max_jogadores": b.MAX_JOGADORES, "listadas": b.LISTADAS, "iniciais": b.INICIAIS}


def rota_estado(params):
    b = _backend()
    params = _dict(params)
    if params.get("comparacao"):
        dados = _ler(b, _cmp(params, b))
        return {"ok": True, "comparacao": _visao(b, dados, letras=_tabela(b, dados["id"], dados, params))}
    if params.get("da_ficha") is True:       # só as comparações das contas da ficha aberta, com as letras de agora
        achadas = []
        for d in b.lista():
            atuais = _letras_da_ficha(b, d["id"])
            if atuais is not None:
                achadas.append(_visao(b, d, letras=atuais))
        return {"ok": True, "comparacoes": achadas}
    return {"ok": True, "comparacoes": [_visao(b, d) for d in b.lista()]}


def rota_ambiente(params):
    """O que falta no PC para a voz funcionar de verdade. Só olha (`find_spec`), não importa nem executa nada."""
    exe = replay_exe.congelado()
    precisa = ("websocket", "demoparser2", "numpy") if exe else ("websocket", "demoparser2", "faster_whisper", "numpy")
    faltam = [m for m in precisa if find_spec(m) is None]        # no exe a transcrição não vai: não conta
    achados = {"replay": os.path.isfile(os.path.join(adaptador.pasta_replay(), "smurf.py")),
               "ffmpeg": os.path.isfile(voz_exe.ffmpeg_embutido()) if exe else shutil.which("ffmpeg") is not None}
    sem_voz = exe and not voz_exe.disponivel()
    return {"ok": True, "modulos_faltando": faltam, "replay_encontrado": achados["replay"], "ffmpeg": achados["ffmpeg"],
            "voz_pronta": not sem_voz and not faltam and achados["replay"] and achados["ffmpeg"],
            "aviso": replay_exe.AVISO_VOZ if sem_voz else ""}


def rota_audio(params):
    """Registra o MP3 pronto no índice e devolve o ID opaco (o front busca em /arquivo/<id> com o token `arquivo` do caso)."""
    b = _backend()
    cmp = _cmp(params, b)
    dados = _ler(b, cmp)
    gc = _gc_da_letra(b, cmp, params.get("letra"), dados, params)
    nome = str(params.get("nome", ""))
    caminho = b.caminho_audio(cmp, gc, nome)
    if not caminho:
        raise ErroDeRota(400, "audio_invalido")
    if not os.path.isfile(caminho):
        raise ErroDeRota(404, "audio_nao_pronto")
    if _indice is None:
        raise ErroDeRota(503, "arquivos_indisponiveis")
    try:
        return {"ok": True, "arquivo": _indice.registrar(caminho, cmp, "audio/mpeg"), "caso": cmp}
    except Exception as e:                                  # ArquivoRecusado etc.: só o tipo
        log.warning("áudio recusado (%s)", type(e).__name__)
        raise ErroDeRota(403, "arquivo_recusado") from None


ROTAS_LER = {"regras": rota_regras, "estado": rota_estado, "ambiente": rota_ambiente, "audio": rota_audio}


# ---------------------------------------------------------------- funções de ação (ROTAS_AGIR: 501 até o passo 8)
def _recusar_no_exe():
    """Nada que baixe demo ou enfileire voz começa no executável: a voz não sairia."""
    if replay_exe.congelado() and not voz_exe.disponivel():
        raise ErroDeRota(503, "voz_indisponivel_no_exe")


def rota_preparar(params):
    """Cria a comparação a partir das LETRAS da ficha. Só enfileira: nada baixa enquanto `iniciar` não rodar."""
    _recusar_no_exe()
    params = _dict(params)
    extra = set(params) - PEDIDO_PERMITIDO
    if extra:
        raise ErroDeRota(400, "id_solto_recusado" if extra & CAMPOS_DE_ID else "campo_nao_aceito")
    b = _backend()
    try:
        pares = adaptador.letras_para_gc(params.get("letras"), adaptador.ficha(), b.MAX_JOGADORES)
    except ValueError as e:
        raise ErroDeRota(409 if str(e) in ("ficha_sem_id_gc", "contas_repetidas") else 400, str(e)) from None
    partidas = params.get("partidas") or {}
    if not isinstance(partidas, dict) or not set(partidas) <= {l for l, _ in pares} \
            or not all(isinstance(v, str) and len(v) <= 300 for v in partidas.values()):
        raise ErroDeRota(400, "partidas_invalidas")
    sal = _sal(b, criar=True)
    if sal is None:                          # falha fechada: sem sal não há como ligar a comparação à ficha com segurança
        raise ErroDeRota(503, "sal_indisponivel")
    entradas = [{"gc": gc, "partidas": partidas.get(letra, "")} for letra, gc in pares]
    try:
        dados = b.nova(entradas)
    except ValueError:                       # a mensagem do Replay cita o que foi digitado: não repete
        raise ErroDeRota(400, "comparacao_invalida") from None
    with open(_arq_letras(b, dados["id"]), "w", encoding="utf-8") as f:
        json.dump({gc: letra for letra, gc in pares}, f)
    steams = (adaptador.ficha() or {}).get("steams") or []
    with open(_arq_chaves(b, dados["id"]), "w", encoding="utf-8") as f:         # só o pseudônimo, nunca a Steam solta
        json.dump({"versao": VERSAO_CHAVES, "contas": {gc: _chave(sal, steams[adaptador.LETRAS.index(letra)]) for letra, gc in pares}}, f)
    return {"ok": True, "comparacao": _visao(b, dados)}


def _mudar(params, funcao):
    b = _backend()
    cmp = _cmp(params, b)
    dados = _ler(b, cmp)
    try:
        novo = funcao(b, cmp, dados)
    except ValueError:
        raise ErroDeRota(409, "nada_a_fazer") from None
    return {"ok": True, "comparacao": _visao(b, novo if isinstance(novo, dict) else _ler(b, cmp))}


def rota_mais_uma(params):
    _recusar_no_exe()
    def fazer(b, cmp, dados):
        letra = params.get("letra")
        return b.mais_uma(cmp, _gc_da_letra(b, cmp, letra, dados, params) if letra else "")
    return _mudar(params, fazer)


def rota_tentar_de_novo(params):
    _recusar_no_exe()
    return _mudar(params, lambda b, cmp, d: b.tentar_de_novo(cmp, _gc_da_letra(b, cmp, params.get("letra"), d, params), _lobby(params.get("lobby"))))


def rota_ler_de_novo(params):
    _recusar_no_exe()
    return _mudar(params, lambda b, cmp, d: b.ler_de_novo(cmp, _gc_da_letra(b, cmp, params.get("letra"), d, params)))


def rota_parar(params):
    def fazer(b, cmp, dados):
        b.parar_comparacao(cmp)
    return _mudar(params, fazer)


def rota_usar(params):
    """Ouvir ou mexer na comparação adia a exclusão automática (a leitura do estado NÃO adia)."""
    def fazer(b, cmp, dados):
        b.usou(cmp)
    return _mudar(params, fazer)


def rota_apagar(params):
    b = _backend()
    cmp = _cmp(params, b)
    _ler(b, cmp)
    try:
        b.apagar(cmp)
    except ValueError:
        raise ErroDeRota(409, "comparacao_rodando") from None
    return {"ok": True}


def rota_limpar(params):
    """A regra das 2 h: apaga comparação parada e sem uso, com as demos que ela baixou."""
    return {"ok": True, "apagadas": _backend().limpar_velhas()}


def rota_iniciar(params):
    """Liga o trabalho do Replay (listar no admin, baixar demo, tirar a voz). Precisa do Celso logado no Chrome do Replay."""
    _recusar_no_exe()
    b = _backend()
    if _iniciado.is_set():
        return {"ok": True, "ja_estava": True}
    _iniciado.set()
    b.retomar()
    threading.Thread(target=b.em_loop, daemon=True, name="smurf_voz_fila").start()
    threading.Thread(target=b.extrair_em_loop, daemon=True, name="smurf_voz_voz").start()
    return {"ok": True, "ja_estava": False}


def limpar_ao_abrir():
    """Para o Atlas chamar ao abrir o app: aplica a regra das 2 h mesmo sem `iniciar`. Nunca derruba a abertura."""
    try:
        return adaptador.replay().limpar_velhas()
    except Exception as e:
        log.warning("limpeza ao abrir falhou (%s)", type(e).__name__)
        return 0


ROTAS_AGIR = {"preparar": rota_preparar, "mais_uma": rota_mais_uma, "tentar_de_novo": rota_tentar_de_novo,
              "ler_de_novo": rota_ler_de_novo, "parar": rota_parar, "usar": rota_usar, "apagar": rota_apagar,
              "limpar": rota_limpar, "iniciar": rota_iniciar}
