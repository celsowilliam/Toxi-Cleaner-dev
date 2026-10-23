"""Histórico da equipe: leitura da nuvem (transporte falso) e cartões (quem baniu quem, quem deu cartão em quem)."""
import time

import pytest

pytest.importorskip("toxigarga_core")
from toxigarga_core.history import SemPermissaoLeitura  # noqa: E402

from modulos.garga import historico_equipe as he  # noqa: E402


def _reg(tipo, alvo, admin="42", criado="2026-10-22T15:30:00+00:00", **payload):
    return {"id": "x", "modulo": "garga", "tipo": tipo, "admin_id": admin, "alvo": alvo, "criado_em": criado, "payload": payload}


# ---------------------------------------------------------------- leitor (a leitura real via RPC é testada em tests/core/test_equipe.py)
class _Leitor:
    def __init__(self, linhas=None, erro=None):
        self.linhas, self.erro = linhas or [], erro

    def listar(self, limite=300, modulo=None, desde=None):
        if self.erro:
            raise self.erro
        return self.linhas


def _leitor(linhas=None, erro=None):
    return _Leitor(linhas, erro), []


# ---------------------------------------------------------------- cartões
def test_smurf_com_principal_mostra_ban_da_secundaria_e_cartao_da_principal():
    sec = he.descrever(_reg("Smurf", "222", acao="ban", status="Banida", principal="111", principal_punida=True,
                            modo="Ban por Smurf"))
    pri = he.descrever(_reg("Principal", "111", acao="cartao", status="Punida", nivel="3", principal="111",
                            secundarias=["222"], punida=True))
    assert sec["titulo"] == "Baniu 222" and sec["acao"] == "ban" and "Conta principal: 111 — punida" in sec["detalhes"]
    assert pri["titulo"] == "Deu cartão C3 em 111" and "Secundária: 222" in pri["detalhes"]
    assert sec["quem"] == "42" and sec["tipo"] == "Smurf"


def test_smurf_sem_punicao_mostra_observacao_e_deixa_claro_que_nao_foi_punida():
    sec = he.descrever(_reg("Smurf (sem punição)", "222", acao="ban", status="Banida", principal="111",
                            principal_punida=False))
    obs = he.descrever(_reg("Principal (observação)", "111", acao="observacao", status="Observada", principal="111",
                            secundarias=["222", "333"], punida=False))
    assert "Conta principal: 111 — sem punição" in sec["detalhes"]
    assert obs["titulo"] == "Lançou observação em 111 (sem punição)" and "Secundárias: 222, 333" in obs["detalhes"]


def test_toxicidade_da_analise_mostra_report_partida_reportante_motivo_prova_e_quem_operou():
    d = he.descrever(_reg("Toxicidade", "7", admin="42", acao="cartao", status="Punida", nivel="ban", staff="Celso",
                          origem="analise", report_id="186033", partida="28115711", reportante="296680",
                          motivo_id="5", prova="https://youtu.be/x"))
    assert d["titulo"] == "Deu cartão Ban em 7" and d["quem"] == "Celso (42)"
    assert d["detalhes"] == ["Report #186033 · Partida 28115711 · Reportante 296680", "Motivo: Mau uso do chat",
                             "Prova: https://youtu.be/x"]
    ban = he.descrever(_reg("Toxicidade", "8", acao="ban", status="Banida"))
    assert ban["titulo"] == "Baniu 8"


def test_registros_antigos_sem_acao_ainda_aparecem_pelo_status():
    assert he.descrever(_reg("Smurf", "9", status="Banida"))["titulo"] == "Baniu 9"
    assert he.descrever(_reg("Alerta", "9", status="Enviado"))["titulo"] == "Enviou alerta para 9"
    assert he.descrever(_reg("Compartilhamento", "9", status="Punida"))["titulo"] == "Puniu 9"


def test_busca_por_id_e_filtro_por_acao():
    regs = [_reg("Smurf", "222", acao="ban", status="Banida", principal="111"),
            _reg("Principal", "111", acao="cartao", status="Punida", nivel="2", secundarias=["222"]),
            _reg("Principal (observação)", "555", acao="observacao", status="Observada", secundarias=["666"])]
    assert len(he.filtrar(regs, busca="111")) == 2                      # acha pela conta principal e pela ligada
    assert [r["alvo"] for r, _ in he.filtrar(regs, acao="ban")] == ["222"]
    assert [r["alvo"] for r, _ in he.filtrar(regs, acao="observacao")] == ["555"]
    assert [r["alvo"] for r, _ in he.filtrar(regs, busca="666")] == ["555"]
    assert he.filtrar(regs, busca="nada disso") == []


# ---------------------------------------------------------------- tela
class _Pagina:
    def update(self, *a, **k):
        pass


def _esperar(cond, n=60):
    for _ in range(n):
        if cond():
            return True
        time.sleep(0.05)
    return False


def _textos(c, acc=None):
    acc = [] if acc is None else acc
    v = getattr(c, "value", None)
    if isinstance(v, str):
        acc.append(v)
    for attr in ("content", "controls"):
        f = getattr(c, attr, None)
        for x in (f if isinstance(f, list) else ([f] if f is not None else [])):
            _textos(x, acc)
    return acc


def test_tela_carrega_ao_abrir_mostra_cartoes_e_filtra():
    leitor, _ = _leitor([_reg("Smurf", "222", acao="ban", status="Banida", principal="111", principal_punida=True),
                               _reg("Principal", "111", acao="cartao", status="Punida", nivel="3")])
    t = he.construir(_Pagina(), criar_leitor=lambda: leitor)
    t.ao_mostrar()
    assert _esperar(lambda: len(t.lista.controls) == 2 and "2 de 2" in t.status.value)
    texto = " | ".join(_textos(t.lista))
    assert "Baniu 222" in texto and "Deu cartão C3 em 111" in texto
    t.busca.value = "222"
    t.renderizar()
    assert len(t.lista.controls) == 1 and "1 de 2" in t.status.value


def test_tela_explica_quando_a_nuvem_nao_libera_a_leitura():
    leitor, _ = _leitor(erro=SemPermissaoLeitura("x"))
    t = he.construir(_Pagina(), criar_leitor=lambda: leitor)
    t.ao_mostrar()
    assert _esperar(lambda: t.estado["erro"])
    texto = " | ".join(_textos(t.lista))
    assert "código da equipe" in texto and "Configurações > Equipe" in texto and "SELECT" not in texto


def test_tela_sem_credenciais_nao_quebra():
    t = he.construir(_Pagina(), criar_leitor=lambda: None)
    t.ao_mostrar()
    assert _esperar(lambda: t.estado["erro"]) and "não está conectado" in " | ".join(_textos(t.lista))
