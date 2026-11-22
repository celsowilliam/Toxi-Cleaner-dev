"""Navegador do robô compartilhado pelo Painel de Smurf: abre UMA vez e fica aberto entre as leituras.

Antes cada par abria e fechava o Edge (3 a 6 s só para abrir, mais a conferência do login). Agora uma thread dona do
navegador roda as tarefas do Painel (buscar pares, ler contas, resumo do mouse, cruzamento, marcar Sim/Não no EMAC) uma
por vez, na ordem de prioridade (o que o staff abriu passa na frente da pré-leitura e do resumo do mouse).

Regras que continuam valendo:
- o perfil do robô é um só: a sessão segura a reserva (`core._lock_navegador`) enquanto está aberta;
- o Scanner, a Punição e o leitor de nick tomam o perfil na hora: `encerrar` está em `core.LIBERADORES_NAVEGADOR`,
  termina a tarefa em curso, fecha o navegador e devolve a reserva (a próxima tarefa do Painel reabre);
- parado por `OCIOSO_SEG`, fecha sozinho e devolve a reserva;
- o Playwright só é usado pela thread que o abriu (a API síncrona não aceita outra).
"""
import itertools
import logging
import threading

log = logging.getLogger("garga.painel_smurf")

OCIOSO_SEG = 120
PRAZO_TAREFA_SEG = 15 * 60     # espera máxima de quem pediu (inclui a fila e os 10 min do login do EMAC)
URGENTE, FUNDO = 0, 1          # prioridade: o que o staff abriu / pré-leitura e resumo do mouse


class NavegadorOcupado(Exception):
    """Outra parte do app (Scanner, Punição) está com o perfil do robô. A mensagem vai para a tela."""


class SessaoEncerrada(Exception):
    """O navegador foi devolvido (outra parte do app pediu) antes de a tarefa rodar."""


class TempoEsgotado(SessaoEncerrada):
    """Quem pediu esperou além do prazo. Se a tarefa ainda estava na fila, ela sai e NUNCA roda; se já estava rodando,
    o resultado é descartado (não dá para interromper o Playwright no meio). `rodando` diz qual dos dois."""

    def __init__(self, mensagem, rodando=False):
        super().__init__(mensagem)
        self.rodando = rodando


class _Tarefa:
    def __init__(self, funcao, invisivel, prioridade, seq):
        self.funcao, self.invisivel, self.prioridade, self.seq = funcao, invisivel, prioridade, seq
        self.pronta = threading.Event()
        self.resultado = None
        self.erro = None


class Aberto:
    """O que a tarefa recebe: o contexto do Playwright, a página e se o login do EMAC já foi conferido nesta sessão."""

    def __init__(self, ctx, invisivel):
        self.ctx, self.invisivel = ctx, invisivel
        self.login_ok = False

    def pagina(self):
        return self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()


def _abrir_real(invisivel):
    """Reserva o perfil e abre o Edge. Devolve (Aberto, fechar)."""
    from modulos.garga import core

    avisos = []

    class _Fila:
        def put(_, ev):
            avisos.append(str(ev[-1]))

    if not core._tentar_reservar_navegador(_Fila()):
        raise NavegadorOcupado(avisos[-1] if avisos else "O navegador do robô está em uso por outra parte do app.")
    pw = ctx = None
    try:
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        ctx = pw.chromium.launch_persistent_context(user_data_dir=core.SESSAO_PATH, channel="msedge", headless=False,
                                                    no_viewport=True, args=core._args_navegador(invisivel))
    except Exception:
        _fechar_tudo(ctx, pw)
        core._liberar_navegador()
        raise

    def fechar():
        _fechar_tudo(ctx, pw)
        core._liberar_navegador()

    return Aberto(ctx, invisivel), fechar


def _fechar_tudo(ctx, pw):
    for coisa in (ctx, pw):
        if coisa is None:
            continue
        try:
            coisa.close() if coisa is ctx else coisa.stop()
        except Exception:
            pass


def _parece_quebrado(e):
    try:
        from modulos.garga import core
        return type(e).__name__ == "NavegadorFechado" or core._parece_fechamento(e)
    except Exception:
        return False


