"""Seção Histórico do app único (passo 3): só leitura, com dados FALSOS. Nada toca a GC, a nuvem ou o cofre."""
from datetime import date, datetime, timedelta

import pytest

from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.historico import api
from modulos.toxi.bot import estatisticas
from toxigarga_core.history.leitura import SemPermissaoLeitura


@pytest.fixture(autouse=True)
def fontes_limpas(monkeypatch):
    monkeypatch.setattr(api, "_fontes", {k: None for k in api._fontes})


def _report(i, grupo, dias_atras=0, resultado="válido ✅", motivo=""):
    agora = datetime.now()
    d = (agora - timedelta(days=dias_atras)).date()
    return estatisticas.ReportUnico(id=str(186000 + i), grupo=grupo, resultado=resultado,
                                    primeira=datetime.combine(d, agora.time()), ultima=datetime.combine(d, agora.time()),
                                    rodadas=1, mudou=False, data_report=d, staff="C", motivo=motivo)


def test_registro_aceita_a_secao_so_com_leitura():
    reg = Registro()
    reg.adicionar("historico", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    assert [r for _s, r, e in reg.listar() if e == "ler"] == ["equipe", "limpezas_dias", "placar", "reports_gc"]
    assert api.ROTAS_AGIR == {}


def test_reports_gc_conta_cada_report_uma_vez_por_grupo():
    api.definir_fontes(base_gc=lambda: estatisticas.Base(unicos=[
        _report(1, "aprovados"), _report(2, "smurf"), _report(3, "aprovados", dias_atras=1)]))
    r = api.reports_gc({"periodo": "mes"})
    assert r["kpis"]["total"] == 3 and r["kpis"]["aprovados"] == 2
    assert r["kpis"]["por_grupo"]["smurf"] == 1
    assert {"chave", "rotulo"} <= set(r["grupos"][0])


def test_reports_gc_periodo_invalido_e_recusado():
    api.definir_fontes(base_gc=lambda: estatisticas.Base(unicos=[]))
    with pytest.raises(ErroDeRota) as e:
        api.reports_gc({"periodo": "século"})
    assert e.value.status == 400


def test_sem_fonte_responde_503_e_nao_inventa_numero(monkeypatch):
    monkeypatch.setattr(api, "_REAIS", {k: None for k in api._REAIS})
    with pytest.raises(ErroDeRota) as e:
        api.reports_gc({"periodo": "mes"})
    assert (e.value.status, e.value.codigo) == (503, "fonte_indisponivel")


def test_limpezas_lista_os_dias_e_mostra_o_status_de_cada_report():
    itens = [
        {"id": "186001", "grupo": "aprovados", "resultado": "Tóxico", "motivo": "", "data_report": "10/11/2026"},
        {"id": "186002", "grupo": "revisao", "resultado": "", "motivo": "", "data_report": "10/11/2026"},
        {"id": "186003", "grupo": "aprovados", "resultado": "", "motivo": "", "data_report": "09/11/2026"},
    ]
    api.definir_fontes(itens_gc=lambda: itens)
    assert api.limpezas_dias({})["dias"] == [{"data": "10/11/2026", "quantidade": 2}, {"data": "09/11/2026", "quantidade": 1}]
    dia = api.limpezas_dias({"data": "10/11/2026"})
    assert [x["id"] for x in dia["reports"]] == ["186001", "186002"]
    assert dia["reports"][1]["status"] == "Revisão Manual ⚠️"


def test_limpezas_data_invalida_e_recusada():
    api.definir_fontes(itens_gc=lambda: [])
    with pytest.raises(ErroDeRota) as e:
        api.limpezas_dias({"data": "2026-11-10"})
    assert e.value.codigo == "data_invalida"


class _Leitor:
    def __init__(self, registros=None, erro=None):
        self.registros, self.erro = registros or [], erro

    def listar(self, limite=300, **_k):
        if self.erro:
            raise self.erro
        return list(self.registros)


def test_equipe_so_le_e_filtra_por_acao():
    regs = [{"id": 1, "tipo": "ban", "alvo": "x", "payload": {"acao": "ban"}, "admin_nome": "C", "criado_em": "2026-11-10T10:00:00+00:00"},
            {"id": 2, "tipo": "observacao", "alvo": "y", "payload": {"acao": "observacao"}, "admin_nome": "C", "criado_em": "2026-11-10T11:00:00+00:00"}]
    api.definir_fontes(criar_leitor=lambda: _Leitor(regs))
    tudo = api.equipe({"acao": "todos"})["registros"]
    assert [x["id"] for x in tudo] == ["1", "2"]
    so_ban = api.equipe({"acao": "ban"})["registros"]
    assert [x["id"] for x in so_ban] == ["1"]


def test_equipe_sem_conexao_e_sem_permissao_viram_erro_previsto():
    api.definir_fontes(criar_leitor=lambda: None)
    with pytest.raises(ErroDeRota) as e:
        api.equipe({})
    assert e.value.status == 409
    api.definir_fontes(criar_leitor=lambda: _Leitor(erro=SemPermissaoLeitura("recusado")))
    with pytest.raises(ErroDeRota) as e:
        api.equipe({})
    assert (e.value.status, e.value.codigo) == (403, "codigo_recusado")


def test_equipe_limite_fora_da_faixa_e_recusado():
    api.definir_fontes(criar_leitor=lambda: _Leitor())
    with pytest.raises(ErroDeRota):
        api.equipe({"limite": 0})


class _Cliente:
    """Só tem leitura: se a seção tentasse gravar no placar, a chamada falharia aqui."""

    def __init__(self):
        self.lidos = []

    def placar_ler(self, desde, ate, gcid=None):
        self.lidos.append((desde, ate))
        return [{"dia": "2026-11-10", "smurfs": 2, "principais": 1}, "lixo"]


def test_placar_so_le_e_descarta_o_que_nao_e_linha():
    cliente = _Cliente()
    api.definir_fontes(criar_cliente=lambda: cliente)
    r = api.placar({"desde": "2026-11-01", "ate": "2026-11-10"})
    assert cliente.lidos == [("2026-11-01", "2026-11-10")]
    assert r["linhas"] == [{"dia": "2026-11-10", "smurfs": 2, "principais": 1}]


def test_placar_datas_invalidas_nao_chamam_a_nuvem():
    cliente = _Cliente()
    api.definir_fontes(criar_cliente=lambda: cliente)
    with pytest.raises(ErroDeRota):
        api.placar({"desde": "10/11/2026", "ate": "2026-11-10"})
    with pytest.raises(ErroDeRota):
        api.placar({"desde": "2026-11-10", "ate": "2026-11-01"})
    assert cliente.lidos == []


def test_a_seção_nao_chama_nenhuma_escrita_do_placar():
    import inspect
    fonte = inspect.getsource(api)
    assert "placar_registrar" not in fonte and "placar_corrigir" not in fonte and "placar_importar" not in fonte


# ------------------------------------------------------------------ fontes reais (dados locais, sem escrever)
def test_sem_fonte_injetada_usa_o_historico_local(monkeypatch, tmp_path):
    csv_falso = tmp_path / "x.csv"
    csv_falso.write_text("timestamp,report_numero\n", encoding="utf-8")     # existe: a leitura real só segue se o CSV existe
    monkeypatch.setattr(api, "_config_local", lambda: {"arquivo_log_csv": str(csv_falso)})
    monkeypatch.setattr(estatisticas, "carregar", lambda cfg: estatisticas.Base(unicos=[_report(1, "aprovados")]))
    r = api.reports_gc({"periodo": "mes"})
    assert r["kpis"]["total"] == 1


@pytest.mark.parametrize("rota,params", [("reports_gc", {"periodo": "mes"}), ("limpezas_dias", {}),
                                         ("limpezas_dias", {"data": "10/11/2026"})])
def test_fonte_que_nao_leu_e_503_e_nunca_zero(rota, params):
    """Não lido (None) ou erro na fonte = 503 nao_consegui_ler. Antes, `or []` virava 'nenhuma limpeza' (zero falso)."""
    def nao_leu():
        return None

    def erro():
        raise OSError("disco ilegível")
    for falha in (nao_leu, erro):
        api.definir_fontes(base_gc=falha, itens_gc=falha)
        with pytest.raises(ErroDeRota) as e:
            getattr(api, rota)(params)
        assert (e.value.status, e.value.codigo) == (503, "nao_consegui_ler")


def test_vazio_de_verdade_continua_vazio_e_com_200():
    api.definir_fontes(base_gc=lambda: estatisticas.Base(unicos=[]), itens_gc=lambda: [])
    assert api.reports_gc({"periodo": "mes"})["kpis"]["total"] == 0
    assert api.limpezas_dias({})["dias"] == []
    assert api.limpezas_dias({"data": "10/11/2026"})["reports"] == []


def test_csv_ausente_nao_vira_zero_e_nao_cria_arquivo(monkeypatch, tmp_path):
    """estatisticas.carregar criaria o CSV (garantir_arquivo) e mostraria zero: a leitura real tem de responder 503."""
    monkeypatch.setattr(api, "_config_local", lambda: {"arquivo_log_csv": str(tmp_path / "logs" / "x.csv")})
    for chamada in (lambda: api.reports_gc({"periodo": "mes"}), lambda: api.limpezas_dias({})):
        with pytest.raises(ErroDeRota) as e:
            chamada()
        assert (e.value.status, e.value.codigo) == (503, "nao_consegui_ler")
    assert not (tmp_path / "logs").exists()


def test_config_local_ausente_vira_503(monkeypatch):
    from modulos.toxi import caminhos
    monkeypatch.setattr(caminhos, "recurso", lambda nome: "/nao/existe/config.json")
    with pytest.raises(ErroDeRota) as e:
        api.reports_gc({"periodo": "mes"})
    assert (e.value.status, e.value.codigo) == (503, "config_indisponivel")


def test_equipe_sem_conexao_no_pc_responde_409(monkeypatch):
    from modulos.garga import historico_equipe as he
    monkeypatch.setattr(he, "_criar_leitor_padrao", lambda: None)
    with pytest.raises(ErroDeRota) as e:
        api.equipe({})
    assert e.value.status == 409


def test_placar_sem_conexao_no_pc_responde_409(monkeypatch):
    from toxigarga_core.history import conexao
    monkeypatch.setattr(conexao, "cliente_equipe", lambda *a, **k: None)
    with pytest.raises(ErroDeRota) as e:
        api.placar({"desde": "2026-11-01", "ate": "2026-11-10"})
    assert e.value.status == 409


# ------------------------------------------------------------------ falhas da nuvem viram 503 com código certo
import socket                                              # noqa: E402
import logging                                             # noqa: E402

from toxigarga_core.history.equipe import LimiteExcedido   # noqa: E402
from toxigarga_core.history.erros import ErroTemporario, ErroPermanente  # noqa: E402


class _Cliente503:
    def __init__(self, erro):
        self.erro = erro

    def placar_ler(self, desde, ate, gcid=None):
        raise self.erro


def _chamar_e_ver(fn):
    with pytest.raises(ErroDeRota) as e:
        fn()
    return e.value.status, e.value.codigo


@pytest.mark.parametrize("erro", [OSError("sem rede"), RuntimeError("socket"), ErroTemporario("rede indisponivel"),
                                  ErroPermanente("HTTP 404"), ConnectionResetError("caiu")])
def test_equipe_falha_de_rede_ou_qualquer_erro_e_nao_consegui_ler(erro):
    api.definir_fontes(criar_leitor=lambda: _Leitor(erro=erro))
    assert _chamar_e_ver(lambda: api.equipe({})) == (503, "nao_consegui_ler")


@pytest.mark.parametrize("erro", [OSError("sem rede"), RuntimeError("socket"), ErroTemporario("rede indisponivel"),
                                  ErroPermanente("HTTP 500")])
def test_placar_falha_de_rede_ou_qualquer_erro_e_nao_consegui_ler(erro):
    api.definir_fontes(criar_cliente=lambda: _Cliente503(erro))
    assert _chamar_e_ver(lambda: api.placar({"desde": "2026-11-01", "ate": "2026-11-10"})) == (503, "nao_consegui_ler")


def test_limite_de_leituras_continua_limite_de_leituras_nas_duas_rotas():
    api.definir_fontes(criar_leitor=lambda: _Leitor(erro=LimiteExcedido("limite_excedido")),
                       criar_cliente=lambda: _Cliente503(LimiteExcedido("limite_excedido")))
    assert _chamar_e_ver(lambda: api.equipe({})) == (503, "limite_de_leituras")
    assert _chamar_e_ver(lambda: api.placar({"desde": "2026-11-01", "ate": "2026-11-10"})) == (503, "limite_de_leituras")


def test_sem_rede_de_verdade_porta_fechada_no_pc_vira_nao_consegui_ler(caplog):
    """Sem internet: o transporte real (urllib) tenta uma porta local FECHADA. Nada chama a nuvem."""
    from toxigarga_core.history import LeitorHistorico, nuvem
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]                         # porta livre e fechada ao sair do bloco
    url_fechada = f"http://127.0.0.1:{porta}/rest/v1/"

    def transporte(metodo, _url, cab, corpo, timeout):
        return nuvem.transporte_urllib(metodo, url_fechada, cab, corpo, 2)

    leitor = LeitorHistorico("https://exemplo.invalid/rest/v1/", "CHAVE-FALSA-123", "CODIGO-FALSO-456",
                             transporte=transporte, timeout=2)
    api.definir_fontes(criar_leitor=lambda: leitor)
    caplog.set_level(logging.WARNING, logger="app_unico.historico")
    assert _chamar_e_ver(lambda: api.equipe({})) == (503, "nao_consegui_ler")
    texto = " ".join(r.getMessage() for r in caplog.records)
    assert "ErroTemporario" in texto
    assert "CHAVE-FALSA" not in texto and "CODIGO-FALSO" not in texto and "127.0.0.1" not in texto
