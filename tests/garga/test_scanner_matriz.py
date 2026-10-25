"""Matriz do Scanner: leitura do EMAC, valores genéricos, uma coluna por conta, linhas que batem e vínculos."""
import flet as ft

from modulos.garga import core
from modulos.garga import scanner_matriz as sm
from modulos.garga import scanner_ui

WIN_A = "qpek93aa211f9bb72910a71be15927612e185g1c4a0c585254988"
WIN_B = "tuufmf79574915dceeb9479d2edcee2e341f8g1c4a0c52824394"


def _emac(nick, gc, contas=(), hwids=(), pcs=(), ips=()):
    return {"nick": nick, "nome": "Fulano", "gc_id": gc, "level": "7", "tipo_conta": "Plus", "ultimo_login": "24/10/2026 07:30",
            "contas": list(contas), "hwids": list(hwids), "pcs": list(pcs), "ips": list(ips), "notas": []}


def _hw(tipo, valor, primeiro, ultimo=""):
    return {"tipo": tipo, "valor": valor, "primeiro": primeiro, "ultimo": ultimo}


def _conta(steam, gc, nick, **kw):
    j = core._novo_jogador(steam)
    ligadas = core.aplicar_emac(j, _emac(nick, gc, **kw))
    return j, ligadas


def _tres_contas():
    a, _ = _conta("76561190000000001", "100", "Antiga", hwids=[
        _hw("WINDOWS", WIN_B, "31/01/2023 16:49", "31/01/2023 16:49"),
        _hw("SYSTEM UUID", "{03000200-0400-0500-0006-000700080009}", "31/01/2023 16:49"),   # UUID padrão de fábrica
        _hw("HDD", "WD-WCC2ERE09802 1H15 ATA WDC WD5000AAKX-0", "31/01/2023 16:49")],
        pcs=[{"cpu": "Xeon", "gpu": "RX550", "ram": "16384", "windows": "Win 10", "nome": "DESKTOP-5NVQ4B4", "data": "11/01/2023 12:02"}])
    b, _ = _conta("76561190000000002", "200", "Media", hwids=[
        _hw("WINDOWS", WIN_B, "06/02/2023 14:45"), _hw("WINDOWS", WIN_A, "10/10/2024 13:42", "14/10/2024 23:54"),
        _hw("SYSTEM UUID", "{03000200-0400-0500-0006-000700080009}", "30/05/2024 16:53"),
        _hw("HDD", "WD-WCC2ERE09802 1H15 ATA WDC WD5000AAKX-0", "05/06/2023 20:30")],
        pcs=[{"cpu": "Xeon", "gpu": "RX550", "ram": "16384", "windows": "Win 10", "nome": "DESKTOP-5NVQ4B4", "data": "30/10/2022 10:24"},
             {"cpu": "i5", "gpu": "GTX", "ram": "8192", "windows": "Win 11", "nome": "PC35", "data": "01/01/2024 10:00"}])
    c, _ = _conta("76561190000000003", "300", "Nova", hwids=[_hw("WINDOWS", WIN_A, "25/09/2026 10:01", "24/10/2026 07:27")],
                  pcs=[{"cpu": "i7", "gpu": "RTX", "ram": "16384", "windows": "Win 11", "nome": "PC35", "data": "02/02/2025 10:00"}])
    for j, criado in ((a, "2022-01-01 10:00:00"), (b, "2022-06-24 15:55:28"), (c, "2023-01-11 11:57:24")):
        j["criado_em"] = criado
    return [c, a, b]


def test_aplicar_emac_le_tudo_e_devolve_so_as_outras_contas_ligadas():
    j, ligadas = _conta("76561190000000001", "2266405", "Nick", contas=[
        {"steam": "76561190000000001", "conta": "login1", "ultimo": "24/10/2026 19:30:42"},
        {"steam": "76561190000000009", "conta": "login2", "ultimo": "10/10/2026 02:32:08"}, {"steam": "lixo", "conta": "x"}],
        hwids=[_hw("WINDOWS", WIN_A, "25/09/2026 10:01", "24/10/2026 07:27")])
    assert (j["nick"], j["gc_id"]) == ("Nick", "2266405") and ligadas == ["76561190000000009"]
    assert j["hw"] == {"WINDOWS": [WIN_A.upper()]} and j["hw_dates"][WIN_A.upper()] == "2026-09-25 10:01:00"
    assert sm.conta_steam(j) == "login1" and j["emac"]["level"] == "7"


