"""Lê as contas de um par ou de uma comparação (2 a 6 contas: EMAC, perfil público e admin da GC) para o Painel de
Smurf. SÓ LEITURA.

Uma leitura por vez, com o perfil do navegador do robô (reservado como nas outras automações do Garga). Quem lê
cada conta é `contas.ler_conta`; aqui só ficam a reserva do navegador, a ordem (A, B, C...), o estado que a página
consulta e um cache em memória por Steam (clicar de novo no mesmo par não abre o navegador). O cache vale só 5 min,
guarda no máximo 200 contas e é limpo a cada abertura do painel e depois de qualquer punição aplicada pelo Garga:
um "não banido" velho poderia levar a punir de novo. "Reler" ignora o cache.
"""
import logging
import re
import threading
import time
from datetime import datetime

from . import coletor

log = logging.getLogger("garga.painel_smurf")

_STEAM = re.compile(r"7656\d{13}")
VALIDADE_CACHE_SEG = 5 * 60
MAX_CACHE = 200
MAX_CONTAS = 6
LETRAS = "ABCDEF"
_cache = {}                     # steam -> (instante, conta)
_trava_cache = threading.Lock()
_relogio = time.monotonic
MAX_GC = 2000
_gc_lidos = {}                  # steam -> (ID da GC ou "", o EMAC foi lido?) da ÚLTIMA leitura. Só o ID, só na memória


def limpar_cache():
    with _trava_cache:
        _cache.clear()


def _do_cache(steam):
    """Conta guardada há menos de 5 min, ou None. Chamar com a trava."""
    item = _cache.get(steam)
    if item is None:
        return None
    if _relogio() - item[0] > VALIDADE_CACHE_SEG:
        del _cache[steam]
        return None
    return item[1]


def _anotar_gc(steam, conta):
    """Guarda o ID da GC que o EMAC mostrou na última leitura. Vale mesmo com a ficha vencida ou fora do cache (login
    caído só no Admin GC): a conta continua aberta na tela. Leitura nova sem o ID apaga o antigo. Chamar com a trava."""
    emac = (conta or {}).get("emac")
    _gc_lidos.pop(steam, None)
    _gc_lidos[steam] = (str((emac or {}).get("gc_id") or ""), bool(emac))
    while len(_gc_lidos) > MAX_GC:
        del _gc_lidos[next(iter(_gc_lidos))]


def gc_lido(steam):
    """(ID ou "", EMAC lido?) ou None se a conta não foi lida nesta abertura do app."""
    with _trava_cache:
        return _gc_lidos.get(steam)


def _guardar(steam, conta):
    with _trava_cache:
        _anotar_gc(steam, conta)
        _cache[steam] = (_relogio(), conta)
        while len(_cache) > MAX_CACHE:
            del _cache[min(_cache, key=lambda k: _cache[k][0])]


PREFIXO_GC = "gc:"
LIMITE_ENTRADA = 300


def conta_da_entrada(texto):
    """Texto colado em "Comparar contas" (Steam64, ID da GC ou URL da GC/admin/EMAC) -> Steam64 ou 'gc:<id>'.
    Só o ID extraído é usado: nenhuma URL vinda da página é aberta. ValueError se não houver ID."""
    from modulos.garga import core
    if not isinstance(texto, str) or not texto.strip() or len(texto) > LIMITE_ENTRADA:
        raise ValueError("Cole o Steam, o ID da GC ou a URL da conta.")
    achado = core.extrair_id_limpo(texto)
    if not achado:
        raise ValueError("Não achei um Steam nem um ID da GC no texto colado.")
    return achado if core.eh_id_steam(achado) else PREFIXO_GC + achado


def validar_par(corpo):
    """Da página: {'id', 'steam_a', 'steam_b'} (par de voz) ou {'entradas': [2 a 6 textos]} (Comparar contas;
    'entrada_a'/'entrada_b' também valem) -> (id, [contas]), cada conta Steam64 ou 'gc:<id>' (resolvido no
    navegador). ValueError se inválido."""
    if "entradas" in corpo or "entrada_a" in corpo or "entrada_b" in corpo:
        entradas = corpo.get("entradas") if "entradas" in corpo else [corpo.get("entrada_a"), corpo.get("entrada_b")]
        if not isinstance(entradas, list) or not 2 <= len(entradas) <= MAX_CONTAS:
            raise ValueError(f"Compare de 2 a {MAX_CONTAS} contas.")
        contas = [conta_da_entrada(e) for e in entradas]
        if len(set(contas)) != len(contas):
            raise ValueError("Tem conta repetida.")
        return None, contas
    a, b = str(corpo.get("steam_a") or ""), str(corpo.get("steam_b") or "")
    if not (_STEAM.fullmatch(a) and _STEAM.fullmatch(b)) or a == b:
        raise ValueError("Par inválido.")
    pid = corpo.get("id")
    if pid is not None and not (isinstance(pid, int) and 0 <= pid < 10 ** 12):
        raise ValueError("Par inválido.")
    return pid, [a, b]


