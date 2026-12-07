"""Motor real do Limpar Toxi no app novo (ordem do Celso, 05/12/2026; contrato: app_unico/CONTRATO_TOXI_F2_B4.md).

Subclasse de BotWorker (cópia local de modulos/toxi). É usado pela seção `limpar_toxi` através de `app_unico/limpar_toxi_job.py`.

Por report:
1. leitura (abre, lê; sessão caiu = login na frente e depois volta ao modo fantasma, como no BotWorker);
2. decisão (espelho de BotWorker.run: prova, Drive, silencioso, IA); só `invalido` escreve na GC;
3. escrita: RESERVA no registro (toxi.resultado, conta "0", origem "novo") ANTES do 1º clique; sem reserva, nada;
   depois `actions._marcar_como_invalido` (sem a trava própria do Clássico, que é de outro dono);
4. resultado: sucesso = `concluir(True)`; erro ANTES do 1º clique = `concluir(False)` (nada gravado);
   erro DEPOIS do 1º clique = `marcar_incerta` (não repete sozinho, o staff confere no site).

Dúvida (revisão manual, ambíguo, pedido de OK manual, reserva recusada, registro indisponível) = devolve `duvida`,
e o Job para. OK manual nunca grava: o motor roda sempre em modo automático, e o callback de OK manual só marca a dúvida.

Log: operacional, como o Clássico (número de report, sem nick, prova, ID de jogador ou Steam).
"""
from __future__ import annotations

import logging
import queue
import secrets
import uuid
from types import SimpleNamespace

from selenium.common.exceptions import TimeoutException

from modulos.toxi.toxi_flet import BotWorker
from toxigarga_core.acoes import resolvido
from toxigarga_core.acoes.registro import RegistroIndisponivel

log = logging.getLogger("toxi.limpar_app")

RESULTADO = "toxi.resultado"     # mesma chave que o Clássico usa para o Resultado do report (mesmo grupo de contas)
CONTA = "0"                      # classico.CONTA_REPORT: o ID da GC nunca é zero
ESPACO = "gc"
ORIGEM = "novo"


def _duvida(motivo: str, gravou: bool = False) -> dict:
    return {"ok": False, "duvida": True, "motivo": motivo, "gravou": gravou}


def _modulos_reais() -> SimpleNamespace:
    from modulos.toxi.bot import actions, browser, evidence, scraper
    return SimpleNamespace(actions=actions, browser=browser, evidence=evidence, scraper=scraper)


def _motivo_de_erro(erro: BaseException, m: SimpleNamespace) -> str:
    if isinstance(erro, m.scraper.ReportTrocado):
        return "report_trocado"
    if isinstance(erro, resolvido.NaoPendente):
        return "resolvido_na_gc"
    if isinstance(erro, m.actions.SemNumeroDoReport):
        return "sem_numero"
    return "erro_antes_da_gravacao"


