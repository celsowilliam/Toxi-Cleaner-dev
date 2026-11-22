"""Serviço de nick em tempo real para o cabeçalho e os cartões da Análise.

Ler o perfil inteiro (nick + punições + observações) abrindo o Edge a cada jogador levava ~5 s, mais lento que o robô
(um report novo a cada poucos segundos): a fila crescia e o report na tela ficava para trás. Aqui:
- UM navegador oculto (perfil já logado do Garga) fica aberto e é REUTILIZADO, e só o nick é lido (sem abas, sem imagens);
- as buscas começam assim que o report chega (antes de ser aberto) e o pedido MAIS RECENTE passa na frente;
- resultado em cache por ID (na sessão); falha nunca entra no cache (nova tentativa depois);
- o navegador fecha sozinho após alguns segundos sem pedidos, devolvendo o "uma automação por vez" ao Garga;
  `encerrar()` fecha na hora (usado antes de aplicar punições).
Só LÊ a página do membro: nenhum clique, nenhum envio.
"""
import re
import threading
from urllib.parse import urlsplit

from modulos.toxi import antecedentes as ant
from modulos.toxi.leitor_membro import URL_MEMBRO, LeituraIndisponivel

OCIOSO = 8.0   # segundos sem pedidos até fechar o navegador


class _Sessao:
    """Navegador oculto aberto: `pagina` para ler e `fechar()` para devolver tudo (inclusive o lock do Garga)."""

    def __init__(self, pagina, fechar):
        self.pagina = pagina
        self.fechar = fechar


def _abrir_real():
    from modulos.garga import core   # perfil logado e o lock "uma automação por vez"

    from toxigarga_core.seguranca.perfil_lock import ReservaPerfil   # vai sempre no exe
    reserva = ReservaPerfil(core.SESSAO_PATH, lock_local=core._lock_navegador)
    if not reserva.adquirir(0):     # sem espera: perfil ocupado por OUTRO processo (Clássico, app novo) = falha fechada
        raise LeituraIndisponivel("navegador do Garga em uso")
    pw = ctx = None
    try:
        from playwright.sync_api import sync_playwright

        pw = sync_playwright().start()
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=core.SESSAO_PATH, channel="msedge", headless=True, no_viewport=True)
        pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
        # só o HTML interessa: sem imagens, fontes e mídia
        pagina.route("**/*", lambda rota: rota.abort() if rota.request.resource_type in ("image", "font", "media")
                     else rota.continue_())
    except Exception:
        for fechar in (getattr(ctx, "close", None), getattr(pw, "stop", None)):
            try:
                fechar and fechar()
            except Exception:
                pass
        reserva.liberar()
        raise

    def fechar():
        try:
            ctx.close()
        except Exception:
            pass
        try:
            pw.stop()
        except Exception:
            pass
        reserva.liberar()

    return _Sessao(pagina, fechar)


def ler_nick(sessao, jid):
    """Abre o perfil do membro e devolve o nick (parse do <h2> do cabeçalho). Levanta LeituraIndisponivel se não der."""
    jid = str(jid).strip()
    if not re.fullmatch(r"\d{1,12}", jid):     # o ID vem do scraping: só números entram na URL
        raise LeituraIndisponivel("ID de jogador inválido")
    pagina = sessao.pagina
    pagina.goto(URL_MEMBRO.format(id=jid), wait_until="domcontentloaded", timeout=15000)
    atual = (pagina.url or "").lower()
    if "login" in atual or "auth" in atual or not urlsplit(atual).path.rstrip("/").endswith(f"/{jid}"):
        raise LeituraIndisponivel("sessão expirada ou página inesperada")
    for _ in range(6):
        nick = ant.parse_nick(pagina.content())
        if nick:
            return nick
        pagina.wait_for_timeout(400)
    raise LeituraIndisponivel("nick não encontrado na página")


def ler_antecedentes(sessao, jid):
    """Punições e observações do membro ({"nick", "punicoes", "observacoes"}) no MESMO navegador oculto do nick. Só leitura
    (abre as abas Punições e Observações; nunca clica em nada que escreva). Levanta LeituraIndisponivel se não der."""
    from modulos.toxi import leitor_membro
    jid = str(jid).strip()
    if not re.fullmatch(r"\d{1,12}", jid):
        raise LeituraIndisponivel("ID de jogador inválido")
    return leitor_membro.ler_pagina_membro(sessao.pagina, jid)