def para_pagina(ficha, steam):
    """Ficha de `contas.ler_conta` -> bloco 'Conta' do contrato da página (sem o campo de erros internos)."""
    ficha = ficha or {}
    return {"steam": steam, "emac": ficha.get("emac"), "perfil_publico": ficha.get("perfil_publico"),
            "admin": ficha.get("admin"), "falhas": sorted((ficha.get("erros") or {}).keys()),
            "lido_em": datetime.now().strftime("%H:%M:%S")}     # do cache, continua a hora da leitura de verdade


def _so_steam(x):
    return x if _STEAM.fullmatch(x or "") else ""                # 'gc:<id>' ainda sem Steam


class EstadoPar(coletor.EstadoBusca):
    """`contas` vem por letra (A, B, C...) na ordem pedida; `steams` é a lista resolvida (steam_a/steam_b = as duas
    primeiras, para a tela de pares)."""

    def __init__(self, pid=None, contas=None):
        super().__init__()
        self._dados = {"estado": "parado", "mensagem": "", "id": pid, "contas": {}, "steams": [], "steam_a": "",
                       "steam_b": ""}
        self._definir_steams([_so_steam(x) for x in (contas or [])])

    def _definir_steams(self, steams):
        self._dados.update(steams=list(steams), steam_a=steams[0] if steams else "",
                           steam_b=steams[1] if len(steams) > 1 else "")

    def definir_steams(self, steams):
        with self._trava:
            self._definir_steams(steams)

    def foto(self):
        with self._trava:
            return {**self._dados, "contas": dict(self._dados["contas"]), "steams": list(self._dados["steams"])}


def pedido_reler(corpo, quantas):
    """Do corpo da página: `reler: true` (todas as contas) ou `reler_contas: ['B']` (só essas letras) -> True, um
    frozenset de letras ou False. `reler` só vale se for exatamente true (como sempre). ValueError se uma letra
    não existir entre as `quantas` contas lidas ou se a lista não for de letras."""
    if corpo.get("reler") is True:
        return True
    letras = corpo.get("reler_contas")
    if letras is None:
        return False
    validas = LETRAS[:quantas]
    if (not isinstance(letras, list) or not letras or len(letras) > MAX_CONTAS
            or not all(isinstance(x, str) and len(x) == 1 and x in validas for x in letras)):
        raise ValueError("Conta para reler inválida.")
    return frozenset(letras)


def _forcar(reler, lado):
    """`reler` True lê todas de novo; um conjunto de letras lê só essas (as outras vêm do cache)."""
    return reler is True or (not isinstance(reler, bool) and bool(reler) and lado in reler)


def ler_par(abrir_pagina, ler_conta, pid, steams, estado, reler=False):
    """Lê as contas na ordem (do cache quando já lidas, salvo `reler`). `reler` pode ser True (todas) ou um conjunto
    de letras (só essas). `abrir_pagina()` só é chamada se faltar alguma. Separado do navegador para os testes."""
    lados = list(zip(LETRAS, steams))
    with _trava_cache:
        prontas = {lado: (None if _forcar(reler, lado) else _do_cache(s)) for lado, s in lados}
    estado.atualizar(contas={k: v for k, v in prontas.items() if v})
    faltam = [(lado, s) for lado, s in lados if not prontas[lado]]
    if faltam:
        pagina = abrir_pagina()
        for lado, steam in faltam:
            if estado.cancelar.is_set():
                raise coletor.BuscaCancelada()
            estado.atualizar(mensagem=f"Lendo a conta {lado}...")
            ficha = ler_conta(pagina, steam)
            conta = para_pagina(ficha, steam)
            if not caiu_no_login(ficha):       # caída no login vai para a tela como erro, mas não fica no cache
                _guardar(steam, conta)
            else:
                with _trava_cache:
                    _cache.pop(steam, None)    # relida e caiu: a ficha anterior também não vale mais
                    _anotar_gc(steam, conta)
            with estado._trava:
                estado._dados["contas"] = {**estado._dados["contas"], lado: conta}
    estado.atualizar(estado="pronto", mensagem="")


