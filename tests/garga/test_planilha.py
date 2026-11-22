"""Envio para a planilha: soma só o que é novo (nunca sobrescreve o que foi ajustado à mão). Aba/planilha falsas."""
import queue
import sys
import types

import pytest

from modulos.garga import core

HOJE = "22/10/2026"


class AbaFalsa:
    """Aba com as linhas como o gspread devolve (listas de texto; a 1ª linha é o cabeçalho)."""

    def __init__(self, linhas):
        self.linhas = [list(l) for l in linhas]

    def get_all_values(self):
        return [list(l) for l in self.linhas]

    def update_cell(self, linha, coluna, valor):
        self.linhas[linha - 1][coluna - 1] = valor

    def append_row(self, valores):
        self.linhas.append(list(valores))


CAB = ["Nome", "Data", "Quantidade", "Auditado", "Origem"]


def test_delta_nunca_e_negativo():
    assert core.calcular_delta_planilha(12, 10) == 2
    assert core.calcular_delta_planilha(10, 10) == 0
    assert core.calcular_delta_planilha(8, 10) == 0      # contador local menor que o enviado: não subtrai da planilha


def test_primeiro_envio_soma_ao_que_ja_estava_na_planilha():
    aba = AbaFalsa([CAB, ["Celso", HOJE, "1", "Não", "manual"]])        # havia 1 lançado à mão
    assert core.somar_na_aba(aba, "Celso", HOJE, 10) == ("atualizada", 11)
    assert aba.linhas[1][2] == "11"


def test_cenario_do_celso_ajuste_manual_e_novo_envio_nao_sobrescreve():
    aba = AbaFalsa([CAB, ["Celso", HOJE, "1", "Não", "manual"]])
    core.somar_na_aba(aba, "Celso", HOJE, core.calcular_delta_planilha(10, 0))     # software: 10 -> planilha 11
    assert aba.linhas[1][2] == "11"
    aba.linhas[1][2] = "13"                                                          # +2 bans à mão, ajustados na planilha
    # o software baniu mais 2 (total 12); já tinha enviado 10: só a diferença (2) entra
    estado, valor = core.somar_na_aba(aba, "Celso", HOJE, core.calcular_delta_planilha(12, 10))
    assert (estado, valor) == ("atualizada", 15) and aba.linhas[1][2] == "15"       # NÃO vira 12 nem 22


def test_sem_linha_do_dia_cria_com_so_a_diferenca():
    aba = AbaFalsa([CAB, ["Outro", HOJE, "5", "Não", "manual"], ["Celso", "21/10/2026", "9", "Não", "manual"]])
    assert core.somar_na_aba(aba, "Celso", HOJE, 4) == ("criada", 4)
    assert aba.linhas[-1][:3] == ["Celso", HOJE, "4"]


def test_acha_a_linha_do_dia_pelo_nome_e_data_seja_manual_ou_do_bot():
    manual = AbaFalsa([CAB, ["celso ", HOJE, "3", "Não", "alguém"]])
    bot = AbaFalsa([CAB, ["Celso", HOJE, "3", "Não", "BOT AUTO"]])
    curta = AbaFalsa([CAB, ["Celso", HOJE, "3"]])                                     # linha sem as colunas extras
    for aba in (manual, bot, curta):
        assert core.somar_na_aba(aba, "Celso", HOJE, 2) == ("atualizada", 5)
    assert core._linha_do_dia([CAB, ["Celso", "21/10/2026", "3"]], "Celso", HOJE) is None   # outro dia: não serve


def test_celula_vazia_conta_como_zero_e_texto_nao_numerico_da_erro_claro():
    aba = AbaFalsa([CAB, ["Celso", HOJE, "", "Não", "x"]])
    assert core.somar_na_aba(aba, "Celso", HOJE, 3) == ("atualizada", 3)
    ruim = AbaFalsa([CAB, ["Celso", HOJE, "abc", "Não", "x"]])
    with pytest.raises(ValueError, match="não é um número"):
        core.somar_na_aba(ruim, "Celso", HOJE, 3)
    assert ruim.linhas[1][2] == "abc"                                                  # nada foi alterado


# ---- o worker inteiro: memória do que já foi enviado
@pytest.fixture
def planilha(monkeypatch):
    """gspread/credenciais falsos e a memória do 'já enviado' em dicionário (sem arquivos reais)."""
    aba = AbaFalsa([CAB, ["Celso", core.datetime.now().strftime("%d/%m/%Y"), "1", "Não", "manual"]])
    aba.title = "Contagem de Banidos"
    gs = types.ModuleType("gspread")
    gs.authorize = lambda cred: types.SimpleNamespace(open_by_key=lambda _id: types.SimpleNamespace(worksheets=lambda: [aba]))
    monkeypatch.setitem(sys.modules, "gspread", gs)
    oauth = types.ModuleType("google.oauth2.service_account")
    oauth.Credentials = types.SimpleNamespace(from_service_account_file=lambda *a, **k: object())
    monkeypatch.setitem(sys.modules, "google.oauth2.service_account", oauth)
    monkeypatch.setattr(core.os.path, "exists", lambda p: True)
    memoria = {}
    monkeypatch.setattr(core, "set_planilha_enviado", lambda admin, nome, total, dia=None: memoria.__setitem__((admin, nome.lower()), total))
    placar = []
    monkeypatch.setattr(core, "update_local_score", lambda admin, s, p: placar.append(s) or (sum(placar), 0))
    aba.placar = placar
    return aba, memoria