def test_valores_de_fabrica_nao_contam_como_vinculo():
    assert sm.valor_generico("SYSTEM UUID", "{03000200-0400-0500-0006-000700080009}")
    assert not sm.valor_generico("SYSTEM UUID", "{03560274-043C-0563-5906-2B0700080009}")
    assert sm.valor_generico("RAM", "Kingston 8GB @ 2400MHz(Serial: 00000000, Part: 9876543210, Tag: x)")
    assert sm.valor_generico("MOTHERBOARD", "Gigabyte B550M K x.x(Serial: Default string, Tag: Default string)")
    assert not sm.valor_generico("RAM", "Kingston 16GB @ 2400MHz(Serial: 2F3B0B67, Part: 0000000000, Tag: KF3200C16D4/16GX)")
    assert sm.valor_generico("MONITOR", "0000000000001 DP(WAM)") and sm.valor_generico("HDD", "0000_0000_0000_0002. H230406a YSSDHB")
    assert not sm.valor_generico("HDD", "WD-WCC2ERE09802 1H15 ATA WDC WD5000AAKX-0")
    assert sm.valor_generico("PC", "PC35") and sm.valor_generico("PC", "USER-PC") and not sm.valor_generico("PC", "DESKTOP-5NVQ4B4")
    assert not sm.valor_generico("WINDOWS", WIN_A)


def test_mesma_conta_pelo_gc_e_pelo_steam_vira_uma_coluna_e_ordem_e_da_mais_antiga():
    contas = _tres_contas()
    dup = dict(contas[0], nick="-", email="x@y.com")
    unidas = sm.unificar(contas + [dup])
    assert [c["nick"] for c in unidas] == ["Antiga", "Media", "Nova"]
    assert next(c for c in unidas if c["nick"] == "Nova")["email"] == "x@y.com"   # completou o que faltava


def test_cada_windows_numa_linha_com_a_ultima_data_e_mais_recentes_primeiro():
    contas = sm.unificar(_tres_contas())
    ls = sm.linhas(contas, "windows")
    assert [ln.valor for ln in ls] == [WIN_A.upper(), WIN_B.upper()] and all(ln.bate for ln in ls)   # 2026 antes de 2023
    win_a = ls[0]
    assert sorted(win_a.celulas) == [1, 2] and sm.fmt_data(win_a.celulas[2].ultima) == "24/10/2026"
    assert sm.fmt_data(win_a.celulas[1].ultima) == "14/10/2024"
    assert sm.fmt_data(ls[1].celulas[1].ultima) == "06/02/2023"                    # sem última utilização: vale a primeira
    assert [ln.valor for ln in sm.linhas(contas, "windows", recentes_primeiro=False)] == [WIN_B.upper(), WIN_A.upper()]


def test_hardware_generico_aparece_mas_nao_bate_e_pc_numerado_de_lan_tambem_nao():
    contas = sm.unificar(_tres_contas())
    hw = {ln.tipo: ln for ln in sm.linhas(contas, "hardware")}
    assert hw["HDD"].bate and not hw["SYSTEM UUID"].bate and hw["SYSTEM UUID"].contas == 2
    pcs = {ln.valor: ln for ln in sm.linhas(contas, "pc")}
    assert pcs["DESKTOP-5NVQ4B4"].bate and not pcs["PC35"].bate
    assert "Xeon" in pcs["DESKTOP-5NVQ4B4"].celulas[0].detalhe


