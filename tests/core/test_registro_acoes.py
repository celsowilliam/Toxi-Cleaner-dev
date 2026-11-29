"""Registro compartilhado de ações reais (REGRAS_SEGURANCA_APP.md, seção c): C1 a C6."""
import multiprocessing as mp
import os
import sqlite3
import subprocess
import sys
import textwrap

import pytest

from toxigarga_core.acoes import NadaAplicado, RegistroAcoes, RegistroIndisponivel, normalizar_steams
from toxigarga_core.acoes import registro as reg

S1, S2 = "76561198000000001", "76561198000000002"
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def banco(tmp_path):
    return str(tmp_path / "pasta" / "registro.db")


def test_steams_normalizados_ordem_e_repeticao_nao_importam():
    assert normalizar_steams([S2, S1, S1]) == normalizar_steams([S1, S2]) == f"{S1},{S2}"
    assert normalizar_steams(f" {S1} ") == S1
    with pytest.raises(ValueError):
        normalizar_steams(["abc"])


def test_mesma_acao_com_steams_em_outra_ordem_e_a_mesma_chave(banco):
    r = RegistroAcoes(banco)
    a = r.reservar("punicao", "186184", [S1, S2])
    b = r.reservar("punicao", "186184", [S2, S1])
    assert a.ok and not b.ok and b.estado == "em_andamento"


def test_tipo_report_ou_steams_diferentes_sao_outras_acoes(banco):
    r = RegistroAcoes(banco)
    assert r.reservar("punicao", "1", [S1]).ok
    assert r.reservar("alerta", "1", [S1]).ok
    assert r.reservar("punicao", "2", [S1]).ok
    assert r.reservar("punicao", "1", [S2]).ok


def test_entrada_invalida_nao_reserva(banco):
    r = RegistroAcoes(banco)
    for args in (("", "1", [S1]), ("punicao", "abc", [S1]), ("punicao", "1", ["x"])):
        with pytest.raises(ValueError):
            r.reservar(*args)


def test_banco_em_wal_e_criado_na_pasta_pedida(banco):
    RegistroAcoes(banco)
    con = sqlite3.connect(banco)
    assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    con.close()


def test_depois_de_feito_nao_reserva_de_novo(banco):
    r = RegistroAcoes(banco)
    res = r.reservar("punicao", "1", [S1])
    r.concluir(res, True)
    outra = r.reservar("punicao", "1", [S1])
    assert not outra.ok and outra.estado == "feito"


def test_falhou_declarado_libera_uma_nova_reserva_so_para_um(banco):
    r = RegistroAcoes(banco)
    res = r.reservar("punicao", "1", [S1])
    r.concluir(res, False)
    a, b = r.reservar("punicao", "1", [S1]), r.reservar("punicao", "1", [S1])
    assert a.ok and not b.ok and b.estado == "em_andamento"


def test_executar_uma_vez_roda_a_acao_uma_so_vez(banco):
    r = RegistroAcoes(banco)
    chamadas = []
    assert r.executar_uma_vez("punicao", "1", [S1], lambda: chamadas.append(1) or "ok")[0] is True
    assert r.executar_uma_vez("punicao", "1", [S1], lambda: chamadas.append(2))[0] is False
    assert chamadas == [1]


def test_so_nada_aplicado_vira_falhou_e_libera_nova_tentativa(banco):
    r = RegistroAcoes(banco)

    def nada():
        raise NadaAplicado("login caiu antes de clicar")
    with pytest.raises(NadaAplicado):
        r.executar_uma_vez("punicao", "2", [S1], nada)
    assert r.estado_de("punicao", "2", [S1]) == "falhou"
    assert r.executar_uma_vez("punicao", "2", [S1], lambda: "ok")[0] is True


