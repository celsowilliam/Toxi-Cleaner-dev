import json

from toxigarga_core.config import Config

DEFAULTS = {"garga": {"sheet_id": "S1", "limite": 5, "ativo": False, "tabela": "t"},
            "toxi": {"modo": "auto"}}


def test_defaults_valem_sem_arquivo_nem_env(tmp_path):
    c = Config(DEFAULTS, env={}, pasta_dados=tmp_path)
    assert c.get("garga", "sheet_id") == "S1"
    assert c.modulo("toxi")["modo"] == "auto"
    assert c.get("garga", "nao_existe", "x") == "x"


def test_arquivo_sobrepoe_defaults_e_env_sobrepoe_arquivo(tmp_path):
    arq = tmp_path / "cfg.json"
    arq.write_text(json.dumps({"garga": {"sheet_id": "ARQ", "tabela": "arq"}}), encoding="utf-8")
    c = Config(DEFAULTS, arquivo=arq, env={"TOXIGARGA_GARGA__TABELA": "env"}, pasta_dados=tmp_path)
    assert c.get("garga", "sheet_id") == "ARQ"
    assert c.get("garga", "tabela") == "env"


def test_namespaces_isolados(tmp_path):
    c = Config({"garga": {"k": 1}, "toxi": {"k": 2}}, env={}, pasta_dados=tmp_path)
    assert c.get("garga", "k") == 1 and c.get("toxi", "k") == 2


def test_env_converte_tipo_do_default(tmp_path):
    env = {"TOXIGARGA_GARGA__LIMITE": "9", "TOXIGARGA_GARGA__ATIVO": "true"}
    c = Config(DEFAULTS, env=env, pasta_dados=tmp_path)
    assert c.get("garga", "limite") == 9 and c.get("garga", "ativo") is True


def test_alias_legado_sem_valor_no_codigo(tmp_path):
    c = Config({}, env={"SUPABASE_URL": "u"}, aliases={("garga", "supabase_url"): "SUPABASE_URL"},
               pasta_dados=tmp_path)
    assert c.get("garga", "supabase_url") == "u"


def test_leitor_de_preferencias_entra_na_camada_de_arquivo(tmp_path):
    c = Config(DEFAULTS, env={}, leitores={"garga": lambda: {"admin_id": "42"}}, pasta_dados=tmp_path)
    assert c.get("garga", "admin_id") == "42"


def test_leitor_que_falha_nao_derruba(tmp_path):
    def quebra():
        raise RuntimeError("x")
    c = Config(DEFAULTS, env={}, leitores={"garga": quebra}, pasta_dados=tmp_path)
    assert c.get("garga", "sheet_id") == "S1"


def test_arquivo_ausente_ou_invalido(tmp_path):
    ruim = tmp_path / "ruim.json"
    ruim.write_text("{nao e json", encoding="utf-8")
    assert Config(DEFAULTS, arquivo=ruim, env={}, pasta_dados=tmp_path).get("garga", "sheet_id") == "S1"
    assert Config(DEFAULTS, arquivo=tmp_path / "nao.json", env={}, pasta_dados=tmp_path).get("garga", "limite") == 5


def test_pastas_por_modulo_e_compatibilidade(tmp_path):
    antiga = tmp_path / "GargaIntelData"
    c = Config({}, env={}, pasta_dados=tmp_path / "comum", pastas_modulo={"garga": antiga})
    assert c.pasta_modulo("garga") == antiga and antiga.is_dir()
    assert c.pasta_modulo("toxi") == tmp_path / "comum" / "toxi"
    assert (tmp_path / "comum" / "toxi").is_dir()


def test_sem_estado_global_e_defaults_nao_vazam(tmp_path):
    a = Config(DEFAULTS, env={}, pasta_dados=tmp_path)
    b = Config(DEFAULTS, env={"TOXIGARGA_GARGA__SHEET_ID": "B"}, pasta_dados=tmp_path)
    assert a.get("garga", "sheet_id") == "S1" and b.get("garga", "sheet_id") == "B"
    DEFAULTS["garga"]["sheet_id"] == "S1"


def test_recarregar_relê_arquivo(tmp_path):
    arq = tmp_path / "c.json"
    arq.write_text(json.dumps({"garga": {"limite": 1}}), encoding="utf-8")
    c = Config(DEFAULTS, arquivo=arq, env={}, pasta_dados=tmp_path)
    arq.write_text(json.dumps({"garga": {"limite": 2}}), encoding="utf-8")
    c.recarregar()
    assert c.get("garga", "limite") == 2
