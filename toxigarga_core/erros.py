"""Tratamento central de falha: exceção -> o que aconteceu, por que (causa provável) e o que fazer, em português simples.

Quem chama diz ONDE (tela, passo, report) e se algo FOI GRAVADO. O detalhe técnico (`detalhe_tecnico`) vai para o log, nunca
para a tela.
"""
from __future__ import annotations

import os

# (marca no tipo ou na mensagem, o que aconteceu, causa provável, o que fazer). A 1ª que bater vale.
_CAUSAS = (
    ("notificarfalhou", "Não consegui notificar o jogador, então o report não foi salvo e continua pendente",
     "o botão Notificar não apareceu ou foi barrado", "analise e notifique este report na GC"),
    ("notificacaoincerta", "Não sei se o jogador foi notificado; o report não foi salvo",
     "o clique em Notificar falhou no meio", "confira no site antes de mexer"),
    ("recusado", "O registro de ações barrou este item", "já foi feito, está em andamento ou ficou incerto",
     "confira no site antes de mexer"),
    ("naopendente: resolvido", "O report já estava resolvido", "outra pessoa ou outro PC tratou antes", "nada a fazer"),
    ("naopendente", "Não deu para confirmar que o report está pendente", "a GC está lenta ou a página veio incompleta",
     "analise este report na GC"),
    ("reportindisponivel", "A GC não abriu o report", "já tratado, apagado ou em análise por outro staff",
     "confira na GC"),
    ("reporttrocado", "A página aberta não era a deste report", "a GC está lenta ou mudou de página sozinha",
     "analise este report na GC"),
    ("salvar não confirmado", "A GC não confirmou o salvamento", "a GC está lenta ou fora do ar",
     "confira no site antes de repetir"),
    ("err_internet_disconnected", "Sem conexão", "a internet deste PC caiu", "confira a internet e rode de novo"),
    ("err_name_not_resolved", "Não achei o site", "a internet deste PC caiu", "confira a internet e rode de novo"),
    ("err_connection", "Não consegui conectar", "a internet caiu ou a GC está fora", "tente de novo em alguns minutos"),
    ("limite_de_leituras", "A nuvem da equipe recusou a leitura", "muitas leituras em pouco tempo", "espere alguns minutos"),
    ("registro_indisponivel", "Não consegui abrir o registro de ações deste PC", "o arquivo está em uso ou danificado",
     "feche o app e o Clássico, abra e tente de novo"),
    ("motor_indisponivel", "O robô não pôde ser preparado", "instalação incompleta neste PC", "avise o time"),
    ("refresherror", "O Google recusou o acesso", "o login do Google venceu", "faça o login do Google de novo"),
    ("invalid_grant", "O Google recusou o acesso", "o login do Google venceu", "faça o login do Google de novo"),
    ("gaierror", "Sem conexão", "a internet deste PC caiu", "confira a internet e tente de novo"),
    ("connectionerror", "Não consegui conectar", "a internet caiu ou o site está fora", "tente de novo em alguns minutos"),
    ("urlerror", "Não consegui conectar", "a internet caiu ou o site está fora", "tente de novo em alguns minutos"),
    ("permissionerror", "Não consegui abrir um arquivo", "ele está aberto em outro programa", "feche o programa e tente de novo"),
    ("login", "O site pediu login", "a sessão venceu", "faça o login na janela do navegador"),
    ("nosuchelement", "Não achei um campo ou botão na página", "o site mudou ou carregou incompleto",
     "analise na GC; se repetir, avise o time"),
    ("não encontrei", "Não achei o que esperava na página", "o site mudou ou carregou incompleto",
     "analise na GC; se repetir, avise o time"),
    ("timeout", "O site demorou demais", "GC lenta ou fora do ar, ou internet ruim", "tente de novo em alguns minutos"),
    ("nosuchwindow", "A janela do navegador fechou", "alguém fechou ou o navegador travou", "rode de novo"),
    ("invalidsession", "O navegador do robô caiu", "ele travou ou foi fechado", "rode de novo"),
    ("webdriver", "O navegador do robô falhou", "navegador travado ou atualizando", "feche o app, abra e rode de novo"),
)
_PADRAO = ("Aconteceu um erro inesperado", "não identificada", "tente de novo; se repetir, avise o time")


def explicar(erro: BaseException) -> dict:
    motivo = getattr(erro, "motivo", "")
    texto = f"{type(erro).__name__}: {motivo} {erro}".lower()
    for marca, o_que, por_que, fazer in _CAUSAS:
        if marca in texto:
            return {"o_que": o_que, "por_que": por_que, "fazer": fazer}
    return dict(zip(("o_que", "por_que", "fazer"), _PADRAO))


def frase(erro: BaseException, passo: str, gravou) -> str:
    """`gravou`: False = nada foi gravado; None = não dá para saber."""
    e = explicar(erro)
    marca = "Nada foi gravado" if gravou is False else "Não sei se gravou" if gravou is None else "Já foi gravado"
    fazer = "confira no site, não repita" if gravou is None else e["fazer"]
    return f"{passo}: {e['o_que']} ({e['por_que']}). {marca}; {fazer}."


def detalhe_tecnico(erro: BaseException) -> str:
    """Tipo e arquivo:linha. A mensagem fica de fora: pode trazer nick, link ou ID de jogador."""
    quadro = erro.__traceback__
    while quadro is not None and quadro.tb_next is not None:
        quadro = quadro.tb_next
    onde = "" if quadro is None else f" em {os.path.basename(quadro.tb_frame.f_code.co_filename)}:{quadro.tb_lineno}"
    return type(erro).__name__ + onde
