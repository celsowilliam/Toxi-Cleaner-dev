"""Ajuda dos testes do painel de análise: preenche e conclui cada jogador, como o staff faz um a um."""


def concluir_todos(p, prova=None, motivo=None, desc=None):
    """Para cada jogador com cartão/ban preenche prova, motivo e descrição (se não vierem, uma descrição de um espaço) e
    conclui o jogador; Nada e Alerta só são concluídos."""
    for j in p.jogadores:
        if j["acao"] not in (None, "nada", "alerta"):
            if prova is not None:
                j["tf_prova"].value = prova
            if motivo is not None and j["dd_motivo"].visible is not False:
                j["dd_motivo"].value = motivo
            if desc is not None:
                j["tf_desc"].value = desc
            elif not j["tf_desc"].value:
                j["tf_desc"].value = " "
        p.concluir_jogador(j["id"])
