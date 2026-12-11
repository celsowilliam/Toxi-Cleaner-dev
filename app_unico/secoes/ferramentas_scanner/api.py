"""Ferramentas > Scanner no app único (passo 4): varredura OSINT e comparação de hardware, SÓ LEITURA.

Reaproveita por import o motor do Garga (`core.GargaWorker`: lê o admin da GC, o EMACLAB e a voz com o PerfilGarga) e a matriz
pura `scanner_matriz` (linhas de Windows, hardware, nome do PC e voz; vínculos; resumo). Nenhuma regra de negócio é reescrita.

- Perfil: o `GargaWorker.run` reserva o navegador por `core._tentar_reservar_navegador`, que soma o lock local à reserva ENTRE
  processos (F4). Se o Painel Clássico (ou outra automação) estiver com o PerfilGarga, a varredura não abre nada e a rota
  `estado` mostra `perfil_em_uso`.
- Login (F3): o robô só observa; o login é do staff, na janela do navegador (a rota `trazer_janela` só pede para a janela vir
  para a frente). A espera tem limite de 10 min (feito no `core`).
- Só leitura: nada aqui clica em punir, banir, alertar ou marcar. As rotas são todas de `ROTAS_LER`; não há `ROTAS_AGIR`.
- Dado de jogador só no retorno das rotas (a tela). Nada vai para log além do tipo do erro e de contagens. 11/12, a pedido do
  dono: a rota `contas` leva também NOME e E-MAIL da conta na GC (só para a tela do staff; nunca em log, resumo nem outra rota).
  Continua sem titular de pagamento nem IP.
- A varredura é uma por vez. Os resultados ficam só na memória deste processo (`limpar` apaga).
"""
import logging
import queue
import threading
from datetime import datetime

from app_unico.contrato import ErroDeRota
from modulos.garga import core, scanner_matriz as sm

log = logging.getLogger("app_unico.ferramentas_scanner")

MAX_ENTRADAS = 12
MAX_LIMITE = 40
MAX_TEXTO = 300
MAX_RESULTADOS = 60
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ERROS_CONHECIDOS = {core.MSG_PERFIL_EM_USO: "perfil_em_uso",
                    "Já existe uma automação com o navegador em andamento.": "navegador_ocupado",
                    "Operação cancelada: navegador fechado.": "navegador_fechado"}
FILTROS_MATRIZ = ("windows", "hardware", "pc")
_criar_worker = None          # troca nos testes: (ids, fila, evento_login, busca_profunda, limite, invisivel) -> Thread


class _Varredura:
    def __init__(self):
        self.trava = threading.Lock()
        self.estado = "parado"             # parado | lendo | login | pronto | erro
        self.codigo = ""                   # código curto do erro (sem dado de jogador)
        self.feitos, self.total = 0, 0
        self.resultados = []
        self.pedidas = []                  # IDs na ordem digitada
        self.evento_login = threading.Event()
        self.fila = queue.Queue()
        self.worker = None

    def foto(self):
        with self.trava:
            return {"estado": self.estado, "codigo": self.codigo, "feitos": self.feitos, "total": self.total,
                    "contas": len(self.resultados), "mensagem": _MENSAGENS.get(self.estado if not self.codigo else self.codigo, "")}


_MENSAGENS = {
    "parado": "", "lendo": "Lendo as contas...", "login": "Entre na janela do navegador que abriu; a leitura continua sozinha.",
    "pronto": "Leitura concluída.", "erro": "Não consegui concluir a leitura. Veja o registro.",
    "perfil_em_uso": "O navegador do Garga já está em uso por outro programa (o Painel Clássico ou o app novo). "
                     "Feche um deles ou espere terminar. Nada foi aberto.",
    "navegador_ocupado": "Já existe uma automação com o navegador em andamento.",
    "navegador_fechado": "O navegador foi fechado antes de a leitura terminar.",
}
_atual = _Varredura()
_trava_inicio = threading.Lock()


def _definir_worker(fabrica):
    global _criar_worker
    _criar_worker = fabrica


def _reiniciar():
    global _atual
    _atual = _Varredura()


# ------------------------------------------------------------------ leitura dos eventos do motor
def _drenar(v):
    """Consome os eventos que o motor põe na fila (até 'fim' ou 'erro', ou o motor morrer sem avisar)."""
    while True:
        try:
            ev = v.fila.get(timeout=0.5)
        except queue.Empty:
            if v.worker is not None and not v.worker.is_alive():
                with v.trava:
                    if v.estado in ("lendo", "login"):
                        v.estado, v.codigo = "erro", "erro"
                return
            continue
        tipo = ev[0] if ev else ""
        with v.trava:
            if tipo == "resultado" and isinstance(ev[1], dict):
                if len(v.resultados) < MAX_RESULTADOS:
                    v.resultados.append(ev[1])
            elif tipo == "progresso":
                v.feitos, v.total = int(ev[1]), int(ev[2])      # o texto do evento leva o ID da conta: descartado
            elif tipo == "pedir_login":
                v.estado = "login"
            elif tipo == "login_resolvido" and v.estado == "login":
                v.estado = "lendo"
            elif tipo == "fim":
                v.estado = "pronto"
                return
            elif tipo == "erro":
                v.estado, v.codigo = "erro", ERROS_CONHECIDOS.get(str(ev[1]), "erro")
                return
            # 'toast', 'progresso_extra' e o resto: textos com ID/Steam, nunca repassados


