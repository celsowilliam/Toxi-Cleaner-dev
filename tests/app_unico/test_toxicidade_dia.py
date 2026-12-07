"""Seção Toxicidade do dia (passo B): só leitura, com dados FALSOS e pastas temporárias. Nada toca a GC, o navegador,
o registro de ações nem a pasta real de dados. Cada proteção tem um teste que falharia sem ela."""
import csv
import json
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.caso_aberto import api as caso_aberto
from app_unico.secoes.toxicidade_dia import api

RAIZ = Path(__file__).resolve().parents[2]
NUM_A, NUM_B, NUM_C = "9100001", "9100002", "9100003"
NICK = "Jogador Falso Nick"
STEAM = "76561198000000042"
IP = "203.0.113.77"
EMAIL = "fulano@exemplo.test"
LINK = "https://exemplo.test/prova/abc"


@pytest.fixture(autouse=True)
def fontes_limpas(monkeypatch):
    monkeypatch.setattr(api, "_fontes", {"itens": None})
    monkeypatch.setattr(caso_aberto, "_fontes", {"itens": None})


def _item(numero, grupo, resultado, data="20/11/2026", motivo="", hora="2026-11-20T14:05:00", registro=None):
    ordem_dia = datetime.strptime(data, "%d/%m/%Y").date() if data else None
    return {"id": numero, "grupo": grupo, "resultado": resultado, "data_report": data, "staff": "", "motivo": motivo,
            "links": [], "detalhes": registro is not None, "registro": registro, "ordem": (ordem_dia, hora)}


def _jogadores(*pares):
    return {"jogadores": [{"id": i, "nick": n} for i, n in pares]}


def _com(*itens):
    api.definir_fontes(itens=lambda: list(itens))
    caso_aberto.definir_fontes(itens=lambda: list(itens))


def _erro(fn, params):
    with pytest.raises(ErroDeRota) as e:
        fn(params)
    return e.value.status, e.value.codigo