def onde_pediu_login(ficha):
    """"emac", "admin" ou "" pelo que a ficha mostra."""
    caidos = {k for k, v in ((ficha or {}).get("erros") or {}).items() if v == "login"}
    if "emac" in caidos:
        return "emac"
    return "admin" if caidos else ""


def pedir_login(core, aberto, pagina, onde, ficha, estado, invisivel=True):
    """Janela para a frente na tela de login, espera o staff e esconde. Sem login a tempo: PermissionError('login')."""
    from toxigarga_core.seguranca.login import LoginNaoFeito

    if onde == "emac":
        aberto.login_ok = False
        coletor.garantir_login_emac(core, pagina, estado, invisivel)
        return
    gc = str((((ficha or {}).get("emac")) or {}).get("gc_id") or "")
    url = f"{core.GC_BASE}/admins/membros/view/{gc}" if gc.isdigit() else f"{core.GC_BASE}/admins"
    estado.atualizar(mensagem="Aguardando login no navegador.")

    def dormir(segundos):
        if estado.cancelar.is_set():
            raise coletor.BuscaCancelada()
        pagina.wait_for_timeout(int(segundos * 1000))

    try:
        pagina.goto(url, wait_until="domcontentloaded", timeout=30000)
        if core._pagina_em_login(pagina):
            core.esperar_login_na_janela(pagina, url, dormir=dormir)
    except LoginNaoFeito:
        raise PermissionError("login") from None
    estado.atualizar(mensagem="Login feito. Lendo...")


class ContaNaoAchada(Exception):
    """Mensagem curta para a página (sem texto da GC)."""


def resolver_contas(abrir_pagina, resolver_steam, contas, estado):
    """'gc:<id>' -> Steam64 lendo a página do membro no admin (só leitura). Depois de resolver, nenhuma pode repetir.
    Separado do navegador para os testes."""
    saida = []
    for n, x in enumerate(contas, 1):
        if x.startswith(PREFIXO_GC):
            if estado.cancelar.is_set():
                raise coletor.BuscaCancelada()
            gc = x[len(PREFIXO_GC):]
            estado.atualizar(mensagem=f"Achando a conta da GC {gc}...")
            try:
                steam = str(resolver_steam(abrir_pagina(), gc) or "")
            except Exception as e:
                if type(e).__name__ == "NavegadorFechado" or isinstance(e, (PermissionError, coletor.BuscaCancelada)):
                    raise
                raise ContaNaoAchada(f"Não achei a conta {n} (ID da GC {gc}).") from e
            if not _STEAM.fullmatch(steam):
                raise ContaNaoAchada(f"Não achei o Steam da conta {n}.")
            x = steam
        saida.append(x)
    if len(set(saida)) != len(saida):
        raise ContaNaoAchada("Duas das contas são a mesma conta.")
    estado.definir_steams(saida)
    return saida


def conferir_gc(estado, entradas, steams):
    """Prova no sentido contrário: a conta lida pelo Steam resolvido tem de ter o MESMO ID da GC digitado. Se o EMAC
    mostrar outro ID, a tela não pode mostrar essa ficha como se fosse a conta pedida."""
    contas = estado.foto()["contas"]
    for n, (lado, entrada, steam) in enumerate(zip(LETRAS, entradas, steams), 1):
        if not entrada.startswith(PREFIXO_GC):
            continue
        gc_lido = str(((contas.get(lado) or {}).get("emac") or {}).get("gc_id") or "")
        if gc_lido != entrada[len(PREFIXO_GC):]:          # sem ID no EMAC também reprova (falha fechada)
            with _trava_cache:
                _cache.pop(steam, None)
                _gc_lidos.pop(steam, None)
            motivo = "o EMAC mostra outro ID da GC" if gc_lido else "o EMAC não confirmou o ID da GC"
            raise ContaNaoAchada(f"A conta {n} não confere: {motivo}.")


