"""Regra de duplicados: original = menor número do grupo; só o maior vira duplicado.
Fixtures anonimizadas: apenas números de report (os 4 grupos reais do dia 13/10)."""
import pytest

from modulos.toxi.bot.duplicados import (
    MemoriaDuplicados, avaliar_duplicado, id_citado_no_texto, normalizar_prova, ordenar_crescente,
)

# (ids do grupo, mesmo reportante?)  — reportado/partida/prova iguais dentro de cada grupo
GRUPOS = [([185711, 185712], False), ([185716, 185718], False), ([185721, 185722], True), ([185723, 185724], False)]
PROVA = "https://drive.example/clip123/"


def _avaliar(mem, rid, grupo, prova=PROVA, corpo="", descricao=""):
    return avaliar_duplicado(mem, report_id=rid, id_reportado=f"alvo{grupo}", id_partida=f"partida{grupo}",
                             texto_provas=prova, corpo_pagina=corpo, texto_descricao=descricao)


@pytest.mark.parametrize("ids,mesmo_reportante", GRUPOS)
def test_grupos_reais_um_original_e_um_duplicado(ids, mesmo_reportante):
    mem = MemoriaDuplicados()
    res = [_avaliar(mem, rid, tuple(ids)) for rid in ids]
    assert [r[0] for r in res] == [False, True]          # o menor é o original; o maior, duplicado
    assert res[1][2] == min(ids) and "#%d" % min(ids) in res[1][1]
    assert sum(not r[0] for r in res) == 1                # nunca os dois duplicados nem os dois válidos


def test_todos_os_grupos_na_mesma_rodada_nao_se_misturam():
    mem = MemoriaDuplicados()
    ordem = ordenar_crescente([i for ids, _ in GRUPOS for i in ids][::-1])
    por_id = {rid: tuple(ids) for ids, _ in GRUPOS for rid in ids}
    resultado = {rid: _avaliar(mem, rid, por_id[rid])[0] for rid in ordem}
    for ids, _ in GRUPOS:
        assert [resultado[i] for i in sorted(ids)] == [False, True]


def test_reportante_diferente_tambem_e_duplicado_pois_a_chave_nao_o_usa():
    mem = MemoriaDuplicados()
    assert _avaliar(mem, 185716, "g")[0] is False
    assert _avaliar(mem, 185718, "g")[0] is True


def test_prova_diferente_nao_e_duplicado_e_sem_prova_nao_agrupa():
    mem = MemoriaDuplicados()
    assert _avaliar(mem, 1001, "g", prova="https://a/x")[0] is False
    assert _avaliar(mem, 1002, "g", prova="https://a/y")[0] is False
    assert _avaliar(mem, 1003, "g", prova="")[0] is False and _avaliar(mem, 1004, "g", prova="")[0] is False


def test_prova_normalizada_ignora_caixa_barra_final_e_ordem():
    assert normalizar_prova("HTTPS://A/x/ https://b/y.") == normalizar_prova("https://b/y https://a/x")


def test_memoria_e_limpa_entre_rodadas():
    mem = MemoriaDuplicados()
    assert _avaliar(mem, 185711, "g")[0] is False and _avaliar(mem, 185712, "g")[0] is True
    mem.limpar()
    assert _avaliar(mem, 185712, "g")[0] is False  # nova rodada: 185712 volta a ser o primeiro visto


def test_mesmo_report_relido_nao_e_duplicado_de_si_mesmo():
    mem = MemoriaDuplicados()
    assert _avaliar(mem, 185711, "g")[0] is False and _avaliar(mem, 185711, "g")[0] is False


def test_ciclo_a_b_a_pela_citacao_no_texto_nunca_marca_os_dois():
    mem = MemoriaDuplicados()
    a = avaliar_duplicado(mem, report_id=185716, id_reportado="x", id_partida="p", texto_provas="https://a/1",
                          corpo_pagina="Duplicado do report #185718", texto_descricao="")
    b = avaliar_duplicado(mem, report_id=185718, id_reportado="y", id_partida="q", texto_provas="https://a/2",
                          corpo_pagina="Duplicado do report #185716", texto_descricao="")
    assert a[0] is False                      # cita um número MAIOR: ele é o original
    assert b[0] is True and b[2] == 185716    # só o maior vira duplicado


def test_citacao_exige_hash_e_ignora_descricao_do_jogador_e_numeros_longos():
    assert id_citado_no_texto("Duplicado do report #185700") == 185700
    assert id_citado_no_texto("original 185700") is None                                  # sem '#'
    assert id_citado_no_texto("original da partida #76561198000000001") is None           # número longo
    assert id_citado_no_texto("a demo original #185700 mostra", texto_descricao="a demo original #185700 mostra") is None
    assert id_citado_no_texto("Resultado\noriginal\n#185700") is None                     # quebra de linha


def test_original_invalido_por_outro_motivo_nao_libera_o_duplicado():
    mem = MemoriaDuplicados()
    assert _avaliar(mem, 10001, "g")[0] is False  # o original pode ser invalidado depois (ex.: sem prova)
    assert _avaliar(mem, 10002, "g")[0] is True   # o duplicado continua duplicado (inválido)


def test_ordenar_crescente_numerica():
    assert ordenar_crescente(["185718", "9", "185716", "x"]) == ["9", "185716", "185718", "x"]