class ServicoNick:
    """Pedidos de nick (e de antecedentes) em segundo plano, uma leitura por vez, o pedido mais recente primeiro.
    O nick passa na frente: é rápido e aparece no cabeçalho; os antecedentes vêm logo depois, no mesmo navegador."""

    def __init__(self, abrir=None, ler=None, ocioso=OCIOSO, ler_ant=None):
        self._abrir = abrir or _abrir_real
        self._ler = ler or ler_nick
        self._ler_ant = ler_ant or ler_antecedentes
        self._ocioso = ocioso
        self._cache = {}
        self._cache_ant = {}
        self._pendentes = {}     # jid -> [entregar, ...] (nick)
        self._pendentes_ant = {}  # jid -> [entregar, ...] (antecedentes)
        self._pilha = []         # jids a buscar; o último é o mais recente
        self._pilha_ant = []
        self._cond = threading.Condition()
        self._thread = None
        self._parar = False

    def em_cache(self, jid):
        return self._cache.get(str(jid))

    def pedir(self, jid, entregar):
        """`entregar({"nick": ...})` ou `entregar({"erro": tipo, "detalhe": motivo})`, de outra thread."""
        jid = str(jid)
        nick = self._cache.get(jid)
        if nick:
            entregar({"nick": nick})
            return
        with self._cond:
            self._pendentes.setdefault(jid, []).append(entregar)
            if jid in self._pilha:
                self._pilha.remove(jid)
            self._pilha.append(jid)          # o mais recente passa na frente
            self._parar = False
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._rodar, daemon=True)
                self._thread.start()
            self._cond.notify()

    def pedir_antecedentes(self, jid, entregar):
        """`entregar({"nick", "punicoes", "observacoes"})` ou `entregar({"erro": tipo, "detalhe": motivo})`, de outra thread.
        Falha nunca entra no cache e nunca vira "sem antecedentes"."""
        jid = str(jid)
        info = self._cache_ant.get(jid)
        if info:
            entregar(info)
            return
        with self._cond:
            self._pendentes_ant.setdefault(jid, []).append(entregar)
            if jid in self._pilha_ant:
                self._pilha_ant.remove(jid)
            self._pilha_ant.append(jid)
            self._parar = False
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._rodar, daemon=True)
                self._thread.start()
            self._cond.notify()

    def encerrar(self, esperar=10.0):
        """Fecha o navegador agora (pedidos pendentes recebem erro e podem ser refeitos depois)."""
        with self._cond:
            self._parar = True
            self._cond.notify_all()
            thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(esperar)

    def _rodar(self):
        sessao = None
        try:
            while True:
                with self._cond:
                    while not self._pilha and not self._pilha_ant and not self._parar:
                        if not self._cond.wait(timeout=self._ocioso) and not self._pilha and not self._pilha_ant:
                            self._thread = None      # ocioso: fecha o navegador e sai
                            return
                    if self._parar:
                        pendentes, self._pendentes, self._pilha = self._pendentes, {}, []
                        pendentes_ant, self._pendentes_ant, self._pilha_ant = self._pendentes_ant, {}, []
                        self._thread = None
                        break
                    antecedentes = not self._pilha            # nick primeiro; antecedentes quando não há nick esperando
                    jid = (self._pilha_ant if antecedentes else self._pilha).pop()
                try:
                    if sessao is None:
                        sessao = self._abrir()
                    if antecedentes:
                        info = self._ler_ant(sessao, jid)
                        if not info or not (info.get("punicoes") is not None and info.get("observacoes") is not None):
                            raise LeituraIndisponivel("antecedentes não lidos")
                        self._cache_ant[jid] = dict(info)
                        if info.get("nick"):
                            self._cache.setdefault(jid, info["nick"])
                        resultado = dict(info)
                    else:
                        nick = self._ler(sessao, jid)
                        if not nick:
                            raise LeituraIndisponivel("nick vazio")
                        self._cache[jid] = nick
                        resultado = {"nick": nick}
                except Exception as e:
                    resultado = {"erro": type(e).__name__, "detalhe": str(e)[:160]}
                    if not isinstance(e, LeituraIndisponivel) or "sessão" not in str(e):
                        # navegador possivelmente quebrado: fecha e reabre no próximo pedido
                        if sessao is not None:
                            try:
                                sessao.fechar()
                            except Exception:
                                pass
                            sessao = None
                with self._cond:
                    entregas = (self._pendentes_ant if antecedentes else self._pendentes).pop(jid, [])
                self._entregar(entregas, resultado)
            for entregas in [*pendentes.values(), *pendentes_ant.values()]:   # encerrado a pedido: avisa quem esperava
                self._entregar(entregas, {"erro": "Encerrado", "detalhe": "serviço de nick encerrado"})
        finally:
            if sessao is not None:
                try:
                    sessao.fechar()
                except Exception:
                    pass

    @staticmethod
    def _entregar(entregas, resultado):
        for cb in entregas:
            try:
                cb(resultado)
            except Exception:
                pass   # erro da tela não derruba o serviço


servico = ServicoNick()


def _registrar_liberador():
    """O Scanner/Punição do Garga tomam o perfil na hora: o leitor de nick o devolve (e tenta de novo depois)."""
    try:
        from modulos.garga import core
        if servico.encerrar not in core.LIBERADORES_NAVEGADOR:
            core.LIBERADORES_NAVEGADOR.append(servico.encerrar)
    except Exception:
        pass


_registrar_liberador()