@pytest.mark.parametrize("erro", [RuntimeError("x"), TimeoutError(), KeyboardInterrupt(), ValueError("meio")])
def test_qualquer_outra_excecao_vira_incerto_e_nao_libera_repeticao(banco, erro):
    r = RegistroAcoes(banco)

    def quebra():
        raise erro
    with pytest.raises(type(erro)):
        r.executar_uma_vez("punicao", "2", [S1], quebra)
    assert r.estado_de("punicao", "2", [S1]) == "incerto"
    chamadas = []
    ex, res, _ = r.executar_uma_vez("punicao", "2", [S1], lambda: chamadas.append(1))
    assert ex is False and res.estado == "incerto" and chamadas == []
    assert [x[2] for x in r.incertos()] == ["2"]


def _tenta(banco, inicio, fila):
    inicio.wait(20)
    fila.put(RegistroAcoes(banco).reservar("punicao", "186184", [S2, S1]).ok)


def test_corrida_entre_processos_so_um_reserva(banco):
    RegistroAcoes(banco)
    ctx = mp.get_context("spawn")
    inicio, fila = ctx.Event(), ctx.Queue()
    procs = [ctx.Process(target=_tenta, args=(banco, inicio, fila)) for _ in range(4)]
    for p in procs:
        p.start()
    inicio.set()
    resultados = [fila.get(timeout=60) for _ in procs]
    for p in procs:
        p.join(60)
    assert resultados.count(True) == 1 and resultados.count(False) == 3


def test_queda_no_meio_vira_incerto_e_nunca_repete_sozinho(banco):
    codigo = textwrap.dedent(f"""
        import os, sys
        sys.path.insert(0, {RAIZ!r})
        from toxigarga_core.acoes import RegistroAcoes
        r = RegistroAcoes({banco!r})
        assert r.reservar("punicao", "186184", [{S1!r}]).ok
        os._exit(1)          # cai no meio da ação: sem concluir
    """)
    assert subprocess.run([sys.executable, "-I", "-c", codigo], timeout=60).returncode == 1
    abertura = RegistroAcoes(banco, incerto_apos_s=0)       # a próxima abertura
    assert abertura.estado_de("punicao", "186184", [S1]) == "incerto"
    assert [x[2] for x in abertura.incertos()] == ["186184"]
    outra = abertura.reservar("punicao", "186184", [S1])
    assert not outra.ok and outra.estado == "incerto"
    ex, _, _ = abertura.executar_uma_vez("punicao", "186184", [S1], lambda: pytest.fail("repetiu sozinho"))
    assert ex is False


def test_reserva_recente_nao_e_incerta_ainda(banco):
    r = RegistroAcoes(banco)
    r.reservar("punicao", "1", [S1])
    assert r.estado_de("punicao", "1", [S1]) == "em_andamento" and r.incertos() == []


def test_so_o_staff_resolve_o_incerto(banco):
    r = RegistroAcoes(banco, incerto_apos_s=0)
    r.reservar("punicao", "1", [S1])
    (id_, *_), = r.incertos()
    r.resolver_incerto(id_, False)
    assert r.estado_de("punicao", "1", [S1]) == "falhou"
    with pytest.raises(RegistroIndisponivel):
        r.resolver_incerto(id_, True)            # já não está incerto


def test_conclusao_chega_mesmo_se_a_reserva_virou_incerto_no_meio(banco):
    r = RegistroAcoes(banco, incerto_apos_s=0)
    res = r.reservar("punicao", "1", [S1])
    assert r.estado_de("punicao", "1", [S1]) == "incerto"
    r.concluir(res, True)
    assert r.estado_de("punicao", "1", [S1]) == "feito"


def test_sqlite_indisponivel_falha_fechado_na_abertura(tmp_path):
    arquivo = tmp_path / "isto_e_um_arquivo"
    arquivo.write_text("x")
    with pytest.raises(RegistroIndisponivel):
        RegistroAcoes(str(arquivo / "registro.db"))      # a "pasta" é um arquivo
    lixo = tmp_path / "corrompido.db"
    lixo.write_bytes(b"isto nao e um banco sqlite" * 200)
    with pytest.raises(RegistroIndisponivel):
        RegistroAcoes(str(lixo))