class SessaoNavegador:
    def __init__(self, abrir=None, ocioso=OCIOSO_SEG, prazo=PRAZO_TAREFA_SEG):
        self._abrir = abrir or _abrir_real
        self._ocioso = ocioso
        self._prazo = prazo
        self._cond = threading.Condition()
        self._fila = []
        self._seq = itertools.count()
        self._thread = None
        self._parar = False
        self._aberta = False        # com a reserva do perfil na mão (só então `encerrar` tem o que devolver)

    # ---------------------------------------------------------------- quem usa
    def executar(self, funcao, invisivel=True, prioridade=URGENTE):
        """Roda `funcao(aberto)` na thread do navegador e devolve o resultado (bloqueia quem chamou). Erros sobem."""
        tarefa = _Tarefa(funcao, bool(invisivel), prioridade, next(self._seq))
        with self._cond:
            self._fila.append(tarefa)
            if self._thread is None or not self._thread.is_alive():
                self._parar = False
                self._thread = threading.Thread(target=self._rodar, daemon=True, name="garga-painel-smurf-navegador")
                self._thread.start()
            self._cond.notify_all()
        if not tarefa.pronta.wait(self._prazo):
            with self._cond:
                if not tarefa.pronta.is_set():
                    if tarefa in self._fila:
                        self._fila.remove(tarefa)          # falha fechada: o que não rodou não roda mais tarde
                        raise TempoEsgotado("O navegador do robô demorou demais e nada foi feito. Tente de novo.")
                    raise TempoEsgotado("O navegador do robô demorou demais. Confira no EMAC o que aconteceu "
                                        "antes de repetir.", rodando=True)
        if tarefa.erro is not None:
            raise tarefa.erro
        return tarefa.resultado

    def tem_urgente(self):
        """Há uma tarefa do staff esperando: a pré-leitura para entre uma conta e outra para ela passar."""
        with self._cond:
            return any(t.prioridade == URGENTE for t in self._fila)

    def encerrar(self, esperar=20.0):
        """Devolve o perfil: termina a tarefa em curso, fecha o navegador e recusa as que esperavam."""
        if threading.current_thread() is self._thread:
            return          # a própria sessão reservando o perfil (os liberadores incluem este): não se derruba
        with self._cond:
            if not self._aberta and not self._fila:
                return
            self._parar = True
            self._cond.notify_all()
            thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(esperar)

    # ---------------------------------------------------------------- a thread dona do navegador
    def _proxima(self):
        """Chamar com a trava. Devolve a tarefa, None (ocioso ou parar)."""
        while not self._fila and not self._parar:
            if not self._cond.wait(timeout=self._ocioso) and not self._fila:
                return None
        if self._parar:
            return None
        tarefa = min(self._fila, key=lambda t: (t.prioridade, t.seq))
        self._fila.remove(tarefa)
        return tarefa

    def _rodar(self):
        aberto = fechar = None
        while True:
            with self._cond:
                tarefa = self._proxima()
                if tarefa is None:
                    # sai fechando DENTRO da trava: quem chegar agora espera e abre uma thread nova (nada fica perdido)
                    if fechar is not None:
                        try:
                            fechar()
                        except Exception:
                            log.debug("Painel de Smurf: fechar o navegador falhou", exc_info=True)
                    recusadas, self._fila = (self._fila, []) if self._parar else ([], self._fila)
                    self._aberta = self._parar = False
                    self._thread = None
                    break
            try:
                if aberto is not None and aberto.invisivel != tarefa.invisivel:
                    fechar()                                    # trocou o modo fantasma: reabre no modo novo
                    aberto = fechar = None
                    with self._cond:
                        self._aberta = False
                if aberto is None:
                    aberto, fechar = self._abrir(tarefa.invisivel)
                    with self._cond:
                        self._aberta = True
                tarefa.resultado = tarefa.funcao(aberto)
            except Exception as e:
                tarefa.erro = e
                if aberto is not None and _parece_quebrado(e):
                    try:
                        fechar()
                    except Exception:
                        pass
                    aberto = fechar = None
                    with self._cond:
                        self._aberta = False
            finally:
                tarefa.pronta.set()
        for t in recusadas:
            t.erro = SessaoEncerrada("O navegador do robô foi para outra parte do app. Tente de novo.")
            t.pronta.set()


sessao = SessaoNavegador()


def _registrar_liberador():
    try:
        from modulos.garga import core
        if sessao.encerrar not in core.LIBERADORES_NAVEGADOR:
            core.LIBERADORES_NAVEGADOR.append(sessao.encerrar)
    except Exception:
        pass


_registrar_liberador()
