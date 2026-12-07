"""Devolver RP por partida (seção `devolver_rp`), como no antigo, reusando `modulos/toxi/rp_worker.py`.

- `buscar` (ler): ID ou URL da partida; só lê a GC. `estado` (ler): drena os eventos do motor. `cancelar` (ler): desiste de uma
  busca ou do login; nunca interrompe um envio.
- `preparar` (ler, vira token `acao`): confere o pedido contra a partida lida e o dono `toxi.devolver_rp` deste PC.
- `enviar` (agir, uso único): reserva cada jogador no registro ANTES do motor; já feito, em andamento ou incerto recusa tudo.

Dúvida depois de começar a enviar deixa a ação "incerta": não repete. Quem já recebeu (atividades do perfil) o motor pula.
Log: só tipo de erro. Nunca partida, jogador ou valor.
"""
import logging
import queue
import re
import secrets
import threading
import time

from app_unico import config
from app_unico.caminho_rp import criar_motor, rp
from app_unico.contrato import ErroDeRota
from toxigarga_core.acoes.registro import RegistroAcoes, RegistroIndisponivel

log = logging.getLogger("app_unico.devolver_rp")

TIPO = "toxi.devolver_rp"
CONFIRMACAO = "Entendo que não pode ser desfeita"
_URL_PARTIDA = re.compile(r"(?:partida|match)/(\d{1,12})(?![\d])", re.I)

_trava = threading.RLock()
_estado = {}


def reiniciar(fabrica=None, registro=None) -> None:
    """Zera a seção. `fabrica(eventos)` -> motor com `pedir` e `encerrar` (testes)."""
    _estado.clear()
    _estado.update(fabrica=fabrica, registro=registro, motor=None, eventos=queue.Queue(), pedidos={}, reservas={},
                   fase="parado", partida=None, jogador=None, ficha=None, jogadores=[], resultados=[], resumo=None, erro=None, progresso="")


reiniciar()


def _registro():
    if _estado["registro"] is None:
        _estado["registro"] = RegistroAcoes()
    return _estado["registro"]


def _dono_do_app() -> None:
    try:
        ok = _registro().dono(TIPO) == "novo"
    except RegistroIndisponivel:
        raise ErroDeRota(503, "registro_indisponivel") from None
    if not ok:
        raise ErroDeRota(501, "acao_real_desligada")


def _limite() -> int:
    from app_unico.secoes.config_toxi import api as config_toxi
    return config_toxi.ler({})["rp_limite"]


def _motor():
    if _estado["motor"] is None:
        _estado["motor"] = _estado["fabrica"](_estado["eventos"]) if _estado["fabrica"] else criar_motor(_estado["eventos"], _limite)
    return _estado["motor"]


def _so(params, campos: set) -> dict:
    if not isinstance(params, dict) or set(params) != campos:
        raise ErroDeRota(400, "campos_invalidos")
    return params


def partida_de(texto) -> int:
    t = str(texto or "").strip()
    if len(t) > 300:
        raise ErroDeRota(400, "partida_invalida")
    m = _URL_PARTIDA.search(t)
    try:
        return rp.validar_id(m.group(1) if m else t, "ID da partida")
    except rp.ErroValidacao:
        raise ErroDeRota(400, "partida_invalida") from None


def _fechar_reserva(jogador: int, como: str) -> None:
    reserva = _estado["reservas"].pop(jogador, None)
    if reserva is None:
        return
    try:
        if como == "incerta":
            _registro().marcar_incerta(reserva)
        else:
            _registro().concluir(reserva, como == "feita")
    except RegistroIndisponivel as e:                    # fica "em andamento" e vira incerta sozinha: nunca repete
        log.warning("não marquei no registro (%s)", type(e).__name__)


