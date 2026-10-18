"""Testes do atualizador. Sem rede real: arquivos temporários e servidor HTTP em 127.0.0.1."""
import base64
import hashlib
import http.server
import json
import threading
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from toxigarga_core.updater import (
    Atualizador as _AtualizadorReal, ErroAssinatura, ErroFonte, ErroIntegridade, ErroManifesto, FonteArquivo,
    FonteHttp, Manifesto, aplicar_pendente as _aplicar_real, e_mais_nova, e_protegido, limpar_antigo,
    parse_versao,
)



def Atualizador(*a, **k):
    """Fluxos sem assinatura: desliga a exigência (o padrão real é exigir)."""
    if "chave_publica" not in k and "exigir_assinatura" not in k:
        k["exigir_assinatura"] = False
    return _AtualizadorReal(*a, **k)


def aplicar_pendente(exe, **k):
    k.setdefault("exigir_assinatura", False)
    return _aplicar_real(exe, **k)


CONTEUDO_NOVO = b"EXE-NOVO-v2" * 5000
CONTEUDO_ANTIGO = b"EXE-ANTIGO-v1"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def manifesto_dict(versao="2.0", conteudo=CONTEUDO_NOVO, **extra):
    d = {"versao": versao, "url": "app_novo.exe", "sha256": sha(conteudo),
         "tamanho": len(conteudo), "notas": ["correções"]}
    d.update(extra)
    return d


def assinar(d: dict, privada: Ed25519PrivateKey) -> dict:
    m = Manifesto.de_dict(d)
    return {**d, "assinatura": base64.b64encode(privada.sign(m.dados_assinados())).decode()}


@pytest.fixture
def pasta_canal(tmp_path):
    canal = tmp_path / "canal"
    canal.mkdir()
    (canal / "app_novo.exe").write_bytes(CONTEUDO_NOVO)
    return canal


@pytest.fixture
def instalacao(tmp_path):
    """Pasta do app com o exe antigo e arquivos do usuário que não podem mudar."""
    app = tmp_path / "app"
    app.mkdir()
    exe = app / "ToxiCleaner.exe"
    exe.write_bytes(CONTEUDO_ANTIGO)
    protegidos = {
        ".env": b"GEMINI_API_KEY=segredo-de-teste",
        "credenciais.py": b"X = 'segredo-de-teste'",
        "preferencias_user.json": b'{"nome": "Ana"}',
        "browser_profile/Cookies": b"cookie-de-teste",
        "browser_profile_drive/Cookies": b"cookie-de-teste",
        "logs/processed_reports.csv": b"a,b\n1,2\n",
        "resumos/resumo.txt": b"resumo",
    }
    for rel, dados in protegidos.items():
        alvo = app / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_bytes(dados)
    return exe, protegidos


def escrever_manifesto(canal: Path, d: dict) -> Path:
    caminho = canal / "manifesto.json"
    caminho.write_text(json.dumps(d), encoding="utf-8")
    return caminho


# ---------------------------------------------------------------- versão numérica
def test_versao_numerica_nao_lexicografica():
    assert e_mais_nova("1.10", "1.9")
    assert not e_mais_nova("1.9", "1.10")
    assert e_mais_nova("2.0.1", "2.0")
    assert not e_mais_nova("2.0", "2.0.0")  # iguais
    assert not e_mais_nova("1.5", "1.5")
    assert parse_versao("v1.10.2") == (1, 10, 2)
    for ruim in ("", "abc", "1..2", "1.2-beta"):
        with pytest.raises(ValueError):
            parse_versao(ruim)


def test_manifesto_invalido_e_recusado():
    with pytest.raises(ErroManifesto):
        Manifesto.de_dict({"versao": "1.0"})
    with pytest.raises(ErroManifesto):
        Manifesto.de_dict(manifesto_dict(sha256="zz"))
    with pytest.raises(ErroManifesto):
        Manifesto.de_dict(manifesto_dict(tamanho=0))
    with pytest.raises(ErroManifesto):
        Manifesto.de_bytes(b"{nao e json")


def test_sem_versao_nova_nao_emite_nem_baixa(pasta_canal, instalacao):
    exe, _ = instalacao
    eventos = []
    escrever_manifesto(pasta_canal, manifesto_dict("1.9"))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.10", exe, emitir=eventos.append)
    assert up.verificar() is None
    assert eventos == []
    assert up.atualizar() is None
    assert not exe.with_name(exe.name + ".novo").exists()