class LeitorPar(threading.Thread):
    def __init__(self, pid, contas, estado, invisivel=True, reler=False):
        super().__init__(daemon=True, name="garga-painel-smurf-par")
        self.pid, self.contas, self.estado, self.invisivel, self.reler = pid, list(contas), estado, invisivel, reler

    def run(self):
        from modulos.garga import core
        from . import contas as fichas
        from . import navegador

        self.estado.atualizar(estado="buscando", mensagem="Abrindo as contas...")
        resolver = any(x.startswith(PREFIXO_GC) for x in self.contas)
        with _trava_cache:
            tudo_no_cache = not resolver and not self.reler and all(_do_cache(x) is not None for x in self.contas)
        if tudo_no_cache:
            ler_par(lambda: None, fichas.ler_conta, self.pid, self.contas, self.estado)
            return

        def no_navegador(aberto):
            abrir = aberto.pagina
            if not aberto.login_ok:
                # sessão do EMAC caída: mostra a janela e espera o staff entrar, em vez de desistir. Conferido uma vez
                # por abertura do navegador (com ele aberto entre os pares, não repete a cada par)
                coletor.garantir_login_emac(core, abrir(), self.estado, self.invisivel)
                aberto.login_ok = True
            def entrar(pagina, onde, ficha=None):
                pedir_login(core, aberto, pagina, onde, ficha, self.estado, self.invisivel)

            def resolver(pagina, gc):
                try:
                    return fichas.resolver_steam(pagina, gc)
                except fichas.Falha as e:
                    if str(e) != "login":
                        raise
                    entrar(pagina, "admin", {"emac": {"gc_id": gc}})
                    return fichas.resolver_steam(pagina, gc)

            steams = resolver_contas(abrir, resolver, self.contas, self.estado)

            def ler_conferindo(pagina, steam):
                ficha = fichas.ler_conta(pagina, steam)
                onde = onde_pediu_login(ficha)
                if onde:                      # o staff entra e a mesma conta é lida de novo, sem outro clique
                    entrar(pagina, onde, ficha)
                    aberto.login_ok = True
                    ficha = fichas.ler_conta(pagina, steam)
                if caiu_no_login(ficha):
                    aberto.login_ok = False      # a sessão caiu no meio: a próxima leitura confere de novo
                return ficha

            ler_par(abrir, ler_conferindo, self.pid, steams, self.estado, reler=self.reler)
            conferir_gc(self.estado, self.contas, steams)

        try:
            navegador.sessao.executar(no_navegador, invisivel=self.invisivel)
        except coletor.BuscaCancelada:
            self.estado.atualizar(estado="parado", mensagem="Leitura cancelada.")
        except ContaNaoAchada as e:
            self.estado.atualizar(estado="erro", mensagem=str(e))
        except (navegador.NavegadorOcupado, navegador.SessaoEncerrada) as e:
            self.estado.atualizar(estado="erro", mensagem=str(e))
        except PermissionError as e:
            self.estado.atualizar(estado="erro", mensagem=coletor._mensagem_de_erro(e))
        except Exception as e:
            log.warning("Painel de Smurf: leitura das contas falhou (%s)", type(e).__name__)
            self.estado.atualizar(estado="erro", mensagem="Não consegui ler as contas. Veja o registro do Garga.")


def caiu_no_login(ficha):
    """Algum bloco da ficha (`contas.ler_conta`) caiu no login: a sessão da GC/EMAC expirou no meio."""
    return "login" in ((ficha or {}).get("erros") or {}).values()


# ---------------------------------------------------------------------------------------------------------------------
# Pré-leitura e resumo do mouse (fundo: o que o staff abriu passa na frente; nunca pede login no fundo)
# ---------------------------------------------------------------------------------------------------------------------
MAX_PRELER = 4                  # contas por pedido de pré-leitura (os próximos 2 pares)
CAMPOS_RESUMO = ("nick", "nome_steam", "level", "tipo_conta", "gc_id", "ultimo_login", "n_contas", "tempo_steam")
_resumos = {}                   # steam -> (instante, resumo): só o EMAC, lido quando o mouse para em cima
_resumos_em_curso = set()
VALIDADE_INDISPONIVEL_SEG = 15  # "não deu para ler" não fica guardado: o mouse de novo tenta outra vez