def test_vinculos_resumem_o_que_cada_par_divide():
    contas = sm.unificar(_tres_contas())
    v = sm.vinculos(contas)
    pares = {(contas[x["a"]]["nick"], contas[x["b"]]["nick"]): x for x in v}
    assert pares[("Antiga", "Media")]["windows"] == 1 and pares[("Antiga", "Media")]["hardware"] == 1
    assert pares[("Antiga", "Media")]["pcs"] == ["DESKTOP-5NVQ4B4"] and pares[("Media", "Nova")]["windows"] == 1
    assert ("Antiga", "Nova") not in pares
    assert sm.contagem_batem(contas) == {"windows": 2, "hardware": 1, "pc": 1, "voz": 0}


def _textos(c, acc=None):
    acc = [] if acc is None else acc
    for attr in ("value", "text", "label"):
        v = getattr(c, attr, None)
        if isinstance(v, str):
            acc.append(v)
    for sp in getattr(c, "spans", None) or []:
        acc.append(sp.text)
    for attr in ("content", "controls", "label"):
        f = getattr(c, attr, None)
        for x in (f if isinstance(f, list) else ([f] if isinstance(f, ft.Control) else [])):
            _textos(x, acc)
    if isinstance(c, ft.SegmentedButton):
        for seg in c.segments:
            _textos(seg.label, acc)
    return acc


def test_tela_mostra_dados_partidas_dos_3_meses_e_so_o_que_bate_sem_vinculos_ip_titular():
    contas = sm.unificar(_tres_contas())
    contas[0]["partidas_lista"] = ["10/2026 - 7 partidas jogadas", "09/2026 - 8 partidas jogadas", "01/2023 - 5 partidas jogadas"]
    contas[0]["horas_cs"] = "712"
    texto = " | ".join(_textos(scanner_ui.construir(contas, {}, lambda k, v: None)))
    for esperado in ("E-mail", "Login da Steam", "Horas de CS", "712", "Partidas", "Windows  2", "Hardware  1", "Nome do PC  1",
                     "QPEK93", "TUUFMF", "24/10/2026", "Só o que aparece em mais de uma conta"):
        assert esperado in texto, esperado
    for sumiu in ("Titular", "IP", "1º", "VÍNCULOS", "Mais recentes", "Só o que bate", "WIN"):
        assert sumiu not in texto, sumiu
    assert texto.count("QPEK93") == 1 and "WHATEVER" not in texto
    hw = " | ".join(_textos(scanner_ui.construir(contas, {"filtro": "hardware"}, lambda k, v: None)))
    assert "Disco" in hw and "WD-WCC2ERE09802" in hw and "{03000200" not in hw and "Ver também o 1 que só" not in hw
    assert "Ver também os 1 que só uma conta tem" in hw
    tudo = " | ".join(_textos(scanner_ui.construir(contas, {"filtro": "hardware", "tudo": True}, lambda k, v: None)))
    assert "UUID" in tudo and "padrão de fábrica" in tudo


def test_ultimos_3_meses_do_calendario_com_zero_quando_nao_jogou():
    from datetime import datetime
    j = {"partidas_lista": ["10/2026 - 41 partidas jogadas", "08/2026 - 14 partidas jogadas", "01/2023 - 52 partidas jogadas"]}
    assert sm.partidas_ultimos_meses(j, 3, datetime(2026, 10, 25)) == [("Out/26", 41), ("Set/26", 0), ("Ago/26", 14)]
    assert sm.partidas_ultimos_meses(j, 3, datetime(2027, 1, 5)) == [("Jan/27", 0), ("Dez/26", 0), ("Nov/26", 0)]
    assert sm.partidas_ultimos_meses({}, 3) == []


def test_codigos_curtos_windows_seis_letras_ram_marca_e_serial():
    assert sm.curto("WINDOWS", "QPEK93AA211F9BB72910A71BE15927612E185G1C4A0C585254988") == "QPEK93AA211F9BB72910A71BE1"   # metade
    assert sm.curto("RAM", "UNKNOWN 8GB @ 2666MHZ(SERIAL: A100D2F9, PART: 0000000000, TAG: KS3200D)") == "UNKNOWN 8GB · A100D2F9"
    assert sm.curto("MAC", "74-56-3C-63-59-2B") == "74-56-3C-63-59-2B"


