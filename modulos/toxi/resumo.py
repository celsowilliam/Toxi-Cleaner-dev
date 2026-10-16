"""Totais do Limpar Toxi: válido + inválido + revisão + erro + sem processar = encontrados no dia."""


def totais(contagens, encontrados):
    """contagens: dict com valido, invalido, smurf, revisao, erro. `smurf` conta como inválido."""
    valido = contagens.get("valido", 0)
    invalido = contagens.get("invalido", 0) + contagens.get("smurf", 0)
    revisao = contagens.get("revisao", 0)
    erro = contagens.get("erro", 0)
    processados = valido + invalido + revisao + erro
    encontrados = max(int(encontrados or 0), processados)  # nunca menos do que já foi tratado
    return {
        "encontrados": encontrados, "valido": valido, "invalido": invalido, "revisao": revisao,
        "erro": erro, "processados": processados, "sem_processar": encontrados - processados,
    }


def linha_resumo(t):
    return (f"Encontrados no dia {t['encontrados']} · Válidos {t['valido']} · Inválidos {t['invalido']} · "
            f"Revisão {t['revisao']} · Erros {t['erro']} · Sem processar {t['sem_processar']}")


def texto_parada(processados, encontrados, motivo):
    """'Processou X de M (parou: …)' quando X < M; vazio se processou tudo."""
    if not encontrados or processados >= encontrados:
        return ""
    return f"Processou {processados} de {encontrados} (parou: {motivo or 'motivo não informado'})"