def test_sqlite_que_falha_depois_de_aberto_nao_executa_a_acao(banco, monkeypatch):
    r = RegistroAcoes(banco)

    def trava(self):
        raise RegistroIndisponivel("OperationalError")
    monkeypatch.setattr(RegistroAcoes, "_conectar", trava)
    executou = []
    with pytest.raises(RegistroIndisponivel):
        r.executar_uma_vez("punicao", "1", [S1], lambda: executou.append(1))
    assert executou == []


def test_banco_travado_por_outro_escritor_bloqueia_e_nao_executa(banco, monkeypatch):
    r = RegistroAcoes(banco)
    monkeypatch.setattr(reg, "_ESPERA_BANCO_S", 0.2)
    trava = sqlite3.connect(banco, isolation_level=None)
    trava.execute("BEGIN EXCLUSIVE")
    try:
        executou = []
        with pytest.raises(RegistroIndisponivel):
            r.executar_uma_vez("punicao", "1", [S1], lambda: executou.append(1))
        assert executou == []
    finally:
        trava.execute("ROLLBACK")
        trava.close()
    assert r.reservar("punicao", "1", [S1]).ok            # destravou: volta a funcionar


def _tudo_no_arquivo(banco):
    con = sqlite3.connect(banco)
    linhas = list(con.execute("SELECT * FROM acoes"))
    con.close()
    return linhas


def test_retencao_apaga_so_falhou_e_feito_perde_o_steam_mas_continua_barrando(banco):
    hora = [1_000_000.0]
    r = RegistroAcoes(banco, retencao_dias=90, incerto_apos_s=10 ** 9, agora=lambda: hora[0])
    r.concluir(r.reservar("punicao", "1", [S1]), True)
    r.concluir(r.reservar("punicao", "2", [S1]), False)
    r.reservar("punicao", "3", [S1])                        # nunca concluída
    hora[0] += 91 * 86400
    r.concluir(r.reservar("punicao", "4", [S1]), True)
    assert r.limpar() == (1, 1)                              # 1 falhou apagada, 1 feito antigo anonimizado
    assert r.estado_de("punicao", "2", [S1]) is None         # falhou antigo some
    assert r.estado_de("punicao", "3", [S1]) == "em_andamento"       # não concluído: nunca mexido
    assert r.estado_de("punicao", "4", [S1]) == "feito"              # recente: intacto
    # o feito antigo continua barrando o MESMO report/steams e só ele
    barrada = r.reservar("punicao", "1", [S1])
    assert not barrada.ok and barrada.estado == "feito"
    assert r.reservar("punicao", "1", [S2]).ok               # outro steam no mesmo report é outra ação
    # nenhum steam em claro no feito antigo, nem no arquivo inteiro
    antigo = [l for l in _tudo_no_arquivo(banco) if l[1] == "punicao" and l[2] == "1" and l[4] is None]
    assert len(antigo) == 1 and S1 not in "".join(str(c) for c in antigo[0])


def test_retencao_nao_mexe_em_incerto(banco):
    hora = [1_000_000.0]
    r = RegistroAcoes(banco, retencao_dias=1, incerto_apos_s=0, agora=lambda: hora[0])
    r.reservar("punicao", "1", [S1])
    hora[0] += 10 * 86400
    assert r.limpar() == (0, 0) and r.estado_de("punicao", "1", [S1]) == "incerto"
    assert r.incertos()[0][3] == S1                          # a revisão do staff ainda vê o steam


def test_hash_dos_steams_tem_sal_proprio_do_banco(tmp_path):
    a = RegistroAcoes(str(tmp_path / "a.db")); b = RegistroAcoes(str(tmp_path / "b.db"))
    a.reservar("punicao", "1", [S1]); b.reservar("punicao", "1", [S1])
    assert _tudo_no_arquivo(str(tmp_path / "a.db"))[0][3] != _tudo_no_arquivo(str(tmp_path / "b.db"))[0][3]


