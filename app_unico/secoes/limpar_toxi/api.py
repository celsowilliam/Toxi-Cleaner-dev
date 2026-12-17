"""Limpar Toxi de verdade (seção `limpar_toxi`). Contrato: app_unico/CONTRATO_TOXI_F2_B4.md, seção "Limpar Toxi de verdade".

- `preparar` (ROTAS_LER, token `ler`): valida data, quantidade e inicial do staff e guarda um pedido de uso único.
  Não lê a GC. O servidor troca o `pedido` por um token `acao` preso a ele (config.ROTAS_QUE_EMITEM_ACAO).
- `iniciar` (ROTAS_AGIR, token `acao`, config.ROTAS_AGIR_LIBERADAS): exige o pedido preparado, os mesmos campos e a
  confirmação exata. Só roda se o registro deste PC diz que o app é o dono de `toxi.resultado` (a reserva real do motor).
  Sem isso: 501 `acao_real_desligada`, e o motor nem é criado.
- `estado` e `parar` (ROTAS_LER): `estado` só lê; `parar` pede parada ao fim do report atual, sem escrever nada.

O motor é criado só em `iniciar`: `definir_fabrica` (testes) ou o motor real (modulos/toxi/limpar_app.py).
"""
import datetime
import logging
import re
import secrets
import threading
import time
import webbrowser

from app_unico import acoes_fluxo, config
from app_unico.contrato import ErroDeRota
from app_unico.limpar_toxi_job import Job, JaRodando, NadaRodando
from app_unico.lote_limpar import validar_quantidade
from toxigarga_core.acoes.registro import RegistroAcoes, RegistroIndisponivel

log = logging.getLogger("app_unico.limpar_toxi")

CONFIRMACAO = "Entendo que não pode ser desfeita"
_DATA = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_STAFF = re.compile(r"^[A-Za-zÀ-ÿ]{1,8}$")
_CAMPOS_PEDIDO = {"data", "quantidade_maxima", "staff"}

_trava = threading.Lock()
_estado = {"fabrica": None, "registro": None, "job": None, "pedidos": {}}


def definir_fabrica(fabrica) -> None:
    """Liga como o motor é criado (`fabrica(staff)` -> motor). None volta ao motor real. Usado pelos testes."""
    _estado["fabrica"] = fabrica


def definir_motor(motor) -> None:
    """Atalho de teste: todo início usa este motor."""
    definir_fabrica(None if motor is None else (lambda staff: motor))


def definir_registro(registro) -> None:
    """Registro de ações usado para conferir o dono (None = o registro padrão deste PC)."""
    _estado["registro"] = registro


def _registro():
    if _estado["registro"] is None:
        try:
            _estado["registro"] = RegistroAcoes()
        except RegistroIndisponivel:
            raise ErroDeRota(503, "registro_indisponivel") from None
    return _estado["registro"]


def _dono_do_app() -> None:
    """O app só age se for o dono de `toxi.resultado` neste PC (a chave que o motor reserva); senão 501 (o Clássico segue)."""
    reg = _registro()
    try:
        ok = reg.dono("toxi.resultado") in ("novo", "ambos")
    except RegistroIndisponivel:
        raise ErroDeRota(503, "registro_indisponivel") from None
    if not ok:
        raise ErroDeRota(501, "acao_real_desligada")


def _fabrica_padrao(staff: str):
    try:
        from app_unico import guardados
        from modulos.toxi.limpar_app import MotorLimparApp
        MotorLimparApp.guardar_dados = staticmethod(guardados.guardar)
        from modulos.toxi.toxi_flet import carregar_config, carregar_preferencias_usuario
    except Exception:
        raise ErroDeRota(503, "motor_indisponivel") from None
    prefs = carregar_preferencias_usuario()
    navegador = str(prefs.get("navegador", "edge"))
    return MotorLimparApp(carregar_config(), _assinatura(prefs, staff), navegador, _registro())


def _assinatura(prefs: dict, staff: str) -> str:
    """Quem assina o comentário, como no antigo: 1º nome da equipe; sem equipe, a "inicial" salva. `staff` é o resto."""
    try:
        from toxigarga_core.history import conexao
        cfg = conexao.config_equipe()
        nome = (getattr(cfg, "nome", "") or "").strip() if cfg else ""
    except Exception:
        nome = ""
    return (nome.split(" ")[0] if nome else str(prefs.get("inicial", "")).strip()) or staff


def _so_campos(params, campos: set) -> dict:
    if not isinstance(params, dict) or set(params) != campos:
        raise ErroDeRota(400, "campos_invalidos")
    return params


