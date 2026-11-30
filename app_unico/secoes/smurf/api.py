"""Seção Smurf do app único: rotas SÓ DE LEITURA sobre o Painel de Smurf (passo 1).

Contrato do Atlas (`app_unico/LEIAME.md`): `ROTAS_LER` (POST /api/smurf/<rota>, token `ler`) e `ROTAS_AGIR` (501 até o passo 8).
Cada rota é `def rota_x(params: dict) -> dict`; erro previsto é `ErroDeRota(status, codigo)`; o servidor só roteia. Nenhuma regra de negócio é reescrita: tudo vem de `modulos/garga/painel_smurf` por import (a busca de pares do
EMAC, a leitura da ficha, o cruzamento de partidas, o Comparar contas). Dado de jogador só passa pelo retorno da rota: nada
vai para log, e o log só leva o tipo do erro.

NÃO existe aqui nada que puna ou marque: `rota_punir_*` e `rota_marcar_*` respondem 501 até o passo 8 (ação real passa por
`toxigarga_core/acoes/registro.py`), e o motor nasce sem a ponte de punição e com a marcação do EMAC trocada por uma recusa.
"""
import logging
import re
import unicodedata
from datetime import datetime

from app_unico.contrato import ErroDeRota
from modulos.garga.painel_smurf import servidor

from . import sinais_conta, sinais_jogo

log = logging.getLogger("app_unico.smurf")

MESES_CRUZAMENTO = sinais_jogo.MESES_JANELA          # 'jogaram juntos nos últimos 4 meses'
_motor = None


# ------------------------------------------------------------------ motor (o PainelSmurf sem servidor HTTP)
def _marcar_bloqueado(*_a, **_k):
    raise RuntimeError("marcar no EMAC é ação real: indisponível até o passo 8")


def criar_motor(invisivel=lambda: True, **injecao):
    """O `PainelSmurf` do Garga usado só como motor de leitura (nunca `.iniciar()`: nenhuma porta é aberta). `injecao`
    troca o coletor/leitor por falsos nos testes. A marcação do EMAC é trocada por uma recusa e não há ponte de punição."""
    motor_novo = servidor.PainelSmurf(invisivel=invisivel, **injecao)
    motor_novo.marcar = _marcar_bloqueado
    return motor_novo


def definir_motor(motor_novo):
    global _motor
    _motor = motor_novo


def motor():
    global _motor
    if _motor is None:
        _motor = criar_motor()
    return _motor


# ------------------------------------------------------------------ resposta (contrato do app_unico)
def _codigo(mensagem):
    """Texto do Painel (fixo, sem dado de jogador) -> código curto [a-z0-9_]. Ex.: 'Intervalo maior que 31 dias' ->
    'intervalo_maior_que_31_dias'."""
    sem_acento = unicodedata.normalize("NFKD", str(mensagem or "")).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "_", sem_acento.lower()).strip("_")[:48].strip("_")
    return slug or "pedido_invalido"


def _converter(status, dados):
    """(status, dados) do Painel -> dict do contrato. Erro vira ErroDeRota (a mensagem do Painel é fixa); começar uma leitura
    (202) vira {'iniciado': True}; o 'ok' do Painel sai (o status HTTP já diz)."""
    dados = dict(dados or {})
    if status >= 400:
        raise ErroDeRota(status, _codigo(dados.get("erro")))
    dados.pop("ok", None)
    return {"iniciado": True, **dados} if status == 202 else dados


def _chamar(funcao, params):
    return _converter(*funcao(params if isinstance(params, dict) else {}))


# ------------------------------------------------------------------ pares do EMAC
def rota_pares_buscar(params):
    """Começa a busca de pares no EMAC. params: desde, ate (datas), hwid, ip. 202 = começou; 409 = já tem leitura."""
    return _chamar(lambda p: motor().buscar(p), params)


def rota_pares_estado(params):
    """Foto da busca: estado, pares (sem os já decididos), vistos."""
    return motor().foto_estado()


def rota_par_visto(params):
    return _chamar(lambda p: motor().marcar_visto(p), params)


# ------------------------------------------------------------------ ficha e Comparar contas
def rota_par_abrir(params):
    """Lê as contas de um par da lista (id, steam_a, steam_b) ou do Comparar contas (entradas: 2 a 6 textos)."""
    return _chamar(lambda p: motor().ver_par(p), params)


rota_comparar_contas_abrir = rota_par_abrir          # o Comparar contas é o mesmo leitor, sem id de par


