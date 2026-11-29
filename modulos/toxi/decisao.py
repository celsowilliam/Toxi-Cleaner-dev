"""Regra pura da decisão da Análise (Limpar Toxi): as ações possíveis e o papel no Devolver RP.

Fica FORA de `analise_painel.py` de propósito: aquele módulo importa a interface (flet) e, por ela, o Selenium. Quem só
precisa da regra (a seção Caso aberto do app único) importa daqui, sem trazer navegador nem motor de punição.
`analise_painel` re-exporta estes nomes, então `analise_painel.ACOES` e `analise_painel.papel_no_devolver` continuam valendo.
"""

# (valor, rótulo) na ordem da tela: Nada, Alerta, C1..C5, Ban. Valor de cartão é o número como texto.
ACOES = [("nada", "Nada"), ("alerta", "Alerta"), ("1", "C1"), ("2", "C2"), ("3", "C3"), ("4", "C4"), ("5", "C5"), ("ban", "Ban")]


def acao_de(valor):
    """Valor da tela para o valor da regra: cartão vira int (C2 -> 2); o resto fica como está."""
    return int(valor) if str(valor).isdigit() else valor


def papel_no_devolver(acao):
    """Papel do jogador no Devolver RP, pela decisão da Análise. Sem decisão ainda: não recebe devolução sugerida
    (pode virar punido depois). 'nada': Reportado, recebe a devolução. Alerta, cartão ou ban: Punido, nunca recebe."""
    if acao is None:
        return "Sem decisão"
    if acao == "nada":
        return "Reportado"
    return "Punido"
