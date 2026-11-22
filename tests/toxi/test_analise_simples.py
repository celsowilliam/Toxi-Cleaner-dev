"""Análise simplificada (T5): só punição por jogador, prova, descrição opcional, adicionar jogador e concluir."""
import flet as ft

from modulos.toxi import analise_painel as ap

DADOS = {"provas": "gamersclub.com.br/highlight/1", "descricao": "xingou", "perfil_reportante": "rep",
         "id_partida": "28066362", "tipo_report": "Toxicidade",
         "jogadores": [{"id": "111", "nick": "Alfa"}, {"id": "222"}]}


def _painel(dados=None, env=None, **kw):
    env = [] if env is None else env
    return ap.construir_painel(7, dados or DADOS, lambda: "Celso", {}, env.append, simplificado=True, **kw), env


def _textos(c, acc=None):
    acc = [] if acc is None else acc
    v = getattr(c, "value", None) or getattr(c, "text", None) or getattr(c, "label", None) or getattr(c, "hint_text", None)
    if isinstance(v, str):
        acc.append(v)
    for attr in ("content", "controls"):
        f = getattr(c, attr, None)
        for x in (f if isinstance(f, list) else ([f] if f is not None else [])):
            _textos(x, acc)
    return acc


def test_constante_liga_a_tela_simplificada_por_padrao():
    assert ap.ANALISE_SIMPLIFICADA is True
    p, _ = _painel()
    assert p.simplificado is True and [j["id"] for j in p.jogadores] == ["111", "222"]


def test_so_mostra_o_essencial_sem_etapas_antigas():
    p, _ = _painel()
    p.definir_acao("111", "2")                      # o leque do jogador mostra motivo, prova e descrição
    texto = " | ".join(_textos(p.corpo) + _textos(p.rodape) + _textos(p.topo)).lower()
    for esperado in ("link da prova", "descrição (obrigatória)", "motivo da punição", "adicionar jogador", "concluir jogador", "concluir"):
        assert esperado in texto, esperado
    for sumiu in ("antecedentes", "pendente", "julgado", "comentário", "observação interna", "nova prova", "detalhado",
                  "resultado"):
        assert sumiu not in texto, sumiu


DADOS_SEM_LINK = dict(DADOS, provas="")


def test_leque_comeca_no_primeiro_jogador_e_abre_um_de_cada_vez():
    p, _ = _painel()
    j1, j2 = p.jogadores
    assert j1["aberto"] and not j2["aberto"] and j1["corpo"].visible and not j2["corpo"].visible
    p.abrir_jogador("222")
    assert j2["aberto"] and not j1["aberto"] and j2["corpo"].visible and not j1["corpo"].visible
    j2["cabeca"].on_click(None)                      # clicar no cabeçalho fecha o leque aberto
    assert not j2["aberto"] and not j2["corpo"].visible


def test_campos_do_leque_dependem_da_punicao():
    p, _ = _painel()
    j = p.jogadores[0]
    assert not j["dd_motivo"].visible and not j["linha_prova"].visible and not j["tf_desc"].visible   # sem decisão
    p.definir_acao("111", "2")
    assert j["dd_motivo"].visible and j["linha_prova"].visible and j["tf_desc"].visible             # cartão: tudo
    p.definir_acao("111", "ban")
    assert not j["dd_motivo"].visible and j["linha_prova"].visible and j["tf_desc"].visible         # ban: sem motivo
    p.definir_acao("111", "alerta")
    assert j["dd_alerta"].visible and not j["linha_prova"].visible and not j["tf_desc"].visible     # alerta: só o tipo
    p.definir_acao("111", "nada")
    assert not j["dd_alerta"].visible and not j["linha_prova"].visible and not j["tf_desc"].visible  # nada: nada


def test_prova_vazia_usa_o_link_do_report_automaticamente():
    p, _ = _painel()                                    # o report trouxe gamersclub.com.br/highlight/1
    j1, j2 = p.jogadores
    assert "gamersclub.com.br/highlight/1" in j1["tf_prova"].helper_text and "https://gamersclub.com.br/highlight/1" in j1["tf_prova"].tooltip
    p.definir_acao("111", "2")
    j1["dd_motivo"].value = "5"
    j1["tf_desc"].value = " "                           # a descrição é obrigatória, mas pode ser só um espaço
    assert p.concluir_jogador("111")                    # sem colar nada: vale o link do report
    p.definir_acao("222", "nada")
    assert p.concluir_jogador("222") and not p.btn_final.disabled
    pay = p.payload()
    assert pay["prova"] == "https://gamersclub.com.br/highlight/1" and pay["prova_do_report"] is True
    assert pay["jogadores"][0]["prova"] == "report" and pay["jogadores"][0]["nova_prova"] == pay["prova"]
    j1["tf_prova"].value = "https://youtu.be/x"         # colou um link: ele passa na frente (e pede concluir de novo)
    j1["tf_prova"].on_change(None)
    assert not j1["concluido"] and p.btn_final.disabled
    p.concluir_jogador("111")
    pay = p.payload()
    assert pay["prova"] == "https://youtu.be/x" and pay["prova_do_report"] is False and pay["jogadores"][0]["prova"] == "nova"