# ------------------------------------------------------------------ entrada
def _validar(params):
    if not isinstance(params, dict):
        raise ErroDeRota(400, "pedido_invalido")
    entradas = params.get("entradas")
    if not isinstance(entradas, list) or not 1 <= len(entradas) <= MAX_ENTRADAS:
        raise ErroDeRota(400, "informe_de_1_a_%d_contas" % MAX_ENTRADAS)
    ids = []
    for e in entradas:
        if not isinstance(e, str) or not e.strip() or len(e) > MAX_TEXTO:
            raise ErroDeRota(400, "entrada_invalida")
        achado = core.extrair_id_limpo(e)
        if not achado:
            raise ErroDeRota(400, "nao_achei_steam_nem_id_da_gc")
        ids.append(achado)
    ids = list(dict.fromkeys(ids))
    limite = params.get("limite", 0)
    if not isinstance(limite, int) or isinstance(limite, bool) or not 0 <= limite <= MAX_LIMITE:
        raise ErroDeRota(400, "limite_de_0_a_%d" % MAX_LIMITE)
    invisivel = params.get("invisivel", True)
    if not isinstance(invisivel, bool):
        raise ErroDeRota(400, "pedido_invalido")
    return ids, limite, invisivel


def rota_iniciar(params):
    """Começa a varredura (leitura). params: entradas (2 a 12 textos: Steam64, ID da GC ou URL), limite (0 = só as informadas
    quando há 2 ou mais), invisivel. Uma de cada vez."""
    ids, limite, invisivel = _validar(params)
    global _atual
    with _trava_inicio:         # checar "já tem uma" e criar a nova num passo só: dois pedidos juntos não criam duas varreduras
        with _atual.trava:
            if _atual.estado in ("lendo", "login"):
                raise ErroDeRota(409, "varredura_em_andamento")
        v = _Varredura()
        fabrica = _criar_worker or core.GargaWorker
        v.worker = fabrica(ids, v.fila, v.evento_login, True, limite, invisivel)   # análise cruzada (HWID) sempre ligada, como no Flet
        v.estado, v.total, v.pedidas = "lendo", len(ids), ids
        _atual = v
        threading.Thread(target=_drenar, args=(v,), daemon=True, name="app-unico-scanner-eventos").start()
        v.worker.start()
    return {"iniciado": True, "contas_pedidas": len(ids)}


def rota_estado(params):
    return _atual.foto()


def rota_trazer_janela(params):
    """Pede ao motor para trazer a janela do navegador para a frente (para o staff fazer o login). Não age na página."""
    if _atual.estado == "login":
        _atual.evento_login.set()
    return {"pedido": _atual.estado == "login"}


def rota_limpar(params):
    with _trava_inicio:
        with _atual.trava:
            if _atual.estado in ("lendo", "login"):
                raise ErroDeRota(409, "varredura_em_andamento")
        _reiniciar()
    return {}


# ------------------------------------------------------------------ saída (puro: recebe os resultados do motor)
def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S") if dt else None


def _conta_json(letra, p, hoje):
    ban = sm.ban_resumo(p)
    voz_texto, _dica, confirmados = sm.voz_resumo(p)
    emac = p.get("emac") or {}
    return {"letra": letra, "nick": p.get("nick") if p.get("nick") not in (None, "-") else "",
            "steam_id": p.get("steam_id") if p.get("steam_id") != sm.SEM else "",
            "gc_id": p.get("gc_id") if p.get("gc_id") != sm.SEM else "", "login_steam": sm.conta_steam(p),
            "criado_em": p.get("criado_em") if p.get("criado_em") not in (None, "-") else "",
            "horas_cs": p.get("horas_cs") if p.get("horas_cs") not in (None, "-") else "",
            "verificado": bool(p.get("verificado")), "assinante": p.get("assinante_tipo") or "Não",
            "ban": None if ban is None else {"rotulo": ban[0], "data": ban[1], "detalhe": ban[2]},
            "level": str(emac.get("level") or "")[:10],
            "nome": p.get("nome") if p.get("nome") not in (None, "-") else "",
            "email": p.get("email") if p.get("email") not in (None, "-") else "",
            "partidas_meses": [[r, n] for r, n in sm.partidas_ultimos_meses(p, 3, hoje)],
            "partidas_horarios": _horarios(p),
            "contas_ligadas": len(emac.get("contas") or []), "voz": {"texto": voz_texto, "confirmados": confirmados}}


def _horarios(p):
    """Início de cada partida lida na aba Partidas (lobby): [{"data": ISO, "lobby": "123"}], do mais novo ao mais antigo. Vazio se não leu."""
    saida = []
    for x in p.get("partidas_horarios") or []:
        dt = sm.parse_data(x.get("data")) if isinstance(x, dict) else None
        lobby = str(x.get("lobby", "")) if isinstance(x, dict) else ""
        if dt and lobby.isdigit() and len(lobby) <= 12:
            saida.append({"data": _iso(dt), "lobby": lobby})
    return sorted(saida, key=lambda m: m["data"], reverse=True)[:400]