def test_app_junta_a_mesma_conta_e_troca_o_filtro(monkeypatch):
    from types import SimpleNamespace
    from modulos.garga import main as gmain

    app = gmain.GargaApp.__new__(gmain.GargaApp)
    app.page = SimpleNamespace(update=lambda: None, launch_url=lambda u: None)
    app.resultados, app.matrix = [], ft.Column()
    app.estado_scan = dict(scanner_ui.ESTADO_PADRAO)
    app.txt_limite = SimpleNamespace(value="3")
    contas = _tres_contas()
    for j in contas + [dict(contas[0])]:
        app._ev_resultado(j)
    assert len(app.matrix.controls) == 1
    texto = " | ".join(_textos(app.matrix))
    ids = texto.split(" | ")
    assert [ids.count(x) for x in ("100", "200", "300")] == [1, 1, 1]   # a conta repetida virou uma só: 3 colunas, não 4
    app._mudar_scan("tudo", True)
    app._mudar_scan("filtro", "pc")
    assert app.estado_scan["filtro"] == "pc" and app.estado_scan["tudo"] is False
    assert "DESKTOP-5NVQ4B4" in " | ".join(_textos(app.matrix))


def test_partidas_por_mes_e_ids_encurtados():
    j = {"partidas_lista": ["10/2026 - 7 partidas jogadas", "09/2026 - 8 partidas jogadas", "lixo"]}
    assert sm.partidas_por_mes(j) == [("10/2026", 7), ("09/2026", 8)]
    assert sm.encurtar("QPEK93AA211F9BB72910A71BE15927612E185G1C4A0C585254988") == "QPEK93AA21…85254988"
    assert sm.encurtar("CURTO") == "CURTO"


def test_ban_aviso_do_perfil_motivo_rotulo_data_e_quem_baniu():
    smurf = core.interpretar_ban("Player está BANIDO: Usuário suspenso por uso de conta secundária ou smurf na Gamers Club por 2512789 em 2026-10-23 17:19:17 até 2031-10-22 17:19:17")
    tox = core.interpretar_ban("Player está BANIDO: Comportamento Tóxico por 41237 em 2026-10-24 20:08:23 até 2031-10-23 20:08:23")
    cheat = core.interpretar_ban("Player está BANIDO: Usuário banido pelo Gamers Club Anti-Cheat por 263622 em 2026-10-25 01:23:42 até 2031-10-25 01:23:42")
    assert (smurf["motivo_ban"], smurf["ban_data"], smurf["ban_por"]) == ("Smurf", "2026-10-23 17:19:17", "2512789")
    assert (tox["motivo_ban"], cheat["motivo_ban"]) == ("Toxicidade", "Cheat") and cheat["ban_ate"].startswith("2031-10-25")
    assert core.interpretar_ban("Player está BANIDO")["motivo_ban"] == ""          # sem formato legível: só banido


def test_conta_banida_fica_em_vermelho_com_motivo_e_data_e_limite_padrao_e_3():
    contas = sm.unificar(_tres_contas())
    contas[1].update(banido=True, **core.interpretar_ban("Player está BANIDO: Comportamento Tóxico por 41237 em 2026-10-24 20:08:23 até 2031-10-23 20:08:23"))
    assert sm.ban_resumo(contas[0]) is None
    rotulo, data, dica = sm.ban_resumo(contas[1])
    assert (rotulo, data) == ("Toxicidade", "24/10/2026") and "Comportamento Tóxico" in dica and "41237" in dica
    texto = " | ".join(_textos(scanner_ui.construir(contas, {}, lambda k, v: None)))
    assert "Banimento" in texto and "Toxicidade" in texto and "24/10/2026" in texto and "Banido · Toxicidade" in texto
    sem_ban = " | ".join(_textos(scanner_ui.construir(sm.unificar(_tres_contas()), {}, lambda k, v: None)))
    assert "Banimento" not in sem_ban
    from types import SimpleNamespace
    from modulos.garga import main as gmain
    app = gmain.GargaApp(SimpleNamespace(update=lambda: None, launch_url=lambda u: None, run_thread=lambda f: f()))
    assert app.txt_limite.value == "3"