def conferir_login_quieto(aberto):
    """Login do EMAC já vale nesta sessão do navegador? Só OLHA (abre o painel e lê a página): nunca mostra a janela
    nem espera o staff entrar. Usado pelo cartão do mouse."""
    if aberto.login_ok:
        return True
    from modulos.garga import core
    pagina = aberto.pagina()
    pagina.goto(coletor.URL_PAINEL, wait_until="domcontentloaded", timeout=30000)
    if coletor._emac_pede_login(core, pagina):
        return False
    aberto.login_ok = True
    return True


def resumo_de(emac, admin=None):
    """Bloco do EMAC (e o Admin GC, se lido) -> o cartão do mouse. Sem IP, e-mail ou localização."""
    emac = emac or {}
    r = {k: emac.get(k) for k in CAMPOS_RESUMO if emac.get(k) not in (None, "")}
    fonte = admin if isinstance(admin, dict) else emac        # o Admin GC, quando lido, manda; senão o aviso do EMAC
    if "banido" in fonte:
        r["banido"] = fonte.get("banido") is True
        if r["banido"] and fonte.get("motivo_ban"):
            r["motivo_ban"] = fonte["motivo_ban"]
    return r


def resumo_do_cache(steam):
    """Resumo já conhecido (da ficha completa ou do cartão do mouse) ou None."""
    with _trava_cache:
        conta = _do_cache(steam)
        if conta and conta.get("emac"):
            return resumo_de(conta["emac"], conta.get("admin"))
        item = _resumos.get(steam)
        if item:
            idade = _relogio() - item[0]
            validade = VALIDADE_INDISPONIVEL_SEG if item[1].get("indisponivel") else VALIDADE_CACHE_SEG
            if idade <= validade:
                return item[1]
    return None


def pedir_resumo(steam, invisivel=True, sessao=None, ler_emac=None, conferir=None):
    """Devolve o resumo se já existe; senão começa a ler só o EMAC desta conta (em segundo plano) e devolve None."""
    if not _STEAM.fullmatch(str(steam or "")):
        raise ValueError("Steam inválido.")
    pronto = resumo_do_cache(steam)
    if pronto is not None:
        return pronto
    with _trava_cache:
        if steam in _resumos_em_curso:
            return None
        _resumos_em_curso.add(steam)

    def ler():
        from . import contas as fichas
        from . import navegador
        s = sessao or navegador.sessao

        def no_navegador(aberto):
            if not (conferir or conferir_login_quieto)(aberto):
                return None                         # deslogado: não pede login por causa do mouse
            return (ler_emac or fichas._ler_emac)(aberto.pagina(), steam)

        try:
            emac = s.executar(no_navegador, invisivel=invisivel, prioridade=navegador.FUNDO)
            resumo = resumo_de(emac) if emac else {"indisponivel": True}
        except Exception as e:
            log.info("Painel de Smurf: resumo da conta não leu (%s)", type(e).__name__)
            resumo = {"indisponivel": True}
        with _trava_cache:
            _resumos_em_curso.discard(steam)
            _resumos[steam] = (_relogio(), resumo)
            while len(_resumos) > MAX_CACHE:
                del _resumos[min(_resumos, key=lambda k: _resumos[k][0])]

    threading.Thread(target=ler, daemon=True, name="garga-painel-smurf-resumo").start()
    return None


def preler(steams, invisivel=True, sessao=None, ler_conta=None):
    """Lê para o cache as contas dos próximos pares, enquanto o staff olha o atual. Para entre uma conta e outra se o
    staff abrir algo (tarefa urgente). Sem login conferido, não faz nada."""
    from . import navegador
    s = sessao or navegador.sessao
    with _trava_cache:
        faltam = [x for x in dict.fromkeys(steams) if _STEAM.fullmatch(str(x or "")) and _do_cache(x) is None]
    faltam = faltam[:MAX_PRELER]
    if not faltam:
        return 0

    def no_navegador(aberto):
        from . import contas as fichas
        lidas = 0
        for steam in faltam:
            if s.tem_urgente() or not aberto.login_ok:
                break
            with _trava_cache:
                if _do_cache(steam) is not None:
                    continue
            ficha = (ler_conta or fichas.ler_conta)(aberto.pagina(), steam)
            if caiu_no_login(ficha):
                aberto.login_ok = False          # não guarda ficha com bloco caído no login
                break
            _guardar(steam, para_pagina(ficha, steam))
            lidas += 1
        return lidas

    return s.executar(no_navegador, invisivel=invisivel, prioridade=navegador.FUNDO)