def maquinas_do_scanner(resultados):
    """Máquinas lidas no EMAC por conta (CPU, GPU, RAM, Windows, nome do PC e data do login), do login mais recente ao mais antigo."""
    saida = {}
    for letra, p in zip(LETRAS, _unificadas(resultados)):
        linhas = []
        for x in (p.get("emac") or {}).get("pcs") or []:
            if not isinstance(x, dict):
                continue
            linhas.append({"cpu": str(x.get("cpu", ""))[:120], "gpu": str(x.get("gpu", ""))[:120], "ram": str(x.get("ram", ""))[:40],
                           "windows": str(x.get("windows", ""))[:120], "nome": str(x.get("nome", ""))[:80],
                           "data": _iso(sm.parse_data(x.get("data")))})
        saida[letra] = sorted(linhas, key=lambda m: m["data"] or "", reverse=True)[:200]
    return saida


def _unificadas(resultados):
    contas = sm.unificar(resultados)
    if len(contas) > len(LETRAS):
        raise ErroDeRota(409, "contas_demais")
    return contas


def contas_do_scanner(resultados, hoje=None):
    hoje = hoje or datetime.now()
    return [_conta_json(LETRAS[i], p, hoje) for i, p in enumerate(_unificadas(resultados))]


def _linha_json(ln):
    return {"tipo": ln.tipo, "rotulo": sm.ROTULOS_TIPO.get(ln.tipo, ln.tipo.title()), "valor": ln.valor,
            "curto": sm.curto(ln.tipo, ln.valor), "bate": ln.bate, "generica": ln.generica, "contas": ln.contas,
            "celulas": {LETRAS[i]: {"primeiro": _iso(c.primeiro), "ultimo": _iso(c.ultima), "detalhe": c.detalhe}
                        for i, c in sorted(ln.celulas.items())}}


def _linha_voz_json(ln):
    return {"parceiro": ln.parceiro, "rotulo": ln.rotulo, "no_scan": ln.no_scan, "bate": ln.bate,
            "pares": {LETRAS[i]: {"score": par.get("score"), "status": sm.status_voz(par), "hwid": bool(par.get("hwid")),
                                  "ip": bool(par.get("ip")), "data": par.get("data") or ""} for i, par in sorted(ln.pares.items())}}


def matriz_do_scanner(resultados, filtro, ordem="acesso"):
    contas = _unificadas(resultados)
    if filtro == "voz":
        return {"filtro": "voz", "linhas": [_linha_voz_json(ln) for ln in sm.linhas_voz(contas)]}
    return {"filtro": filtro, "linhas": [_linha_json(ln) for ln in sm.linhas(contas, filtro, ordem=ordem)]}


def resumo_do_scanner(resultados, hoje=None):
    contas = _unificadas(resultados)
    return {"batem": sm.contagem_batem(contas), "ligadas": sm.resumo_ligadas(contas, hoje),
            "vinculos": [{"a": LETRAS[v["a"]], "b": LETRAS[v["b"]], "windows": v["windows"], "hardware": v["hardware"],
                          "pcs": len(v["pcs"])} for v in sm.vinculos(contas)],
            "texto": sm.resumo_texto(contas)}


# ------------------------------------------------------------------ rotas de leitura dos resultados
def na_ordem_pedida(resultados, pedidas):
    """As abas do robô terminam fora de ordem. A letra A tem de ser a 1ª conta digitada, como no par a par e na punição."""
    def posicao(r):
        return next((i for i, x in enumerate(pedidas) if x in (str(r.get("steam_id")), str(r.get("gc_id")))), len(pedidas))
    return sorted(resultados, key=posicao)


def _pronta():
    with _atual.trava:
        if not _atual.resultados:
            raise ErroDeRota(409, "sem_resultado")
        return na_ordem_pedida(_atual.resultados, _atual.pedidas)


def rota_contas(params):
    return {"contas": contas_do_scanner(_pronta())}


def rota_matriz(params):
    if not isinstance(params, dict) or params.get("filtro") not in FILTROS_MATRIZ + ("voz",):
        raise ErroDeRota(400, "filtro_invalido")
    ordem = params.get("ordem", "acesso")
    if ordem not in ("acesso", "nome"):
        raise ErroDeRota(400, "ordem_invalida")
    return matriz_do_scanner(_pronta(), params["filtro"], ordem)


def rota_maquinas(params):
    return {"contas": maquinas_do_scanner(_pronta())}


def rota_resumo(params):
    return resumo_do_scanner(_pronta())


ROTAS_LER = {"iniciar": rota_iniciar, "estado": rota_estado, "trazer_janela": rota_trazer_janela, "limpar": rota_limpar,
             "contas": rota_contas, "matriz": rota_matriz, "resumo": rota_resumo, "maquinas": rota_maquinas}
ROTAS_AGIR = {}
