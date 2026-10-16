import json
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from toxigarga_core.history import (
    FilaEnvio, HistoricoStore, Registro, converter_item_garga, ler_historico_garga, novo_registro,
)
from toxigarga_core.cofre import Cofre


@pytest.fixture
def cofre():
    return Cofre(Fernet.generate_key())


@pytest.fixture
def store(tmp_path, cofre):
    return HistoricoStore(tmp_path / "h.dat", cofre)


def test_registro_campos_e_utc():
    r = novo_registro("garga", "Smurf", admin_id=2512789, alvo="123", payload={"a": 1}, app_versao="1.0")
    d = r.para_dict()
    assert set(d) == {"id", "modulo", "tipo", "admin_id", "alvo", "payload", "criado_em", "app_versao", "enviado"}
    assert d["criado_em"].endswith("+00:00") and d["admin_id"] == "2512789" and d["enviado"] is False
    assert "enviado" not in r.para_linha_nuvem()
    assert Registro.de_dict(d) == r


def test_registro_valida_modulo_tipo_e_uuid():
    with pytest.raises(ValueError):
        Registro(modulo="outro", tipo="x")
    with pytest.raises(ValueError):
        Registro(modulo="toxi", tipo="")
    with pytest.raises(ValueError):
        Registro(modulo="toxi", tipo="x", id="nao-e-uuid")


def test_store_persiste_cifrado_e_reabre(tmp_path, cofre):
    p = tmp_path / "h.dat"
    s = HistoricoStore(p, cofre)
    r = s.adicionar(novo_registro("toxi", "Hack", alvo="9"))
    assert b"Hack" not in p.read_bytes()  # arquivo cifrado
    s2 = HistoricoStore(p, cofre)
    assert [x.id for x in s2.listar()] == [r.id] and len(s2) == 1
    assert not list(tmp_path.glob("*.tmp"))  # escrita atomica nao deixa residuo


def test_adicionar_idempotente_por_id(store):
    r = novo_registro("garga", "Smurf")
    store.adicionar(r)
    store.adicionar(r)
    assert len(store) == 1
    assert store.adicionar_varios([r, novo_registro("garga", "Principal")]) == 1


def test_filtros(store):
    store.adicionar(novo_registro("garga", "Smurf", admin_id="1"))
    store.adicionar(novo_registro("toxi", "Hack", admin_id="2"))
    assert len(store.listar(modulo="toxi")) == 1
    assert len(store.listar(tipo="Smurf", admin_id="1")) == 1
    assert store.listar(admin_id="9") == []


def test_falha_de_gravacao_desfaz_memoria(tmp_path, cofre, monkeypatch):
    s = HistoricoStore(tmp_path / "h.dat", cofre)
    s.adicionar(novo_registro("garga", "A"))
    monkeypatch.setattr(cofre, "salvar_arquivo", lambda *a, **k: False)
    with pytest.raises(OSError):
        s.adicionar(novo_registro("garga", "B"))
    assert len(s) == 1


def test_fila_envia_em_lotes_e_marca(store):
    for i in range(5):
        store.adicionar(novo_registro("garga", f"t{i}"))
    lotes = []
    fila = FilaEnvio(store, lambda linhas: lotes.append(linhas), tamanho_lote=2)
    assert fila.processar() == (5, 0)
    assert [len(l) for l in lotes] == [2, 2, 1] and store.pendentes() == []
    assert fila.processar() == (0, 0)


def test_fila_mantem_pendentes_quando_envio_falha(store):
    for i in range(3):
        store.adicionar(novo_registro("toxi", f"t{i}"))
    chamadas = []

    def enviar(linhas):
        chamadas.append(len(linhas))
        if len(chamadas) == 2:
            raise ConnectionError("sem internet")

    fila = FilaEnvio(store, enviar, tamanho_lote=1)
    assert fila.processar() == (1, 2)  # nao levanta
    assert len(store.pendentes()) == 2
    assert fila.processar() == (2, 0)


def test_pendentes_sobrevivem_a_reinicio(tmp_path, cofre):
    p = tmp_path / "h.dat"
    s = HistoricoStore(p, cofre)
    a = s.adicionar(novo_registro("garga", "A"))
    s.adicionar(novo_registro("garga", "B"))
    s.marcar_enviados([a.id])
    assert [r.tipo for r in HistoricoStore(p, cofre).pendentes()] == ["B"]


def test_legado_garga_somente_leitura(tmp_path, cofre):
    f = tmp_path / "garga_history.json"
    itens = [{"id": "2512789", "tipo": "Smurf", "status": "Banida", "data": "15/10/2026 18:08:00"},
             {"id": "77", "tipo": "Principal", "status": "Punida", "data": "texto invalido"}]
    f.write_bytes(cofre.cifrar_json(itens))
    antes = f.read_bytes()
    regs = ler_historico_garga(f, cofre, admin_id="9", app_versao="v")
    assert [r.alvo for r in regs] == ["2512789", "77"]
    assert regs[0].tipo == "Smurf" and regs[0].payload["status"] == "Banida" and regs[0].admin_id == "9"
    assert f.read_bytes() == antes and [p.name for p in tmp_path.iterdir()] == ["garga_history.json"]
    # ids deterministicos: importar de novo nao duplica
    assert [r.id for r in regs] == [r.id for r in ler_historico_garga(f, cofre, "9", "v")]
    assert converter_item_garga(itens[0]).id == regs[0].id


def test_legado_chave_errada_nao_cria_backup_nem_altera(tmp_path, cofre):
    f = tmp_path / "garga_history.json"
    f.write_bytes(Cofre(Fernet.generate_key()).cifrar_json([{"id": "1"}]))
    antes = f.read_bytes()
    assert ler_historico_garga(f, cofre) == []
    assert f.read_bytes() == antes and [p.name for p in tmp_path.iterdir()] == ["garga_history.json"]


def test_legado_em_claro_e_arquivo_inexistente(tmp_path, cofre):
    f = tmp_path / "garga_history.json"
    f.write_text(json.dumps([{"id": "5", "tipo": "Smurf", "status": "Banida", "data": "01/01/2026 10:00:00"}]))
    assert len(ler_historico_garga(f, cofre)) == 1
    assert ler_historico_garga(tmp_path / "nada.json", cofre) == []


def test_migration_sql_existe_e_tem_rls_sem_credenciais():
    sql = (Path(__file__).parents[2] / "docs" / "core" / "migrations" / "0001_historico.sql").read_text(encoding="utf-8")
    baixo = sql.lower()
    assert "enable row level security" in baixo
    assert "create policy historico_insert_anon" in baixo and "create policy historico_select_anon" in baixo
    assert "for update" not in baixo and "for delete" not in baixo
    assert "eyj" not in baixo and "supabase.co" not in baixo