def test_caminho_explicito_dentro_do_onedrive_e_recusado(tmp_path):
    with pytest.raises(RegistroIndisponivel):
        RegistroAcoes(str(tmp_path / "OneDrive" / "Trabalho" / "registro.db"))
    assert not (tmp_path / "OneDrive").exists()              # nem chegou a criar a pasta


def test_sem_numero_de_report_exige_chave_alternativa_explicita(banco):
    r = RegistroAcoes(banco)
    with pytest.raises(ValueError):
        r.reservar("comparar_contas", None, [S1, S2])                    # nada informado
    with pytest.raises(ValueError):
        r.reservar("comparar_contas", "abc", [S1, S2])                   # report que não é número
    with pytest.raises(ValueError):
        r.reservar("comparar_contas", "1", [S1, S2], chave_alternativa="x")   # os dois: ambíguo
    with pytest.raises(ValueError):
        r.reservar("comparar_contas", None, [S1, S2], chave_alternativa="Com Espaço!")
    a = r.reservar("comparar_contas", None, [S2, S1], chave_alternativa="Comparar_Contas")
    b = r.reservar("comparar_contas", None, [S1, S2], chave_alternativa="comparar_contas")
    assert a.ok and not b.ok
    assert r.estado_de("comparar_contas", None, [S1, S2], chave_alternativa="comparar_contas") == "em_andamento"
    assert r.reservar("comparar_contas", None, [S1, S2], chave_alternativa="outra").ok
    assert r.reservar("comparar_contas", "123", [S1, S2]).ok       # a chave alternativa não colide com report numérico


def test_so_guarda_steams_e_numero_do_report(banco):
    r = RegistroAcoes(banco)
    r.reservar("punicao", "186184", [S1])
    con = sqlite3.connect(banco)
    colunas = {c[1] for c in con.execute("PRAGMA table_info(acoes)")}
    con.close()
    assert colunas == {"id", "tipo", "report", "hash_steams", "steams", "estado", "token", "criado_em", "concluido_em"}


def test_caminho_padrao_fica_fora_do_onedrive_e_do_repositorio(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    p = reg.caminho_padrao()
    assert p.startswith(str(tmp_path)) and p.endswith("registro.db")
    assert "onedrive" not in p.lower() and not p.startswith(RAIZ)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "OneDrive" / "x"))
    with pytest.raises(RegistroIndisponivel):
        reg.caminho_padrao()
    monkeypatch.delenv("LOCALAPPDATA")
    with pytest.raises(RegistroIndisponivel):
        reg.caminho_padrao()


def test_sal_perdido_com_acoes_gravadas_falha_fechado_e_nao_cria_sal_novo(banco):
    r = RegistroAcoes(banco)
    r.concluir(r.reservar("punicao", "1", [S1]), True)
    con = sqlite3.connect(banco)
    con.execute("DELETE FROM meta WHERE chave='sal'")
    con.commit(); con.close()
    with pytest.raises(RegistroIndisponivel):
        RegistroAcoes(banco)                                  # abrir de novo
    with pytest.raises(RegistroIndisponivel):
        r.reservar("punicao", "1", [S1])                      # quem já estava aberto também não passa
    con = sqlite3.connect(banco)
    assert con.execute("SELECT COUNT(*) FROM meta WHERE chave='sal'").fetchone()[0] == 0     # nada de sal novo
    con.close()


def test_sal_ausente_com_tabela_vazia_e_criado(tmp_path):
    caminho = str(tmp_path / "v.db")
    RegistroAcoes(caminho)
    con = sqlite3.connect(caminho)
    con.execute("DELETE FROM meta WHERE chave='sal'")
    con.commit(); con.close()
    r = RegistroAcoes(caminho)                                 # nenhuma ação: pode criar
    assert r.reservar("punicao", "1", [S1]).ok