def _data_valida(texto) -> str:
    if not isinstance(texto, str) or not _DATA.match(texto):
        raise ErroDeRota(400, "data_invalida")
    try:
        datetime.datetime.strptime(texto, "%d/%m/%Y")
    except ValueError:
        raise ErroDeRota(400, "data_invalida") from None
    return texto


def _staff_valido(texto) -> str:
    if not isinstance(texto, str) or not _STAFF.match(texto):
        raise ErroDeRota(400, "staff_invalido")
    return texto


def _campos_do_pedido(params) -> tuple:
    _so_campos(params, _CAMPOS_PEDIDO)
    return _data_valida(params["data"]), validar_quantidade(params["quantidade_maxima"]), _staff_valido(params["staff"])


def preparar(params: dict) -> dict:
    data, quantidade, staff = _campos_do_pedido(params)
    _dono_do_app()
    ident = secrets.token_hex(12)
    agora = time.time()
    with _trava:
        pedidos = _estado["pedidos"]
        for k in [k for k, v in pedidos.items() if v["vence"] < agora]:
            del pedidos[k]
        pedidos[ident] = {"data": data, "quantidade": quantidade, "staff": staff,
                          "vence": agora + config.VALIDADE_S["acao"]}
    return {"pedido": ident, "data": data, "quantidade_maxima": quantidade, "confirmacao_exigida": CONFIRMACAO}


def iniciar(params: dict, pedido=None) -> dict:
    data, quantidade, staff = _campos_com_confirmacao(params)
    with _trava:
        guardado = _estado["pedidos"].get(str(pedido)) if pedido else None
        if guardado is None or guardado["vence"] < time.time():
            raise ErroDeRota(401, "pedido_vencido")
        if (guardado["data"], guardado["quantidade"], guardado["staff"]) != (data, quantidade, staff):
            raise ErroDeRota(403, "pedido_diferente")
    if params["confirmacao"] != CONFIRMACAO:
        raise ErroDeRota(400, "confirmacao_ausente")
    _dono_do_app()
    with _trava:
        _estado["pedidos"].pop(str(pedido), None)            # uso único: o pedido não serve para outro início
        janela = _estado.get("login_drive")
        if janela is not None and janela.is_alive():        # a limpeza usa o mesmo perfil do navegador
            raise ErroDeRota(409, "login_drive_aberto")
        job_atual = _estado["job"]
        if job_atual is not None and job_atual.rodando() or acoes_fluxo.em_execucao():
            raise ErroDeRota(409, "ja_rodando")
        fabrica = _estado["fabrica"] or _fabrica_padrao
        try:
            motor = fabrica(staff)
        except ErroDeRota:
            raise
        except Exception:
            raise ErroDeRota(503, "motor_indisponivel") from None
        if motor is None:
            raise ErroDeRota(503, "motor_indisponivel")
        job = Job(motor)
        try:
            job.iniciar(data, quantidade)
        except JaRodando:
            raise ErroDeRota(409, "ja_rodando") from None
        _estado["job"] = job
    return {"iniciado": True}


def analisar(params: dict) -> dict:
    """Só lê e classifica os reports do SITE daquele dia (nada a ver com o .report do jogo/Replay). Não grava nada, por
    isso não pede token `acao` nem dono. Motor sem `preparar_analise` não roda (nunca vira limpeza)."""
    data = _data_valida(_so_campos(params, {"data"})["data"])
    with _trava:
        janela = _estado.get("login_drive")
        if janela is not None and janela.is_alive():
            raise ErroDeRota(409, "login_drive_aberto")
        atual = _estado["job"]
        if atual is not None and atual.rodando() or acoes_fluxo.em_execucao():
            raise ErroDeRota(409, "ja_rodando")
        try:
            motor = (_estado["fabrica"] or _fabrica_padrao)("analise")
            motor.preparar_analise()
        except ErroDeRota:
            raise
        except Exception:
            raise ErroDeRota(503, "motor_indisponivel") from None
        job = Job(motor)
        job.iniciar(data, None)
        _estado["job"] = job
    return {"iniciado": True}


def abrir_report(params: dict) -> dict:
    """Abre no navegador deste PC um report da análise atual ou salvo neste PC, para o staff ver no site."""
    numero = _so_campos(params, {"numero"})["numero"]
    job = _estado["job"]
    da_rodada = job is not None and numero in [c["numero"] for c in job.estado()["cards"]]
    if not isinstance(numero, str) or not numero.isdigit() or not (da_rodada or _salvo(numero)):
        raise ErroDeRota(404, "report_nao_encontrado")
    from modulos.toxi.toxi_flet import carregar_config
    url = carregar_config()["url_analisar_template"].format(id=numero)
    if not (_estado.get("abrir_url") or webbrowser.open)(url):
        raise ErroDeRota(502, "navegador_nao_abriu")
    return {"aberto": True}