class MotorLimparApp(BotWorker):
    def __init__(self, config, staff: str, navegador: str, registro, modulos=None, headless: bool = True):
        super().__init__(config, staff_nome=staff, staff_inicial=staff, data_str="", navegador=navegador,
                         modo_automatico=True, quantidade_maxima=None, fila_eventos=queue.Queue(),
                         headless=headless, zona_teste=False, modo="limpar")
        self._registro = registro
        self._m = modulos or _modulos_reais()
        self._casos: dict = {}           # caso opaco -> número do report (só aqui dentro; nunca sai do motor)
        self._feitos = 0
        self._driver = None
        self._iniciada_em = None

    # -- o Job chama -------------------------------------------------------------------------------
    def casos(self, data: str) -> list:
        m = self._m
        self._runlog.abrir()
        self._runlog.escrever(f"inicio | data={data} | modo=automatico | qtd_max=todos | navegador={self.navegador} "
                              f"| staff={self.staff_inicial}")
        self._driver = m.browser.abrir_navegador(self.navegador, self.config, headless=self.headless)
        if self._driver is None:
            raise RuntimeError("navegador_nao_abriu")
        if not m.scraper.esta_logado(self._driver, self.config, timeout=6):
            self._driver = self._aguardar_login(self._driver, m.browser, m.scraper)   # navegador na frente, depois escondido
            if self._driver is None:
                raise RuntimeError("login_nao_feito")
        m.scraper.ir_para_pendentes(self._driver, self.config)
        numeros, _diag = m.scraper.listar_reports_do_dia(self._driver, data)
        from modulos.toxi.bot.duplicados import ordenar_crescente
        self._casos = {}
        fila = []
        for numero in ordenar_crescente(numeros):
            caso = "c_" + secrets.token_hex(6)
            self._casos[caso] = str(numero)
            fila.append(caso)
        import time
        self._iniciada_em = time.time()
        return fila

    def resolver(self, caso: str) -> dict:
        numero = self._casos.get(caso)
        if numero is None or self._driver is None:
            return _duvida("caso_desconhecido")
        try:
            dados, corpo = self._abrir_e_ler(numero)
            decisao = self._decidir(numero, dados, corpo)
        except Exception as erro:                 # nada foi escrito nesta etapa
            log.warning("leitura/decisão do report falhou (%s)", type(erro).__name__)
            return _duvida("leitura_falhou")
        if decisao["status"] == "valido":
            self._feitos += 1
            return {"ok": True, "duvida": False, "motivo": None, "gravou": False}
        if decisao["status"] != "invalido":        # revisão manual ou ambíguo: não escreve, para
            return _duvida(decisao["status"])
        return self._invalidar(numero, decisao)

    def gravar_ultimo_dia(self, data: str) -> bool:
        """Último dia limpo na nuvem (0007): só chamado pelo Job quando a fila acabou sem parar."""
        self.log(f"✅ Processo concluído! Total: {self._feitos}")
        try:
            from modulos.toxi import execucoes_equipe as ex
            from toxigarga_core.history import conexao
            cliente = conexao.cliente_equipe()           # None = PC sem conexão com a equipe
            if cliente is None:
                return False
            registro = {"id": str(uuid.uuid4()), "dia": ex._dia(data), "status": "completo",
                        "iniciada_em": self._iniciada_em_iso(), "finalizada_em": ex._agora(),
                        "numeros": {"total": int(self._feitos)}, "app_versao": ex._versao()}
            gravadas = int(cliente.registrar_execucoes([registro]))
            return gravadas == 1
        except Exception as erro:
            log.warning("gravação do último dia na nuvem falhou (%s)", type(erro).__name__)
            return False
        finally:
            self.fila.put(("fim", self._feitos, self._feitos, ""))

    def fechar(self) -> None:
        try:
            self._fechar_drive()
        except Exception:
            pass
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception:
                pass
            self._driver = None

    # -- por report --------------------------------------------------------------------------------
    def _iniciada_em_iso(self) -> str:
        import datetime
        base = self._iniciada_em or 0
        return datetime.datetime.fromtimestamp(base, datetime.timezone.utc).isoformat(timespec="seconds")

    def _abrir_e_ler(self, numero: str):
        s = self._m.scraper
        try:
            s.abrir_report_por_id(self._driver, self.config, numero)
        except TimeoutException:
            if s.esta_logado(self._driver, self.config, timeout=6):
                raise
            self.log("⚠ A sessão da GC caiu no meio da limpeza. Faça o login na janela do navegador.")
            self._driver = self._aguardar_login(self._driver, self._m.browser, s)
            if self._driver is None:
                raise RuntimeError("login_nao_feito")
            s.abrir_report_por_id(self._driver, self.config, numero)
        try:
            dados = s.ler_report_atual(self._driver, report_id=numero)
        except s.ReportTrocado:
            s.abrir_report_por_id(self._driver, self.config, numero)
            dados = s.ler_report_atual(self._driver, report_id=numero)
        return dados, s.texto_corpo(self._driver)

    def _decidir(self, numero: str, dados: dict, corpo: str) -> dict:
        """Espelho de BotWorker.run (decisão do report). Mudou lá: mudar aqui e no teste."""
        s, ev = self._m.scraper, self._m.evidence
        resumo_desc = dados.get("resumo_desc", "")
        eh_duplicado = bool(dados.get("eh_duplicado", False))
        resultado = ev.classificar_provas(dados["texto_provas"], self.config["whitelist_dominios"],
                                          self.config["blacklist_padroes"])
        resultado = self._avaliar_drive(dados["texto_provas"], resultado, numero, com_print=not eh_duplicado)
        tem_smurf = bool(s.PADRAO_SILENCIOSO.search(corpo))
        tem_toxicidade = bool(resumo_desc and resumo_desc != "Outros/Sem tags")
        silencioso = tem_smurf and not tem_toxicidade
        if silencioso and not eh_duplicado:
            veredito = s.consultar_ia_report(dados.get("descricao_completa", ""))
            if (veredito or {}).get("decisao", "INDISPONIVEL") == "VALIDO_POR_TOXICIDADE":
                silencioso = False
                resultado["status"] = "revisao"
        if eh_duplicado:
            categoria = "Duplicado"
        elif silencioso:
            categoria = s.classificar_silencioso(dados.get("descricao_completa", ""), dados.get("texto_provas", ""), corpo)
        else:
            categoria = resultado.get("categoria", "")
        if eh_duplicado or silencioso:
            resultado["status"] = "invalido"
        if resultado["status"] == "invalido" and not categoria:
            categoria = "Sem provas" if not resultado.get("links") else "Link inválido"
        return {"status": resultado["status"], "categoria": categoria, "duplicado": eh_duplicado,
                "silencioso": silencioso, "dados": dados, "resultado": resultado}

    def _invalidar(self, numero: str, d: dict) -> dict:
        m = self._m
        try:
            if self._registro.dono(RESULTADO) not in ("novo", "ambos"):          # o Clássico é o dono deste PC: não escreve
                return _duvida("dono_classico")
            reserva = self._registro.reservar(RESULTADO, numero, [CONTA], espaco=ESPACO, origem=ORIGEM)
        except RegistroIndisponivel:
            return _duvida("registro_indisponivel")
        except ValueError:
            return _duvida("report_invalido")
        if not reserva.ok:                                          # já feito, em andamento ou incerto: não repete
            return _duvida("reserva_" + str(reserva.estado))

        clicou, manual = [], []
        comentario_motivo = m.actions.motivo_do_comentario(
            d["categoria"], self.config,
            d["dados"].get("id_original") if d["duplicado"] else None,
            d["resultado"].get("link_print") if d["categoria"] == "Link sem acesso" else None)
        try:
            m.actions._marcar_como_invalido(
                self._driver, self.config, self.staff_inicial, True,
                callback_aguardar_manual=lambda: manual.append(True) or False,   # OK manual: nunca grava
                eh_duplicado=d["duplicado"], eh_hack=d["silencioso"], motivo=comentario_motivo, report_id=numero,
                _ao_clicar=lambda: clicou.append(True))
        except BaseException as erro:
            if clicou or manual:                                    # houve clique que grava: resultado incerto
                self._concluir(reserva, incerta=True)
                return {"ok": False, "duvida": True, "motivo": "incerta", "gravou": True}
            self._concluir(reserva, ok=False)                       # nada clicado: nada aplicado
            return _duvida(_motivo_de_erro(erro, m))
        if manual:
            self._concluir(reserva, incerta=True)
            return _duvida("ok_manual_pedido", gravou=True)
        self._concluir(reserva, ok=True)
        self._feitos += 1
        self._assentar_lista()
        return {"ok": True, "duvida": False, "motivo": None, "gravou": True}

    def _concluir(self, reserva, ok: bool = False, incerta: bool = False) -> None:
        try:
            if incerta:
                self._registro.marcar_incerta(reserva)
            else:
                self._registro.concluir(reserva, ok)
        except RegistroIndisponivel:
            log.warning("não marquei o resultado no registro: fica em andamento e vira incerto")

    def _assentar_lista(self) -> None:
        self._assentar_apos_salvar(self._driver, self._m.scraper)