# ---------------------------------------------------------------- fluxo feliz
def test_fluxo_completo_emite_evento_baixa_e_aplica(pasta_canal, instalacao):
    exe, _ = instalacao
    eventos = []
    escrever_manifesto(pasta_canal, manifesto_dict("1.10"))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.9", exe, emitir=eventos.append)
    novo = up.atualizar()

    assert [e.tipo for e in eventos] == ["update_disponivel"]
    assert eventos[0].payload["versao"] == "1.10" and eventos[0].payload["versao_atual"] == "1.9"
    assert novo == exe.with_name("ToxiCleaner.exe.novo")
    assert novo.read_bytes() == CONTEUDO_NOVO
    assert exe.read_bytes() == CONTEUDO_ANTIGO  # ainda intacto até a próxima inicialização
    assert not list(exe.parent.glob(".baixando-*"))

    assert aplicar_pendente(exe) == "1.10"
    assert exe.read_bytes() == CONTEUDO_NOVO
    assert exe.with_name("ToxiCleaner.exe.antigo").read_bytes() == CONTEUDO_ANTIGO
    assert not novo.exists()
    assert limpar_antigo(exe) is True
    assert aplicar_pendente(exe) is None  # nada pendente


# ---------------------------------------------------------------- integridade
def test_hash_errado_recusa_e_app_antigo_intacto(pasta_canal, instalacao):
    exe, _ = instalacao
    escrever_manifesto(pasta_canal, manifesto_dict("2.0", sha256="0" * 64))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe)
    with pytest.raises(ErroIntegridade, match="SHA-256"):
        up.atualizar()
    assert exe.read_bytes() == CONTEUDO_ANTIGO
    nomes = [p.name for p in exe.parent.iterdir()]
    assert not any(n.startswith(".baixando-") or n.endswith((".novo", ".novo.json")) for n in nomes)


def test_download_truncado_arquivo_recusa(pasta_canal, instalacao):
    exe, _ = instalacao
    (pasta_canal / "app_novo.exe").write_bytes(CONTEUDO_NOVO[:1000])  # menor que o declarado
    escrever_manifesto(pasta_canal, manifesto_dict("2.0"))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe)
    with pytest.raises(ErroIntegridade, match="truncado"):
        up.atualizar()
    assert exe.read_bytes() == CONTEUDO_ANTIGO
    assert not exe.with_name("ToxiCleaner.exe.novo").exists()
    assert not list(exe.parent.glob(".baixando-*"))


def test_artefato_maior_que_declarado_recusa(pasta_canal, instalacao):
    exe, _ = instalacao
    (pasta_canal / "app_novo.exe").write_bytes(CONTEUDO_NOVO + b"lixo")
    escrever_manifesto(pasta_canal, manifesto_dict("2.0"))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe)
    with pytest.raises(ErroIntegridade, match="maior"):
        up.atualizar()
    assert exe.read_bytes() == CONTEUDO_ANTIGO


def test_pendencia_adulterada_nao_e_aplicada(pasta_canal, instalacao):
    exe, _ = instalacao
    escrever_manifesto(pasta_canal, manifesto_dict("2.0"))
    novo = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe).atualizar()
    novo.write_bytes(b"adulterado" * 10)  # alguém troca o .novo depois da validação
    assert aplicar_pendente(exe) is None
    assert exe.read_bytes() == CONTEUDO_ANTIGO
    assert not novo.exists()


def test_fonte_arquivo_nao_sai_da_pasta(pasta_canal, instalacao):
    exe, _ = instalacao
    fora = pasta_canal.parent / "fora.exe"
    fora.write_bytes(CONTEUDO_NOVO)
    escrever_manifesto(pasta_canal, manifesto_dict("2.0", url="../fora.exe"))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe)
    with pytest.raises(ErroFonte):
        up.atualizar()
    assert exe.read_bytes() == CONTEUDO_ANTIGO


# ---------------------------------------------------------------- assinatura
def test_assinatura_valida_aceita(pasta_canal, instalacao):
    exe, _ = instalacao
    privada = Ed25519PrivateKey.generate()  # gerada no teste; nada fixo no repo
    publica = privada.public_key()
    escrever_manifesto(pasta_canal, assinar(manifesto_dict("2.0"), privada))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe, chave_publica=publica)
    assert up.atualizar().read_bytes() == CONTEUDO_NOVO


def test_chave_publica_em_hex_e_base64():
    from cryptography.hazmat.primitives import serialization
    privada = Ed25519PrivateKey.generate()
    bruto = privada.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    m = Manifesto.de_dict(assinar(manifesto_dict(), privada))
    from toxigarga_core.updater import verificar_manifesto
    verificar_manifesto(m, bruto.hex())
    verificar_manifesto(m, base64.b64encode(bruto).decode())
    verificar_manifesto(m, bruto)