def _campos_com_confirmacao(params) -> tuple:
    _so_campos(params, _CAMPOS_PEDIDO | {"confirmacao"})
    return _data_valida(params["data"]), validar_quantidade(params["quantidade_maxima"]), _staff_valido(params["staff"])


def rodando() -> bool:
    """Limpeza ou Analisar em curso (a ação real num report espera). Pela trava: não passa no meio de um início."""
    with _trava:
        job = _estado["job"]
        return job is not None and job.rodando()


def ficha_lida(numero: str):
    """O que o Analisar atual leu deste report (ele não salva nada em disco), ou None."""
    motor = getattr(_estado["job"], "_motor", None)
    return (getattr(motor, "fichas", None) or {}).get(numero) if getattr(motor, "analise", False) else None


def _salvo(numero: str) -> bool:
    from app_unico.secoes.toxicidade_dia import api as dia
    try:
        return any(str(i.get("id")) == numero for i in dia._itens())
    except ErroDeRota:
        return False


def fichas_da_analise() -> dict:
    """Número -> ficha (como a da limpeza) dos reports da análise atual que dá para responder no app: de 1 a 6 jogadores,
    todos com ID. É o "salvo" que a ação real compara com a página ao vivo (186184)."""
    job = _estado["job"]
    motor = getattr(job, "_motor", None)
    if motor is None or not getattr(motor, "analise", False):
        return {}
    fichas = {}
    for numero, dados in list(getattr(motor, "fichas", {}).items()):
        jogadores = (dados or {}).get("jogadores") or []
        if (str(numero).isdigit() and 1 <= len(jogadores) <= 6 and all(str(j.get("id", "")).isdigit() for j in jogadores)
                and dados.get("report_id_pagina") == str(numero)):
            fichas[str(numero)] = {"id": str(numero), "grupo": "analise", "registro": {
                "jogadores": [{"id": str(j["id"]), "nick": str(j.get("nick", ""))} for j in jogadores],
                "reportante": str(dados.get("perfil_reportante") or "")}}
    return fichas


def estado(params: dict) -> dict:
    _so_campos(params, set())
    job = _estado["job"]
    if job is None:
        return {"estado": "parado", "data": None, "feitos": 0, "parou_em": None, "motivo": None,
                "ultimo_dia_gravado": None, "reports": [], "drive_sem_login": False, "analise": False, "cards": []}
    r = job.estado()
    if _estado.get("drive_logado") is job:                   # logou depois desta rodada: o aviso sai
        r["drive_sem_login"] = False
    if r.get("analise"):                                     # o id opaco para "Analisar" no app
        from app_unico.secoes.caso_aberto import api as casos
        fichas = fichas_da_analise()
        r["cards"] = [{**c, "caso": casos._caso_id(c["numero"])} if c["numero"] in fichas else c for c in r["cards"]]
        r["cards"] = _com_demo(r["cards"])
        if LER_NOMES_ANTES and fichas and not job.rodando() and _estado.get("nomes_de") is not job:
            _estado["nomes_de"] = job                        # uma vez por análise
            threading.Thread(target=_ler_nomes, args=(fichas,), daemon=True).start()
    return r


LER_NOMES_ANTES = True       # os testes desligam: nada de navegador


def _ler_nomes(fichas: dict) -> None:
    """Lê os nicks de todos os reports analisados antes de o staff abrir cada um. De dois em dois, para o navegador ficar
    livre entre uma leitura e outra (abrir um report ou gravar não esperam a lista toda). Só leitura."""
    try:
        from app_unico import guardados, leitura_report
        ids = list(dict.fromkeys(i for f in fichas.values()
                                 for i in [*(j["id"] for j in f["registro"]["jogadores"]), f["registro"]["reportante"]]
                                 if str(i).isdigit()))
        for _volta in range(2):                              # 2ª volta: quem falhou porque o navegador estava ocupado
            faltam = [i for i in ids if i not in guardados.nicks(ids)]
            for n in range(0, len(faltam), 2):
                guardados.guardar_nicks(leitura_report.ler_nicks(faltam[n:n + 2]))
                time.sleep(1)
    except Exception as e:                                   # E2: só o tipo
        log.warning("nomes da análise não lidos (%s)", type(e).__name__)


