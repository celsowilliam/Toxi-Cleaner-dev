"""Tratamento central de falha: exceção -> o que aconteceu, por que (causa provável) e o que fazer, em português simples.

Quem chama diz ONDE (tela, passo, report) e se algo FOI GRAVADO. O detalhe técnico vai para o log, nunca para a tela:
ver `detalhe_tecnico`, que tira link, e-mail, Steam, IP e números longos.
"""
from __future__ import annotations

import re

# (marca no tipo ou na mensagem, o que aconteceu, causa provável, o que fazer). A 1ª que bater vale.
_CAUSAS = (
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
_PADRAO = ("Aconteceu um erro inesperado", "não identificada", "analise na GC; se repetir, avise o time")
_SIGILO = ((re.compile(r"(?:https?://|www\.)\S+"), "[link]"), (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
           (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "[ip]"), (re.compile(r"\b\d{7,}\b"), "[numero]"))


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
    linhas = str(erro).replace("Message: ", "").strip().splitlines()
    texto = linhas[0][:200] if linhas else ""
    for padrao, troca in _SIGILO:
        texto = padrao.sub(troca, texto)
    return f"{type(erro).__name__}: {texto}"
