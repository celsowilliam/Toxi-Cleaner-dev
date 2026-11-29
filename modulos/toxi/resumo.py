"""Totais do Limpar Toxi: válido + hack + smurf + hack/smurf + outros inválidos + revisão + erro + sem processar
= encontrados no dia.

Hack (cheat) e Smurf são motivos SEPARADOS. Um report cujo texto tem os dois sinais é a categoria própria
"Hack/Smurf" (não conta em dobro): assim a soma sempre fecha com o total encontrado.
"""

CATEGORIAS_INVALIDAS = ("hack", "smurf", "hacksmurf", "invalido")


def categoria_do_status(status):
    """Texto do card (ex.: 'Inválido - Smurf ❌', 'válido ✅') -> chave da categoria do Limpar Toxi."""
    st = (status or "").lower()
    if "para analisar" in st:
        return "analisar"   # modo Analisar: só leitura, ainda sem resultado
    if "erro de leitura" in st:
        return "erro"
    if "hack/smurf" in st:
        return "hacksmurf"
    if "smurf" in st:
        return "smurf"
    if "hack" in st or "xit" in st:
        return "hack"
    if "inválido" in st or "duplicado" in st:
        return "invalido"
    if "válido" in st:
        return "valido"
    return "revisao"


def eh_revisao_manual(status):
    """Revisão manual de verdade: o robô não invalidou e o report segue para a staff, então PASSOU. A categoria "revisao"
    (acima) é o balde padrão: 'Cancelado 🛑', status vazio e qualquer texto desconhecido caem nela e NÃO passaram. Na
    dúvida não conta: só vale o texto que diz "revisão"."""
    texto = (status or "").lower()
    return categoria_do_status(status) == "revisao" and "revis" in texto and "cancelad" not in texto


def totais(contagens, encontrados):
    """contagens: dict com valido, hack, smurf, hacksmurf, invalido (outros inválidos), revisao, erro.

    `revisao_manual` (opcional) é a parte de `revisao` que passou (sem os cancelados); entra em `passou`, nunca na soma
    de `processados` (já está dentro de `revisao`)."""
    g = lambda k: contagens.get(k, 0)
    valido, hack, smurf, hs, outros = g("valido"), g("hack"), g("smurf"), g("hacksmurf"), g("invalido")
    revisao, erro = g("revisao"), g("erro")
    revisao_manual = min(g("revisao_manual"), revisao)
    invalido_total = hack + smurf + hs + outros
    processados = valido + invalido_total + revisao + erro
    encontrados = max(int(encontrados or 0), processados)  # nunca menos do que já foi tratado
    return {
        "encontrados": encontrados, "valido": valido, "hack": hack, "smurf": smurf, "hacksmurf": hs,
        "invalido": outros, "invalido_total": invalido_total, "revisao": revisao, "erro": erro,
        "processados": processados, "sem_processar": encontrados - processados,
        "revisao_manual": revisao_manual, "passou": valido + revisao_manual,
    }


def linha_resumo(t):
    return (f"Encontrados no dia {t['encontrados']} · Válidos {t['valido']} · Hack {t['hack']} · Smurf {t['smurf']} · "
            f"Hack/Smurf {t['hacksmurf']} · Outros inválidos {t['invalido']} · "
            f"Revisão {t['revisao']} · Erros {t['erro']} · Sem processar {t['sem_processar']}")


def texto_invalidos_detalhe(t):
    """Linha pequena do cartão 'Inválidos': a quebra por motivo."""
    return f"Hack {t['hack']} · Smurf {t['smurf']} · Hack/Smurf {t['hacksmurf']} · Outros {t['invalido']}"


def texto_parada(processados, encontrados, motivo):
    """'Processou X de M (parou: …)' quando X < M; vazio se processou tudo."""
    if not encontrados or processados >= encontrados:
        return ""
    return f"Processou {processados} de {encontrados} (parou: {motivo or 'motivo não informado'})"