def _com_demo(cards: list) -> list:
    """Cada card ganha `partida` (só dígitos, do report lido) e `sem_demo` (a demo não está no PC). Só leitura; se o Replay não
    carregar, os cards seguem como estão (sem a marca)."""
    motor = getattr(_estado["job"], "_motor", None)
    lidas = getattr(motor, "fichas", {}) or {}
    partidas = {}
    for c in cards:
        m = re.search(r"\d{5,12}", str((lidas.get(c["numero"]) or {}).get("id_partida") or ""))
        if m:
            partidas[c["numero"]] = m.group(0)
    if not partidas:
        return cards
    try:
        from app_unico.secoes.ferramentas_replay import adaptador
        sem = adaptador.partidas_sem_demo(set(partidas.values()))
    except Exception:                                      # E2: sem o Replay não há marca, e a lista segue
        sem = set()
    # a demo só é cobrada quando o report não traz prova (link no campo Provas); com prova dá para decidir sem ela
    from modulos.toxi.analise_report import extrair_links
    return [{**c, "partida": partidas[c["numero"]],
             "sem_demo": partidas[c["numero"]] in sem and not extrair_links(str((lidas.get(c["numero"]) or {}).get("provas") or ""))}
            if c["numero"] in partidas else c for c in cards]


def _abrir_login_do_drive() -> bool:
    from modulos.toxi.bot import drive_check
    from modulos.toxi.toxi_flet import carregar_preferencias_usuario
    return drive_check.modo_login(str(carregar_preferencias_usuario().get("navegador", "edge")))


def login_drive(params: dict) -> dict:
    """Abre a janela do Google no perfil do verificador. Quem digita é o staff; o robô só espera o Drive aparecer."""
    _so_campos(params, set())
    with _trava:
        job = _estado["job"]
        if job is not None and job.rodando():                # a limpeza está usando o mesmo perfil
            raise ErroDeRota(409, "ja_rodando")
        aberta = _estado.get("login_drive")
        if aberta is not None and aberta.is_alive():
            return {"aberto": True}

        def esperar():
            try:
                if (_estado.get("abrir_login") or _abrir_login_do_drive)():
                    _estado["drive_logado"] = job
                    _estado["drive_entrou"] = True
            except Exception as erro:
                logging.getLogger("app_unico.limpar_toxi").warning("login do Drive falhou (%s)", type(erro).__name__)

        _estado["login_drive"] = threading.Thread(target=esperar, daemon=True)
        _estado["login_drive"].start()
    return {"aberto": True}


def logins(params: dict) -> dict:
    """O que este app SABE do login do Google desde que abriu; nada é aberto nem conferido aqui."""
    _so_campos(params, set())
    janela, job = _estado.get("login_drive"), _estado["job"]
    if janela is not None and janela.is_alive():
        return {"drive": "aguardando"}
    if job is not None and _estado.get("drive_logado") is not job and job.estado().get("drive_sem_login"):
        return {"drive": "sem_login"}
    return {"drive": "entrou" if _estado.get("drive_entrou") else "nao_conferido"}


def parar(params: dict) -> dict:
    _so_campos(params, set())
    job = _estado["job"]
    if job is None:
        raise ErroDeRota(409, "nada_rodando")
    try:
        job.parar()
    except NadaRodando:
        raise ErroDeRota(409, "nada_rodando") from None
    return {"parando": True}


def _pedir(params: dict, nome: str) -> None:
    _so_campos(params, set())
    job = _estado["job"]
    if job is None:
        raise ErroDeRota(409, "nada_rodando")
    try:
        getattr(job, nome)()
    except NadaRodando:
        raise ErroDeRota(409, "nada_rodando") from None


def pausar(params: dict) -> dict:
    _pedir(params, "pausar")
    return {"pausado": True}


def retomar(params: dict) -> dict:
    """Só segue a rodada que o staff já iniciou com o token `acao`; não começa outra."""
    job = _estado["job"]
    if job is None or not job.estado()["analise"]:
        _dono_do_app()
    _pedir(params, "retomar")
    return {"retomado": True}


# `parar`, `pausar` e `retomar` são de leitura (token `ler`): só mexem na memória da rodada já autorizada.
ROTAS_LER = {"estado": estado, "preparar": preparar, "parar": parar, "pausar": pausar, "retomar": retomar,
             "login_drive": login_drive, "analisar": analisar, "abrir_report": abrir_report, "logins": logins}
ROTAS_AGIR = {"iniciar": iniciar}