def _drenar() -> None:
    while True:
        try:
            ev = _estado["eventos"].get_nowait()
        except queue.Empty:
            return
        nome = ev[0]
        if nome == "rp_jogador" and _estado["fase"] in ("buscando", "login"):
            j = ev[1]
            if j.encontrado and j.id == _estado["jogador"]:
                _estado.update(fase="pronta", ficha={"id": j.id, "rating": j.rating, "desafio": j.desafio_rp, "freeze": j.freeze_rp})
            else:
                _estado.update(fase="erro", erro="Jogador não encontrado na GC.")
        elif nome == "rp_partida" and _estado["fase"] in ("buscando", "login"):
            p = ev[1]
            if p.encontrada and p.id == _estado["partida"] and p.jogadores:
                _estado.update(fase="pronta", jogadores=[
                    {"id": j.id, "time": j.time, "pontos": j.pontos, "sugestao": rp.devolucao_sugerida(j.pontos)}
                    for j in p.jogadores])
            else:
                _estado.update(fase="erro", erro="Partida não encontrada na GC.")
        elif nome == "rp_login" and _estado["fase"] == "buscando":
            _estado["fase"] = "login"
        elif nome == "rp_login_ok" and _estado["fase"] == "login":
            _estado["fase"] = "buscando"
        elif nome == "rp_progresso":
            _estado["progresso"] = str(ev[3])
        elif nome == "rp_resultado":
            r = ev[1]
            _estado["resultados"].append({"jogador": r["jogador"], "quantidade": r["quantidade"], "estado": r["estado"],
                                          "detalhe": str(r.get("detalhe") or "")[:200]})
            _fechar_reserva(r["jogador"], {"confirmado": "feita", "enviado": "feita", "pulado": "livre"}.get(r["estado"], "incerta"))
        elif nome == "rp_fim":
            for j in list(_estado["reservas"]):           # sem resultado próprio: não sabemos
                _fechar_reserva(j, "incerta")
            _estado.update(fase="terminou", resumo={k: int(ev[1].get(k, 0)) for k in ("sucesso", "erro", "pulados")})
        elif nome == "rp_erro":
            enviando = _estado["fase"] == "enviando"
            nada = enviando and str(ev[2]).endswith("Nada foi enviado.")
            for j in list(_estado["reservas"]):
                _fechar_reserva(j, "livre" if nada else "incerta")
            _estado.update(fase="erro" if (nada or not enviando) else "incerta", erro=str(ev[2])[:300])


def estado(params: dict) -> dict:
    _so(params, set())
    with _trava:
        _drenar()
        return {**{k: _estado[k] for k in ("fase", "partida", "jogador", "ficha", "jogadores", "resultados", "resumo", "erro", "progresso")},
                "motivos_jogador": [{"valor": v, "rotulo": r} for v, r in rp.MOTIVOS_JOGADOR],
                "motivos": [{"valor": v, "rotulo": r} for v, r in rp.MOTIVOS_PARTIDA], "limite": _limite()}


def _livre() -> None:
    _drenar()
    if _estado["fase"] in ("buscando", "login", "enviando"):
        raise ErroDeRota(409, "ocupado")
    from app_unico.secoes.limpar_toxi import api as limpar          # o perfil do navegador é um só
    job = limpar._estado["job"]
    if job is not None and job.rodando():
        raise ErroDeRota(409, "ocupado")


def buscar(params: dict) -> dict:
    partida = partida_de(_so(params, {"partida"})["partida"])
    with _trava:
        _livre()
        motor = _motor()
        _estado.update(fase="buscando", partida=partida, jogador=None, ficha=None, jogadores=[], resultados=[], resumo=None, erro=None, progresso="",
                       pedidos={})
        motor.pedir({"tipo": "buscar_partida", "id": partida})
    return {"buscando": True, "partida": partida}


def cancelar(params: dict) -> dict:
    _so(params, set())
    with _trava:
        _drenar()
        if _estado["fase"] not in ("buscando", "login"):
            raise ErroDeRota(409, "nada_a_cancelar")
        motor, _estado["motor"] = _estado["motor"], None
        _estado.update(fase="parado", eventos=queue.Queue())
    threading.Thread(target=motor.encerrar, daemon=True).start()
    return {"cancelado": True}


