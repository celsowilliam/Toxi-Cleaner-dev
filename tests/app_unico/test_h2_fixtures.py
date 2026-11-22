"""H2: toda fixture que entra no repositório passa pela checagem de dado real (e-mail, IP, Steam64, UUID, número de report, token).

Varre as pastas de amostras (tests/fixtures, tests/garga/dados, tests/toxi/fixtures_rp e qualquer `fixtures`/`dados`/`amostras`
dentro de tests/app_unico). Pasta NOVA de fixture dentro de `tests/` também entra: o teste `test_toda_pasta_de_fixture_esta_coberta`
reprova se aparecer uma pasta de amostras que a varredura não enxerga.
"""
import os
import re

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TESTS = os.path.join(RAIZ, "tests")
EXTENSOES = (".html", ".htm", ".json", ".txt", ".csv", ".js", ".md", ".xml")
NOMES_DE_PASTA = {"fixtures", "fixtures_rp", "dados", "amostras", "gc_real"}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_STEAM64 = re.compile(r"(?<!\d)7656119\d{10}(?!\d)")
_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_REPORT = re.compile(r"(?i)report[^0-9\n]{0,30}(\d{4,})")
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}")
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_COOKIE = re.compile(r"(?i)(?:set-)?cookie\s*:\s*\S+|\b(?:sessionid|PHPSESSID|connect\.sid)\s*[=:]\s*[\"']?[A-Za-z0-9%._-]{8,}")
_TOKEN_VALOR = re.compile(r"(?i)\b(?:csrf[-_]?token|authenticity_token|api[-_]?key|access[-_]?token|refresh[-_]?token)\b"
                          r"[\"']?\s*(?:value\s*=\s*|[:=])\s*[\"']?([A-Za-z0-9+/_=.-]{12,})")
_INPUT_COM_VALOR = re.compile(r"(?is)<input[^>]*\btype\s*=\s*[\"']?(?:hidden|password)[\"']?[^>]*\bvalue\s*=\s*[\"']([^\"']{12,})[\"']")

_FALSO_STEAM = re.compile(r"^(76561198000000\d{3}|76561190000000\d{3})$")
_FALSO_UUID = re.compile(r"^0{8}-")
_FALSO_REPORT = re.compile(r"^(9000|9100|5000|3000)\d{3}$")
# faixas reservadas para DOCUMENTAÇÃO (RFC 5737): nenhuma é IP de pessoa. A regra do Cyber cita 203.0.113.x; as outras duas já eram usadas
# nas amostras feitas à mão do Garga (192.0.2.x).
_IP_DOC = ("203.0.113.", "192.0.2.", "198.51.100.")
# valor de campo oculto que é só um caminho (admins/membros/view) não é token
_CAMINHO = re.compile(r"^[a-z_]+(?:/[a-z_]+)+$")


def achados_de_dado_real(texto: str):
    """Lista de (tipo, prefixo) do que parece dado real. Vazio = a amostra pode entrar. Nunca devolve o valor inteiro."""
    achados = []
    for x in _EMAIL.findall(texto):
        dominio = x.rsplit("@", 1)[1].lower()
        if not (dominio == "exemplo.test" or dominio.endswith(".exemplo.test")):
            achados.append(("e-mail fora de exemplo.test", x[:2] + "…"))
    for x in _IPV4.findall(texto):
        if all(int(p) <= 255 for p in x.split(".")) and not x.startswith(_IP_DOC + ("0.", "127.", "255.")):
            achados.append(("IP fora das faixas de documentação", x[:3] + "…"))
    for x in _STEAM64.findall(texto):
        if not _FALSO_STEAM.match(x):
            achados.append(("Steam64 fora do falso", x[:7] + "…"))
    for x in _UUID.findall(texto):
        if not _FALSO_UUID.match(x):
            achados.append(("UUID fora do padrão 0000…", x[:4] + "…"))
    for x in _REPORT.findall(texto):
        if not _FALSO_REPORT.match(x):
            achados.append(("número de report real", x[:2] + "…"))
    for rotulo, padrao in (("Bearer", _BEARER), ("JWT", _JWT), ("cookie", _COOKIE)):
        if padrao.search(texto):
            achados.append((rotulo, "…"))
    for x in _TOKEN_VALOR.findall(texto) + [v for v in _INPUT_COM_VALOR.findall(texto) if not _CAMINHO.match(v)]:
        achados.append(("token ou valor de campo oculto", x[:3] + "…"))
    return achados


