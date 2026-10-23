import json
import logging
import threading
import time

import pytest
from cryptography.fernet import Fernet

from toxigarga_core.cofre import Cofre
from toxigarga_core.history import (
    EnvioEmSegundoPlano, EnviadorSupabase, ErroPermanente, ErroTemporario, FilaEnvio,
    HistoricoStore, ajustar_limites, novo_registro,
)

CHAVE_FALSA = "chave-publica-falsa-para-teste"
URL = "https://exemplo.supabase.co"


class Transporte:
    """Transporte falso: roteiro de respostas por chamada; registra o que recebeu."""

    def __init__(self, *roteiro, padrao=(201, "")):
        self.roteiro = list(roteiro)
        self.padrao = padrao
        self.chamadas = []

    def __call__(self, metodo, url, cab, corpo, timeout):
        self.chamadas.append({"metodo": metodo, "url": url, "cab": dict(cab),
                              "corpo": json.loads(corpo) if corpo else None, "timeout": timeout})
        r = self.roteiro.pop(0) if self.roteiro else self.padrao
        if isinstance(r, Exception):
            raise r
        return r


def enviador(t, **kw):
    kw.setdefault("dormir", lambda s: None)
    kw.setdefault("aleatorio", lambda: 0.5)
    return EnviadorSupabase(URL, CHAVE_FALSA, transporte=t, **kw)


def linha(**kw):
    return novo_registro("garga", "Smurf", alvo="1", **kw).para_linha_nuvem()


def test_requisicao_correta():
    t = Transporte()
    l1, l2 = linha(), linha()
    assert enviador(t)([l1, l2]) == [l1["id"], l2["id"]]
    c = t.chamadas[0]
    assert c["metodo"] == "POST" and c["url"] == f"{URL}/rest/v1/historico?on_conflict=id"
    assert c["cab"]["apikey"] == CHAVE_FALSA and c["cab"]["Authorization"] == f"Bearer {CHAVE_FALSA}"
    assert "return=minimal" in c["cab"]["Prefer"] and "ignore-duplicates" in c["cab"]["Prefer"]
    assert [x["id"] for x in c["corpo"]] == [l1["id"], l2["id"]] and "enviado" not in c["corpo"][0]
    assert all(c["metodo"] == "POST" for c in t.chamadas)  # nunca SELECT/GET


def test_409_de_registro_unico_e_sucesso():
    l = linha()
    assert enviador(Transporte((409, "duplicate key")))([l]) == [l["id"]]


def test_409_em_lote_reenvia_individualmente_sem_perder_novos():
    a, b = linha(), linha()
    t = Transporte((409, ""), (201, ""), (409, ""))  # lote duplicado; a novo; b ja existia
    assert enviador(t)([a, b]) == [a["id"], b["id"]]
    assert len(t.chamadas) == 3 and len(t.chamadas[1]["corpo"]) == 1


def test_400_isola_o_registro_ruim():
    a, b = linha(), linha()
    t = Transporte((400, ""), (201, ""), (400, ""))
    assert enviador(t)([a, b]) == [a["id"]]


def test_retry_com_backoff_em_5xx_e_rede():
    esperas = []
    t = Transporte(ErroTemporario("rede"), (503, ""), (201, ""))
    l = linha()
    assert enviador(t, dormir=esperas.append)([l]) == [l["id"]]
    assert len(t.chamadas) == 3 and esperas == [1.0, 2.0]  # base 1, dobra, jitter 0.5+0.5=1


def test_esgota_tentativas_levanta_temporario():
    t = Transporte(padrao=(500, ""))
    with pytest.raises(ErroTemporario):
        enviador(t, tentativas=3)([linha()])
    assert len(t.chamadas) == 3


@pytest.mark.parametrize("status", [401, 403, 404])
def test_credencial_recusada_e_permanente_sem_retry(status):
    t = Transporte(padrao=(status, "new row violates row-level security policy"))
    with pytest.raises(ErroPermanente):
        enviador(t)([linha()])
    assert len(t.chamadas) == 1


def test_chave_nao_vaza_em_repr_erro_ou_log(caplog):
    e = enviador(Transporte(padrao=(401, "x")))
    assert CHAVE_FALSA not in repr(e)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(ErroPermanente) as info:
            e([linha()])
    assert CHAVE_FALSA not in str(info.value) and CHAVE_FALSA not in caplog.text


def test_url_e_chave_validadas():
    with pytest.raises(ValueError):
        EnviadorSupabase("http://exemplo.com", "k")
    with pytest.raises(ValueError):
        EnviadorSupabase(URL, "")
    EnviadorSupabase("http://localhost:54321", "k")


def test_ajustar_limites_da_migration():
    l = linha()
    l.update(tipo="t" * 200, alvo="a" * 500, admin_id="9" * 100, app_versao="v" * 90,
             payload={"x": "y" * 30000})
    r = ajustar_limites(l)
    assert len(r["tipo"]) == 80 and len(r["alvo"]) == 200 and len(r["admin_id"]) == 40
    assert len(r["app_versao"]) == 40 and r["payload"] == {"truncado": True}
    assert ajustar_limites(linha(payload={"ok": 1}))["payload"] == {"ok": 1}