# ------------------------------------------------------------------ contrato e imports
def test_so_leitura_cinco_rotas_e_nenhuma_acao():
    reg = Registro()
    reg.adicionar("toxicidade_dia", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    assert api.ROTAS_AGIR == {}
    assert sorted(r for _s, r, e in reg.listar() if e == "ler") == ["detalhe", "dia", "dias", "fila", "ultimo"]
    assert all(e == "ler" for _s, _r, e in reg.listar())


def test_nao_importa_navegador_flet_nem_o_card_antigo():
    """Em processo novo, com as três rotas usadas. Pega também import INDIRETO (limpezas_por_dia puxa flet e Selenium)."""
    codigo = (
        "import sys\n"
        "from app_unico.secoes.toxicidade_dia import api\n"
        "api.definir_fontes(itens=lambda: [])\n"
        "api.dias({}); api.fila({}); api.dia({'data': '20/11/2026'})\n"
        "print('\\n'.join(sorted(sys.modules)))\n")
    saida = subprocess.run([sys.executable, "-c", codigo], cwd=str(RAIZ), capture_output=True, text=True, timeout=120)
    assert saida.returncode == 0, saida.stderr
    proibidos = ("selenium", "webdriver", "webview", "flet", "toxigarga_core", "modulos.garga", "modulos.toxi.toxi_flet",
                 "modulos.toxi.limpezas_por_dia", "modulos.toxi.reports_salvos", "modulos.toxi.bot.actions",
                 "modulos.toxi.bot.scraper", "modulos.toxi.bot.rp", "app_unico.acoes_fluxo", "app_unico.servidor")
    achados = [m for m in saida.stdout.split() if any(m == p or m.startswith(p + ".") for p in proibidos)]
    assert achados == []


# ------------------------------------------------------------------ dias
def test_dias_do_mais_recente_e_no_maximo_14():
    itens = [_item(str(9100000 + n), "aprovados", "Válido", data=f"{n:02d}/11/2026") for n in range(1, 17)]
    _com(*itens)
    dias = api.dias({})["dias"]
    assert len(dias) == api.DIAS_VISIVEIS == 14
    assert dias[0] == {"data": "16/11/2026", "quantidade": 1}
    assert [d["data"] for d in dias] == sorted([d["data"] for d in dias], key=lambda s: s[3:5] + s[:2], reverse=True)


def test_dia_sem_data_nao_entra_em_dia_nenhum():
    _com(_item(NUM_A, "aprovados", "Válido", data=""))
    assert api.dias({})["dias"] == []


# ------------------------------------------------------------------ dia: campos, categorias e contagens
def test_dia_traz_numero_resultado_grupo_categoria_motivo_situacao_e_hora():
    _com(_item(NUM_A, "smurf", "Inválido - Smurf", motivo="Smurf sem toxicidade", hora="2026-11-20T09:31:00"),
         _item(NUM_B, "revisao", "Revisão manual", motivo="Pendente", hora="2026-11-20T10:02:00",
               registro=_jogadores(("9000001", "x"))))
    r = api.dia({"data": "20/11/2026"})
    assert r["data"] == "20/11/2026"
    assert [x["numero"] for x in r["reports"]] == [NUM_A, NUM_B]        # ordem pelo número
    a = r["reports"][0]
    assert a == {"numero": NUM_A, "resultado": "Inválido - Smurf", "grupo": "smurf", "categoria": "smurf",
                 "situacao": "Inválido - Smurf ❌", "motivo": "Smurf sem toxicidade", "hora": "09:31",
                 "em_revisao": False, "caso": None}


def test_contagens_por_categoria_total_e_revisao():
    _com(_item(NUM_A, "aprovados", "Válido"),
         _item(NUM_B, "hack", "Inválido - Hack"),
         _item(NUM_C, "revisao", "Revisão manual", registro=_jogadores(("9000001", "a"))))
    c = api.dia({"data": "20/11/2026"})["contagens"]
    assert c == {"total": 3, "revisao": 1, "por_categoria": {"valido": 1, "hack": 1, "revisao": 1}}


def test_dia_sem_reports_e_zero_de_verdade_quando_a_leitura_deu_certo():
    _com(_item(NUM_A, "aprovados", "Válido", data="19/11/2026"))
    assert api.dia({"data": "20/11/2026"}) == {"data": "20/11/2026",
                                               "contagens": {"total": 0, "revisao": 0, "por_categoria": {}}, "reports": []}


def test_revisao_traz_o_mesmo_caso_c_que_o_caso_aberto_abre():
    _com(_item(NUM_A, "aprovados", "Válido"),
         _item(NUM_B, "revisao", "Revisão manual", registro=_jogadores(("9000001", "a"), ("9000002", "b"))))
    reports = {x["numero"]: x for x in api.dia({"data": "20/11/2026"})["reports"]}
    assert reports[NUM_A]["caso"] is None and reports[NUM_A]["em_revisao"] is False
    caso_do_aberto = next(c["caso"] for c in caso_aberto.casos({})["casos"] if c["numero"] == NUM_B)
    assert reports[NUM_B]["caso"] == caso_do_aberto
    assert caso_do_aberto.startswith("c_") and NUM_B not in caso_do_aberto


def test_hora_vem_do_texto_iso_ou_do_datetime_e_sem_hora_fica_vazia():
    _com(_item(NUM_A, "aprovados", "Válido", hora="2026-11-20T07:08:09"),
         _item(NUM_B, "aprovados", "Válido", hora=datetime(2026, 11, 20, 18, 45)),
         _item(NUM_C, "aprovados", "Válido", hora=None))
    horas = {x["numero"]: x["hora"] for x in api.dia({"data": "20/11/2026"})["reports"]}
    assert horas == {NUM_A: "07:08", NUM_B: "18:45", NUM_C: ""}


def test_data_invalida_e_campos_a_mais_ou_a_menos_sao_400():
    _com()
    assert _erro(api.dia, {"data": "31/02/2026"}) == (400, "data_invalida")
    assert _erro(api.dia, {"data": "2026-11-20"}) == (400, "data_invalida")
    assert _erro(api.dia, {"data": 20112026}) == (400, "data_invalida")
    assert _erro(api.dia, {}) == (400, "campos_invalidos")
    assert _erro(api.dia, {"data": "20/11/2026", "numero": NUM_A}) == (400, "campos_invalidos")
    assert _erro(api.dias, {"data": "20/11/2026"}) == (400, "campos_invalidos")
    assert _erro(api.fila, {"x": 1}) == (400, "campos_invalidos")


# ------------------------------------------------------------------ fila do Punir
def test_fila_so_casos_em_revisao_com_o_mesmo_id_do_caso_aberto():
    _com(_item(NUM_A, "aprovados", "Válido"),
         _item(NUM_B, "revisao", "Revisão manual", data="19/11/2026", registro=_jogadores(("9000001", "a"))),
         _item(NUM_C, "revisao", "Revisão manual", data="20/11/2026", registro=None))
    fila = api.fila({})["casos"]
    assert [c["numero"] for c in fila] == [NUM_C, NUM_B]
    assert fila[0]["estado"] == "nao_consegui_ler" and fila[0]["letras"] == []
    assert fila[1] == {**caso_aberto._visao(_item(NUM_B, "revisao", "x", registro=_jogadores(("9000001", "a")))),
                       "data": "19/11/2026", "etiqueta": "Motivo não guardado"}


def test_fila_diz_o_motivo_curto_e_deixa_de_fora_o_que_foi_falha_do_robo():
    def item(numero, porque="", motivo=""):
        return _item(numero, "revisao", "Revisão manual", motivo=motivo,
                     registro={**_jogadores(("9000001", "a")), "porque_revisao": porque})

    _com(item(NUM_A, "Link do Drive não pôde ser verificado automaticamente."),
         item(NUM_B, "IA achou toxicidade em report de hack/smurf"),
         item(NUM_C, motivo="Ao gravar o Inválido: o site demorou (x). Nada foi gravado; tente."))
    assert {c["numero"]: c["etiqueta"] for c in api.fila({})["casos"]} == {
        NUM_A: "Drive não conferido", NUM_B: "IA achou toxicidade"}


# ------------------------------------------------------------------ ilegível nunca vira zero
@pytest.mark.parametrize("rota,params", [(api.dias, {}), (api.fila, {}), (api.dia, {"data": "20/11/2026"})])
def test_falha_de_leitura_e_503_nao_consegui_ler_e_nunca_lista_vazia(rota, params):
    def quebra():
        raise OSError("disco ilegível")
    api.definir_fontes(itens=quebra)
    assert _erro(rota, params) == (503, "nao_consegui_ler")


def test_csv_ausente_e_503_e_nao_cria_nada(tmp_path, monkeypatch):
    """storage.garantir_arquivo CRIARIA o CSV: a leitura real precisa responder 503 e deixar a pasta como estava."""
    from modulos.toxi.bot import storage
    (tmp_path / "config.json").write_text(json.dumps({"arquivo_log_csv": "logs/processed_reports.csv"}), encoding="utf-8")
    monkeypatch.setattr(api, "recurso", lambda nome: str(tmp_path / nome))
    monkeypatch.setattr(api, "raiz_dados", lambda: str(tmp_path))
    monkeypatch.setattr(storage, "_base_dir", lambda: str(tmp_path))     # o storage também resolve a pasta: a pasta real fica intocada
    antes = sorted(os.listdir(tmp_path))
    assert _erro(api.dias, {}) == (503, "nao_consegui_ler")
    assert _erro(api.dia, {"data": "20/11/2026"}) == (503, "nao_consegui_ler")
    assert sorted(os.listdir(tmp_path)) == antes and not (tmp_path / "logs").exists()


def test_config_ausente_e_503(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "recurso", lambda nome: str(tmp_path / nome))
    monkeypatch.setattr(api, "raiz_dados", lambda: str(tmp_path))
    assert _erro(api.fila, {}) == (503, "nao_consegui_ler")


def test_leitura_real_do_csv_e_do_arquivo_de_reports(tmp_path, monkeypatch):
    """Dados locais de verdade (pasta temporária): CSV + reports_arquivo.jsonl. Sem a pasta real."""
    pasta_logs = tmp_path / "logs"
    pasta_logs.mkdir()
    (tmp_path / "config.json").write_text(json.dumps({"arquivo_log_csv": "logs/processed_reports.csv"}), encoding="utf-8")
    with open(pasta_logs / "processed_reports.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["timestamp", "report_numero", "data_report", "staff", "resultado", "motivo",
                                          "links_encontrados"])
        w.writeheader()
        w.writerow({"timestamp": "2026-11-20 14:05:00", "report_numero": NUM_A, "data_report": "20/11/2026",
                    "staff": "", "resultado": "Inválido - Hack", "motivo": "Hack", "links_encontrados": ""})
        w.writerow({"timestamp": "2026-11-20 15:10:00", "report_numero": NUM_B, "data_report": "20/11/2026",
                    "staff": "", "resultado": "Revisão manual", "motivo": "", "links_encontrados": ""})
        w.writerow({"timestamp": "2026-11-20 15:11:00", "report_numero": "7", "data_report": "20/11/2026",
                    "staff": "", "resultado": "Válido", "motivo": "", "links_encontrados": ""})   # ID de teste: fica de fora
    arquivado = {"id": NUM_B, "salvo_em": "2026-11-20T16:00:00", "data_report": "20/11/2026", "resultado": "Revisão manual",
                 "grupo": "revisao", "jogadores": [{"id": "9000001", "nick": "Jogador Falso"}]}
    (pasta_logs / "reports_arquivo.jsonl").write_text(json.dumps(arquivado, ensure_ascii=False) + "\n", encoding="utf-8")
    monkeypatch.setattr(api, "recurso", lambda nome: str(tmp_path / nome))
    monkeypatch.setattr(api, "raiz_dados", lambda: str(tmp_path))
    # o arquivo de reports resolve a pasta pelo storage (mesma raiz em produção): aponto as duas para a pasta falsa
    from modulos.toxi.bot import storage
    monkeypatch.setattr(storage, "_base_dir", lambda: str(tmp_path))
    dia = api.dia({"data": "20/11/2026"})
    assert [x["numero"] for x in dia["reports"]] == [NUM_A, NUM_B]
    assert dia["contagens"]["revisao"] == 1
    assert dia["reports"][1]["caso"].startswith("c_")
    assert api.dias({})["dias"] == [{"data": "20/11/2026", "quantidade": 2}]
    # o arquivado tem jogador: o caso é LIDO (estado ok, com letra), não "nao_consegui_ler"
    assert [(c["numero"], c["estado"], c["letras"]) for c in api.fila({})["casos"]] == [(NUM_B, "ok", ["A"])]


