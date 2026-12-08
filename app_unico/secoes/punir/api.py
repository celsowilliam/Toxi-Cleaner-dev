"""Seção Punir: o que a tela precisa para montar um pedido de punição do Garga ou do Painel de Smurf. SÓ LEITURA.

Rotas (contrato em `app_unico/CONTRATO_PUNIR.md`):
- `catalogo`: modalidades, níveis, motivos, mensagens de alerta e o ID Admin salvo neste PC;
- `rascunho`: valida o formulário e devolve o identificador opaco que vai para `/api/acao/preparar`;
- `andamento`: o estado por letra da execução em curso (ou da última);
- `registros` e `log`: Garga > Registros e o fim do log das punições (`registros.py`);
- `rascunho_escrita`: o pedido de Corrigir número, Enviar ou Marcar no EMAC (`escritas.py`), sem gravar nada.

Aqui nada pune, abre navegador ou grava: a ação real é só por `/api/acao/*`. Nada de dado de jogador em log.
"""
import copy
import logging
import threading

from app_unico.contrato import ErroDeRota
from app_unico.secoes.punir import escritas, rascunho, registros
from app_unico.secoes.smurf import api as smurf
from modulos.garga import core
from modulos.garga.alertas import ALERTAS

log = logging.getLogger("app_unico.punir")

_PARADO = {"estado": "parado", "caso": "", "mensagem": "", "alvos": [], "alertas": []}
_andamento = copy.deepcopy(_PARADO)
_trava = threading.Lock()


def _admin_salvo() -> str:
    try:
        return str((core.load_local_prefs() or {}).get("admin_id", ""))
    except Exception as erro:
        log.info("preferências não lidas (%s)", type(erro).__name__)
        return ""


def rota_catalogo(params: dict) -> dict:
    if params:
        raise ErroDeRota(400, "campos_invalidos")
    return {
        "modalidades": [{"id": i, "nome": n, "explicacao": e, "tipo": t,
                         "campos": list(rascunho.CAMPOS[i]),
                         "campos_do_par": list(rascunho.CAMPOS_PAR) if i.startswith("smurf") else []}
                        for i, n, e, t, _ in rascunho.MODALIDADES],
        "niveis": [{"valor": v, "rotulo": r} for v, r in core.NIVEIS_PUNICAO],
        "nivel_ban": core.NIVEL_BAN,
        "nivel_padrao": core.NIVEL_PADRAO,
        "motivos": [{"valor": v, "rotulo": r} for v, r in core.MOTIVOS_PUNICAO],
        "motivos_ban": [{"valor": v, "rotulo": r} for v, r in core.MOTIVOS_BAN],
        "motivo_ban_padrao": dict(rascunho.MOTIVO_BAN_PADRAO),
        "alertas": [{"chave": a["chave"], "nome": a["nome"], "assunto": a["assunto"], "texto": a["texto"]}
                    for a in ALERTAS],
        "admin_id": _admin_salvo(),
        "max_contas": len(rascunho.LETRAS),
    }


def rota_rascunho(params: dict) -> dict:
    r = rascunho.criar(params, foto_do_par=lambda: smurf.motor().estado_par.foto())
    return {"caso": r.caso, "tipo": r.tipo, "modalidade": r.modalidade, "decisao": rascunho.DECISAO,
            "letras": [x["letra"] for x in r.linhas], "contas": [dict(x) for x in r.linhas],
            "textos": dict(r.textos), "avisos": list(r.avisos), "validade_s": rascunho.VALIDADE_S}


def rota_rascunho_escrita(params: dict) -> dict:
    return escritas.criar(params)


# ----------------------------------------------------------------- andamento (quem escreve é o caminho de ação)
def iniciar_andamento(caso: str, letras) -> None:
    global _andamento
    with _trava:
        _andamento = {"estado": "executando", "caso": caso, "mensagem": "",
                      "alvos": [{"letra": x, "estado": "pendente", "detalhe": ""} for x in letras], "alertas": []}


def marcar_alvo(letra: str, estado: str, detalhe: str = "") -> None:
    with _trava:
        for alvo in _andamento["alvos"]:
            if alvo["letra"] == letra:
                alvo.update(estado=estado, detalhe=detalhe)


