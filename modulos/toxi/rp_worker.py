"""Thread que executa as operações de Devolver RP no navegador do ToxiBot (perfil e sessão GC dele).

A interface só enfileira comandos e lê eventos; nada de Selenium roda fora desta thread. Login: sem sessão,
o navegador abre visível, o robô espera o login (como a triagem) e volta ao modo fantasma conforme as
Configurações. O navegador fica aberto entre buscas e fecha sozinho depois de um tempo ocioso.
Nenhum envio acontece sem `confirmado=True` no comando (o diálogo de confirmação é da interface).
"""
from __future__ import annotations

import queue
import threading
import time
import traceback
from typing import Any, Callable, Dict, Optional

from modulos.toxi.bot import rp

OCIOSO_FECHAR_S = 180.0


def _recusa_se_for_do_app() -> Optional[str]:
    """Trava do programa antigo: com o Devolver RP por partida passado ao app novo neste PC, aqui nada é enviado."""
    from toxigarga_core.acoes import classico
    from toxigarga_core.acoes.registro import RegistroAcoes, RegistroIndisponivel
    try:
        dono = RegistroAcoes().dono("toxi.devolver_rp")
    except RegistroIndisponivel:
        return classico.MENSAGENS["registro"]
    return None if dono == "classico" else classico.MENSAGENS["dono"]