def test_assinatura_invalida_recusa(pasta_canal, instalacao):
    exe, _ = instalacao
    privada, outra = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    escrever_manifesto(pasta_canal, assinar(manifesto_dict("2.0"), outra))  # chave errada
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe,
                     chave_publica=privada.public_key())
    with pytest.raises(ErroAssinatura):
        up.atualizar()
    assert exe.read_bytes() == CONTEUDO_ANTIGO
    assert not exe.with_name("ToxiCleaner.exe.novo").exists()


def test_manifesto_alterado_depois_de_assinado_recusa(pasta_canal, instalacao):
    exe, _ = instalacao
    privada = Ed25519PrivateKey.generate()
    d = assinar(manifesto_dict("2.0"), privada)
    d["sha256"] = sha(b"outro binario")  # atacante troca o hash mantendo a assinatura
    escrever_manifesto(pasta_canal, d)
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe,
                     chave_publica=privada.public_key())
    with pytest.raises(ErroAssinatura):
        up.verificar()


def test_manifesto_sem_assinatura_com_chave_configurada_recusa(pasta_canal, instalacao):
    exe, _ = instalacao
    escrever_manifesto(pasta_canal, manifesto_dict("2.0"))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe,
                     chave_publica=Ed25519PrivateKey.generate().public_key())
    with pytest.raises(ErroAssinatura):
        up.verificar()


def test_exigir_assinatura_sem_chave_recusa(pasta_canal, instalacao):
    exe, _ = instalacao
    escrever_manifesto(pasta_canal, manifesto_dict("2.0"))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe, exigir_assinatura=True)
    with pytest.raises(ErroAssinatura):
        up.verificar()


# ---------------------------------------------------------------- arquivos protegidos
def _instantaneo(pasta: Path) -> dict:
    return {str(p.relative_to(pasta)): p.read_bytes() for p in pasta.rglob("*") if p.is_file()}


def test_arquivos_protegidos_ficam_intactos_no_fluxo_completo(pasta_canal, instalacao):
    exe, protegidos = instalacao
    antes = _instantaneo(exe.parent)
    escrever_manifesto(pasta_canal, manifesto_dict("2.0"))
    Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe).atualizar()
    aplicar_pendente(exe)
    limpar_antigo(exe)
    depois = _instantaneo(exe.parent)
    for rel, dados in protegidos.items():
        assert depois[str(Path(rel))] == dados
    # só o exe mudou; nenhum arquivo novo sobrou além dele
    assert {k for k in depois if k not in antes} == set()
    assert depois["ToxiCleaner.exe"] == CONTEUDO_NOVO


def test_atualizador_recusa_gravar_sobre_arquivo_protegido(pasta_canal, tmp_path):
    from toxigarga_core.updater import ErroAtualizacao
    segredo = tmp_path / ".env"
    segredo.write_bytes(b"segredo")
    escrever_manifesto(pasta_canal, manifesto_dict("2.0"))
    up = Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", segredo)
    with pytest.raises(ErroAtualizacao):  # destino seria .env.novo, nome protegido
        up.atualizar()
    assert segredo.read_bytes() == b"segredo"
    assert not (tmp_path / ".env.novo").exists()
    with pytest.raises(ErroAtualizacao):
        aplicar_pendente(tmp_path / ".env")
    assert e_protegido(".env.local") and e_protegido("browser_profile_drive/x")
    assert not e_protegido("ToxiCleaner.exe")


