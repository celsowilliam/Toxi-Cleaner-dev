"""tools/gerar_codigo_equipe.py: código legível e forte, SQL só com hash salgado, nada do código em arquivo."""
import hashlib
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "tools"))
import gerar_codigo_equipe as g  # noqa: E402

from toxigarga_core.cofre import pareamento  # noqa: E402

FORMATO = re.compile(r"^[A-Z2-9]{5}(-[A-Z2-9]{5}){3}$")


def test_codigo_tem_4_blocos_de_5_sem_caracteres_confusos():
    codigos = {g.gerar_codigo() for _ in range(300)}
    assert len(codigos) == 300                                   # sorteio não repete
    for c in codigos:
        assert FORMATO.match(c) and not set(c.replace("-", "")) & set("01OI")
    assert len(g.ALFABETO) == 32 and len(set(g.ALFABETO)) == 32  # 5 bits por símbolo x 20 = 100 bits


def test_hash_e_sha256_de_salt_mais_codigo_e_o_salt_muda_o_hash():
    salt = bytes(range(16))
    assert g.calcular_hash(salt, "ABCDE-FGHJK-LMNPQ-RSTUV") == hashlib.sha256(salt + b"ABCDE-FGHJK-LMNPQ-RSTUV").digest()
    assert g.calcular_hash(salt, "ABCDE-FGHJK-LMNPQ-RSTUV") != g.calcular_hash(bytes(16), "ABCDE-FGHJK-LMNPQ-RSTUV")
    assert g.gerar_salt() != g.gerar_salt() and len(g.gerar_salt()) == 16


def test_sql_leva_so_salt_e_hash():
    salt, codigo = g.gerar_salt(), g.gerar_codigo()
    h = g.calcular_hash(salt, codigo)
    sql = g.montar_sql(salt, h)
    assert codigo not in sql and codigo.replace("-", "") not in sql
    assert f"decode('{salt.hex()}', 'hex')" in sql and f"decode('{h.hex()}', 'hex')" in sql
    assert "equipe_definir_codigo" in sql


def test_main_imprime_o_codigo_uma_vez_e_nao_grava_o_codigo(tmp_path):
    saidas = []
    arq = tmp_path / "equipe.sql"
    assert g.main(["--saida-sql", str(arq)], escrever=saidas.append) == 0
    tela = "\n".join(saidas)
    codigo = re.search(r"[A-Z2-9]{5}(?:-[A-Z2-9]{5}){3}", tela).group(0)
    assert len(re.findall(re.escape(codigo), tela)) == 1                      # aparece UMA vez, na caixa do código
    assert "equipe_definir_codigo" in tela and "TG1." not in tela             # sem URL/chave não monta a string
    gravado = arq.read_text(encoding="utf-8")
    assert "equipe_definir_codigo" in gravado and codigo not in gravado       # arquivo: só hash + salt
    assert [p.name for p in tmp_path.iterdir()] == ["equipe.sql"]             # nenhum outro arquivo (log, cópia do código)


def test_main_com_url_e_chave_gera_a_string_que_o_app_aceita():
    saidas = []
    assert g.main(["--url", "https://x.supabase.co", "--chave", "anon-publica"], escrever=saidas.append) == 0
    tela = "\n".join(saidas)
    codigo = re.search(r"[A-Z2-9]{5}(?:-[A-Z2-9]{5}){3}", tela).group(0)
    string = re.search(r"TG1\.[A-Za-z0-9_-]+", tela).group(0)
    assert pareamento.ler_string(string) == ("https://x.supabase.co", "anon-publica", codigo)
    # o hash impresso no SQL é o do MESMO código que está na string
    salt_hex, hash_hex = re.findall(r"decode\('([0-9a-f]+)', 'hex'\)", tela)
    assert g.calcular_hash(bytes.fromhex(salt_hex), codigo).hex() == hash_hex


def test_main_exige_url_e_chave_juntos():
    import pytest

    with pytest.raises(SystemExit):
        g.main(["--url", "https://x.supabase.co"], escrever=lambda *_: None)