def test_report_sem_link_continua_exigindo_o_link_da_prova():
    p, _ = _painel(DADOS_SEM_LINK)
    j1 = p.jogadores[0]
    assert "Cole o link da prova" in j1["tf_prova"].hint_text
    p.definir_acao("111", "2")
    j1["dd_motivo"].value = "5"
    j1["tf_desc"].value = " "
    assert not p.concluir_jogador("111") and "prova" in j1["aviso"].value.lower() and j1["aviso"].visible


def test_cada_jogador_e_concluido_separado_e_o_leque_passa_para_o_proximo():
    p, env = _painel(DADOS_SEM_LINK)
    j1, j2 = p.jogadores
    assert p.btn_final.disabled and "punição" in p.txt_faltam.value.lower()
    p.simular()
    assert env == [] and p.faixa_erro.visible
    p.definir_acao("111", "2")
    j1["dd_motivo"].value = "5"
    j1["tf_prova"].value = "https://youtu.be/x"
    assert not p.concluir_jogador("111") and "descrição" in j1["aviso"].value.lower()   # descrição obrigatória
    j1["tf_desc"].value = "xingou no chat"
    assert p.concluir_jogador("111")
    assert j1["concluido"] and not j1["aberto"] and j2["aberto"]                          # fechou e abriu o próximo
    assert "✓" in j1["selo"].value and p.btn_final.disabled and "punição" in p.txt_faltam.value.lower()
    p.definir_acao("222", "nada")                                                         # nada: sem prova nem descrição
    assert p.concluir_jogador("222") and not p.btn_final.disabled
    j1["tf_desc"].value = "mudou"                                                         # mexer reabre a pendência
    j1["tf_desc"].on_change(None)
    assert not j1["concluido"] and p.btn_final.disabled and "conclua" in p.txt_faltam.value.lower()


def test_payload_tem_motivo_prova_e_descricao_de_cada_jogador():
    p, env = _painel()
    j1, j2 = p.jogadores
    p.definir_acao("111", "3")
    j1["dd_motivo"].value = "5"
    j1["tf_prova"].value = "https://youtu.be/x"
    j1["tf_desc"].value = "  xingou no chat  "
    p.concluir_jogador("111")
    p.definir_acao("222", "1")
    j2["dd_motivo"].value = "2"
    j2["tf_prova"].value = "https://youtu.be/y"
    j2["tf_desc"].value = "racismo"
    p.concluir_jogador("222")
    p.simular()
    (pay,) = env
    a, b = pay["jogadores"]
    assert (a["id"], a["acao"], a["rep"], a["motivo_id"], a["nova_prova"], a["observacao"]) == ("111", 3, 30, "5", "https://youtu.be/x", "xingou no chat")
    assert (b["acao"], b["motivo_id"], b["nova_prova"], b["observacao"]) == (1, "2", "https://youtu.be/y", "racismo")
    assert pay["report_id"] == 7 and pay["resultado"] == "Cartão 3" and pay["comentario"].startswith("Celso")
    assert (pay["aplicavel"], pay["reportante_id"]) == (True, "rep") and pay["motivo_id"] == "5"


def test_nada_e_alerta_nao_levam_prova_nem_descricao_e_adicionar_remover_jogador():
    p, env = _painel()
    assert p.adicionar("333", extra=True) and not p.adicionar("333")
    assert [j["id"] for j in p.jogadores] == ["111", "222", "333"]
    p.definir_acao("111", "nada")
    p.definir_acao("222", "alerta")
    p.definir_acao("333", "ban")
    p.jogadores[2]["tf_prova"].value = "https://youtu.be/x"
    p.jogadores[2]["tf_desc"].value = "x"
    for jid in ("111", "222", "333"):
        assert p.concluir_jogador(jid)
    p.simular()
    j = env[0]["jogadores"]
    assert env[0]["resultado"] == "Banido" and (j[0]["nova_prova"], j[0]["observacao"]) == ("", "") and (j[1]["nova_prova"], j[1]["observacao"]) == ("", "")
    assert j[2]["observacao"] == "x" and j[2]["motivo_id"] == ""