def _pastas_de_fixture():
    achadas = []
    for dirpath, dirnames, _ in os.walk(TESTS):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "node_modules")]
        if os.path.basename(dirpath) in NOMES_DE_PASTA:
            achadas.append(dirpath)
            dirnames[:] = []
    return achadas


def _arquivos():
    saida = []
    for pasta in _pastas_de_fixture():
        for dirpath, _, nomes in os.walk(pasta):
            saida += [os.path.join(dirpath, n) for n in nomes if n.lower().endswith(EXTENSOES)]
    return sorted(saida)


def _ler(caminho):
    with open(caminho, encoding="utf-8", errors="replace") as f:
        return f.read()


def test_ha_fixtures_para_checar():
    assert len(_arquivos()) >= 20, "a varredura não achou as amostras: o caminho mudou?"


@pytest.mark.parametrize("caminho", _arquivos(), ids=lambda c: os.path.relpath(c, TESTS).replace(os.sep, "/"))
def test_h2_fixture_sem_dado_real(caminho):
    assert achados_de_dado_real(_ler(caminho)) == []


def test_toda_pasta_de_fixture_esta_coberta():
    """Uma pasta de amostras com outro nome escaparia da varredura: aqui, qualquer pasta de `tests/` com .html/.json de GC/EMAC
    fora das conhecidas é reprovada até alguém acrescentar o nome em NOMES_DE_PASTA (e passar pela checagem)."""
    cobertas = {os.path.realpath(p) for p in _pastas_de_fixture()}
    suspeitas = []
    for dirpath, dirnames, nomes in os.walk(TESTS):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "node_modules")]
        if any(os.path.realpath(dirpath).startswith(c) for c in cobertas):
            continue
        if any(n.lower().endswith((".html", ".htm")) for n in nomes):
            suspeitas.append(os.path.relpath(dirpath, TESTS))
    assert suspeitas == [], f"pasta de HTML fora da checagem H2: {suspeitas}"


# ---------------------------------------------------------------------------- a checagem não pode ser cega
@pytest.mark.parametrize("sujo, tipo", [
    ("contato maria@gmail.com", "e-mail"),
    ("origem 191.32.10.5", "IP"),
    ("perfil 76561198123456789", "Steam64"),
    ("id 123e4567-e89b-12d3-a456-426614174000", "UUID"),
    ("ANALISANDO REPORT ID 186184", "report"),
    ("Authorization: Bearer abcdefgh12345678", "Bearer"),
    ("token eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0NTY3", "JWT"),
    ("Set-Cookie: sessao=abc123def456", "cookie"),
    ('<input type="hidden" name="x" value="aB3dE5gH7jK9mN1p">', "campo oculto"),
    ("csrf_token: 'Zm9vYmFyYmF6cXV4MTIzNDU2'", "token"),
])
def test_h2_planta_dado_real_e_a_checagem_reprova(sujo, tipo):
    assert achados_de_dado_real(sujo), f"a checagem não pegou {tipo}"


@pytest.mark.parametrize("limpo", [
    "contato fulano@exemplo.test e x@demos.exemplo.test",
    "origem 203.0.113.7 e 127.0.0.1",
    "perfil 76561198000000001",
    "id 00000000-0000-0000-0000-000000000001",
    "REPORT ID 9000500 e 3000074",
    "origem 192.0.2.10 e 198.51.100.4",
    '<input type="hidden" name="acao" value="admins/membros/view">',
])
def test_h2_dado_falso_passa(limpo):
    assert achados_de_dado_real(limpo) == []


def test_h2_arquivo_novo_com_dado_real_reprova_a_varredura(tmp_path, monkeypatch):
    """Ponta a ponta: uma amostra nova com e-mail real, jogada numa pasta `fixtures`, tem de reprovar o teste por arquivo."""
    nova = tmp_path / "tests" / "fixtures"
    nova.mkdir(parents=True)
    (nova / "nova.html").write_text("<p>joao@empresa.com.br</p>", encoding="utf-8")
    monkeypatch.setitem(globals(), "TESTS", str(tmp_path / "tests"))
    arquivos = _arquivos()
    assert [os.path.basename(a) for a in arquivos] == ["nova.html"]
    assert achados_de_dado_real(_ler(arquivos[0]))