def _pedido(params) -> tuple:
    """(partida, {jogador: RP}, motivo) conferidos contra a partida lida."""
    partida = partida_de(params["partida"])
    if _estado["fase"] != "pronta" or partida != _estado["partida"]:
        raise ErroDeRota(409, "busque_de_novo")
    brutas = params["quantidades"]
    presentes = {j["id"] for j in _estado["jogadores"]}
    if not isinstance(brutas, dict) or not brutas:
        raise ErroDeRota(400, "sem_valores")
    qtds = {}
    try:
        motivo = rp.validar_motivo(params["motivo"], rp.MOTIVOS_PARTIDA)
        limite = _limite()
        for j, q in brutas.items():
            jogador = rp.validar_id(j, "ID do jogador")
            if jogador not in presentes or jogador in qtds or not isinstance(q, int) or isinstance(q, bool):
                raise ErroDeRota(400, "quantidade_invalida")
            qtds[jogador] = rp.validar_quantidade(q, limite)
    except rp.ErroValidacao:
        raise ErroDeRota(400, "quantidade_invalida") from None
    return partida, qtds, motivo


def preparar(params: dict) -> dict:
    _so(params, {"partida", "quantidades", "motivo"})
    with _trava:
        _drenar()
        chave = _pedido(params)
        _dono_do_app()
        ident = secrets.token_hex(12)
        _estado["pedidos"] = {ident: (chave, time.time() + config.VALIDADE_S["acao"])}      # um pedido por vez
    return {"pedido": ident, "partida": chave[0], "jogadores": len(chave[1]), "total": sum(chave[1].values()),
            "notifica": rp.notifica_jogador(chave[2]), "confirmacao_exigida": CONFIRMACAO}


def enviar(params: dict, pedido=None) -> dict:
    _so(params, {"partida", "quantidades", "motivo", "confirmacao"})
    with _trava:
        _drenar()
        guardado = _estado["pedidos"].get(str(pedido))
        if guardado is None or guardado[1] < time.time():
            raise ErroDeRota(401, "pedido_vencido")
        partida, qtds, motivo = chave = _pedido(params)
        if guardado[0] != chave:
            raise ErroDeRota(403, "pedido_diferente")
        if params["confirmacao"] != CONFIRMACAO:
            raise ErroDeRota(400, "confirmacao_ausente")
        _dono_do_app()
        _estado["pedidos"] = {}
        motor = _motor()
        try:
            for jogador in qtds:
                r = _registro().reservar(TIPO, str(partida), [str(jogador)], espaco="gc")
                if not r.ok:
                    for j in list(_estado["reservas"]):
                        _fechar_reserva(j, "livre")
                    raise ErroDeRota(409, "ja_registrado")
                _estado["reservas"][jogador] = r
        except RegistroIndisponivel:
            for j in list(_estado["reservas"]):
                _fechar_reserva(j, "livre")
            raise ErroDeRota(503, "registro_indisponivel") from None
        _estado.update(fase="enviando", resultados=[], resumo=None, erro=None)
        motor.pedir({"tipo": "enviar_partida", "id": partida, "quantidades": dict(qtds), "motivo": motivo,
                     "confirmado": True})
    return {"iniciado": True}


# -- por jogador -------------------------------------------------------------------------------------
_URL_JOGADOR = re.compile(r"(?:jogador|player)/(\d{1,12})(?![\d])", re.I)
OPERACOES = ("rp", "desafio", "freeze")


def buscar_jogador(params: dict) -> dict:
    texto = str(_so(params, {"jogador"})["jogador"] or "").strip()[:300]
    m = _URL_JOGADOR.search(texto)
    try:
        jogador = rp.validar_id(m.group(1) if m else texto, "ID do jogador")
    except rp.ErroValidacao:
        raise ErroDeRota(400, "jogador_invalido") from None
    with _trava:
        _livre()
        motor = _motor()
        _estado.update(fase="buscando", partida=None, jogador=jogador, ficha=None, jogadores=[], resultados=[], resumo=None,
                       erro=None, progresso="", pedidos={})
        motor.pedir({"tipo": "buscar_jogador", "id": jogador})
    return {"buscando": True, "jogador": jogador}


