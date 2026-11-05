"""Harness da limpeza (BotWorker.run real) com navegador, scraper, IA e Drive SIMULADOS. Não toca na GC nem na conta.

Como medir: o tempo é escalado. 1 s simulado = LIMPEZA_ESCALA s reais (padrão 0.05), para que as threads (IA em
segundo plano) se sobreponham de verdade. Os resultados são convertidos de volta para segundos simulados.

Custos simulados (SUPOSIÇÕES, não medidas na GC; ajuste pelas variáveis de ambiente):
  NAV_S     carregar uma página da GC (driver.get + espera) ........ LIMPEZA_NAV_S (padrão 1.2)
  IA_S      consulta à IA (Gemini) ................................ LIMPEZA_IA_S  (padrão 2.0)
  DRIVE_S   checar um link do Drive ............................... LIMPEZA_DRIVE_S (padrão 2.5)
  INVALIDAR_S  marcar como inválido (cliques e esperas de actions.py, modo automático) ... 3.5 (fixo, do código)
  LEITURA_S    ler o report (ler_report_atual tem ~0.3 s de estabilização) ........ 0.6 (fixo, do código)

Os números que importam são as DECISÕES (status por report, igual antes e depois) e a contagem de navegações,
consultas à IA e tempo por report. O tempo absoluto depende dos custos acima.
"""
import os
import queue
import tempfile
import time
from types import SimpleNamespace

ESCALA = float(os.environ.get("LIMPEZA_ESCALA", "0.05"))
NAV_S = float(os.environ.get("LIMPEZA_NAV_S", "1.2"))
IA_S = float(os.environ.get("LIMPEZA_IA_S", "2.0"))
DRIVE_S = float(os.environ.get("LIMPEZA_DRIVE_S", "2.5"))
INVALIDAR_S = 3.5
LEITURA_S = 0.6

_sleep_real = time.sleep
_AUSENTE = object()


def esperar(segundos_simulados):
    if segundos_simulados > 0:
        _sleep_real(segundos_simulados * ESCALA)


CONFIG = {
    "url_pendentes": "https://gc/pendentes", "url_analisar_template": "https://gc/analisar/{id}",
    "whitelist_dominios": ["gamersclub.com.br", "youtube.com", "youtu.be"], "blacklist_padroes": [],
    "resultado_invalido_texto_opcao": "Inválido", "comentario_staff_template": "Staff {inicial}",
    "pasta_perfil_navegador": "browser_profile",
}

LINK_DRIVE = "https://drive.google.com/file/d/abc123/view"


def gerar_reports(quantidade):
    """Mistura parecida com a de um dia real: válidos, sem prova, hack/smurf silencioso (usa IA) e Drive."""
    reports = []
    for i in range(quantidade):
        numero = 186000 + i
        tipo = ("valido", "sem_prova", "silencioso", "drive")[i % 4]
        if tipo == "valido":
            provas, corpo, descricao, resumo = "https://youtu.be/x1", "texto da página", "xingou o time", "Tóxico"
        elif tipo == "sem_prova":
            provas, corpo, descricao, resumo = "", "texto da página", "sem descrição útil", "Outros/Sem tags"
        elif tipo == "silencioso":
            provas, corpo, descricao, resumo = "https://youtu.be/x2", "usou hack no jogo", "usou hack", "Outros/Sem tags"
        else:
            provas, corpo, descricao, resumo = LINK_DRIVE, "texto da página", "xingou o time", "Tóxico"
        reports.append({"numero": numero, "tipo": tipo, "provas": provas, "corpo": corpo,
                        "descricao": descricao, "resumo": resumo})
    return reports


class FakeDriver:
    def __init__(self, reports):
        self.reports = {r["numero"]: r for r in reports}
        self.navegacoes = []
        self.url = ""
        self.atual = None

    def get(self, url):
        self.navegacoes.append(url)
        esperar(NAV_S)
        self.url = url
        self.atual = None
        for r in self.reports.values():
            if url.endswith(f"/{r['numero']}"):
                self.atual = r

    def quit(self):
        pass

    @property
    def current_url(self):
        return self.url

    @property
    def title(self):
        return "GC"


class Medidor:
    """Conta navegações, consultas à IA, checagens do Drive e as decisões tomadas."""

    def __init__(self):
        self.ia = 0
        self.drive = 0
        self.invalidacoes = 0