RESPOSTA_VOZ = {"suspects": [
    {"steam_1": "76561190000000001", "steam_2": "76561190000000002", "score": "0.2061", "is_smurf": False, "categorized_at": None,
     "hwid_link": True, "ip_link": True, "created_at": "2026-09-21T05:47:58.000Z",
     "suspectOne": {"audio": {"object_key": "https://segredo/assinada"}}},
    {"steam_1": "76561199999999999", "steam_2": "76561190000000001", "score": "0.2140", "is_smurf": True,
     "categorized_at": "2025-11-06T19:37:42.000Z", "hwid_link": False, "ip_link": True, "created_at": "2025-09-19T00:00:00.000Z"},
    {"steam_1": "76561180000000000", "steam_2": "76561170000000000", "score": "0.1", "is_smurf": False}]}


def test_pares_de_voz_so_os_da_conta_sem_links_de_audio_e_do_mais_parecido_ao_menos():
    pares = core.pares_de_voz("76561190000000001", RESPOSTA_VOZ)
    assert [(p["parceiro"], p["score"], p["smurf"], p["categorizado"]) for p in pares] == [
        ("76561190000000002", 0.2061, False, False), ("76561199999999999", 0.214, True, True)]
    assert "segredo" not in str(pares) and "audio" not in str(pares).lower()
    assert core.pares_de_voz("x", {}) == [] and core.pares_de_voz("x", None) == []


def test_voz_na_matriz_bate_quando_a_outra_conta_tambem_foi_varrida_ou_aparece_em_duas():
    contas = sm.unificar(_tres_contas())
    a, b, c = (next(x for x in contas if x["nick"] == n) for n in ("Antiga", "Media", "Nova"))
    par = lambda dest, score, smurf=False: {"parceiro": dest, "score": score, "smurf": smurf, "categorizado": smurf,
                                           "hwid": True, "ip": False, "data": "2026-09-21"}
    a["voz"] = [par(b["steam_id"], 0.2), par("76561199999999999", 0.3, True)]
    b["voz"] = [par("76561199999999999", 0.25)]
    c["voz"] = []
    ls = sm.linhas_voz(contas)
    por = {ln.parceiro: ln for ln in ls}
    assert por[b["steam_id"]].bate and por[b["steam_id"]].no_scan and por[b["steam_id"]].rotulo == "Media"
    assert por["76561199999999999"].bate and len(por["76561199999999999"].pares) == 2 and not por["76561199999999999"].no_scan
    assert sm.contagem_batem(contas)["voz"] == 2
    assert sm.voz_resumo(a) [0] == "2 pares" and sm.voz_resumo(a)[2] == 1 and sm.voz_resumo(c)[0] == "nada detectado"
    assert sm.voz_resumo({"voz": None})[0] == "—" and sm.status_voz(par("x", 1, True)) == "smurf confirmado"


def test_tela_voz_mostra_similaridade_status_e_resumo_nos_dados():
    contas = sm.unificar(_tres_contas())
    a = next(x for x in contas if x["nick"] == "Antiga")
    a["voz"] = [{"parceiro": "76561199999999999", "score": 0.206, "smurf": True, "categorizado": True, "hwid": True, "ip": True, "data": "2026-09-21"}]
    dados = " | ".join(_textos(scanner_ui.construir(contas, {}, lambda k, v: None)))
    assert "Voz detectada" in dados and "1 par" in dados and "1 smurf confirmado" in dados and "Voz" in dados
    voz = " | ".join(_textos(scanner_ui.construir(contas, {"filtro": "voz"}, lambda k, v: None)))
    assert "0.206" in voz and "smurf confirmado" in voz and "…999999" in voz and "Não mostra o áudio" in voz
    sem = " | ".join(_textos(scanner_ui.construir(sm.unificar(_tres_contas()), {"filtro": "voz"}, lambda k, v: None)))
    assert "Não consegui ler a voz" in sem and "Voz detectada" not in sem