_CAMPOS_JOGADOR = {"jogador", "operacao", "valor", "motivo", "torneio", "partida"}


def _pedido_jogador(params) -> tuple:
    jogador, operacao, valor = params["jogador"], params["operacao"], params["valor"]
    if _estado["fase"] != "pronta" or _estado["jogador"] is None or str(jogador) != str(_estado["jogador"]):
        raise ErroDeRota(409, "busque_de_novo")
    if operacao not in OPERACOES or not isinstance(valor, int) or isinstance(valor, bool):
        raise ErroDeRota(400, "quantidade_invalida")
    motivo, torneio, partida = "", "", ""
    try:
        if operacao == "rp":
            valor = rp.validar_quantidade(valor, _limite())
            motivo = rp.validar_motivo(params["motivo"], rp.MOTIVOS_JOGADOR)
            if motivo == "tournament" and params["torneio"]:
                torneio = str(rp.validar_id(params["torneio"], "ID do campeonato"))
            if motivo == "cheater" and params["partida"]:
                partida = str(rp.validar_id(params["partida"], "ID da partida"))
        elif not 0 <= valor <= 1000:
            raise ErroDeRota(400, "quantidade_invalida")
    except rp.ErroValidacao:
        raise ErroDeRota(400, "quantidade_invalida") from None
    return _estado["jogador"], operacao, valor, motivo, torneio, partida


def preparar_jogador(params: dict) -> dict:
    _so(params, _CAMPOS_JOGADOR)
    with _trava:
        _drenar()
        chave = _pedido_jogador(params)
        _dono_do_app()
        ident = secrets.token_hex(12)
        _estado["pedidos"] = {ident: (chave, time.time() + config.VALIDADE_S["acao"])}
    return {"pedido": ident, "confirmacao_exigida": CONFIRMACAO}


def enviar_jogador(params: dict, pedido=None) -> dict:
    _so(params, _CAMPOS_JOGADOR | {"confirmacao"})
    with _trava:
        _drenar()
        guardado = _estado["pedidos"].get(str(pedido))
        if guardado is None or guardado[1] < time.time():
            raise ErroDeRota(401, "pedido_vencido")
        jogador, operacao, valor, motivo, torneio, partida = chave = _pedido_jogador(params)
        if guardado[0] != chave:
            raise ErroDeRota(403, "pedido_diferente")
        if params["confirmacao"] != CONFIRMACAO:
            raise ErroDeRota(400, "confirmacao_ausente")
        _dono_do_app()
        _estado["pedidos"] = {}
        motor = _motor()
        # sem report: o mesmo valor ao mesmo jogador não repete no dia; contador (define, não soma) não repete no minuto
        selo = time.strftime("%Y%m%d" if operacao == "rp" else "%Y%m%d%H%M")
        nome = f"rpj-{operacao}-{selo}-{'n' if valor < 0 else 'p'}{abs(valor)}"
        try:
            r = _registro().reservar(TIPO, None, [str(jogador)], chave_alternativa=nome, espaco="gc")
        except RegistroIndisponivel:
            raise ErroDeRota(503, "registro_indisponivel") from None
        if not r.ok:
            raise ErroDeRota(409, "ja_registrado")
        _estado["reservas"][jogador] = r
        _estado.update(fase="enviando", resultados=[], resumo=None, erro=None)
        if operacao == "rp":
            motor.pedir({"tipo": "enviar_jogador", "id": jogador, "quantidade": valor, "motivo": motivo,
                         "torneio_id": torneio or None, "partida_id": partida or None, "confirmado": True})
        else:
            motor.pedir({"tipo": f"alterar_{operacao}", "id": jogador, "valor": valor, "confirmado": True,
                         "texto_digitado": "confirmar"})
    return {"iniciado": True}


ROTAS_LER = {"estado": estado, "buscar": buscar, "cancelar": cancelar, "preparar": preparar,
             "buscar_jogador": buscar_jogador, "preparar_jogador": preparar_jogador}
ROTAS_AGIR = {"enviar": enviar, "enviar_jogador": enviar_jogador}