def test_painel_completo_continua_disponivel_com_simplificado_falso():
    p = ap.construir_painel(7, DADOS, lambda: "Celso", {}, lambda x: None)
    assert not getattr(p, "simplificado", False) and hasattr(p, "dd_resultado") and hasattr(p, "tf_comentario")


def test_motivo_e_sugerido_pelo_tipo_do_report_e_ban_nao_exige_motivo():
    from modulos.garga.core import MOTIVOS_PUNICAO
    assert ap.motivo_sugerido("Mau uso do chat", MOTIVOS_PUNICAO) == "5"
    assert ap.motivo_sugerido("antijogo", MOTIVOS_PUNICAO) == "4"
    assert ap.motivo_sugerido("Toxicidade", MOTIVOS_PUNICAO) is None and ap.motivo_sugerido("", MOTIVOS_PUNICAO) is None
    p, _ = _painel(dict(DADOS, tipo_report="Discurso de ódio"))
    assert p.jogadores[0]["dd_motivo"].value == "2"
    p, _ = _painel()
    j = p.jogadores[0]
    p.definir_acao("111", "ban")
    j["tf_prova"].value = "https://youtu.be/x"
    j["tf_desc"].value = " "
    assert p.concluir_jogador("111")   # ban usa o motivo fixo do Garga


# ----------------------------------------------------------------- identificação no cabeçalho (T6)
def _pessoas(ctrl):
    """Texto do cabeçalho -> [(nick|id principal, id pequeno ou None se oculto)]. Pessoa = Column(nick, id)."""
    if isinstance(ctrl, ft.Text):
        return [(ctrl.value, None)]
    colunas = ctrl.controls if isinstance(ctrl, ft.Row) or isinstance(ctrl.controls[0], ft.Column) else [ctrl]   # vários reportados: um embaixo do outro
    return [(c.controls[0].value, c.controls[1].value if c.controls[1].visible else None) for c in colunas]


def _ident(p):
    """[(rótulo, [(principal, id_pequeno)])] na ordem em que aparece."""
    coluna = p.topo.content.controls[0]
    grupos = [c for c in coluna.controls[0].controls if isinstance(c, ft.Container)]                      # a partida, ao lado do #id
    grupos += [c for c in (coluna.controls[1].controls if len(coluna.controls) > 1 else []) if isinstance(c, ft.Container)]
    ordem = {"Reportante:": 0, "Partida:": 1, "Reportado:": 2, "Reportados:": 2}
    achados = [(g.content.controls[0].value, _pessoas(g.content.controls[1])) for g in grupos]
    return sorted(achados, key=lambda x: ordem[x[0]])


DADOS_T6 = dict(DADOS, perfil_reportante="1412514", nick_reportante="Zeta", id_partida="28066362",
                jogadores=[{"id": "111", "nick": "Alfa"}, {"id": "222", "nick": "Beta"}])


def test_cabecalho_ordem_reportante_partida_reportados_nick_em_cima_e_id_embaixo():
    p, _ = _painel(DADOS_T6)
    assert _ident(p) == [("Reportante:", [("Zeta", "1412514")]), ("Partida:", [("28066362", None)]),
                         ("Reportados:", [("Alfa", "111"), ("Beta", "222")])]
    # o ID é um texto próprio, menor e discreto, abaixo do nick
    coluna = p.topo.content.controls[0]
    linha = coluna.controls[1]
    pessoa = linha.controls[0].content.controls[1]
    assert isinstance(pessoa, ft.Column) and pessoa.controls[1].size < pessoa.controls[0].size
    # a partida fica ao lado do #id; embaixo, reportante -> reportados lado a lado (nunca um em cima do outro)
    assert len(coluna.controls[0].controls) == 2 and coluna.controls[0].controls[1].content.controls[0].value == "Partida:"
    assert isinstance(linha, ft.Row) and len(linha.controls) == 3 and isinstance(linha.controls[1], ft.Icon)
    assert linha.controls[0].content.controls[0].value == "Reportante:" and linha.controls[2].content.controls[0].value == "Reportados:"
    assert all(c.bgcolor for c in (linha.controls[0], linha.controls[2]))               # pastilhas
    completo = ap.construir_painel(7, DADOS_T6, lambda: "Celso", {}, lambda x: None)
    linha = completo.topo.content.controls[0].controls[1]
    assert [(g.content.controls[0].value, _pessoas(g.content.controls[1])) for g in linha.controls] == _ident(p)   # painel completo: igual