# -- integracao com a fila local ------------------------------------------------
@pytest.fixture
def store(tmp_path):
    return HistoricoStore(tmp_path / "h.dat", Cofre(Fernet.generate_key()))


def test_fila_offline_mantem_pendente_e_depois_envia(store):
    for i in range(3):
        store.adicionar(novo_registro("garga", f"t{i}"))
    t = Transporte(padrao=(503, ""))
    fila = FilaEnvio(store, enviador(t, tentativas=2), tamanho_lote=10)
    assert fila.processar() == (0, 3) and len(store.pendentes()) == 3
    t.padrao = (201, "")
    assert fila.processar() == (3, 0) and store.pendentes() == []


def test_fila_aceitacao_parcial_marca_so_os_aceitos(store):
    a = store.adicionar(novo_registro("garga", "A"))
    b = store.adicionar(novo_registro("garga", "B"))
    t = Transporte((400, ""), (201, ""), (400, ""))
    fila = FilaEnvio(store, enviador(t), tamanho_lote=10)
    assert fila.processar() == (1, 1)
    assert [r.id for r in store.pendentes()] == [b.id] and a.id not in [r.id for r in store.pendentes()]


def test_fila_permanente_nao_levanta_e_mantem(store):
    store.adicionar(novo_registro("toxi", "X"))
    fila = FilaEnvio(store, enviador(Transporte(padrao=(401, ""))))
    assert fila.processar() == (0, 1)


def _esperar(cond, limite=3.0):
    fim = time.time() + limite
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_segundo_plano_envia_sem_bloquear_e_recupera_apos_falha(store):
    store.adicionar(novo_registro("garga", "A"))
    t = Transporte((503, ""), padrao=(201, ""))
    fila = FilaEnvio(store, enviador(t, tentativas=1))
    bg = EnvioEmSegundoPlano(fila, espera_ociosa=0.05, backoff_min=0.02, backoff_max=0.05)
    inicio = time.time()
    bg.iniciar()
    assert time.time() - inicio < 0.5  # iniciar nao bloqueia
    try:
        assert _esperar(lambda: store.pendentes() == [])  # 1a falha, 2a envia
        assert len(t.chamadas) >= 2
        store.adicionar(novo_registro("garga", "B"))
        bg.acordar()
        assert _esperar(lambda: store.pendentes() == [])
    finally:
        bg.parar()
    assert not bg._thread.is_alive()


def test_segundo_plano_iniciar_duas_vezes_usa_uma_thread(store):
    bg = EnvioEmSegundoPlano(FilaEnvio(store, enviador(Transporte())), espera_ociosa=0.05)
    bg.iniciar()
    t1 = bg._thread
    bg.iniciar()
    try:
        assert bg._thread is t1
    finally:
        bg.parar()


# ---------------------------------------------------------------- modo RPC (código único da equipe + admin GCID/nome)
CODIGO_FALSO = "tg_" + "cd" * 20


def enviador_rpc(t, **kw):
    kw.setdefault("dormir", lambda s: None)
    kw.setdefault("aleatorio", lambda: 0.5)
    return EnviadorSupabase(URL, CHAVE_FALSA, transporte=t, codigo=CODIGO_FALSO,
                            admin_gcid="1234567", admin_nome="Ana", **kw)


def _ok():
    return (200, json.dumps({"ok": True, "recebidos": 1}))


def test_rpc_envia_codigo_no_corpo_e_nao_na_url():
    t = Transporte(padrao=_ok())
    l = linha()
    assert enviador_rpc(t)([l]) == [l["id"]]
    c = t.chamadas[0]
    assert c["url"] == f"{URL}/rest/v1/rpc/registrar_eventos" and CODIGO_FALSO not in c["url"]
    assert c["corpo"]["p_codigo"] == CODIGO_FALSO and c["corpo"]["p_eventos"][0]["id"] == l["id"]
    assert (c["corpo"]["p_gcid"], c["corpo"]["p_nome"]) == ("1234567", "Ana")      # admin vai junto; sem PC/dispositivo
    assert "dispositivo" not in json.dumps(c["corpo"]).lower()
    assert CODIGO_FALSO not in repr(enviador_rpc(t))


def test_rpc_acesso_negado_e_permanente_sem_vazar_codigo():
    t = Transporte(padrao=(200, json.dumps({"ok": False, "erro": "acesso_negado"})))
    with pytest.raises(ErroPermanente) as e:
        enviador_rpc(t)([linha()])
    assert CODIGO_FALSO not in str(e.value) and len(t.chamadas) == 1


def test_rpc_limite_excedido_tenta_de_novo_e_depois_vira_temporario():
    limite = (200, json.dumps({"ok": False, "erro": "limite_excedido"}))
    t = Transporte(limite, _ok())
    l = linha()
    assert enviador_rpc(t)([l]) == [l["id"]] and len(t.chamadas) == 2
    t2 = Transporte(padrao=limite)
    with pytest.raises(ErroTemporario):
        enviador_rpc(t2, tentativas=2)([linha()])


def test_rpc_formato_invalido_isola_o_registro_ruim():
    ruim = (200, json.dumps({"ok": False, "erro": "formato_invalido"}))
    a, b = linha(), linha()
    t = Transporte(ruim, ruim, _ok())  # lote recusado; a recusado; b aceito
    assert enviador_rpc(t)([a, b]) == [b["id"]]