def _contas_com_ligadas(ligadas, lidas=1):
    base = []
    for k in range(lidas):
        j, _ = _conta(f"7656119000000000{k + 1}", str(100 + k), f"Lida{k}", contas=[
            {"steam": f"7656119000000000{k + 1}", "conta": f"l{k}", "ultimo": "24/10/2026 10:00:00"}, *ligadas])
        base.append(j)
    return sm.unificar(base)


def test_resumo_ligadas_conta_recentes_pendentes_e_sugere_o_limite():
    from datetime import datetime
    ligadas = [{"steam": "76561198000000001", "conta": "a", "ultimo": "20/10/2026 10:00:00"},
               {"steam": "76561198000000002", "conta": "b", "ultimo": "01/08/2026 00:00:00"},     # agosto ainda conta (3 meses do calendário)
               {"steam": "76561198000000003", "conta": "c", "ultimo": "31/07/2026 23:59:59"},     # julho não
               {"steam": "76561198000000004", "conta": "d", "ultimo": "N/A"}]
    r = sm.resumo_ligadas(_contas_com_ligadas(ligadas), datetime(2026, 10, 25))
    assert (r["grupo"], r["recentes"], r["lidas"], r["pendentes"], r["pendentes_recentes"], r["sugestao"]) == (5, 3, 1, 4, 2, 3)
    assert sm.resumo_ligadas(_contas_com_ligadas([], 2), datetime(2026, 10, 25))["pendentes"] == 0


def test_aviso_uma_conta_so_e_aviso_de_limite_com_numero_sugerido():
    sozinha = _contas_com_ligadas([])
    texto = " | ".join(_textos(scanner_ui.construir(sozinha, {}, lambda k, v: None, limite="3")))
    assert "Só foi identificada 1 conta para este jogador." in texto
    ligadas = [{"steam": f"7656119800000000{k}", "conta": f"x{k}", "ultimo": "20/10/2026 10:00:00"} for k in range(5)]
    cortada = " | ".join(_textos(scanner_ui.construir(_contas_com_ligadas(ligadas), {}, lambda k, v: None, limite="3")))
    assert "6 contas com acesso nos últimos 3 meses (1 lida, faltam 5)" in cortada
    assert "Para ler todas, suba o limite para 6. Limite atual: 3." in cortada and "Só foi identificada" not in cortada
    assert "28" not in cortada and "Ainda não lidas" not in cortada                      # só o essencial
    todas = _contas_com_ligadas([], 6)
    assert "(6 lidas, todas lidas)" in " | ".join(_textos(scanner_ui.construir(todas, {}, lambda k, v: None, limite="9")))


def test_ordem_por_nome_agrupa_por_tipo_mac_primeiro_e_alfabetica_e_tela_tem_o_seletor():
    contas = sm.unificar(_tres_contas())
    a, b = contas[0], contas[1]
    for c, mac in ((a, "74-56-3C-63-59-2B"), (b, "74-56-3C-63-59-2B")):
        c["emac"]["hwids"] += [_hw("MAC", mac, "01/01/2025 10:00"), _hw("MOTHERBOARD", "ASUS TUF(Serial: ABC123XYZ)", "01/01/2024 10:00")]
        c["hw"].setdefault("MAC", []).append(mac)
    por_nome = sm.linhas(contas, "hardware", ordem="nome")
    tipos = [ln.tipo for ln in por_nome]
    assert tipos.index("MAC") < tipos.index("MOTHERBOARD") < tipos.index("HDD")
    valores_hdd = [ln.valor for ln in por_nome if ln.tipo == "HDD"]
    assert valores_hdd == sorted(valores_hdd)
    mudou = []
    tela = " | ".join(_textos(scanner_ui.construir(contas, {"filtro": "hardware", "ordem": "nome"}, lambda k, v: mudou.append((k, v)))))
    assert "Ordenar por" in tela and "Último acesso" in tela and "Nome" in tela and "Agrupado por tipo" in tela
    assert [ln.valor for ln in sm.linhas(contas, "windows", ordem="nome")] == sorted(ln.valor for ln in sm.linhas(contas, "windows"))