def anotar_print(letra: str, link: str, nome: str = "") -> None:
    """Alerta enviado: o link do print daquela conta e a linha do resumo "Alertas enviados" (na ordem de envio)."""
    with _trava:
        for alvo in _andamento["alvos"]:
            if alvo["letra"] == letra:
                alvo["print"] = str(link)
                _andamento["alertas"].append({"letra": letra, "nome": str(nome), "print": str(link)})


def avisar(mensagem: str) -> None:
    with _trava:
        _andamento["mensagem"] = mensagem


def encerrar_andamento(estado: str, mensagem: str = "") -> None:
    with _trava:
        _andamento["estado"] = estado
        if mensagem:
            _andamento["mensagem"] = mensagem
        for alvo in _andamento["alvos"]:
            if alvo["estado"] == "pendente":
                alvo.update(estado="ignorado", detalhe="Não executado")
            elif alvo["estado"] == "executando":
                alvo.update(estado="interrompido", detalhe="Operação interrompida")


def rota_andamento(params: dict) -> dict:
    if params:
        raise ErroDeRota(400, "campos_invalidos")
    with _trava:
        return copy.deepcopy(_andamento)


def rota_ultimos(params: dict) -> dict:
    """Os 3 últimos BANIDOS por este PC, do histórico local cifrado (o mesmo da tela Registros)."""
    if params:
        raise ErroDeRota(400, "campos_invalidos")
    from modulos.garga import core
    from modulos.garga import security
    historico = security.carregar_criptografado(core.LOCAL_HISTORY_FILE, core.APP_DIR, [])
    banidos = [x for x in historico if isinstance(x, dict) and x.get("status") == "Banida"]
    return {"ultimos": [{"id": str(x.get("id", "")), "nick": str(x.get("nick", "")),
                         "motivo": str(x.get("motivo", "")), "quando": str(x.get("data", ""))[:16]}
                        for x in reversed(banidos[-3:])]}


def rota_jogador(params: dict) -> dict:
    """O que este PC já aplicou NESTE jogador (para marcar na página dos reports): do mesmo histórico local."""
    jogador = params.get("id")
    if set(params) != {"id"} or not isinstance(jogador, str) or not jogador.isdigit() or len(jogador) > 12:
        raise ErroDeRota(400, "campos_invalidos")
    from modulos.garga import core
    from modulos.garga import security
    historico = security.carregar_criptografado(core.LOCAL_HISTORY_FILE, core.APP_DIR, [])
    dele = [x for x in historico if isinstance(x, dict) and str(x.get("id")) == jogador]
    return {"aplicados": [{"o_que": " · ".join(str(x[k]) for k in ("tipo", "status") if x.get(k)),
                           "quando": str(x.get("data", ""))[:16]} for x in reversed(dele[-3:])]}


LER_NICK = None            # a leitura no site; quem liga é a montagem das ações (a seção não alcança o robô)


def rota_nick(params: dict) -> dict:
    conta = params.get("conta")
    if set(params) != {"conta"} or not isinstance(conta, str) or not conta.strip() or len(conta) > 600:
        raise ErroDeRota(400, "campos_invalidos")
    from modulos.garga import core
    entrada = core.extrair_id_limpo(conta.strip())
    if not entrada:
        raise ErroDeRota(400, "conta_invalida")
    if LER_NICK is None:
        raise ErroDeRota(503, "leitura_indisponivel")
    return LER_NICK(entrada)


def rota_demo(params: dict) -> dict:
    """As demos que este PC está guardando ou guardou depois de um ban."""
    if params:
        raise ErroDeRota(400, "campos_invalidos")
    from app_unico import guardar_demo
    return {"demos": [{k: x[k] for k in ("partida", "estado", "motivo")} for x in guardar_demo.andamento()[:5]]}


ROTAS_LER = {"nick": rota_nick, "jogador": rota_jogador, "demo": rota_demo, "ultimos": rota_ultimos, "catalogo": rota_catalogo, "rascunho": rota_rascunho, "andamento": rota_andamento,
             "registros": registros.registros, "log": registros.log, "rascunho_escrita": rota_rascunho_escrita}
ROTAS_AGIR = {}
