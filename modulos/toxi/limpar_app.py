"""Limpar Toxi no app novo: é o robô do antigo (`BotWorker.run`), sem cópia da lógica.

O que muda em volta, e só isso:
- os eventos da fila viram o andamento que a tela lê (sem tela Flet);
- report que ficou "incerto" no registro (falhou depois de um clique que grava) PARA a rodada;
- se este PC tem o Resultado só no app novo, a trava do antigo aceita o próprio app (`classico.como_app`);
- o último dia limpo é gravado na equipe só quando a rodada chega ao fim.

As travas de cada gravação são as do antigo: número do report, página certa, report ainda pendente no site e reserva
por conta no registro (`actions.marcar_como_invalido`).
"""
from __future__ import annotations

import datetime
import logging
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from toxigarga_core import erros
from modulos.toxi.bot.actions import SemNumeroDoReport
from modulos.toxi.toxi_flet import BotWorker
from toxigarga_core.acoes import classico
from toxigarga_core.acoes.registro import RegistroIndisponivel

log = logging.getLogger("toxi.limpar_app")

RESULTADO = classico.TIPO_RESULTADO


class _Eventos:
    """No lugar da fila da tela: cada evento é tratado na hora, na thread do robô."""

    def __init__(self, tratar):
        self.put = tratar