def test_titulo_do_scanner_sem_cara_de_atendimento():
    import inspect
    from modulos.garga import main as gmain
    fonte = inspect.getsource(gmain)
    assert 'cabecalho_pagina("Scanner", "Cole IDs ou URLs para pesquisar e comparar perfis.")' in fonte
    assert "Matrix de Investigação" not in fonte and "OSINT" not in fonte


def test_matriz_nao_usa_expand_nem_wrap_dentro_da_rolagem_horizontal():
    """A matriz fica numa Row com rolagem horizontal (largura sem limite): um filho com expand/wrap ali dentro faz o
    Flutter desenhar um retângulo cinza gigante no lugar das linhas (bug visto no app)."""
    contas = sm.unificar(_tres_contas())

    def percorrer(c, dentro=False, achados=None):
        achados = [] if achados is None else achados
        rolagem = dentro or (isinstance(c, ft.Row) and c.scroll is not None)
        if dentro and (getattr(c, "expand", None) or (isinstance(c, ft.Row) and c.wrap)):
            achados.append(type(c).__name__)
        for attr in ("content", "controls"):
            f = getattr(c, attr, None)
            for x in (f if isinstance(f, list) else ([f] if isinstance(f, ft.Control) else [])):
                percorrer(x, rolagem, achados)
        return achados

    for filtro in ("windows", "hardware", "pc", "voz"):
        for ordem in ("acesso", "nome"):
            tela = scanner_ui.construir(contas, {"filtro": filtro, "ordem": ordem, "tudo": True}, lambda k, v: None, limite="3")
            assert percorrer(tela) == [], (filtro, ordem)


def test_resumo_texto_traz_contas_vinculos_ban_e_voz_sem_links_de_audio():
    contas = sm.unificar(_tres_contas())
    media = next(c for c in contas if c["nick"] == "Media")
    media.update(banido=True, **core.interpretar_ban("Player está BANIDO: Comportamento Tóxico por 41237 em 2026-10-24 20:08:23 até 2031-10-23 20:08:23"))
    par = {"parceiro": "76561199999999999", "score": 0.214, "smurf": True, "categorizado": True, "hwid": True, "ip": True, "data": "x"}
    media["voz"] = [par]
    next(c for c in contas if c["nick"] == "Nova")["voz"] = [dict(par, score=0.23)]   # duas contas com a mesma voz parecida
    texto = sm.resumo_texto(contas)
    for esperado in ("Contas analisadas: 3", "- Media:", "BANIDA Toxicidade em 24/10/2026", "Windows em comum:", "QPEK93AA211F9BB72910A71BE1",
                     "Media (14/10/2024)", "Nova (24/10/2026)", "Nome de PC em comum:", "DESKTOP-5NVQ4B4", "Voz parecida"):
        assert esperado in texto, esperado
    assert "http" not in texto
    copiado = []
    tela = " | ".join(_textos(scanner_ui.construir(contas, {}, lambda k, v: None, copiar=lambda: copiado.append(1))))
    assert "Copiar resumo" in tela


def test_fim_da_busca_sem_nenhuma_conta_avisa():
    from types import SimpleNamespace
    from modulos.garga import main as gmain
    avisos = []
    app = gmain.GargaApp.__new__(gmain.GargaApp)
    app.resultados, app.lbl_status, app.barra_scan = [], SimpleNamespace(value=""), SimpleNamespace(value=0)
    app.btn_iniciar = SimpleNamespace(text="", icon=None, disabled=True)
    app._toast = lambda m, t="info": avisos.append((m, t))
    app._ev_fim_varredura()
    assert "Nenhuma conta encontrada" in app.lbl_status.value and avisos[0][1] == "warning"