def _enviar(planilha, total, ja):
    aba, memoria = planilha
    fila = queue.Queue()
    core.GargaSheetAPIWorker("Celso", total, fila, admin_id="42", ja_enviado=ja).run()
    eventos = []
    while not fila.empty():
        eventos.append(fila.get())
    return eventos


def test_worker_envia_so_a_diferenca_e_lembra_do_total_enviado(planilha):
    aba, memoria = planilha
    ev = _enviar(planilha, total=10, ja=0)
    assert aba.linhas[1][2] == "11" and memoria[("42", "celso")] == 11   # 10 do software + 1 lançado à mão
    assert any(e[0] == "fim_planilha" and "+10" in e[1] and "agora 11" in e[1] for e in ev)
    aba.linhas[1][2] = "13"                                    # ajuste manual
    ev = _enviar(planilha, total=12, ja=10)
    assert aba.linhas[1][2] == "15" and memoria[("42", "celso")] == 15
    assert any(e[0] == "fim_planilha" and "+2" in e[1] and "agora 15" in e[1] for e in ev)


def test_worker_sem_novidade_nao_mexe_na_planilha(planilha):
    aba, memoria = planilha
    ev = _enviar(planilha, total=10, ja=10)
    assert aba.linhas[1][2] == "1" and memoria == {("42", "celso"): 10}      # planilha intacta; o total fica registrado
    assert any(e[0] == "fim_planilha" and "Nada novo" in e[1] for e in ev)


def test_worker_se_falhar_nao_marca_como_enviado(planilha):
    aba, memoria = planilha
    aba.linhas[1][2] = "abc"                                   # célula inválida: a gravação falha
    ev = _enviar(planilha, total=10, ja=0)
    assert memoria == {} and any(e[0] == "erro" and "não é um número" in e[1] for e in ev)
    aba.linhas[1][2] = "1"                                     # corrigiu na planilha: a próxima tentativa envia a mesma diferença
    _enviar(planilha, total=10, ja=0)
    assert aba.linhas[1][2] == "11" and memoria[("42", "celso")] == 11   # 10 do software + 1 lançado à mão


def test_memoria_local_por_dia_e_pessoa(monkeypatch):
    dados = {}
    monkeypatch.setattr(core, "_carregar_dados", lambda: dados)
    monkeypatch.setattr(core, "salvar_criptografado", lambda *a, **k: None)
    assert core.get_planilha_enviado("42", "Celso", "2026-10-22") is None          # nunca enviou com a lógica nova
    core.set_planilha_enviado("42", "Celso", 10, "2026-10-22")
    assert core.get_planilha_enviado("42", "celso", "2026-10-22") == 10          # nome sem diferenciar maiúsculas
    assert core.get_planilha_enviado("42", "Celso", "2026-10-23") is None        # outro dia começa do zero
    assert core.get_planilha_enviado("42", "Bob", "2026-10-22") is None          # outra pessoa na planilha
    assert dados["scores"]["2026-10-22"]["42"]["smurfs"] == 0                    # não mexe no placar


# ---- transição: o envio ANTIGO gravava o total numa linha "BOT AUTO"; isso não pode ser somado de novo
def test_transicao_envio_antigo_ja_estava_na_planilha_nao_soma_de_novo(planilha):
    aba, memoria = planilha
    hoje = aba.linhas[1][1]
    aba.linhas = [CAB, ["Kauê", hoje, "13", "Não", ""], ["Celso", hoje, "1", "Não", ""], ["Celso", hoje, "10", "Não", "BOT AUTO"]]
    ev = _enviar(planilha, total=10, ja=None)                       # sem memória local: o worker confere na planilha
    assert [l[2] for l in aba.linhas[1:]] == ["13", "1", "10"]       # nada mudou: os 10 já estavam lá (soma de Celso = 11)
    assert memoria[("42", "celso")] == 11 and any("Nada novo" in e[1] for e in ev if e[0] == "fim_planilha")
    # depois o software bane mais 2 (total 12): entra só a diferença, na primeira linha do dia da Celso
    aba.linhas[2][2] = "3"                                           # (ajuste manual: 1 -> 3, p. ex.)
    _enviar(planilha, total=12, ja=10)
    assert [l[2] for l in aba.linhas[1:]] == ["13", "5", "10"]       # soma de Celso agora = 15 (3 manuais + 2 novos + 10)


