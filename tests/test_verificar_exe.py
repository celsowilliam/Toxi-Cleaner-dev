import base64
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("verificar_exe", Path(__file__).resolve().parent.parent / "tools" / "verificar_exe.py")
ve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ve)


def _jwt(role):
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=")
    return b"%s.%s.%s" % (b(b"x" and {"alg": "HS256"}), b({"role": role, "iss": "supabase"}), b"s" * 20)


def test_detecta_segredos_sinteticos_sem_vazar_valor():
    casos = [b"k='AIza" + b"A" * 35 + b"'", b"GOCSPX-" + b"a" * 24, b"sb_secret_" + b"b" * 20,
             _jwt("service_role"), b'FIREBASE_SECRET = "abcdefghijk"',  # aegis:ok (valor sintético)
             b"-----BEGIN PRIVATE KEY-----\n" + b"M" * 60]
    for c in casos:
        r = ve.varrer_conteudo("mod", c)
        assert r and all("AAAAAAAA" not in x and "abcdefghijk" not in x for x in r), c[:20]


def test_nao_acusa_chave_publica_nem_texto_comum():
    assert ve.varrer_conteudo("m", _jwt("anon")) == []
    assert ve.varrer_conteudo("m", b"-----BEGIN PRIVATE KEY----- exemplo de doc") == []
    assert ve.varrer_conteudo("m", b"def f(): return 'AIza curto'") == []


def test_pasta_com_arquivo_de_texto(tmp_path):
    (tmp_path / "config.json").write_bytes(b'{"k": "GOCSPX-' + b"z" * 24 + b'"}')
    (tmp_path / "ok.txt").write_text("nada")
    achados = [a for n, d in ve.conteudos_da_pasta(str(tmp_path)) for a in ve.varrer_conteudo(n, d)]
    assert achados == ["config.json: segredo de cliente OAuth Google (GOCSPX-)"]


def test_detecta_codigo_da_equipe_e_string_de_pareamento():
    codigo = b"tg_" + b"0a" * 20
    assert ve.varrer_conteudo("m", b"CODIGO = '" + codigo + b"'")
    assert ve.varrer_conteudo("m", b"x = 'TG1." + b"A" * 60 + b"'")
    assert ve.varrer_conteudo("m", b"prefixo tg_ e TG1. sem corpo") == []
    assert all(codigo.decode() not in r for r in ve.varrer_conteudo("m", codigo))


def test_pem_com_barra_n_escapado():
    corpo = b"-----BEGIN PRIVATE KEY-----" + bytes([92]) + b"n" + b"M" * 60
    assert ve.varrer_conteudo("m", corpo)


def _pacote_falso(monkeypatch, modulos):
    """Troca os leitores do PyInstaller: um PYZ com `modulos` = {nome: objeto ou exceção}."""
    from PyInstaller.archive import readers

    class Exe:
        def __init__(self, caminho):
            self.toc = {"PYZ.pyz": None} if modulos is not None else {"outro": None}

        def extract(self, nome):
            return b""

    class Pyz:
        def __init__(self, caminho):
            self.toc = dict(modulos)

        def extract(self, nome):
            if isinstance(modulos[nome], Exception):
                raise modulos[nome]
            return modulos[nome]

    monkeypatch.setattr(readers, "CArchiveReader", Exe)
    monkeypatch.setattr(readers, "ZlibArchiveReader", Pyz)


@pytest.mark.parametrize("modulos", [{"a": "x", "quebrado": ImportError("x"), "c": "y"}, {}, None])
def test_modulo_ilegivel_ou_pacote_sem_modulos_nunca_da_ok(monkeypatch, tmp_path, capsys, modulos):
    _pacote_falso(monkeypatch, modulos)
    monkeypatch.setattr(ve, "listar", lambda alvo: [])
    monkeypatch.setattr(ve.sys, "argv", ["x", str(tmp_path / "a.exe")])
    assert ve.main() == 2
    assert "OK:" not in capsys.readouterr().out


def test_pacote_lido_por_inteiro_da_ok_inclusive_com_namespace(monkeypatch, tmp_path):
    _pacote_falso(monkeypatch, {"a": "x", "ns": None})
    monkeypatch.setattr(ve, "listar", lambda alvo: [])
    monkeypatch.setattr(ve.sys, "argv", ["x", str(tmp_path / "a.exe")])
    assert ve.main() == 0


def test_jwt_que_nao_da_para_ler_e_acusado_sem_vazar():
    falso = b"eyJ" + b"a" * 12 + b".eyJ" + b"!".replace(b"!", b"_") * 13 + b"." + b"s" * 20
    achados = ve.varrer_conteudo("m", falso)
    assert achados == ["m: JWT que não consegui ler"]


def test_arquivo_de_texto_grande_tambem_e_lido(tmp_path):
    (tmp_path / "grande.js").write_bytes(b" " * (9 * 1024 * 1024) + b"GOCSPX-" + b"z" * 24)
    achados = [a for n, d in ve.conteudos_da_pasta(str(tmp_path)) for a in ve.varrer_conteudo(n, d)]
    assert achados == ["grande.js: segredo de cliente OAuth Google (GOCSPX-)"]


def test_pasta_que_nao_abre_derruba_a_varredura(tmp_path):
    with pytest.raises(OSError):
        list(ve.conteudos_da_pasta(str(tmp_path / "nao_existe")))