# ---------------------------------------------------------------- HTTP local
class _Handler(http.server.BaseHTTPRequestHandler):
    manifesto = b""
    artefato = b""
    truncar = False

    def log_message(self, *a):  # silencioso
        pass

    def do_GET(self):
        if self.path.endswith("manifesto.json"):
            corpo = self.manifesto
            declarado = len(corpo)
        else:
            corpo = self.artefato
            declarado = len(corpo)
            if self.truncar:
                corpo = corpo[: len(corpo) // 2]  # promete tudo, entrega metade e fecha
        self.send_response(200)
        self.send_header("Content-Length", str(declarado))
        self.end_headers()
        self.wfile.write(corpo)


@pytest.fixture
def servidor():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def test_fonte_http_local_fluxo_completo(servidor, instalacao):
    srv, base = servidor
    exe, _ = instalacao
    _Handler.manifesto = json.dumps(manifesto_dict("3.0")).encode()
    _Handler.artefato, _Handler.truncar = CONTEUDO_NOVO, False
    up = Atualizador(FonteHttp(base + "/manifesto.json"), "2.0", exe)
    assert up.atualizar().read_bytes() == CONTEUDO_NOVO


def test_fonte_http_download_truncado_recusa(servidor, instalacao):
    srv, base = servidor
    exe, _ = instalacao
    _Handler.manifesto = json.dumps(manifesto_dict("3.0")).encode()
    _Handler.artefato, _Handler.truncar = CONTEUDO_NOVO, True
    up = Atualizador(FonteHttp(base + "/manifesto.json"), "2.0", exe)
    with pytest.raises((ErroFonte, ErroIntegridade)):
        up.atualizar()
    assert exe.read_bytes() == CONTEUDO_ANTIGO
    assert not exe.with_name("ToxiCleaner.exe.novo").exists()
    assert not list(exe.parent.glob(".baixando-*"))


def test_fonte_http_recusa_http_nao_local():
    with pytest.raises(ErroFonte):
        FonteHttp("http://exemplo.invalid/manifesto.json")
    FonteHttp("https://exemplo.invalid/manifesto.json")  # https é aceito (sem acessar a rede)


# ---------------------------------------------------------------- T9: padrão seguro
def test_padrao_exige_assinatura(pasta_canal, instalacao):
    exe, _ = instalacao
    escrever_manifesto(pasta_canal, manifesto_dict("2.0"))
    up = _AtualizadorReal(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe)
    with pytest.raises(ErroAssinatura):
        up.verificar()
    assert not exe.with_name(exe.name + ".novo").exists()


def test_aplicar_revalida_assinatura_do_meta(pasta_canal, instalacao):
    exe, _ = instalacao
    privada = Ed25519PrivateKey.generate()
    escrever_manifesto(pasta_canal, assinar(manifesto_dict("2.0"), privada))
    up = _AtualizadorReal(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe,
                          chave_publica=privada.public_key())
    up.atualizar()
    assert _aplicar_real(exe, chave_publica=privada.public_key()) == "2.0"
    assert exe.read_bytes() == CONTEUDO_NOVO


def test_pendencia_forjada_sem_assinatura_e_descartada(pasta_canal, instalacao):
    """Atacante escreve .novo e .novo.json coerentes (sha/tamanho), mas não sabe assinar."""
    exe, _ = instalacao
    falso = b"EXE-MALICIOSO" * 100
    exe.with_name(exe.name + ".novo").write_bytes(falso)
    exe.with_name(exe.name + ".novo.json").write_text(json.dumps(
        {"versao": "9.9", "sha256": sha(falso), "tamanho": len(falso)}), encoding="utf-8")
    assert _aplicar_real(exe, chave_publica=Ed25519PrivateKey.generate().public_key()) is None
    assert exe.read_bytes() == CONTEUDO_ANTIGO
    assert not exe.with_name(exe.name + ".novo").exists()


def test_pendencia_com_manifesto_assinado_por_outra_chave_e_descartada(pasta_canal, instalacao):
    exe, _ = instalacao
    outra = Ed25519PrivateKey.generate()
    legitima = Ed25519PrivateKey.generate()
    escrever_manifesto(pasta_canal, assinar(manifesto_dict("2.0"), outra))
    _AtualizadorReal(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe,
                     chave_publica=outra.public_key()).atualizar()
    assert _aplicar_real(exe, chave_publica=legitima.public_key()) is None
    assert exe.read_bytes() == CONTEUDO_ANTIGO


def test_aplicar_sem_chave_e_exigindo_assinatura_descarta(pasta_canal, instalacao):
    exe, _ = instalacao
    escrever_manifesto(pasta_canal, manifesto_dict("2.0"))
    Atualizador(FonteArquivo(pasta_canal / "manifesto.json"), "1.0", exe).atualizar()
    assert _aplicar_real(exe) is None
    assert exe.read_bytes() == CONTEUDO_ANTIGO


def test_redirect_https_para_http_externo_e_recusado(monkeypatch):
    import urllib.request
    f = FonteHttp("https://exemplo.test/manifesto.json")
    h = None

    class Resp:  # captura o handler de redirecionamento montado em _abrir
        pass

    def fake_build_opener(*handlers):
        nonlocal h
        h = handlers[0]
        raise RuntimeError("parar aqui")

    monkeypatch.setattr(urllib.request, "build_opener", fake_build_opener)
    with pytest.raises(ErroFonte):
        f._abrir("https://exemplo.test/m.json")
    req = urllib.request.Request("https://exemplo.test/m.json")
    with pytest.raises(ErroFonte, match="não permitida"):
        h().redirect_request(req, None, 302, "Found", {}, "http://malvado.test/exe")