def test_primeiro_envio_do_dia_nao_soma_por_cima_do_que_foi_lancado_a_mao(planilha):
    # caso do Celso: 9 lançados à mão na planilha, software com 10 (os 9 + 1 novo): a planilha vai a 10, nunca 19
    aba, memoria = planilha
    aba.linhas[1][2] = "9"
    _enviar(planilha, total=10, ja=None)
    assert aba.linhas[1][2] == "10" and memoria[("42", "celso")] == 10
    _enviar(planilha, total=10, ja=10)                               # reenviar não muda nada
    assert aba.linhas[1][2] == "10"


def test_primeiro_envio_com_planilha_igual_ou_maior_nao_escreve(planilha):
    aba, memoria = planilha
    aba.linhas[1][2] = "10"
    _enviar(planilha, total=10, ja=None)
    assert aba.linhas[1][2] == "10"
    _enviar(planilha, total=3, ja=None)
    assert aba.linhas[1][2] == "10"                                  # nunca passa do que já está lá


def test_transicao_nunca_considera_enviado_mais_que_o_total_do_software(planilha):
    aba, memoria = planilha
    hoje = aba.linhas[1][1]
    aba.linhas = [CAB, ["Celso", hoje, "50", "Não", "BOT AUTO"]]     # linha do bot maior que o contador local atual
    _enviar(planilha, total=10, ja=None)
    assert aba.linhas[1][2] == "50" and memoria[("42", "celso")] == 50   # a planilha tem 50: o software passa a contar 50


# ---- ban feito por fora e lançado direto na planilha: o software passa a contar, sem somar de novo
def test_ban_lancado_por_fora_entra_no_software_e_nao_e_contado_de_novo(planilha):
    aba, memoria = planilha
    aba.linhas[1][2] = "12"                                    # software e planilha em 12
    aba.linhas[1][2] = "14"                                    # +2 lançados por fora na planilha
    ev = _enviar(planilha, total=13, ja=12)                    # o software baniu mais 1 (12 -> 13)
    assert aba.linhas[1][2] == "15"                            # 14 da planilha + só o 1 novo
    assert memoria[("42", "celso")] == 15 and aba.placar == [2]   # placar do software ganha os 2 de fora
    assert any(e[0] == "placar" and e[1] == 2 for e in ev)
    assert any(e[0] == "fim_planilha" and "+2 lançados por fora" in e[1] for e in ev)
    ev = _enviar(planilha, total=15, ja=15)                    # enviar de novo: nada muda e nada é recontado
    assert aba.linhas[1][2] == "15" and aba.placar == [2] and memoria[("42", "celso")] == 15


def test_planilha_menor_que_o_software_nao_diminui_nada(planilha):
    aba, memoria = planilha
    aba.linhas[1][2] = "10"
    _enviar(planilha, total=12, ja=12)                         # alguém baixou o valor na planilha
    assert aba.linhas[1][2] == "10" and aba.placar == [] and memoria[("42", "celso")] == 12


def test_sem_linha_do_dia_o_bot_cria(planilha):
    aba, memoria = planilha
    aba.linhas = [CAB]
    _enviar(planilha, total=3, ja=0)
    assert aba.linhas[1][2:] == ["3", "Não", "BOT AUTO"] and aba.placar == []


# ---- correção manual do placar (o staff acerta o número que ficou errado)
def _placar_falso(monkeypatch, dados):
    monkeypatch.setattr(core, "_carregar_dados", lambda: dados)
    monkeypatch.setattr(core, "salvar_criptografado", lambda *a, **k: None)
    monkeypatch.setattr(core, "_corrigir_na_nuvem", lambda *a, **k: None)
    monkeypatch.setattr(core, "_cliente_equipe", lambda: pytest.fail("não deveria consultar a nuvem"))


def test_corrigir_placar_define_o_valor_baixa_o_enviado_e_trava_a_nuvem(monkeypatch):
    dados = {}
    _placar_falso(monkeypatch, dados)
    hoje = core._hoje()
    dados["scores"] = {hoje: {"42": {"smurfs": 19, "principais": 5, "planilha": {"celso": 19, "bob": 4}}}}
    assert core.corrigir_placar("42", 10) == (10, 5)                      # define (não soma) e mantém principais
    e = dados["scores"][hoje]["42"]
    assert e["planilha"] == {"celso": 10, "bob": 4} and e["corrigido"] is True
    # a nuvem só sobe: com o dia corrigido ela não devolve o 19 antigo
    assert core.sincronizar_dados_nuvem_para_local("42") == (10, 5)


def test_corrigir_placar_recusa_negativo(monkeypatch):
    _placar_falso(monkeypatch, {})
    with pytest.raises(ValueError):
        core.corrigir_placar("42", -1)