class RPWorker:
    def __init__(self, config: Dict[str, Any], eventos: "queue.Queue",
                 navegador: Callable[[], str] = lambda: "edge",
                 headless: Callable[[], bool] = lambda: True,
                 limite: Callable[[], int] = lambda: rp.LIMITE_PADRAO,
                 abrir: Optional[Callable[..., Any]] = None,
                 registrar: Optional[Callable[..., Any]] = None,
                 sessao_cls: Callable[..., rp.SessaoRP] = rp.SessaoRP,
                 admin: Callable[[], str] = lambda: "",
                 bloqueio: Optional[Callable[[], Optional[str]]] = None) -> None:
        self.config = config
        self.eventos = eventos
        self._navegador = navegador
        self._headless = headless
        self._limite = limite
        self._admin = admin
        self._abrir = abrir
        self._registrar = registrar
        self._sessao_cls = sessao_cls
        self._bloqueio = bloqueio or _recusa_se_for_do_app
        self._fila: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._parar = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._ocupado = False
        self._driver: Any = None
        self._ultimo_uso = time.monotonic()
        self.registro = rp.RegistroSessao()

    # ---------------- API da interface ----------------
    def pedir(self, comando: Dict[str, Any]) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._parar.clear()
            self._thread = threading.Thread(target=self._laco, daemon=True, name="RPWorker")
            self._thread.start()
        self._fila.put(comando)

    def ocupado(self) -> bool:
        return self._ocupado or not self._fila.empty()

    def navegador_aberto(self) -> bool:
        return self._driver is not None

    def fechar_navegador(self) -> None:
        """Pede o fechamento do navegador (feito pela própria thread, para não competir com o driver)."""
        if self._thread is not None and self._thread.is_alive():
            self._fila.put({"tipo": "_fechar"})
        else:
            self._fechar_agora()

    def encerrar(self, esperar: float = 8.0) -> None:
        self._parar.set()
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=esperar)
        self._fechar_agora()

    # ---------------- internos ----------------
    def _emitir(self, *evento: Any) -> None:
        self.eventos.put(evento)

    def _log(self, msg: str) -> None:
        self._emitir("rp_log", msg)

    def _fechar_agora(self) -> None:
        d, self._driver = self._driver, None
        if d is not None:
            try:
                d.quit()
            except Exception:
                pass

    def _abrir_navegador(self, headless: bool) -> Any:
        abrir = self._abrir
        if abrir is None:
            from modulos.toxi.bot import browser
            abrir = browser.abrir_navegador
        d = abrir(self._navegador(), self.config, headless=headless)
        if d is None:
            raise rp.ErroRP("Não foi possível abrir o navegador.")
        return d

    def _sessao(self) -> rp.SessaoRP:
        if self._driver is None:
            self._log("Abrindo o navegador...")
            self._driver = self._abrir_navegador(self._headless())
        return self._sessao_cls(self._driver, limite=self._limite())

    def _com_sessao(self, fn: Callable[[rp.SessaoRP], Any]) -> Any:
        """Roda `fn(sessao)`; se faltar login, mostra o navegador, espera e tenta de novo uma vez."""
        try:
            return fn(self._sessao())
        except rp.ErroSessao:
            self._esperar_login()
            return fn(self._sessao())

    def _esperar_login(self) -> None:
        headless = self._headless()
        if headless:
            self._fechar_agora()
            self._driver = self._abrir_navegador(False)
        d = self._driver
        self._log("⚠ Sessão não encontrada na GC. Faça o login na janela do navegador; continuo sozinho.")
        self._emitir("rp_login")
        try:
            d.get(rp.URL_BASE + "/partida")
        except Exception:
            pass
        while not self._parar.is_set():
            time.sleep(2)
            try:
                formulario = bool(d.find_elements("css selector", "input[type='password']"))
                url = (d.current_url or "").lower()
            except Exception:
                formulario, url = True, "login"
            if not formulario and not any(t in url for t in ("/login", "signin", "oauth", "/auth")):
                break
        if self._parar.is_set():
            raise rp.ErroRP("Operação cancelada.")
        self._emitir("rp_login_ok")
        if headless:
            self._fechar_agora()
            self._driver = self._abrir_navegador(True)

    def _laco(self) -> None:
        while not self._parar.is_set():
            try:
                cmd = self._fila.get(timeout=1.0)
            except queue.Empty:
                if self._driver is not None and time.monotonic() - self._ultimo_uso > OCIOSO_FECHAR_S:
                    self._fechar_agora()
                continue
            self._ocupado = True
            try:
                self._executar(cmd)
            except rp.ErroRP as e:
                self._emitir("rp_erro", cmd.get("tipo", ""), str(e))
            except Exception as e:  # um erro numa operação não derruba a thread
                traceback.print_exc()
                self._emitir("rp_erro", cmd.get("tipo", ""), f"Erro inesperado: {e}")
            finally:
                self._ocupado = False
                self._ultimo_uso = time.monotonic()

    def _executar(self, cmd: Dict[str, Any]) -> None:
        tipo = cmd.get("tipo")
        if tipo == "_fechar":
            self._fechar_agora()
        elif tipo == "buscar_partida":
            p = self._com_sessao(lambda s: s.abrir_partida(cmd["id"]))
            self._emitir("rp_partida", p)
        elif tipo == "buscar_jogador":
            j = self._com_sessao(lambda s: s.abrir_jogador(cmd["id"]))
            self._emitir("rp_jogador", j)
        elif tipo == "enviar_partida":
            self._enviar_partida(cmd)
        elif tipo == "enviar_jogador":
            self._enviar_jogador(cmd)
        elif tipo in ("alterar_desafio", "alterar_freeze"):
            self._alterar_contador(cmd)
        else:
            raise rp.ErroRP(f"Comando desconhecido: {tipo}")

    # ---------------- operações ----------------
    def _historico(self, quantidade: int, jogador: int, payload: Dict[str, Any]) -> None:
        if self._registrar is None:
            return
        try:
            self._registrar(rp.tipo_historico(quantidade), str(jogador), payload, self._admin())
        except Exception:
            traceback.print_exc()

    def _enviar_partida(self, cmd: Dict[str, Any]) -> None:
        partida = rp.validar_id(cmd["id"], "ID da partida")
        qtds = {int(j): int(q) for j, q in cmd["quantidades"].items()}
        motivo = cmd.get("motivo", "")
        confirmado = cmd.get("confirmado") is True
        if not confirmado:
            raise rp.ErroRP("Envio recusado: falta a confirmação do usuário.")
        recusa = self._bloqueio()
        if recusa:
            raise rp.ErroRP(recusa)
        # Antes de tudo: confere no perfil de cada jogador (atividades) quem JÁ recebeu devolução desta partida. Quem já
        # recebeu não recebe de novo; quem não deu para conferir também fica de fora (na dúvida, não envia).
        self._emitir("rp_progresso", 0, len(qtds), "Conferindo nos perfis quem já recebeu...")
        ja_recebeu: Dict[int, str] = {}

        def _conferir(s: rp.SessaoRP):
            for jid, q in list(qtds.items()):
                if q <= 0:
                    continue                      # retirada não é devolução
                try:
                    if partida in s.partidas_devolvidas(jid):
                        ja_recebeu[jid] = "já recebeu a devolução desta partida (consta nas atividades do perfil)"
                except rp.ErroSessao:
                    raise
                except rp.ErroRP as e:
                    ja_recebeu[jid] = f"não deu para conferir o perfil, por isso não enviei ({e})"
        self._com_sessao(_conferir)
        for jid, motivo_pulo in ja_recebeu.items():
            q = qtds.pop(jid)
            self._emitir("rp_resultado", {"jogador": jid, "quantidade": q, "estado": "pulado", "mensagem": "",
                                          "http": None, "rating_antes": None, "rating_depois": None, "detalhe": motivo_pulo})
        if not qtds:
            self._emitir("rp_fim", {"sucesso": 0, "erro": 0, "pulados": len(ja_recebeu)})
            return
        chave = rp.RegistroSessao.chave_partida(partida, qtds, motivo)
        self._emitir("rp_progresso", 0, len(qtds), f"Conferindo ratings antes ({len(qtds)} jogador(es))...")
        antes: Dict[int, Optional[int]] = {}
        if cmd.get("verificar", True):
            def _ler_antes(s: rp.SessaoRP):
                for jid in qtds:
                    antes[jid] = s.abrir_jogador(jid).rating
            try:
                self._com_sessao(_ler_antes)
            except rp.ErroPagina as e:   # jogador sem página de skill-level: segue sem conferir o rating
                self._log(f"Aviso: não foi possível ler o rating antes: {e}")
                antes = {}
        self._emitir("rp_progresso", 0, len(qtds), "Enviando à GC...")
        r = self._com_sessao(lambda s: s.enviar_partida(partida, qtds, motivo, confirmado=confirmado))
        if r.ok:
            self.registro.marcar(chave)
        depois: Dict[int, Optional[int]] = {}
        if r.ok and antes:
            def _ler_depois(s: rp.SessaoRP):
                for jid in qtds:
                    depois[jid] = s.abrir_jogador(jid).rating
            try:
                self._com_sessao(_ler_depois)
            except rp.ErroRP as e:
                self._log(f"Aviso: não foi possível ler o rating depois: {e}")
        resumo = {"sucesso": 0, "erro": 0}
        for i, (jid, q) in enumerate(qtds.items(), start=1):
            a, d = antes.get(jid), depois.get(jid)
            estado = r.estado
            detalhe = r.detalhe
            if r.ok and a is not None and d is not None:
                estado = "confirmado" if d == a + q else "enviado"
                detalhe = "" if estado == "confirmado" else "O rating não mudou exatamente pela quantidade; confira na GC."
            item = {"jogador": jid, "quantidade": q, "estado": estado, "mensagem": r.mensagem, "http": r.http,
                    "rating_antes": a, "rating_depois": d, "detalhe": detalhe}
            resumo["sucesso" if estado in ("confirmado", "enviado") else "erro"] += 1
            self._emitir("rp_resultado", item)
            self._emitir("rp_progresso", i, len(qtds), f"Jogador {jid}: {estado}")
            self._historico(q, jid, {"quantidade": q, "motivo": motivo, "origem": "partida", "partida_id": partida,
                                     "estado": estado, "rating_antes": a, "rating_depois": d})
        resumo["pulados"] = len(ja_recebeu)
        self._emitir("rp_fim", resumo)

    def _enviar_jogador(self, cmd: Dict[str, Any]) -> None:
        jid = rp.validar_id(cmd["id"], "ID do jogador")
        q = int(cmd["quantidade"])
        motivo = cmd.get("motivo", "")
        confirmado = cmd.get("confirmado") is True
        recusa = self._bloqueio()
        if recusa:
            raise rp.ErroRP(recusa)
        chave = rp.RegistroSessao.chave_jogador(jid, q, motivo, cmd.get("torneio_id"), cmd.get("partida_id"))
        self._emitir("rp_progresso", 0, 1, "Enviando à GC...")
        r = self._com_sessao(lambda s: s.enviar_jogador(jid, q, motivo, cmd.get("torneio_id"), cmd.get("partida_id"),
                                                        confirmado=confirmado))
        if r.ok:
            self.registro.marcar(chave)
        item = {"jogador": jid, "quantidade": q, "estado": r.estado, "mensagem": r.mensagem, "http": r.http,
                "rating_antes": r.rating_antes, "rating_depois": r.rating_depois, "detalhe": r.detalhe}
        self._emitir("rp_resultado", item)
        self._emitir("rp_progresso", 1, 1, f"Jogador {jid}: {r.estado}")
        self._historico(q, jid, {"quantidade": q, "motivo": motivo, "origem": "jogador",
                                 "torneio_id": cmd.get("torneio_id") or "", "partida_id": cmd.get("partida_id") or "",
                                 "estado": r.estado, "rating_antes": r.rating_antes, "rating_depois": r.rating_depois})
        self._emitir("rp_fim", {"sucesso": 1 if r.ok else 0, "erro": 0 if r.ok else 1})

    def _alterar_contador(self, cmd: Dict[str, Any]) -> None:
        jid = rp.validar_id(cmd["id"], "ID do jogador")
        valor = cmd["valor"]
        desafio = cmd["tipo"] == "alterar_desafio"
        rotulo = "Desafio RP" if desafio else "Freeze RP"
        recusa = self._bloqueio()
        if recusa:
            raise rp.ErroRP(recusa)
        self._emitir("rp_progresso", 0, 1, f"Alterando {rotulo}...")
        def _fazer(s: rp.SessaoRP):
            f = s.alterar_desafio_rp if desafio else s.alterar_freeze_rp
            return f(jid, valor, confirmado=cmd.get("confirmado") is True, texto_digitado=cmd.get("texto_digitado", ""))
        r = self._com_sessao(_fazer)
        item = {"jogador": jid, "quantidade": int(valor), "estado": r.estado, "mensagem": r.mensagem,
                "http": r.http, "detalhe": r.detalhe, "rotulo": rotulo}
        self._emitir("rp_resultado", item)
        if self._registrar is not None:
            try:
                self._registrar("rp_desafio_alterar" if desafio else "rp_freeze_alterar", str(jid),
                                {"valor": int(valor), "estado": r.estado}, self._admin())
            except Exception:
                traceback.print_exc()
        self._emitir("rp_fim", {"sucesso": 1 if r.ok else 0, "erro": 0 if r.ok else 1})