def rodar(reports, modo="limpar", monkeypatch=None):
    """Roda BotWorker.run de verdade com as partes externas simuladas. Devolve as métricas e as decisões."""
    from modulos.toxi import toxi_flet
    from modulos.toxi.bot import actions, browser, drive_check, scraper
    from modulos.toxi.bot import arquivo_reports

    medidor = Medidor()
    driver = FakeDriver(reports)
    por_numero = {r["numero"]: r for r in reports}
    lista = [r["numero"] for r in reports]

    def abrir_navegador(*a, **k):
        return driver

    def ir_para_pendentes(d, config, timeout=30):
        d.get(config["url_pendentes"])

    def abrir_report_por_id(d, config, numero, timeout=30):
        d.get(config["url_analisar_template"].format(id=numero))

    def listar_reports_do_dia(d, data_str, max_scrolls=150):
        esperar(NAV_S)   # rolagens da listagem: o custo real é de algumas rolagens
        return list(lista), {"linhas_do_dia_na_tabela": len(lista), "scrolls_realizados": 3, "divergencia": ""}

    def ler_report_atual(d, report_id=None):
        esperar(LEITURA_S)
        r = d.atual
        return {"report_id": str(r["numero"]), "texto_provas": r["provas"], "resumo_desc": r["resumo"],
                "descricao_completa": r["descricao"], "id_partida": "28066362", "nick_reportado": "x",
                "id_original": None, "eh_duplicado": False, "motivo_duplicado": ""}

    def texto_corpo(d):
        return d.atual["corpo"] if d.atual else ""

    def consultar_ia_report(descricao):
        medidor.ia += 1
        esperar(IA_S)
        return {"decisao": "INVALIDO_SMURF_HACK", "motivo": "sem toxicidade"}

    class VerificadorFake:
        def __init__(self, navegador="edge"):
            pass

        def verificar(self, url, capturar=False):
            medidor.drive += 1
            esperar(DRIVE_S)
            return {"link": url, "status": "ok", "motivo": "ok"}

        def fechar(self):
            pass

    def marcar_como_invalido(*a, **k):
        assert k.get("report_id"), "gravar sem dizer o report deixa a conferência da página desligada"
        medidor.invalidacoes += 1
        esperar(INVALIDAR_S)

    registros = []
    patches = [
        (browser, "abrir_navegador", abrir_navegador),
        (scraper, "esta_logado", lambda *a, **k: True),
        (scraper, "ir_para_pendentes", ir_para_pendentes),
        (scraper, "abrir_report_por_id", abrir_report_por_id),
        (scraper, "listar_reports_do_dia", listar_reports_do_dia),
        (scraper, "ler_report_atual", ler_report_atual),
        (scraper, "texto_corpo", texto_corpo),
        (scraper, "consultar_ia_report", consultar_ia_report),
        (scraper, "limpar_memoria_duplicados", lambda: None),
        (actions, "marcar_como_invalido", marcar_como_invalido),
        (drive_check, "VerificadorDrive", VerificadorFake),
        (toxi_flet.storage, "registrar", lambda *a, **k: registros.append(a)),
        (arquivo_reports, "salvar", lambda *a, **k: None),
        (toxi_flet.BotWorker, "_pasta_logs", staticmethod(lambda cfg: tempfile.mkdtemp())),
    ]
    if monkeypatch is None:
        import contextlib
        saidas = []
        for obj, nome, valor in patches:
            # guarda o objeto cru do __dict__ (um staticmethod continua staticmethod ao voltar)
            saidas.append((obj, nome, vars(obj).get(nome, _AUSENTE)))
            setattr(obj, nome, valor)

        def restaurar():
            for obj, nome, original in reversed(saidas):
                if original is _AUSENTE:
                    delattr(obj, nome)
                else:
                    setattr(obj, nome, original)
    
    else:
        for obj, nome, valor in patches:
            monkeypatch.setattr(obj, nome, valor)
        restaurar = lambda: None   # noqa: E731
    fila = queue.Queue()
    worker = toxi_flet.BotWorker(CONFIG, "Celso Ferreira", "Celso", "25/10/2026", "edge", True, None, fila,
                                 modo=modo)
    try:
        inicio = time.perf_counter()
        worker.run()
        decorrido = time.perf_counter() - inicio
    finally:
        restaurar()

    eventos = []
    while not fila.empty():
        eventos.append(fila.get())
    decisoes = [(e[1], e[2]) for e in eventos if e[0] == "resultado"]
    n = len(reports)
    simulados = decorrido / ESCALA
    return {
        "reports": n,
        "tempo_simulado_s": round(simulados, 1),
        "por_report_s": round(simulados / n, 2) if n else 0,
        "navegacoes": len(driver.navegacoes),
        "navegacoes_por_report": round(len(driver.navegacoes) / n, 2) if n else 0,
        "consultas_ia": medidor.ia,
        "checagens_drive": medidor.drive,
        "invalidacoes": medidor.invalidacoes,
        "decisoes": decisoes,
    }


if __name__ == "__main__":   # python -m tests.toxi.harness_limpeza [quantidade] [limpar|analisar]
    import json
    import sys
    qtd = int(sys.argv[1]) if len(sys.argv) > 1 else 46
    modo = sys.argv[2] if len(sys.argv) > 2 else "limpar"
    r = rodar(gerar_reports(qtd), modo=modo)
    import hashlib
    r["decisoes_sha"] = hashlib.sha256(json.dumps(r["decisoes"], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    r["decisoes"] = len(r["decisoes"])
    print(json.dumps(r, ensure_ascii=False))