def rota_par_estado(params):
    """Foto da leitura do par: contas por letra (emac, perfil público, admin), falhas por conta. `marca` identifica este
    par para o pedido de punição (`/api/punir/rascunho`), que não recebe Steam."""
    from app_unico.secoes.punir import rascunho
    foto = motor().estado_par.foto()
    return {**foto, "marca": rascunho.marca_do_par(foto["steams"])} if foto.get("steams") else foto


def rota_par_resumo(params):
    """Cartão da Steam (o do mouse em cima): 200 se já conhecido, 202 se começou a ler."""
    return _chamar(lambda p: motor().resumo(p), params)


def rota_par_preler(params):
    return _chamar(lambda p: motor().preler(p), params)


def rota_cancelar(params):
    return _chamar(lambda p: motor().cancelar(p), params)


# ------------------------------------------------------------------ jogo: cruzamento e faixa 'Jogo'
def rota_jogo_ler(params):
    """Lê as partidas das contas já abertas (só leitura). Padrão: 4 meses ('jogaram juntos nos últimos 4 meses')."""
    corpo = {**(params if isinstance(params, dict) else {})}
    corpo.setdefault("meses", MESES_CRUZAMENTO)
    return _chamar(lambda p: motor().cruzar(p), corpo)


def rota_jogo_estado(params):
    """Foto da leitura das partidas (estado, mensagem, resultado com as linhas do tempo)."""
    return motor().estado_cruzamento.foto()


def rota_jogo_faixa(params, hoje=None):
    """A faixa 'Jogo' de cada par de contas lidas: jogaram juntos (4 meses), mesmo horário em partidas diferentes e
    sequência de troca de conta. Sem leitura pronta, cada sinal diz 'nao_consegui_ler'."""
    hoje = hoje or datetime.now()
    meses = params.get("meses", MESES_CRUZAMENTO) if isinstance(params, dict) else MESES_CRUZAMENTO
    if not isinstance(meses, int) or isinstance(meses, bool) or not 1 <= meses <= 6:
        raise ErroDeRota(400, "meses_de_1_a_6")
    return sinais_jogo.faixa_jogo_do_resultado(motor().estado_cruzamento.foto(), hoje, meses)


def rota_conta_faixa(params, hoje=None):
    """A faixa 'Conta' de cada par de contas abertas: HWID (só não genérico), e-mail (o app não lê), nomes e conta nova com
    taxa de vitória alta, cada sinal com forca e porque. Sem leitura pronta: estado 'nao_consegui_ler'."""
    return sinais_conta.faixa_conta_do_estado(motor().estado_par.foto(), hoje or datetime.now())


def rota_voz_faixa(params):
    """A faixa 'Voz': quantas comparações de voz já existem para as contas da ficha aberta (seção `smurf_voz`). A voz se decide
    OUVINDO: o app não dá força automática. Sem comparação, ou com o Replay indisponível, 'nao_consegui_ler' e o porquê."""
    from app_unico.secoes.smurf_voz import api as voz
    try:
        comparacoes = voz.rota_estado({"da_ficha": True}).get("comparacoes") or []
    except Exception as e:                  # Replay ausente, não carregou etc.: só o tipo vai para o log
        log.info("faixa Voz sem leitura (%s)", type(e).__name__)
        return sinais_conta.faixa_voz("A voz não está disponível agora.")
    if not comparacoes:
        return sinais_conta.faixa_voz("Nenhuma comparação de voz aberta para estas contas. Prepare uma na faixa Voz.")
    return {"estado": "pronto", "comparacoes": len(comparacoes), "pares": [],
            "porque": "Comparação de voz pronta: ouça as vozes lado a lado e decida. O app não dá força automática à voz."}


# ------------------------------------------------------------------ ação real: 501 até o passo 8
def _acao_desligada(params):
    """Nunca é chamada pelo servidor (ROTAS_AGIR responde 501 sem chamar); se for, recusa do mesmo jeito."""
    raise ErroDeRota(501, "acao_real_desligada")


ROTAS_LER = {
    "pares_buscar": rota_pares_buscar, "pares_estado": rota_pares_estado, "par_visto": rota_par_visto,
    "par_abrir": rota_par_abrir, "par_estado": rota_par_estado, "par_resumo": rota_par_resumo,
    "par_preler": rota_par_preler, "comparar_abrir": rota_comparar_contas_abrir, "cancelar": rota_cancelar,
    "jogo_ler": rota_jogo_ler, "jogo_estado": rota_jogo_estado, "jogo_faixa": rota_jogo_faixa,
    "conta_faixa": rota_conta_faixa, "voz_faixa": rota_voz_faixa,
}
ROTAS_AGIR = {nome: _acao_desligada for nome in
              ("punir_estado", "punir_preparar", "punir_confirmar", "marcar_sim", "marcar_nao")}