# ------------------------------------------------------------------ privacidade
def test_nada_de_jogador_steam_ip_email_ou_link_sai_na_resposta():
    registro = _jogadores(("9000001", NICK), ("9000002", "Outro Falso"))
    registro["provas"] = f"{LINK} {EMAIL}"
    registro["duplicado_de"] = ""
    _com(_item(NUM_A, "revisao", f"Revisão manual {LINK}",
               motivo=f"ip {IP} steam {STEAM} contato {EMAIL} veja {LINK}", registro=registro))
    tudo = json.dumps([api.dia({"data": "20/11/2026"}), api.fila({}), api.dias({})], ensure_ascii=False)
    for proibido in (NICK, "Outro Falso", "9000001", STEAM, IP, EMAIL, LINK, "exemplo.test/prova"):
        assert proibido not in tudo, proibido
    assert "[link]" in tudo and "[ip]" in tudo and "[steam]" in tudo and "[email]" in tudo


# ------------------------------------------------------------------ regra igual à do card antigo
def test_regra_do_card_e_dos_dias_e_igual_a_do_limpezas_por_dia():
    """Cópia pura: se o original muda, este teste acusa. (O original só é importado aqui, no teste.)"""
    from modulos.toxi import limpezas_por_dia as antigo
    itens = [
        _item(NUM_A, "aprovados", "Válido", motivo="ok"),
        _item(NUM_B, "hack", "Inválido - Hack", motivo="hack"),
        _item(NUM_C, "hack", "Inválido - Hack/Smurf", motivo="hs"),
        _item("9100004", "smurf", "Inválido - Smurf"),
        _item("9100005", "revisao", "Revisão manual", motivo="rev", registro=_jogadores(("9000001", "a"))),
        _item("9100006", "outros", "Erro de leitura do report"),
        _item("9100007", "duplicado", "Duplicado", registro={"duplicado_de": NUM_A}),
        _item("9100008", "outros", "Cancelado 🛑", motivo="x"),
    ]
    for item in itens:
        assert api._status(item) == antigo.status_do_item(item), item["id"]
    assert api._dias(itens) == antigo.dias(itens)
    assert [i["id"] for i in api._do_dia(itens, "20/11/2026")] == [i["id"] for i in antigo.do_dia(itens, "20/11/2026")]