class MotorLimparApp(BotWorker):
    EXIGE_NOTIFICAR = True
    TENTATIVAS = 3                      # a 1ª e mais 2, só em falha sem clique de gravação
    _PASSOS = {"ler": "Ao ler o report", "gravar": "Ao gravar o Inválido", "recusa": "Ao gravar o Inválido",
               "outro": "Ao gravar o Inválido"}

    def __init__(self, config, staff: str, navegador: str, registro, headless: bool = True):
        super().__init__(config, staff_nome=staff, staff_inicial=staff, data_str="", navegador=navegador,
                         modo_automatico=True, quantidade_maxima=None, fila_eventos=_Eventos(self._evento),
                         headless=headless, zona_teste=False, modo="limpar")
        self._registro = registro
        self._ao_contar = lambda n: None
        self._feitos = 0
        self.vistos: list = []          # números desta rodada: a tela mostra só os cards deles
        self.drive_sem_login = False
        self._fim = ""
        self._incerta = False
        self._prova_so_demo: set = set()    # reports Inválidos pela prova (só demo ou link da GC): a IA não os manda para revisão
        self._iniciada_em = None

    analise = False
    cards = ()
    fichas: dict = {}                   # só na análise: número -> o que a página mostrava (para responder no app)

    def preparar_analise(self) -> None:
        """"Analisar": o mesmo robô na zona de teste (lê e classifica; não clica, não notifica, não grava histórico, equipe,
        print no Drive nem último dia). Os cards ficam só na memória."""
        self.analise, self.zona_teste, self.cards = True, True, []
        self.fichas = {}
        self._ia, self._ia_pool, self._ia_trava = {}, ThreadPoolExecutor(max_workers=3), threading.RLock()

    # -- IA em paralelo, SÓ no Analisar: o robô segue lendo e o card é atualizado quando a resposta chega ----------
    def _consultar_ia(self, scraper, numero, descricao):
        if not self.analise:                       # na limpeza a resposta decide a gravação: espera, como sempre
            return super()._consultar_ia(scraper, numero, descricao)
        self._ia[str(numero)] = self._ia_pool.submit(scraper.consultar_ia_report, descricao)
        return {"decisao": "CONFERINDO"}

    def _aplicar_ia(self, numero) -> None:
        with self._ia_trava:
            futuro = self._ia.get(numero)
            card = next((c for c in self.cards if c["numero"] == numero), None)
            if futuro is None or card is None:
                return
            if not futuro.done():
                card.setdefault("local", (card["grupo"], card["motivo"]))
                card.update(grupo="revisao", motivo="A IA ainda está conferindo este report")
                return
            veredito = None if futuro.cancelled() or futuro.exception() else futuro.result()
            grupo, motivo = card.pop("local", (card["grupo"], card["motivo"]))
            if (veredito or {}).get("decisao") == "VALIDO_POR_TOXICIDADE" and str(numero) not in self._prova_so_demo:
                grupo, motivo = "revisao", "IA achou toxicidade em report de hack/smurf"
            card.update(grupo=grupo, motivo=motivo)
            del self._ia[numero]

    def _esperar_ia(self) -> None:
        parado = self._parar.is_set()
        self._ia_pool.shutdown(wait=not parado, cancel_futures=parado)
        for numero in list(self._ia):
            self._aplicar_ia(numero)
        for card in self.cards:                     # parado antes de a IA responder: fica para a pessoa
            if card.pop("local", None):
                card.update(grupo="revisao", motivo="Análise parada antes de a IA conferir")

    # -- o Job chama -------------------------------------------------------------------------------
    def executar(self, data: str, quantidade, ao_contar) -> dict:
        self.data_str, self.quantidade_maxima, self._ao_contar = data, quantidade, ao_contar
        self._iniciada_em = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        for saida in (sys.stdout, sys.stderr):      # no pythonw é `nul` em cp1252: um print com emoji cancelava a gravação
            if hasattr(saida, "reconfigure"):
                saida.reconfigure(errors="replace")
        with classico.como_app():
            self.run()
        if self.analise:
            self._esperar_ia()
        if self._incerta:
            return {"estado": "incerta", "motivo": "incerta"}
        if self._fim == "erro":
            causa = self._erro_da_rodada
            intacto = self.analise or (not self.vistos and not self._tentou_gravar)
            motivo = "lote_falhou" if causa is None else erros.frase(
                causa, "Ao abrir e listar o dia" if intacto else "No meio da limpeza", False if intacto else None)
            return {"estado": "erro", "motivo": motivo}
        if self._parar.is_set():
            return {"estado": "parou", "motivo": "parado_pelo_staff"}
        if self._fim:
            return {"estado": "parou", "motivo": self._fim}
        return {"estado": "terminou", "motivo": None}

    def _motivo(self, erro, passo) -> str:
        log.warning("report: %s falhou: %s", passo, erros.detalhe_tecnico(erro))
        self._runlog.escrever(f"detalhe | {passo} | {erros.detalhe_tecnico(erro)}")
        # sem a marca do `actions` numa falha de gravação, não se jura que nada foi gravado
        antes = passo == "ler" or isinstance(erro, (classico.Recusado, SemNumeroDoReport))
        clicou = getattr(erro, "houve_clique", not antes)
        return erros.frase(erro, self._PASSOS[passo], None if clicou else False)

    def emitir_resultado(self, numero, status, *resto, **chaves):
        if self.analise:
            self._card_da_analise(str(numero), status, resto, chaves.get("categoria", ""))
            return
        # falha do robô (Cancelado, Erro de leitura) fica como falha, nunca como revisão: o report segue pendente no site
        super().emitir_resultado(numero, status, *resto, **chaves)      # histórico, arquivo e equipe, como no antigo
        self.vistos.append(str(numero))
        if self._drive is not None and self._drive.sessao_ok is False:
            self.drive_sem_login = True
        try:
            estado = self._registro.estado_de(RESULTADO, numero, [classico.CONTA_REPORT])
        except (RegistroIndisponivel, ValueError):
            estado = "incerto"                                          # sem saber, para
        if estado == "incerto":
            self._incerta = True
            self.parar()

    def _card_da_analise(self, numero, status, resto, categoria) -> None:
        porque, self._porque = self._porque, ""
        status = status.replace(" (Simulado)", "")
        if status.startswith("Erro de leitura"):
            grupo, motivo = "revisao", resto[1] if len(resto) > 1 else ""
        elif status.startswith("Revisão"):
            grupo, motivo = "revisao", porque
        elif status.lower().startswith("inválido"):
            grupo, motivo = "invalido", categoria or porque
        else:
            grupo, motivo = "valido", ""
        self.cards.append({"numero": numero, "grupo": grupo, "motivo": str(motivo or "")[:300]})
        futuro = self._ia.get(numero)
        if futuro is not None:
            self._aplicar_ia(numero)
            futuro.add_done_callback(lambda _f, n=numero: self._aplicar_ia(n))
        self.vistos.append(numero)
        if self._drive is not None and self._drive.sessao_ok is False:
            self.drive_sem_login = True

    def gravar_ultimo_dia(self, data: str) -> bool:
        if self.analise:
            return False
        try:
            from modulos.toxi import execucoes_equipe as ex
            from toxigarga_core.history import conexao
            cliente = conexao.cliente_equipe()           # None = PC sem conexão com a equipe
            if cliente is None:
                return False
            registro = {"id": str(uuid.uuid4()), "dia": ex._dia(data), "status": "completo",
                        "iniciada_em": self._iniciada_em, "finalizada_em": ex._agora(),
                        "numeros": {"total": int(self._feitos)}, "app_versao": ex._versao()}
            return int(cliente.registrar_execucoes([registro])) == 1
        except Exception as erro:
            log.warning("gravação do último dia na nuvem falhou (%s)", type(erro).__name__)
            return False

    def fechar(self) -> None:
        driver, self.navegador_instance = getattr(self, "navegador_instance", None), None
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass

    guardar_dados = staticmethod(lambda numero, dados: None)      # o app liga o cache dele aqui (este módulo não o importa)

    # -- eventos do robô ---------------------------------------------------------------------------
    def _evento(self, ev) -> None:
        if ev[0] == "dados_report":
            self.guardar_dados(ev[1], ev[2])           # abrir o report depois é instantâneo (Limpar e Analisar)
            if self.analise:
                self.fichas[str(ev[1])] = ev[2]
        elif ev[0] == "contador":
            self._feitos = ev[1]
            self._ao_contar(ev[1])
        elif ev[0] == "fim":
            self._fim = ev[3] if len(ev) > 3 else ""
        elif ev[0] == "pedir_ok_manual":               # o app roda sempre em automático: OK manual nunca grava
            ev[3]["ok"] = False
            ev[2].set()