def test_cabecalho_busca_nick_ja_na_montagem_e_atualiza_cabecalho_e_cartao():
    dados = dict(DADOS_T6, nick_reportante="", jogadores=[{"id": "111"}, {"id": "222", "nick": "Beta"}])
    pedidos = []
    p = ap.construir_painel(7, dados, lambda: "Celso", {}, lambda x: None, simplificado=True,
                            consultar_nick=lambda jid, entregar: pedidos.append((jid, entregar)))
    assert [j for j, _ in pedidos] == ["1412514", "111"]           # pede já, só quem está sem nick (222 já tem)
    p.carregar_nicks()
    assert len(pedidos) == 2                                        # idempotente
    # enquanto carrega: só o ID, sem linha de ID embaixo
    assert _ident(p) == [("Reportante:", [("1412514", None)]), ("Partida:", [("28066362", None)]),
                         ("Reportados:", [("111", None), ("Beta", "222")])]
    pedidos[0][1]({"nick": "Zeta"})
    pedidos[1][1]({"nick": "Alfa"})
    assert _ident(p) == [("Reportante:", [("Zeta", "1412514")]), ("Partida:", [("28066362", None)]),
                         ("Reportados:", [("Alfa", "111"), ("Beta", "222")])]
    cartao = p.jogadores[0]                                          # o cartão do jogador também: nick em cima, ID embaixo
    assert cartao["tx_nick"].value == "Alfa" and cartao["tx_id"].value == "111" and cartao["tx_id"].visible


def test_falha_de_leitura_mantem_o_id_e_tenta_de_novo(monkeypatch):
    monkeypatch.setattr(ap, "ESPERA_NOVA_TENTATIVA", (0.05, 0.05))
    tentativas = []

    def consultar(jid, entregar):
        tentativas.append(jid)
        entregar({"erro": "LeituraIndisponivel", "detalhe": "navegador do Garga em uso"} if len(tentativas) < 3
                 else {"nick": "Carc"})

    p = ap.construir_painel(7, dict(DADOS_T6, nick_reportante="", jogadores=[]), lambda: "Celso", {}, lambda x: None,
                            simplificado=True, consultar_nick=consultar)
    import time
    for _ in range(40):
        if _ident(p)[0][1][0][0] == "Carc":
            break
        time.sleep(0.05)
    assert tentativas == ["1412514"] * 3 and _ident(p)[0] == ("Reportante:", [("Carc", "1412514")])


def test_cabecalho_some_graciosamente_com_dados_faltando():
    p, _ = _painel(dict(DADOS, jogadores=[{"id": "111", "nick": "Alfa"}], perfil_reportante="", id_partida=""))
    assert _ident(p) == [("Reportado:", [("Alfa", "111")])]
    p, _ = _painel(dict(DADOS, jogadores=[], perfil_reportante="55", id_partida="https://gc/partida/9?x=1"))
    assert _ident(p) == [("Reportante:", [("55", None)]), ("Partida:", [("9", None)])]   # link colado: só o ID entra
    p, _ = _painel(dict(DADOS, jogadores=[], perfil_reportante="", id_partida=""))
    assert len(p.topo.content.controls[0].controls) == 1   # nada a mostrar: só o número


def test_ids_sem_nick_para_buscar_na_chegada():
    assert ap.ids_sem_nick(dict(perfil_reportante="9", jogadores=[{"id": "1", "nick": "A"}, {"id": "2"}, {"id": "2"}])) == ["9", "2"]
    assert ap.ids_sem_nick(dict(perfil_reportante="9", nick_reportante="Z", jogadores=[])) == []


def test_extracao_guarda_o_nick_do_reportante_quando_a_pagina_traz():
    from modulos.toxi import analise_report as ar
    d = ar.extrair_dados_report("Perfil do Reportante: 1412514 - Zeta\nLink da Partida 55\nProvas\nx\nDescrição do Report\nt\nJogadores reportados\nJogador: 1 - a\n")
    assert d["perfil_reportante"] == "1412514" and d["nick_reportante"] == "Zeta"
    d = ar.extrair_dados_report("Perfil do Reportante: 7\nLink da Partida 55\nProvas\nx\n")
    assert d["perfil_reportante"] == "7" and d["nick_reportante"] == ""