# ------------------------------------------------------------------ G4: por conta no mesmo report
def test_conta_ja_usada_no_report_barra_outro_conjunto_e_outro_tipo_de_punicao(banco):
    r = RegistroAcoes(banco)
    r.concluir(r.reservar("toxi.punir", "7", [S1]), True)
    depois = RegistroAcoes(banco)                                  # outra tela ou app reaberto
    for tipo, contas in (("toxi.punir", [S1, S2]), ("garga.punir", [S1]), ("smurf.punir", [S2, S1])):
        barrada = depois.reservar(tipo, "7", contas)
        assert (barrada.ok, barrada.estado) == (False, "feito")
    assert depois.reservar("garga.punir", "7", [S2]).ok            # outra conta: livre
    assert depois.reservar("toxi.punir", "8", [S1]).ok             # outro report: livre
    assert depois.reservar("toxi.devolver_rp", "7", [S1]).ok       # devolver RP é outro grupo...
    assert not depois.reservar("toxi.devolver_rp", "7", [S1, S2]).ok      # ...e também é por conta


@pytest.mark.parametrize("estado", ["em_andamento", "incerto", "feito"])
def test_so_falhou_libera_a_conta(banco, estado):
    r = RegistroAcoes(banco)
    a = r.reservar("toxi.punir", "7", [S1])
    if estado == "incerto":
        r.marcar_incerta(a)
    if estado == "feito":
        r.concluir(a, True)
    assert r.reservar("toxi.punir", "7", [S1, S2]).estado == estado


def test_falha_declarada_libera_e_a_nova_reserva_volta_a_barrar(banco):
    r = RegistroAcoes(banco)
    r.concluir(r.reservar("toxi.punir", "7", [S1]), False)
    b = r.reservar("toxi.punir", "7", [S1, S2])
    assert b.ok
    assert not r.reservar("toxi.punir", "7", [S1]).ok              # a antiga "falhou" não volta com a conta ocupada
    r.concluir(b, False)
    assert r.reservar("toxi.punir", "7", [S1]).ok
    assert not r.reservar("toxi.punir", "7", [S1, S2]).ok


def test_identificador_de_outro_espaco_no_report_nao_se_compara_e_barra(banco):
    r = RegistroAcoes(banco)
    r.reservar("toxi.punir", "7", ["11"], espaco="gc")
    assert not r.reservar("smurf.punir", "7", [S1], espaco="steam").ok
    assert r.reservar("smurf.punir", "8", [S1], espaco="steam").ok


def test_corrida_de_conjuntos_diferentes_com_conta_em_comum(banco):
    import threading
    RegistroAcoes(banco)
    for n in range(15):
        largada, saida = threading.Barrier(2), []

        def tentar(contas):
            r = RegistroAcoes(banco)
            largada.wait()
            saida.append(r.reservar("toxi.punir", str(100 + n), contas).ok)

        ts = [threading.Thread(target=tentar, args=(c,)) for c in ([S1], [S1, S2])]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        assert sorted(saida) == [False, True]


def test_tabela_de_contas_nao_guarda_steam_e_limpar_apaga_as_orfas(banco):
    hora = [1000.0]
    r = RegistroAcoes(banco, retencao_dias=1, agora=lambda: hora[0])
    r.concluir(r.reservar("toxi.punir", "7", [S1], letras={S1: "A"}), False)
    r.concluir(r.reservar("toxi.punir", "8", [S2]), True)
    con = sqlite3.connect(banco)
    assert all(S1 not in str(x) and S2 not in str(x) for x in con.execute("SELECT * FROM contas"))
    con.close()
    hora[0] += 3 * 86400
    r.limpar()
    con = sqlite3.connect(banco)
    assert [x[0] for x in con.execute("SELECT report FROM contas")] == ["8"]
    con.close()
    assert not r.reservar("toxi.punir", "8", [S2, S1]).ok          # anonimizada continua barrando
