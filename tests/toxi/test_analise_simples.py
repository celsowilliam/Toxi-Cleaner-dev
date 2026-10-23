"""Análise simplificada (T5): só punição por jogador, prova, descrição opcional, adicionar jogador e concluir."""
import flet as ft

from modulos.toxi import analise_painel as ap

DADOS = {"provas": "gamersclub.com.br/highlight/1", "descricao": "xingou", "perfil_reportante": "rep",
         "id_partida": "28066362", "tipo_report": "Toxicidade",
         "jogadores": [{"id": "111", "nick": "Alfa"}, {"id": "222"}]}


def _painel(dados=None, env=None):
    env = [] if env is None else env
    return ap.construir_painel(7, dados or DADOS, lambda: "Celso", {}, env.append, simplificado=True), env


def _textos(c, acc=None):
    acc = [] if acc is None else acc
    v = getattr(c, "value", None) or getattr(c, "text", None) or getattr(c, "hint_text", None)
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
    texto = " | ".join(_textos(p.corpo) + _textos(p.rodape) + _textos(p.topo)).lower()
    for esperado in ("punição por jogador", "link da prova", "descrição (opcional)", "adicionar jogador", "concluir"):
        assert esperado in texto, esperado
    for sumiu in ("antecedentes", "pendente", "julgado", "comentário", "observação interna", "nova prova", "detalhado",
                  "resultado"):
        assert sumiu not in texto, sumiu


def test_concluir_exige_punicao_de_todos_e_prova_so_se_houver_punicao():
    p, env = _painel()
    assert p.btn_final.disabled and "punição" in p.txt_faltam.value.lower()
    p.definir_acao("111", "2")
    p.definir_acao("222", "nada")
    assert p.btn_final.disabled and "prova" in p.txt_faltam.value.lower()
    p.simular()
    assert env == [] and p.faixa_erro.visible
    p.tf_prova.value = "https://youtu.be/x"
    p.recalcular()
    assert p.btn_final.disabled and "motivo" in p.txt_faltam.value.lower()   # cartão exige o motivo
    p.dd_motivo.value = "5"
    p.recalcular()
    assert not p.btn_final.disabled
    # todos "nada": não precisa de prova
    p2, _ = _painel()
    p2.definir_acao("111", "nada")
    p2.definir_acao("222", "nada")
    assert not p2.btn_final.disabled


def test_payload_mantem_o_formato_e_aplica_a_prova_e_a_descricao_so_a_quem_tem_acao():
    p, env = _painel()
    p.definir_acao("111", "3")
    p.definir_acao("222", "nada")
    p.tf_prova.value = "https://youtu.be/x"
    p.tf_descricao.value = "  xingou no chat  "
    p.dd_motivo.value = "5"
    p.recalcular()
    p.simular()
    (pay,) = env
    j1, j2 = pay["jogadores"]
    assert (j1["id"], j1["acao"], j1["rep"], j1["nova_prova"], j1["observacao"]) == ("111", 3, 30, "https://youtu.be/x", "xingou no chat")
    assert (j2["acao"], j2["rep"], j2["nova_prova"], j2["observacao"]) == ("nada", None, "", "")
    assert pay["report_id"] == 7 and pay["resultado"] == "Cartão 3" and pay["comentario"].startswith("Celso")
    assert (pay["aplicavel"], pay["prova"], pay["motivo_id"], pay["reportante_id"]) == (True, "https://youtu.be/x", "5", "rep")


def test_descricao_e_opcional_e_adicionar_remover_jogador():
    p, env = _painel()
    assert p.adicionar("333", extra=True) and not p.adicionar("333")
    assert [j["id"] for j in p.jogadores] == ["111", "222", "333"]
    for jid in ("111", "222", "333"):
        p.definir_acao(jid, "ban")
    p.tf_prova.value = "https://youtu.be/x"
    p.recalcular()
    p.simular()
    assert env and env[0]["resultado"] == "Banido" and env[0]["jogadores"][2]["observacao"] == ""


def test_painel_completo_continua_disponivel_com_simplificado_falso():
    p = ap.construir_painel(7, DADOS, lambda: "Celso", {}, lambda x: None)
    assert not getattr(p, "simplificado", False) and hasattr(p, "dd_resultado") and hasattr(p, "tf_comentario")


def test_motivo_e_sugerido_pelo_tipo_do_report_e_ban_nao_exige_motivo():
    from modulos.garga.core import MOTIVOS_PUNICAO
    assert ap.motivo_sugerido("Mau uso do chat", MOTIVOS_PUNICAO) == "5"
    assert ap.motivo_sugerido("antijogo", MOTIVOS_PUNICAO) == "4"
    assert ap.motivo_sugerido("Toxicidade", MOTIVOS_PUNICAO) is None and ap.motivo_sugerido("", MOTIVOS_PUNICAO) is None
    p, _ = _painel(dict(DADOS, tipo_report="Discurso de ódio"))
    assert p.dd_motivo.value == "2"
    p, _ = _painel()
    p.definir_acao("111", "ban")
    p.definir_acao("222", "nada")
    p.tf_prova.value = "https://youtu.be/x"
    p.recalcular()
    assert not p.btn_final.disabled   # ban usa o motivo fixo do Garga


# ----------------------------------------------------------------- identificação no cabeçalho (T6)
def _pessoas(ctrl):
    """Texto do cabeçalho -> [(nick|id principal, id pequeno ou None se oculto)]. Pessoa = Column(nick, id)."""
    if isinstance(ctrl, ft.Text):
        return [(ctrl.value, None)]
    colunas = ctrl.controls if isinstance(ctrl, ft.Row) else [ctrl]
    return [(c.controls[0].value, c.controls[1].value if c.controls[1].visible else None) for c in colunas]


def _ident(p):
    """[(rótulo, [(principal, id_pequeno)])] na ordem em que aparece."""
    linha = p.topo.content.controls[0].controls[1]
    return [(g.content.controls[0].value, _pessoas(g.content.controls[1])) for g in linha.controls]


DADOS_T6 = dict(DADOS, perfil_reportante="1412514", nick_reportante="Zeta", id_partida="28066362",
                jogadores=[{"id": "111", "nick": "Alfa"}, {"id": "222", "nick": "Beta"}])


def test_cabecalho_ordem_reportante_partida_reportados_nick_em_cima_e_id_embaixo():
    p, _ = _painel(DADOS_T6)
    assert _ident(p) == [("Reportante:", [("Zeta", "1412514")]), ("Partida:", [("28066362", None)]),
                         ("Reportados:", [("Alfa", "111"), ("Beta", "222")])]
    # o ID é um texto próprio, menor e discreto, abaixo do nick
    pessoa = p.topo.content.controls[0].controls[1].controls[0].content.controls[1]
    assert isinstance(pessoa, ft.Column) and pessoa.controls[1].size < pessoa.controls[0].size
    # lado a lado numa só linha: reportante à esquerda, partida no centro, reportados à direita
    linha = p.topo.content.controls[0].controls[1]
    assert isinstance(linha, ft.Row) and not linha.wrap and len(linha.controls) == 3
    assert [c.alignment for c in linha.controls] == [ft.alignment.top_left, ft.alignment.top_center, ft.alignment.top_right]
    completo = ap.construir_painel(7, DADOS_T6, lambda: "Celso", {}, lambda x: None)
    linha = completo.topo.content.controls[0].controls[1]
    assert [(g.content.controls[0].value, _pessoas(g.content.controls[1])) for g in linha.controls] == _ident(p)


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
